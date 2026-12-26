"""Verify a signed, stored output in JupyterLab at its configured base."""

import os

import nbformat
from nbformat.sign import NotebookNotary
from playwright.sync_api import expect, sync_playwright
from verify_science import POSCAR
from verify_workspace import main, prepare


def setup(root, home):
    html = prepare(root, home)
    (root / "MoS2.vasp").write_text(POSCAR)
    nb = nbformat.v4.new_notebook()
    nb.cells = [
        nbformat.v4.new_code_cell(
            "from jupyter_workdeck import workspace\nworkspace('Pilot', actions=True, editor=True, jobs_control=True)",
            execution_count=1,
            outputs=[nbformat.v4.new_output("display_data", data={"text/html": html})],
        )
    ]
    NotebookNotary().sign(nb)
    nbformat.write(nb, root / "Test.ipynb")
    return html


def exercise(url, token, root, home, html, browser_path):
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=browser_path, headless=True)
        page = browser.new_page(viewport={"width": 1550, "height": 1080})
        page.set_default_timeout(12000)
        page.goto(url + "lab/tree/Test.ipynb?token=" + token, timeout=45000)
        try:
            page.locator(".jp-Notebook .jp-CodeCell").first.wait_for(timeout=45000)
            page.locator("dialog").get_by_role("button", name="No Kernel", exact=True).click()
            v = page.frame_locator('iframe[data-workdeck-kind="workspace"]')
            d = v.frame_locator('iframe[title="Files"]')
            expect(d.locator(".row").filter(has_text="MoS2.vasp")).to_be_visible(timeout=22000)
            d.locator(".row").filter(has_text="MoS2.vasp").dblclick()
            expect(d.locator(".sci-summary")).to_contain_text("3 atoms")
            fixed = d.locator(".sci:visible canvas").element_handle()
            with page.expect_file_chooser(timeout=6000) as pending:
                page.locator(".jp-FileBrowser-toolbar").locator('[title*="Upload"]').first.click()
            pending.value.set_files(
                {"name": "fresh.txt", "mimeType": "text/plain", "buffer": b"new"}
            )

            page.locator(".lm-TabBar-tab").filter(has_text="fresh.txt").first.wait_for()
            page.locator(".lm-TabBar-tab").filter(has_text="Test.ipynb").first.click()
            expect(d.locator(".row").filter(has_text="fresh.txt")).to_be_visible()
            assert fixed.evaluate("node=>node.isConnected")
            assert (root / "fresh.txt").read_bytes() == b"new"
            print("PASS signed notebook in JupyterLab")
        finally:
            if os.getenv("WORKDECK_NOTEBOOK_SHOT"):
                page.screenshot(path=os.environ["WORKDECK_NOTEBOOK_SHOT"])
            browser.close()


if __name__ == "__main__":
    main(exercise, setup)
