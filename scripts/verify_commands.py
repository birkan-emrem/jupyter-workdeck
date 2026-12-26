"""Exercise the command menu against a local, authenticated Jupyter server."""

from __future__ import annotations

from playwright.sync_api import expect, sync_playwright
from verify_files import shot
from verify_workspace import main, prepare


def setup(root, home):
    from IPython.utils.capture import capture_output

    normal = prepare(root, home)
    from jupyter_workdeck import workspace

    with capture_output(display=True) as captured:
        workspace("Read only", root, height=650, appearance="dark")
    return normal, captured.outputs[0].data["text/html"]


def exercise(url, token, root, home, html, browser_path):
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=browser_path, headless=True)
        page = browser.new_page(viewport={"width": 1080, "height": 850})
        page.set_default_timeout(10000)
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.goto(url + "workdeck/apps/?token=" + token)
        frame = page.locator('iframe[data-workdeck-kind="workspace"]')
        v = page.frame_locator('iframe[data-workdeck-kind="workspace"]')
        d = v.frame_locator('iframe[title="Files"]')
        search = v.locator("#commands input")
        choices = v.locator("#commands .choices button")
        menu = v.locator("#palette")
        item = d.locator('.row[data-path$="/movie.xyz"]').first

        def pick(label):
            v.locator("#commands .choices").get_by_text(label, exact=True).click()

        def run(query):
            menu.click()
            search.fill(query)
            search.press("Enter")

        def mount(content):
            page.set_content("<!doctype html><body>" + content + "</body>")
            frame.evaluate("el=>el.style.height='650px'")
            expect(item).to_be_visible()

        try:
            mount(html[0])
            item.dblclick()
            canvas = d.locator(".sci:visible canvas").first
            expect(canvas).to_be_visible()
            assert canvas.bounding_box()["width"] > 420
            shot(page, "preview")
            menu.click()
            for width in (1080, 400, 1440):
                page.set_viewport_size({"width": width, "height": 850})
                expect(choices).to_have_text(["Files", "Terminal", "Workspace", "View", "System"])
                for selector in ("#commands", "#commands .choices"):
                    assert v.locator(selector).evaluate(
                        "e=>e.scrollHeight<=e.clientHeight+1 && e.scrollWidth<=e.clientWidth+1"
                    )
                shot(page, f"commands-{width}")
            search.press("ArrowDown")
            search.press("Enter")
            expect(choices).to_have_count(3)
            pick("Rename shell")
            expect(choices).to_have_count(3)
            search.press("Backspace")
            search.press("Escape")
            expect(choices).to_have_count(5)
            pick("Files")
            search.fill("rename")
            expect(choices).to_have_count(1)
            search.fill("rename shell 2")
            search.press("Enter")
            rename = v.locator("#rename-shell input")
            expect(rename).to_have_value("Shell 2")
            rename.fill("Analysis")
            rename.press("Enter")
            shell = v.locator('[data-tool="terminal2"]')
            expect(shell).to_have_attribute("aria-label", "Analysis")
            shell.click(button="right")
            expect(rename).to_have_value("Analysis")
            rename.press("Escape")
            assert not v.locator('iframe[data-workdeck-kind="terminal"]').count()
            print("PASS  five rows, nested navigation, global search and targeted rename")
            menu.press("Control+Shift+p")
            search.fill("xyzunknown")
            expect(choices).to_have_count(0)
            search.press("Enter")
            search.press("Escape")
            expect(choices).to_have_count(5)
            pick("View")
            pick("Layout")
            expect(choices).to_have_count(4)
            v.get_by_label("Back to View", exact=True).click()
            pick("Appearance")
            expect(d.locator(".designmenu select").first).to_be_visible()
            run("search files")
            expect(d.locator(".wsinput")).to_be_focused()
            run("new file")
            expect(d.locator("#newname")).to_be_visible()
            d.locator(".dialog").get_by_text("Cancel", exact=True).click()
            run("new folder")
            expect(d.locator('.row[data-path$="/New_Folder"]').first).to_be_visible()
            assert (root / "New_Folder").is_dir()
            menu.click()
            pick("Workspace")
            pick("Workspace settings")
            expect(v.locator("#commands")).to_contain_text("File actions on")
            search.press("Escape")
            pick("Save checkpoint")
            expect(v.locator("#state")).to_contain_text("Checkpoint")
            run("restore checkpoint")
            with page.expect_response("**/workdeck/workspace_load"):
                v.locator("#restore-checkpoint .primary").click()
            expect(shell).to_have_attribute("aria-label", "Analysis")
            expect(canvas).to_be_visible()
            print("PASS  appearance, file actions and confirmed checkpoint restore")
            page.set_viewport_size({"width": 400, "height": 850})
            run("search files")
            expect(d.locator(".wsinput")).to_be_visible()
            page.set_viewport_size({"width": 1080, "height": 850})
            d.locator('.row[data-path$="/input.txt"]').first.dblclick()
            d.locator("#editorbox:visible").fill("unsaved")
            run("restore checkpoint")
            expect(v.locator("#restore-checkpoint .primary")).to_be_disabled()
            page.keyboard.press("Escape")
            expect(d.locator("#editorbox:visible")).to_have_value("unsaved")
            mount(html[1])
            menu.click()
            shot(page, "commands-dark")
            pick("Files")
            expect(choices).to_have_count(4)
            search.fill("new")
            expect(choices).to_have_count(0)
            search.fill("jobs")
            search.press("Enter")
            expect(v.locator('iframe[title="Jobs"]')).to_be_visible()
            print("PASS  narrow search, dirty draft guard and read-only access")
            assert not errors, errors
        except Exception:
            shot(page, "failed")
            print("Browser errors", errors[:4])
            raise
        finally:
            browser.close()


if __name__ == "__main__":
    main(exercise, setup)
