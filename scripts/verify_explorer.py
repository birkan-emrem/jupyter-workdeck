"""Authenticated browser tests for core viewers and installed optional readers."""

from __future__ import annotations

import importlib.util
import os
import wave

from playwright.sync_api import expect, sync_playwright
from verify_files import shot
from verify_workspace import main, prepare


def setup(root, home):
    html = prepare(root, home)
    (root / "survey.csv").write_text("year,score,group\n2020,10,West\n2021,20,East\n2022,,West\n")
    (root / "second.csv").write_text("year,score,group\n2020,13,West\n2021,25,East\n")
    (root / "map.geojson").write_text(
        '{"type":"FeatureCollection","features":[{"type":"Feature","properties":{"name":"Town"},"geometry":{"type":"Point","coordinates":[10,48]}}]}'
    )
    (root / "record.json").write_text('{"one":{"name":"Town","amount":42}}')
    (root / "growing.log").write_text("first line\n" + "123456789\n" * 65000 + "last line\n")
    (root / "script.py").write_text("def example():\n    return 40 + 2\n")
    (root / "charge.cube").write_text(
        "a\nb\n1 0 0 0\n3 1 0 0\n3 0 1 0\n3 0 0 1\n1 0 0 0 0\n"
        + " ".join(str(i) for i in range(27))
        + "\n"
    )
    (root / "events.bin").write_bytes(b"hello\x00world")
    (root / "notes.md").write_text("# Reading list\n\nTwo books.")
    with wave.open(str(root / "tone.wav"), "wb") as w:
        w.setparams((1, 2, 8000, 8000, "NONE", "test"))
        w.writeframes(b"\x00" * 16000)
    for name in ["initial", "revised"]:
        folder = root / name
        folder.mkdir()
        (folder / "values").write_text(name)
    if importlib.util.find_spec("openpyxl"):
        import openpyxl

        book = openpyxl.Workbook()
        book.active.append(["Name", "Total"])
        book.active.append(["Alpha", 2])
        sheet = book.create_sheet("Budget")
        sheet.append(["Name", "Total"])
        sheet.append(["Beta", 12])
        book.save(root / "budget.xlsx")
    if importlib.util.find_spec("dulwich"):
        from dulwich import porcelain

        with porcelain.init(root) as repo:
            porcelain.add(repo, paths=[str(root / "script.py")])
            porcelain.commit(
                repo,
                message=b"Example project",
                author=b"Test <test@example.invalid>",
                committer=b"Test <test@example.invalid>",
            )
        (root / "script.py").write_text("def example():\n    return 41 + 1\n")
    if os.getenv("WORKDECK_NO_SCHEDULER"):
        (home / "bin" / "squeue").unlink()
    return html


def scenario(url, token, root, home, html, browser_path):
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=browser_path, headless=True)
        page = browser.new_page(viewport={"width": 1360, "height": 920})
        page.set_default_timeout(10000)
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.goto(url + "workdeck/apps/?token=" + token, timeout=30000)
        page.set_content("<!doctype html><body>" + html + "</body>")
        v = page.frame_locator('iframe[data-workdeck-kind="workspace"]')
        d = v.frame_locator('iframe[title="Files"]')
        pane = d.locator(".tabpane.activepane")

        def file(name):
            return d.locator('.row[data-path$="/' + name + '"]').first

        def show(name):
            file(name).dblclick()
            expect(pane).to_contain_text(name)

        def mode(label):
            pane.get_by_label("View", exact=True).select_option(label)

        def btn(name):
            return pane.get_by_role("button", name=name, exact=True)

        def more(label):
            d.locator('[data-fcmd="more"]').first.click()
            d.locator(".wd-file-menu").get_by_text(label, exact=True).click()

        def compare(a, b):
            file(a).click()
            file(b).click(modifiers=["Control"])
            more("Compare selection")

        try:
            show("survey.csv")
            expect(pane.locator("tbody tr")).to_have_count(3)
            if os.getenv("WORKDECK_NO_SCHEDULER"):
                expect(v.locator('[data-tool="jobs"]')).to_have_count(0)
            pane.get_by_label("Filter rows").fill("West")
            expect(pane.locator("tbody tr")).to_have_count(2)
            btn("Missing").click()
            expect(pane.locator("tbody tr")).to_have_count(1)
            btn("Missing").click()
            pane.get_by_label("Filter rows").fill("")
            mode("Statistics")
            expect(pane.locator("tbody tr").nth(1)).to_contain_text("15")
            mode("Plot")
            for kind in ("Line", "Scatter", "Histogram", "Heatmap", "Bar"):
                pane.get_by_label("Plot type").select_option(kind)
                expect(pane.locator(".wx-plot")).to_be_visible()
            shot(page, "plot")
            mode("Raw")
            expect(pane.locator(".wx-raw")).to_contain_text("West")
            pane.get_by_label("Find on page").fill("202")
            expect(pane.locator("mark")).to_have_count(3)
            btn(".*").click()
            pane.get_by_label("Find on page").fill("20[0-9]{2}")
            expect(pane.locator("mark").first).to_have_text("2020")
            print("PASS  filter, missing values, statistics, five plots, raw and regex")
            show("growing.log")
            pane.get_by_label("Find on page").fill("last line")
            expect(pane).to_contain_text("0 matches")
            btn("Scan next").click()
            expect(pane.locator("mark").first).to_have_text("last line", timeout=17000)
            pane.get_by_label("Find on page").fill("")
            btn("Tail").click()
            expect(pane.locator(".wx-raw")).to_contain_text("last line")
            pane.get_by_label("Line", exact=True).fill("65002")
            btn("Go").click()
            expect(pane.locator(".wx-number").first).to_have_text("65002")
            btn("Live").click()
            with (root / "growing.log").open("a") as f:
                f.write("new observation\n")
            expect(pane.locator(".wx-raw")).to_contain_text("new observation", timeout=17000)
            show("events.bin")
            mode("Hex")
            expect(pane.locator(".wx-raw")).to_contain_text("hello.world")
            show("record.json")
            mode("Tree")
            pane.locator("summary").filter(has_text="one").click()
            expect(pane).to_contain_text("Town")
            show("map.geojson")
            expect(pane.locator(".wx-space")).to_be_visible()
            shot(page, "map")
            show("tone.wav")
            expect(pane.locator("audio")).to_be_visible()
            show("notes.md")
            expect(pane.locator("h1")).to_have_text("Reading list")
            print("PASS  large file line jump and follow, hex, tree, map, audio and Markdown")
            compare("survey.csv", "second.csv")
            expect(pane.locator(".wx-diff")).to_contain_text("East")
            btn("Overlay plots").click()
            expect(pane.locator(".wx-plot")).to_be_visible()
            compare("initial", "revised")
            expect(pane.locator(".wx-table")).to_contain_text("Different")
            show("script.py")
            btn("Tools").click()
            expect(pane.get_by_label("Outline")).to_contain_text("example")
            if (root / ".git").exists():
                btn("Git").click()
                expect(pane).to_contain_text("Modified")
                expect(pane).to_contain_text("Example project")
            print(
                "PASS  file and folder comparisons, overlay and code tools",
                "with Git" if (root / ".git").exists() else "",
            )
            if (root / "budget.xlsx").exists():
                show("budget.xlsx")
                expect(pane).to_contain_text("Alpha")
                pane.get_by_label("Worksheet").select_option("1")
                expect(pane).to_contain_text("Beta")
                print("PASS  spreadsheet switching")
            if importlib.util.find_spec("skimage"):
                show("charge.cube")
                expect(pane.locator(".wx-space")).to_be_visible()
                btn("Isosurface").click()
                expect(pane).to_contain_text("triangles", timeout=20000)
                shot(page, "surface")
                print("PASS  volume slice and isosurface")
            show("movie.xyz")
            btn("Live").click()
            with (root / "movie.xyz").open("a") as f:
                f.write("2\nframe\nH 0 0 0\n")
            page.wait_for_timeout(5800)
            expect(pane.locator(".sci-summary")).to_contain_text("Frame 2 / 2")
            with (root / "movie.xyz").open("a") as f:
                f.write("H 0 0 1.1\n")
            expect(pane.locator(".sci-summary")).to_contain_text("Frame 3 / 3", timeout=16000)
            print("PASS  incomplete append and live final frame")
            d.get_by_text("Templates", exact=True).first.click()
            page.once("dialog", lambda dlg: dlg.accept("demo"))
            d.get_by_text("Data analysis", exact=True).first.click()
            expect(file("analysis.py")).to_be_visible()
            more("Apps in this folder")
            apps = v.frame_locator('iframe[title="Apps"]')
            expect(apps.locator(".launch-folder")).to_contain_text(str(root / "demo"))
            apps.locator("#pda-manage-apps").click()
            apps.locator('input[name="command"]').fill("demo-app")
            expect(apps.locator('input[name="id"]')).to_have_value("demo-app")
            print("PASS  project creation, Apps folder and form defaults")
            assert not errors, errors
        except Exception:
            shot(page, "failed")
            print("Errors", errors[:2], "Pane", pane.inner_text(timeout=3000)[:450])
            raise
        finally:
            browser.close()


if __name__ == "__main__":
    main(scenario, setup)
