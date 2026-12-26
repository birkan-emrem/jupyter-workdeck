"""Fault-injection UI checks for missing assets, damaged layouts and stale responses."""

from __future__ import annotations

from playwright.sync_api import expect, sync_playwright
from verify_files import shot
from verify_workspace import main, prepare


def setup(root, home):
    (root / "subfolder").mkdir()
    (root / "subfolder" / "data.txt").write_text("first")
    (root / "old").mkdir()
    (root / "old" / "stale.txt").write_text("stale")
    (root / "new").mkdir()
    (root / "new" / "current.txt").write_text("current")
    return prepare(root, home)


def exercise(url, token, root, home, html, browser_path):
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=browser_path, headless=True)
        page = browser.new_page(viewport={"width": 1000, "height": 920})
        page.set_default_timeout(12000)
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.goto(url + "workdeck/apps/?token=" + token, timeout=30000)

        def mount():
            page.set_content("<!doctype html><body>" + html + "</body>")
            return page.frame_locator('iframe[data-workdeck-kind="workspace"]')

        def item(name):
            return d.locator('.row[data-path$="/' + name + '"]').first

        try:
            page.route(
                "**/workdeck/static/*/workdeck_shell.css*",
                lambda route: route.fulfill(status=404, body=""),
            )
            v = mount()
            expect(v.locator("#wd-loading")).to_contain_text("HTTP 404")
            expect(v.locator("#wd-loading")).to_contain_text("second Open OnDemand session")
            page.unroute("**/workdeck/static/*/workdeck_shell.css*")
            print("PASS  missing assets show recovery instructions")
            v = mount()
            d = v.frame_locator('iframe[title="Files"]')
            expect(item("subfolder")).to_be_visible()
            # Hold one response until after the next folder is already displayed.
            saved = []

            def delay(route):
                if str(root / "old") == route.request.post_data_json["path"]:
                    saved.append(route)
                else:
                    route.continue_()

            page.route("**/workdeck/list", delay)
            with page.expect_request(
                lambda req: (
                    req.url.endswith("/workdeck/list")
                    and req.post_data_json["path"] == str(root / "old")
                )
            ):
                item("old").dblclick()
            item("new").dblclick()
            expect(item("current.txt")).to_be_visible()
            with page.expect_response("**/workdeck/list"):
                saved[0].continue_()
            expect(item("stale.txt")).to_have_count(0)
            expect(item("current.txt")).to_be_visible()
            page.unroute("**/workdeck/list")
            print("PASS  delayed folder response cannot reverse navigation")

            def up():
                d.locator(".toolbar button").nth(2).click()
                expect(item("subfolder")).to_be_visible()

            up()
            item("subfolder").dblclick()
            item("data.txt").dblclick()
            box = d.locator("#editorbox:visible")
            expect(box).to_have_value("first")
            (root / "subfolder/data.txt").write_text("revised")
            d.locator(".wd-outside-note").get_by_text("Reload", exact=True).click()
            expect(box).to_have_value("revised")
            expect(d.locator(".wd-outside-note")).to_have_count(0)
            up()
            item("subfolder").click()
            page.keyboard.press("F2")
            d.locator("#renamename").fill("renamed")
            d.locator(".dialog").get_by_text("Rename", exact=True).last.click()
            expect(item("renamed")).to_be_visible()
            box.fill("after rename")
            with page.expect_response("**/workdeck/write") as response:
                d.get_by_text("Save", exact=True).filter(visible=True).first.click()
            assert response.value.ok
            assert (root / "renamed/data.txt").read_text() == "after rename"
            print("PASS  external reload, rename folder, save nested editor to new path")
            v.locator("#save").click()
            expect(v.locator("#state")).to_contain_text("Checkpoint")
            layout = next((home / "state/workspaces").glob("*.json"))
            damaged = '{"schema":1,"incomplete":'
            layout.write_text(damaged)
            v = mount()
            expect(v.locator("#error")).to_contain_text("preserved")
            v.get_by_text("Open without checkpoints", exact=True).click()
            expect(v.locator("#save")).to_be_disabled()
            d = v.frame_locator('iframe[title="Files"]')
            expect(item("renamed")).to_be_visible()
            assert layout.read_text() == damaged
            page.set_viewport_size({"width": 400, "height": 920})
            item("movie.xyz").dblclick()
            expect(d.locator(".sci:visible canvas")).to_be_visible()
            assert d.locator(".sci:visible canvas").bounding_box()["width"] > 250
            d.locator(".wd-switch").get_by_text("Files", exact=True).click()
            expect(item("movie.xyz")).to_be_visible()
            d.locator(".wd-switch").get_by_text("Preview", exact=False).click()
            expect(d.locator(".sci:visible canvas")).to_be_visible()
            print("PASS  narrow-screen Files and Preview navigation")
            print("PASS  temporary workspace preserves the damaged checkpoint")
            assert not errors, errors
        except Exception:
            shot(page, "failed")
            print("Browser errors", errors[:2])
            raise
        finally:
            browser.close()


if __name__ == "__main__":
    main(exercise, setup)
