"""Run a local authenticated Workdeck browser test with isolated scheduler executables.

Requires a POSIX host, the installed candidate, JupyterLab, requests, Playwright and
Chromium. Only the server subprocess can see the fake Slurm commands. This test
does not run notebook code through a kernel or contact any external scheduler.
"""

from __future__ import annotations

import argparse
import os
import re
import secrets
import socket
import subprocess
import sys
import time
from pathlib import Path
from tempfile import TemporaryDirectory

import requests
from playwright.sync_api import expect, sync_playwright


def prepare(root, home):
    (root / "input.txt").write_text("before\n")
    (root / "spare.txt").write_text("recover me")
    (root / "movie.xyz").write_text("2\nframe\nH 0 0 0\nH 0 0 0.75\n" * 2)
    (root / "qe.out").write_text("total energy = -22.1 Ry\n!    total energy = -23.2 Ry\n")
    (root / "slurm-42.out").write_text("Output fixture\n")
    (root / "demo.sbatch").write_text("#!/bin/sh\n#SBATCH --nodes=2\necho fixture\n")
    fake = home / "bin"
    fake.mkdir()
    for name, cmd in {
        "squeue": "echo '42|RUNNING|test|16|1|gpu:1|0:10|1:00|host|Si-32'",
        "sbatch": 'while IFS= read -r line; do echo "$line"; done > "$HOME/received"; echo 903',
        "scancel": 'echo "$1" > "$HOME/canceled"',
        "xpu-smi": "echo 'Synthetic GPU sample'",
    }.items():
        path = fake / name
        path.write_text("#!/bin/sh\n" + cmd + "\n")
        path.chmod(0o700)
    conf = home / "config" / "jupyter_server_config.d"
    conf.mkdir(parents=True)
    (conf / "workdeck.json").write_text(
        '{"ServerApp":{"jpserver_extensions":{"jupyter_workdeck.server":true}}}'
    )
    os.environ.update(
        HOME=str(home),
        JUPYTER_CONFIG_DIR=str(home / "config"),
        JUPYTER_RUNTIME_DIR=str(home / "runtime"),
        JUPYTER_DATA_DIR=str(home / "data"),
        IPYTHONDIR=str(home / "ipython"),
        JUPYTER_WORKDECK_HOME=str(home / "state"),
    )
    from IPython.utils.capture import capture_output

    from jupyter_workdeck import workspace

    here = Path.cwd()
    try:
        os.chdir(root)
        with capture_output(display=True) as captured:
            workspace("Pilot", actions=True, editor=True, jobs_control=True)
        return captured.outputs[0].data["text/html"]
    finally:
        os.chdir(here)


def run_browser(url, token, root, home, html, browser_path):
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=browser_path, headless=True)
        context = browser.new_context(viewport={"width": 1330, "height": 960})
        page = context.new_page()
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.set_default_timeout(10000)
        page.goto(url + "workdeck/apps/?token=" + token, timeout=30000)

        def mount():
            page.set_content("<!doctype html><body>" + html + "</body>")
            frame = page.frame_locator('iframe[data-workdeck-kind="workspace"]')
            expect(frame.locator("#starting")).to_have_count(0)
            return frame

        view = mount()

        def tool(name):
            view.locator('[data-tool="' + name + '"]').click()

        def child(name):
            return view.frame_locator('iframe[title="' + name + '"]')

        def box():
            return child("Files").locator("#editorbox:visible")

        def file(name):
            child("Files").locator(".row").filter(has_text=name).first.dblclick()

        def checkpoint():
            with page.expect_response("**/workdeck/workspace_save") as saved:
                view.locator("#save").click()
            assert saved.value.status == 200
            expect(view.locator("#state")).to_contain_text("Checkpoint")

        d = child("Files")
        d.locator(".row").filter(has_text="spare.txt").first.click(button="right")
        page.once("dialog", lambda dialog: dialog.accept())
        d.locator(".menu").get_by_text("Delete", exact=True).click()
        expect(d.locator("#wd-undo")).to_be_visible()
        assert not (root / "spare.txt").exists()
        d.get_by_text("Trash", exact=True).filter(visible=True).first.click()
        d.locator("#wd-trash").get_by_text("Restore", exact=True).click()
        expect(d.locator("#wd-trash")).to_have_count(0)
        assert (root / "spare.txt").read_text() == "recover me"
        print("PASS  context menu delete and trash recovery")
        file("movie.xyz")
        expect(d.locator(".sci:visible canvas")).to_have_count(1)
        d.locator('input[aria-label="Trajectory frame"]').fill("1")
        file("qe.out")
        expect(d.locator(".sci:visible")).to_contain_text("-23.2 Ry")
        print("PASS  molecule, trajectory and QE chart")
        file("input.txt")
        box().fill("first change")
        delayed = []
        page.route("**/workdeck/write", lambda route: delayed.append(route))
        d.get_by_text("Save", exact=True).filter(visible=True).first.click()
        for _ in range(100):
            if delayed:
                break
            page.wait_for_timeout(20)
        assert len(delayed) == 1
        box().fill("a later draft")
        with page.expect_response("**/workdeck/write") as result:
            delayed[0].continue_()
        assert result.value.status == 200
        page.unroute("**/workdeck/write")
        expect(box()).to_have_value("a later draft")
        assert (root / "input.txt").read_text() == "first change"
        expect(d.locator(".status-left")).to_contain_text("Unsaved")
        print("PASS  delayed save retains newer typing")
        d.get_by_text("Review changes", exact=True).filter(visible=True).first.click()
        reviewed = d.get_by_text("Save these changes", exact=True).filter(visible=True).first
        expect(reviewed).to_be_visible()
        d.locator(".tab").nth(2).click()
        box().fill("latest draft")
        d.locator(".tab").last.click()
        reviewed.click()
        expect(d.locator(".status-left")).to_contain_text("out of date")
        d.locator(".tab").nth(2).click()
        expect(box()).to_have_value("latest draft")
        assert (root / "input.txt").read_text() == "first change"
        print("PASS  stale review blocked without losing a newer draft")
        tool("jobs")
        jobs = child("Jobs")
        expect(jobs.locator("#queue")).to_contain_text("Si-32")
        jobs.get_by_text("Output", exact=True).click()
        expect(jobs.locator("#output")).to_contain_text("Output fixture")
        jobs.locator("#pause").click()
        jobs.locator("#script").fill("demo.sbatch")
        jobs.get_by_text("Review submission").click()
        expect(jobs.locator("#source")).to_contain_text("--nodes=2")
        assert not (home / "received").exists()
        jobs.locator("#commit").click()
        expect(jobs.locator("#notice")).to_contain_text("903")
        assert (home / "received").read_bytes() == (root / "demo.sbatch").read_bytes()
        jobs.locator("#queue").get_by_text("Cancel", exact=True).click()
        expect(jobs.locator("#question")).to_contain_text("42")
        assert not (home / "canceled").exists()
        jobs.locator("#commit").click()
        expect(jobs.locator("#notice")).to_contain_text("Cancellation requested")
        assert (home / "canceled").read_text().strip() == "42"
        jobs.locator("summary").click()
        jobs.locator("#gpu").click()
        expect(jobs.locator("#gpuText")).to_contain_text("Synthetic GPU")
        print("PASS  fixture queue, output, submission, cancellation and GPU sample")
        tool("desktop")
        view.locator('button[data-layout="rows"]').click()
        t = child("Terminal")
        expect(t.locator("#state")).to_contain_text("WebSocket connected", timeout=12000)
        pid = re.search(r"pid (\d+)", t.locator("#state").inner_text()).group(1)
        t.locator(".xterm-screen").click()
        page.keyboard.type("echo $$ > live-pid")
        page.keyboard.press("Enter")
        for _ in range(100):
            if (root / "live-pid").exists():
                break
            page.wait_for_timeout(30)
        assert (root / "live-pid").read_text().strip() == pid
        view.locator("#divider").press("ArrowDown")
        checkpoint()
        second = page.context.new_page()
        second.goto(url + "workdeck/apps/")
        second.set_content("<!doctype html><body>" + html + "</body>")
        peer = second.frame_locator('iframe[data-workdeck-kind="workspace"]').frame_locator(
            'iframe[title="Terminal"]'
        )
        expect(peer.locator("#state")).to_contain_text("WebSocket connected", timeout=12000)
        expect(peer.locator("#state")).to_contain_text("pid " + pid)
        expect(peer.locator(".xterm-rows")).to_contain_text("live-pid")
        t.locator(".xterm-screen").click()
        page.keyboard.type("echo test-$((7*9))")
        page.keyboard.press("Enter")
        for terminal in (t, peer):
            expect(terminal.locator(".xterm-rows")).to_contain_text("test-63")
        second.close()
        print("PASS  two viewers receive the same live terminal stream")
        (root / "input.txt").write_text("external change")
        view = mount()
        expect(view.locator("#divider")).to_have_attribute("aria-valuenow", "53")
        expect(box()).to_have_value("latest draft")
        t = child("Terminal")
        expect(t.locator("#state")).to_contain_text("WebSocket connected", timeout=12000)
        expect(t.locator("#state")).to_contain_text("pid " + pid)
        print("PASS  split ratio, live shell PID, WebSocket and unsaved draft restored")
        d = child("Files")
        with page.expect_response("**/workdeck/write") as conflict:
            d.get_by_text("Save", exact=True).filter(visible=True).first.click()
        assert conflict.value.status >= 400
        expect(box()).to_have_value("latest draft")
        assert (root / "input.txt").read_text() == "external change"
        t.get_by_text("Stop", exact=True).click()
        expect(t.locator("#state")).to_contain_text("stopped", timeout=12000)
        print("PASS  outside edit protected and terminal stopped")
        assert not errors, errors
        browser.close()


def main(scenario=run_browser, setup=prepare):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--chromium", help="Optional Chromium binary")
    parser.add_argument("--base-url", default="/node/demo/8874/")
    args = parser.parse_args()
    if os.name != "posix" or not re.fullmatch(r"/(?:[A-Za-z0-9_-]+/)*", args.base_url):
        parser.error("Use a POSIX host and a local Jupyter base path ending in /")
    # Resolve the original browser cache before prepare() isolates HOME.
    if sys.platform == "linux" and not args.chromium and not os.getenv("PLAYWRIGHT_BROWSERS_PATH"):
        cache = Path(os.getenv("XDG_CACHE_HOME") or Path.home() / ".cache")
        os.environ["PLAYWRIGHT_BROWSERS_PATH"] = str(cache.expanduser().resolve() / "ms-playwright")
    with TemporaryDirectory() as temp:
        root = Path(temp) / "root"
        home = Path(temp) / "home"
        home.mkdir()
        root.mkdir()
        from IPython.core.interactiveshell import InteractiveShell

        # IPython's display capture needs an initialized shell.
        os.environ["IPYTHONDIR"] = str(home / "ipython")
        from traitlets.config import Config

        config = Config()
        config.HistoryManager.hist_file = ":memory:"
        InteractiveShell.instance(config=config)
        html = setup(root, home)
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            port = sock.getsockname()[1]
        token = secrets.token_urlsafe(32)
        url = f"http://127.0.0.1:{port}" + args.base_url
        env = {**os.environ, "JUPYTER_TOKEN": token, "PATH": str(home / "bin"), "SHELL": "/bin/sh"}
        with (home / "log").open("w") as log:
            server = subprocess.Popen(
                [
                    sys.executable,
                    "-m",
                    "jupyterlab",
                    "--no-browser",
                    "--ServerApp.root_dir=" + str(root),
                    "--ServerApp.ip=127.0.0.1",
                    "--ServerApp.base_url=" + args.base_url,
                    "--ServerApp.port=" + str(port),
                    "--ServerApp.port_retries=0",
                    "--LabApp.extension_manager=readonly",
                ],
                env=env,
                cwd=root,
                stdout=log,
                stderr=log,
            )
            try:
                # Cold imports can be slow on shared filesystems and loaded runners.
                deadline = time.monotonic() + 90
                while time.monotonic() < deadline:
                    try:
                        response = requests.get(
                            url + "api/status",
                            headers={"Authorization": "token " + token},
                            timeout=1,
                        )
                        if response.ok:
                            break
                    except (requests.ConnectionError, requests.Timeout):
                        pass
                    if server.poll() is not None:
                        raise RuntimeError("The test Jupyter server exited early.")
                    time.sleep(0.2)
                else:
                    raise RuntimeError("Timed out waiting for the test Jupyter server.")
                scenario(url, token, root, home, html, args.chromium)
            finally:
                server.terminate()
                try:
                    server.wait(10)
                except subprocess.TimeoutExpired:
                    server.kill()
                    server.wait()


if __name__ == "__main__":
    main()
