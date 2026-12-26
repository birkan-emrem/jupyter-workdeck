"""Smoke-test all panels using only the zero-argument notebook entry point."""

from __future__ import annotations

import os

from playwright.sync_api import expect, sync_playwright
from verify_files import shot
from verify_workspace import main, prepare


def setup(root, home):
    prepare(root, home)
    from IPython.utils.capture import capture_output

    from jupyter_workdeck import workspace

    previous = os.getcwd()
    try:
        os.chdir(root)
        with capture_output(display=True) as captured:
            workspace()
        assert len(captured.outputs) == 1
        return captured.outputs[0].data["text/html"]
    finally:
        os.chdir(previous)


def exercise(url, token, root, home, html, browser_path):
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=browser_path, headless=True)
        page = browser.new_page(viewport={"width": 1080, "height": 900})
        page.set_default_timeout(12000)
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.goto(url + "workdeck/apps/?token=" + token)
        v = page.frame_locator('iframe[data-workdeck-kind="workspace"]')

        def mount():
            page.set_content("<!doctype html><body>" + html + "</body>")
            expect(v.locator("#project")).to_have_text("My Project")
            expect(v.locator("#path")).to_have_text(str(root))
            expect(v.locator("#access")).to_have_text("Files read only")
            expect(v.locator("#tabs button")).to_have_count(8)

        def open_tool(key, title):
            v.locator('[data-tool="' + key + '"]').click()
            return v.frame_locator('iframe[title="' + title + '"]')

        try:
            mount()
            files = v.frame_locator('iframe[title="Files"]')
            expect(files.locator('.row[data-path$="/movie.xyz"]').first).to_be_visible()
            expect(files.locator('[data-fcmd="upload"]')).to_have_count(0)
            expect(v.locator('iframe[data-workdeck-kind="terminal"]')).to_have_count(0)
            shot(page, "default")
            for key, title in (
                ("terminal", "Terminal"),
                ("terminal2", "Shell 2"),
                ("terminal3", "Shell 3"),
            ):
                t = open_tool(key, title)
                expect(t.locator("#state")).to_contain_text("WebSocket connected", timeout=15000)
                t.locator(".xterm-screen").click()
                page.keyboard.type("echo ready-$((13*17))")
                page.keyboard.press("Enter")
                expect(t.locator(".xterm-rows")).to_contain_text("ready-221")
                t.get_by_text("Stop", exact=True).click()
                expect(t.locator("#state")).to_contain_text("stopped", timeout=12000)
            print("PASS  default workspace root, permissions and three real shells")
            apps = open_tool("apps", "Apps")
            apps.locator("#pda-manage-apps").click()
            expect(apps.locator("#pda-app-form")).to_be_visible()
            expect(apps.locator("#pda-editor-source option")).to_have_count(4)
            apps.locator("#pda-editor-cancel").click()
            web = open_tool("browser", "Browser")
            expect(web.locator("#pdb-address")).to_be_visible()
            jobs = open_tool("jobs", "Jobs")
            expect(jobs.locator("#queue")).to_contain_text("Si-32", timeout=12000)
            open_tool("monitor", "Monitor")
            expect(v.locator("#numbers")).to_contain_text("Terminals")
            v.locator("#system").click()
            expect(v.locator("#diagnostics")).to_contain_text("Server API")
            v.locator("#diagnostics .dialog-head button").click()
            print(
                "PASS  Apps registration form, Browser panel, fixture jobs, monitor and diagnostics"
            )
            open_tool("desktop", "Files")
            v.locator('[data-tool="browser"]').click(button="left", modifiers=["Shift"])
            with page.expect_response("**/workdeck/workspace_save") as saved:
                v.locator("#save").click()
            assert saved.value.ok
            expect(v.locator("#state")).to_contain_text("Checkpoint")
            mount()
            expect(v.locator("#stage")).to_have_attribute("data-layout", "columns")
            expect(web.locator("#pdb-address")).to_be_visible()
            expect(files.locator('.row[data-path$="/movie.xyz"]').first).to_be_visible()
            print("PASS  checkpoint and restore with no notebook arguments")
            assert not errors, errors
        except Exception:
            shot(page, "failed")
            print("Browser errors", errors[:4])
            raise
        finally:
            browser.close()


if __name__ == "__main__":
    main(exercise, setup)
