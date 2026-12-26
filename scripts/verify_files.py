"""Live browser qualification of file watching, storage and shell navigation."""

from __future__ import annotations

import os
import zipfile
from pathlib import Path

from playwright.sync_api import expect, sync_playwright
from verify_workspace import main, prepare


def setup(root, home):
    for name in ("alpha", "beta", "gamma"):
        (root / name).mkdir()
    (root / ".hidden.txt").write_text("private")
    (root / "alpha" / "one.txt").write_text("one")
    (root / "alpha" / "two.txt").write_text("two")
    for i in range(90):
        (root / "gamma" / f"test-{i:02}.txt").write_text(str(i))
    with zipfile.ZipFile(root / "results.zip", "w") as archive:
        archive.writestr("run-a/energy.out", "1")
        archive.writestr("run-b/forces.out", "2")
    return prepare(root, home)


def shot(page, name):
    folder = os.getenv("WORKDECK_TEST_SHOTS")
    if folder:
        folder = Path(folder)
        folder.mkdir(parents=True, exist_ok=True)
        page.locator('iframe[data-workdeck-kind="workspace"]').screenshot(
            path=folder / (name + ".png")
        )


def exercise(url, token, root, home, html, browser_path):
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=browser_path, headless=True)
        p = browser.new_page(viewport={"width": 1400, "height": 955})
        p.set_default_timeout(12000)
        errors = []
        p.on("pageerror", lambda e: errors.append(str(e)))
        p.goto(url + "workdeck/apps/?token=" + token, timeout=30000)

        def mount():
            p.set_content("<!doctype html><body>" + html + "</body>")
            return p.frame_locator('iframe[data-workdeck-kind="workspace"]')

        v = mount()
        d = v.frame_locator('iframe[title="Files"]')

        def item(name):
            return d.locator(".row").filter(has_text=name).first

        def button(cmd):
            return d.locator('[data-fcmd="' + cmd + '"]')

        def up():
            d.locator(".toolbar button").nth(2).click()
            expect(item("alpha")).to_be_visible()

        def clickTool(name):
            v.locator('[data-tool="' + name + '"]').click()

        def checkpoint():
            with p.expect_response("**/workdeck/workspace_save") as saved:
                v.locator("#save").click()
            assert saved.value.status == 200
            expect(v.locator("#state")).to_contain_text("Checkpoint")

        try:
            expect(item("alpha")).to_be_visible()
            expect(item(".hidden.txt")).to_have_count(0)
            button("hidden").click()
            expect(item(".hidden.txt")).to_be_visible()
            button("hidden").press("Control+h")
            expect(item(".hidden.txt")).to_have_count(0)
            print("PASS  hidden items are opt-in")
            (root / "from-ood.txt").write_text("incoming")
            expect(item("from-ood.txt")).to_be_visible(timeout=9000)
            item("from-ood.txt").dblclick()
            box = d.locator("#editorbox:visible")
            box.fill("private draft")
            (root / "from-ood.txt").write_text("external")
            expect(d.locator(".wd-outside-note")).to_contain_text("Changed on disk", timeout=9000)
            expect(box).to_have_value("private draft")
            clickTool("jobs")
            (root / "appeared.txt").write_text("late")
            clickTool("desktop")
            expect(item("appeared.txt")).to_be_visible(timeout=3000)
            (root / "appeared.txt").unlink()
            expect(item("appeared.txt")).to_have_count(0, timeout=9000)
            expect(box).to_have_value("private draft")
            print(
                "PASS  upload by another client, change alert, return refresh, deletion, draft retention"
            )
            item("results.zip").dblclick()
            expect(d.locator(".sci:visible")).to_contain_text("run-a/energy.out")
            d.get_by_label("Filter member paths").fill("forces")
            expect(d.locator(".sci:visible")).not_to_contain_text("energy.out")
            expect(d.locator(".sci:visible")).to_contain_text("forces.out")
            print("PASS  ZIP index and filter")
            item("gamma").dblclick()
            expect(item("test-55.txt")).to_be_visible()
            item("test-55.txt").click()
            y = item("test-55.txt").bounding_box()["y"]
            (root / "gamma" / "aaa.txt").write_text("new earlier entry")
            expect(item("aaa.txt")).to_be_attached(timeout=9500)
            assert abs(item("test-55.txt").bounding_box()["y"] - y) < 3
            expect(d.locator(".row.selected")).to_contain_text("test-55.txt")
            up()
            print("PASS  refresh preserves selected row and scroll anchor")
            item("alpha").dblclick()
            expect(item("one.txt")).to_be_visible()
            button("bookmark").click()
            expect(button("bookmark")).to_have_attribute("aria-pressed", "true")
            item("one.txt").click()
            item("two.txt").click(modifiers=["Control"])
            expect(d.locator(".row.selected")).to_have_count(2)
            button("more").click()
            with p.expect_download() as downloaded:
                d.get_by_text("Download selection", exact=True).click()
            with zipfile.ZipFile(downloaded.value.path()) as z:
                assert z.read("one.txt") == b"one" and z.read("two.txt") == b"two"
            button("more").click()
            d.locator(".wd-file-menu").get_by_text("Copy", exact=False).first.click()
            up()
            item("beta").dblclick()
            expect(d.locator(".row")).to_have_count(0)
            button("paste").click()
            expect(item("one.txt")).to_be_visible()
            assert (root / "beta" / "two.txt").read_text() == "two"
            d.locator("#wd-upload").set_input_files(
                {
                    "name": "blob.bin",
                    "mimeType": "application/octet-stream",
                    "buffer": b"\x00\x01\x05",
                }
            )
            expect(item("blob.bin")).to_be_visible()
            assert (root / "beta" / "blob.bin").read_bytes() == b"\x00\x01\x05"
            item("blob.bin").click()
            p.keyboard.press("Control+x")
            up()
            button("paste").click()
            expect(item("blob.bin")).to_be_visible()
            assert not (root / "beta" / "blob.bin").exists()
            print("PASS  bookmark, multiselect, ZIP download, copy, binary upload and cut")
            item("alpha").click()
            button("terminal").click()
            t = v.frame_locator('iframe[title="Terminal"]')
            expect(t.locator("#state")).to_contain_text("WebSocket connected", timeout=15000)
            expect(t.locator("#wd-cwd")).to_contain_text("alpha")
            t.locator(".xterm-screen").click()
            p.keyboard.type("pwd > cwd.txt; echo test-$((8*13))")
            p.keyboard.press("Enter")
            expect(t.locator(".xterm-rows")).to_contain_text("test-104")
            assert (root / "alpha" / "cwd.txt").read_text().strip() == str(root / "alpha")
            t.get_by_text("Find", exact=True).click()
            t.locator("#wd-search").fill("test-104")
            expect(t.locator("#wd-hits")).to_contain_text("1 / 1")
            t.locator("#wd-search").press("Escape")
            t.locator(".term-tools").click()
            t.get_by_label("Increase font size").click()
            expect(t.locator("#wd-font")).to_have_text("14 px")
            t.locator("#wd-follow").check()
            expect(item("cwd.txt")).to_be_visible()
            t.locator(".xterm-screen").click()
            p.keyboard.type("cd ../beta")
            p.keyboard.press("Enter")
            expect(d.locator(".pathbar")).to_contain_text("beta", timeout=8000)
            t.locator("#wd-term-name").click()
            v.locator("#rename-shell input").fill("Analysis")
            v.locator("#rename-shell input").press("Enter")
            t = v.frame_locator('iframe[title="Analysis"]')
            expect(t.locator("#wd-term-name")).to_have_text("Analysis")
            shot(p, "split")
            print("PASS  terminal in selected directory, search, font, live sync and rename")
            checkpoint()
            v = mount()
            t = v.frame_locator('iframe[title="Analysis"]')
            expect(t.locator("#wd-font")).to_have_text("14 px")
            expect(t.locator("#wd-cwd")).to_contain_text("beta")
            v.locator("#palette").click()
            v.locator("#commands input").fill("system diag")
            v.locator("#commands input").press("Enter")
            expect(v.locator("#diagnostics")).to_contain_text("Server API")
            v.locator("#diagnostics .primary").click()
            expect(v.locator("#diagnostics")).to_contain_text("Import OK", timeout=40000)
            shot(p, "diagnostics")
            v.locator("#diagnostics .dialog-head button").click()
            expect(t.locator("#state")).to_contain_text("WebSocket connected")
            t.get_by_text("Stop", exact=True).click()
            expect(t.locator("#state")).to_contain_text("stopped", timeout=12000)
            print("PASS  persistent shell settings, commands, diagnostics and stop")
            assert not errors, errors
        except Exception:
            shot(p, "failed")
            print("Browser errors", errors[:4])
            raise
        finally:
            browser.close()


if __name__ == "__main__":
    main(exercise, setup)
