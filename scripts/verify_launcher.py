"""Exercise the launcher against an isolated authenticated server and test executables."""

import os
from pathlib import Path

from playwright.sync_api import expect, sync_playwright
from verify_workspace import main, prepare


def setup(root, home):
    html = prepare(root, home)
    (root / "Example").mkdir()
    for path in [root / "Example" / "test app", home / "bin" / "kate", home / "bin" / "xterm"]:
        path.write_text("#!/bin/sh\nexit 0\n")
        path.chmod(0o700)
    return html


def scenario(url, token, root, home, html, browser_path):
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=browser_path, headless=True)
        page = browser.new_page(viewport={"width": 1080, "height": 850})
        page.set_default_timeout(6500)
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.goto(url + "workdeck/apps/?token=" + token)
        page.set_content("<!doctype html><body>" + html + "</body>")
        v = page.frame_locator('iframe[data-workdeck-kind="workspace"]')
        a = v.frame_locator('iframe[title="Apps"]')
        d = v.frame_locator('iframe[title="Files"]')

        def shot(label):
            shots = os.getenv("WORKDECK_TEST_SHOTS")
            if shots:
                Path(shots).mkdir(exist_ok=True, parents=True)
                page.screenshot(path=str(Path(shots) / (label + ".png")))

        def button(label):
            return a.get_by_role("button", name=label, exact=True)

        def add():
            a.locator("#pda-manage-apps").click()

        def submit():
            a.locator("#pda-save-app").click()
            expect(a.locator("dialog[open]")).to_have_count(0)

        try:
            # The toolbar is clickable before workspace_load enables tool changes.
            expect(v.locator('iframe[title="Files"]')).to_be_visible()
            apps = v.locator('[data-tool="apps"]')
            apps.click()
            expect(apps).to_have_attribute("aria-pressed", "true")
            status = a.locator("#pda-running-status")
            expect(status).to_be_visible()
            page.set_viewport_size({"width": 640, "height": 850})
            expect(status).to_be_hidden()
            expect(a.locator("#pda-manage-apps")).to_be_visible()
            page.set_viewport_size({"width": 1080, "height": 850})
            expect(status).to_be_visible()
            add()
            button("Kate").click()
            expect(a.locator('[name="accepts_files"]')).to_be_checked()
            shot("add")
            submit()
            kate = a.locator('[data-app-id="kate"]')
            expect(kate).to_be_visible()
            kate.click(button="right")
            button("Add to favorites").click()
            a.locator("#launch-collection").select_option("Favorites")
            expect(kate).to_be_visible()
            kate.click(button="right")
            button("Rename").click()
            a.locator('[name="title"]').fill("Notes")
            submit()
            expect(kate).to_contain_text("Notes")
            button("Options for Notes").click()
            button("Duplicate").click()
            submit()
            a.locator('[data-app-id="kate-2"]').click(button="right")
            page.once("dialog", lambda x: x.accept())
            button("Remove from Workdeck").click()
            expect(a.locator('[data-app-id="kate-2"]')).to_have_count(0)
            assert (home / "bin" / "kate").exists()
            add()
            a.locator("#pda-editor-source").select_option("custom")
            button("Browse project").click()
            button("▸ Example").click()
            button("test app").click()
            submit()
            expect(a.locator('[data-app-id="test-app"]')).to_be_visible()
            add()
            a.locator('[name="command"]').fill("missing-executable")
            a.locator("#pda-save-app").click()
            expect(a.locator(".pda-validation")).to_contain_text("not found")
            button("Cancel").click()
            add()
            button("XTerm").click()
            submit()
            shot("launchers")
            kate.click(button="right")
            shot("options")
            button("Close").click()
            a.locator("#pda-search").fill("Notes")
            expect(a.locator(".launch-tile")).to_have_count(1)
            a.locator("#pda-search").fill("")
            v.locator('[data-tool="desktop"]').click()
            f = d.locator('.row[data-path$="/input.txt"]').first
            f.click(button="right")
            d.locator(".menu").get_by_text("Open with…", exact=True).click()
            choice = d.locator(".wd-open-with")
            expect(choice).to_contain_text("Notes")
            shot("openwith")
            # Exercise remembered launches without needing a display or starting an executable.
            calls = []

            def intercept(route):
                calls.append(route.request.post_data_json)
                route.fulfill(json={"ok": True, "session_id": "fixture"})

            page.route("**/apps/api/v1/launch", intercept)
            choice.locator("input").check()
            choice.get_by_text("Notes", exact=False).click()
            expect(choice).to_have_count(0)
            assert calls[0]["open_file"] == str(root / "input.txt") and calls[0]["app_id"] == "kate"
            v.locator('[data-tool="desktop"]').click()
            with page.expect_request("**/apps/api/v1/launch"):
                f.dblclick()
            v.locator('[data-tool="desktop"]').click()
            f.click(button="right")
            d.locator(".menu").get_by_text("Open with…", exact=True).click()
            choice.locator("input").check()
            choice.get_by_text("Workdeck preview").click()
            expect(d.locator(".tabpane.activepane")).to_contain_text("before")
            assert not errors, errors
            print(
                "PASS launcher, suggestions, favorite, rename, copy, remove, browse, validation and file choices"
            )
        except Exception:
            shot("error")
            print("Errors", errors)
            raise
        finally:
            browser.close()


if __name__ == "__main__":
    main(scenario, setup)
