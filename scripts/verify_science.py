"""Local Jupyter and browser viewer test. Optional WORKDECK_PDB_5IY5 points at RCSB 5IY5.pdb."""

from __future__ import annotations

import os
import shutil
import struct
import time
from pathlib import Path

from playwright.sync_api import expect, sync_playwright
from verify_files import shot
from verify_workspace import main, prepare

POSCAR = """Monolayer MoS2 demo
1
3.16 0 0
-1.58 2.73664 0
0 0 14
Mo S
1 2
Direct
0.33333333 0.66666667 0.5
0.66666667 0.33333333 0.612
0.66666667 0.33333333 0.388
"""


def setup(root, home):
    (root / "MoS2.vasp").write_text(POSCAR)
    (root / "angle.xyz").write_text("3\nright angle\nC -1 0 0\nO 0 0 0\nH 0 1 0\n")
    (root / "OSZICAR").write_text(
        "DAV: 1 -12.21\n 1 F= -14.1 E0= -14.1\nDAV: 1 -14.26\n 2 F= -14.3 E0= -14.3\n"
    )
    (root / "trace.pdb").write_text(
        "".join(
            f"ATOM  {i + 1:5d}  CA  ALA {chain}{i + 1:4d}    {3.8 * i:8.3f}{y:8.3f}{0.0:8.3f}  1.00  0.00           C  \n"
            for chain, y in [("A", 0.0), ("B", 5.0)]
            for i in range(6)
        )
    )
    if os.getenv("WORKDECK_PDB_5IY5"):
        shutil.copyfile(os.environ["WORKDECK_PDB_5IY5"], root / "5IY5.pdb")
    if os.getenv("WORKDECK_LARGE"):
        with (root / "large.xyz").open("w") as stream:
            stream.write("100000\nSynthetic simple grid\n")
            for i in range(100000):
                stream.write(f"C {i % 50 * 1.5} {i // 50 % 50 * 1.5} {i // 2500 * 1.5}\n")
    return prepare(root, home)


def exercise(url, token, root, home, html, browser_path):
    with sync_playwright() as pw:
        use_gl = bool(os.getenv("WORKDECK_TEST_GL"))
        args = (
            ["--use-gl=angle", "--use-angle=swiftshader", "--enable-unsafe-swiftshader"]
            if use_gl
            else ["--disable-webgl"]
        )
        browser = pw.chromium.launch(executable_path=browser_path, headless=True, args=args)
        page = browser.new_page(viewport={"width": 1390, "height": 920})
        page.set_default_timeout(16000)
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.on("console", lambda m: print(m.text[:250]) if "graphics fallback" in m.text else None)
        page.goto(url + "workdeck/apps/?token=" + token, timeout=30000)
        page.set_content("<!doctype html><body>" + html + "</body>")
        v = page.frame_locator('iframe[data-workdeck-kind="workspace"]')
        d = v.frame_locator('iframe[title="Files"]')
        sci = d.locator(".sci:visible")
        canvas = sci.locator("canvas")
        title = "WebGL2" if use_gl else "Canvas"

        def open_file(name):
            d.locator(".row").filter(has_text=name).first.dblclick()

        def name_button(name):
            return sci.get_by_role("button", name=name, exact=True)

        def atoms(n):
            expect(sci).to_have_attribute("data-count", str(n), timeout=35000)
            expect(canvas).to_have_attribute("data-engine", title, timeout=35000)
            print("VIEW", title, n, sci.locator(".sci-summary").text_content())

        try:
            open_file("MoS2.vasp")
            atoms(3)
            expect(sci).to_have_attribute("data-links", "6")
            name_button("Repeat").click()
            for axis in "ab":
                q = sci.get_by_label("Repeat " + axis)
                q.fill("6")
                q.press("Tab")
            atoms(108)
            expect(sci).to_have_attribute("data-links", "216")
            name_button("Top").click()
            page.wait_for_timeout(300)
            shot(page, "sheet")
            with page.expect_download() as save:
                name_button("PNG").click()
            data = Path(save.value.path()).read_bytes()
            assert (
                data[:8] == b"\x89PNG\r\n\x1a\n" and max(struct.unpack(">II", data[16:24])) >= 2399
            )
            assert len(data) > 20000
            name_button("Periodic links").click()
            assert int(sci.get_attribute("data-links")) < 216
            sci.get_by_label("Representation").select_option("Space fill")
            expect(sci).to_have_attribute("data-links", "0")
            print("PASS  monolayer 6 × 6, periodic bonds, representation, high-resolution export")
            open_file("angle.xyz")
            atoms(3)
            name_button("Options").click()
            name_button("Top").click()
            page.wait_for_timeout(180)
            # Derive pixel positions from the actual canvas colors on the unrotated view.
            points = canvas.evaluate("""node=>{
                const ctx=node.getContext('2d'), w=node.width,h=node.height;
                const src=ctx.getImageData(0,0,w,h).data;
                const acc=[[0,0,0],[0,0,0],[0,0,0]];
                for(let i=0;i<src.length;i+=4){
                    const [r,g,b]=src.subarray(i,i+3);
                    const x=(i/4)%w,y=Math.floor(i/4/w);
                    const j=(x<w*.45&&g>74)?0:(r>g*1.6&&r>110)?1:(y<h*.52&&r>100&&b>115)?2:-1;
                    if(j>=0){acc[j][0]+=x;acc[j][1]+=y;acc[j][2]++;}
                }
                return acc.map(([x,y,n])=>({x:x/n*node.clientWidth/w,y:y/n*node.clientHeight/h}));
            }""")
            for j, point in enumerate(points):
                canvas.click(position=point)
                if j == 1:
                    expect(sci).to_contain_text("1.0000 Å")
            expect(sci).to_contain_text("90.00°")
            print("PASS  atom picking, distance and angle")
            open_file("movie.xyz")
            atoms(2)
            sci.get_by_label("Playback speed").select_option("1")
            name_button("Play").click()
            expect(sci).to_contain_text("Frame 2 / 2")
            name_button("Pause").click()
            open_file("trace.pdb")
            atoms(12)
            name_button("Filters").click()
            sci.get_by_label("chains", exact=True).select_option("B")
            sci.get_by_label("Representation").select_option("Trace")
            atoms(6)
            expect(sci).to_have_attribute("data-links", "5")
            print("PASS  trajectory and chain trace")
            open_file("OSZICAR")
            expect(sci).to_contain_text("-14.3 eV")
            sci.get_by_label("Output series").select_option("VASP · electronic iterations")
            expect(sci).to_contain_text("-14.26 eV")
            name_button("Live").click()
            with (root / "OSZICAR").open("a") as out:
                out.write("DAV: 2 -14.36\n")
            expect(sci).to_contain_text("-14.36 eV")
            expect(name_button("Live")).to_have_attribute("aria-pressed", "true")
            print("PASS  live series follows appended simulation output")
            if (root / "5IY5.pdb").exists():
                start = time.monotonic()
                open_file("5IY5.pdb")
                atoms(34765)
                expect(sci).not_to_contain_text("Partial preview")
                print("5IY5 seconds", round(time.monotonic() - start, 3))
                shot(page, "structure")
                name_button("Filters").click()
                sci.get_by_label("alt sites", exact=True).select_option("A")
                atoms(34560)
                sci.get_by_label("Representation").select_option("Trace")
                expect(sci).to_contain_text("trace links")
                shot(page, "trace")
                print("PASS  all 5IY5 records, alternate-position filter, polymer trace")
            if (root / "large.xyz").exists():
                start = time.monotonic()
                open_file("large.xyz")
                atoms(100000)
                print("100000 atoms seconds", round(time.monotonic() - start, 3))
            assert not errors, errors
        except Exception:
            shot(page, "failed")
            print("Errors", errors[:4])
            raise
        finally:
            browser.close()


if __name__ == "__main__":
    main(exercise, setup)
