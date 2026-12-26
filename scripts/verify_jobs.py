"""Test the Jobs panel with local command fixtures and no external scheduler."""

from __future__ import annotations

import os
import time

from playwright.sync_api import expect, sync_playwright
from verify_files import shot
from verify_workspace import main, prepare


def setup(root, home):
    start = int(time.time())
    os.environ.update(
        SLURM_JOB_ID="42",
        SLURM_JOB_NAME="Notebook",
        SLURM_JOB_PARTITION="interactive",
        SLURM_JOB_GPUS="0,1",
        SLURM_JOB_CPUS_PER_NODE="32",
        SLURM_JOB_NUM_NODES="1",
        SLURM_JOB_START_TIME=str(start - 600),
        SLURM_JOB_END_TIME=str(start + 3600),
    )
    html = prepare(root, home)
    (home / "bin" / "squeue").write_text("""#!/bin/sh
echo '42|RUNNING|interactive|32|1|gpu:2|10:00|1:00:00|host|Notebook'
echo '43|PENDING|batch|128|4|(null)|0:00|6:00:00|(Resources)|MoS2-relax'
""")
    accounting = home / "bin" / "sacct"
    accounting.write_text("""#!/bin/sh
echo "$@" >> "$HOME/requests"
echo '41|COMPLETED|batch|64|2|00:23:15|2026-01-01T10:52:15|0:0|convergence'
echo '40|FAILED|batch|16|1|00:05:45|2026-01-01T09:10:33|1:0|pilot'
echo '42|RUNNING|batch|16|1|00:03:00|Unknown|0:0|active'
""")
    accounting.chmod(0o700)
    return html


def exercise(url, token, root, home, html, browser_path):
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=browser_path, headless=True)
        page = browser.new_page(viewport={"width": 1450, "height": 955})
        page.set_default_timeout(12000)
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.goto(url + "workdeck/apps/?token=" + token, timeout=30000)
        page.set_content("<!doctype html><body>" + html + "</body>")
        v = page.frame_locator('iframe[data-workdeck-kind="workspace"]')
        v.locator('[data-tool="jobs"]').click()
        d = v.frame_locator('iframe[title="Jobs"]')

        def choose(name):
            d.locator('[data-state="' + name + '"]').click()

        try:
            rows = d.locator("#queue tbody tr")
            expect(rows).to_have_count(2)
            expect(d.locator("#allocation")).to_contain_text("interactive")
            timer = d.locator("#countdown")
            expect(timer).not_to_have_text(timer.text_content(), timeout=3000)
            choose("Running")
            expect(rows).to_contain_text("Notebook")
            choose("Pending")
            expect(rows).to_contain_text("MoS2")
            assert not (home / "requests").exists()
            choose("History")
            expect(rows).to_have_count(2)
            expect(d.locator("#queue")).to_contain_text("FAILED")
            expect(d.locator("#queue")).not_to_contain_text("Cancel")
            assert "--user=" + str(os.getuid()) in (home / "requests").read_text()
            d.locator("#query").fill("convergence")
            expect(rows).to_have_count(1)
            d.locator("#query").fill("")
            print("PASS  resource dashboard, clock, active filters, manual accounting, job search")
            choose("Pending")
            d.locator("#queue").get_by_text("Output", exact=True).click()
            expect(d.locator("#fileStatus")).to_contain_text("Retrying")
            out = root / "slurm-43.out"
            out.write_text("Iteration 1\nTotal energy = -17.8 Ry\n")
            expect(d.locator("#output")).to_contain_text("Iteration 1")
            with out.open("a") as stream:
                stream.write("Iteration 2\nTotal energy = -18.1 Ry\n")
            d.locator("#logsearch").fill("energy")
            expect(d.locator("#output")).to_contain_text("-18.1")
            expect(d.locator("#output")).not_to_contain_text("Iteration")
            d.locator("#pause").click()
            choose("All")
            assert len((home / "requests").read_text().splitlines()) == 1
            shot(page, "jobs")
            assert not errors, errors
            print(
                "PASS  waiting for output, following, line filter, pause, no background accounting"
            )
        except Exception:
            shot(page, "failed")
            raise
        finally:
            browser.close()


if __name__ == "__main__":
    main(exercise, setup)
