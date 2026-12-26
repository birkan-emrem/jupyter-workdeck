"""Measure keypress-to-DOM echo on a real shell, then force HTTP fallback."""

from __future__ import annotations

import statistics

from playwright.sync_api import expect, sync_playwright
from verify_workspace import main


def exercise(url, token, root, home, html, browser_path):
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=browser_path, headless=True)
        for fallback in (False, True):
            page = browser.new_page(viewport={"width": 1170, "height": 820})
            page.set_default_timeout(12000)
            errors = []
            page.on("pageerror", lambda e: errors.append(str(e)))
            if fallback:
                page.add_init_script(
                    'window.WebSocket = class {constructor(){throw Error("forced fallback")}}'
                )
            page.goto(url + "workdeck/apps/?token=" + token)
            page.set_content("<!doctype html><body>" + html + "</body>")
            view = page.frame_locator('iframe[data-workdeck-kind="workspace"]')
            view.locator('[data-tool="terminal"]').click()
            terminal = view.frame_locator('iframe[title="Terminal"]')
            mode = "HTTP fallback" if fallback else "WebSocket connected"
            expect(terminal.locator("#state")).to_contain_text(mode)
            rows = terminal.locator(".xterm-rows")
            terminal.locator(".xterm-screen").click()
            page.keyboard.type("echo ready-$((2+3))")
            page.keyboard.press("Enter")
            expect(rows).to_contain_text("ready-5")
            rows.evaluate("""r=>{
                window.latencies=[];
                let start=0;
                const count=()=>r.textContent.split('z').length-1, baseline=count();
                document.addEventListener('keydown',e=>{if(e.key==='z')start=performance.now()},true);
                new MutationObserver(()=>{
                    if(start && count()-baseline>=latencies.length+1){
                        latencies.push(performance.now()-start); start=0;
                    }
                }).observe(r,{childList:true,subtree:true,characterData:true});
            }""")
            for i in range(40):
                page.wait_for_timeout([22, 59, 80, 48, 107, 140, 26][i % 7])
                page.keyboard.press("z")
                rows.evaluate(
                    """(r,i)=>new Promise((resolve,reject)=>{
                    const end=performance.now()+3000;
                    function wait(){
                      if(latencies.length===i+1)resolve();
                      else if(performance.now()>end)reject(Error('Missing echo at '+i));
                      else setTimeout(wait,4);
                    }
                    wait();
                })""",
                    i,
                )
            times = sorted(rows.evaluate("()=>window.latencies"))
            assert len(times) == 40
            print(
                f"PASS {mode}, 40 keys, median {statistics.median(times):.1f} ms, p95 {times[37]:.1f} ms"
            )
            page.keyboard.press("Control+u")
            page.keyboard.type("echo ordered-$((111111+222222))")
            page.keyboard.press("Enter")
            expect(rows).to_contain_text("ordered-333333")
            terminal.get_by_text("Stop", exact=True).click()
            expect(terminal.locator("#state")).to_contain_text("stopped")
            assert not errors, errors
            page.close()
        browser.close()


if __name__ == "__main__":
    main(exercise)
