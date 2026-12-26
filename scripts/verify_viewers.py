"""Check real noVNC pointer packets over an isolated local framebuffer fixture."""

from __future__ import annotations

import argparse
import struct
import threading
from pathlib import Path
from urllib.parse import urlparse

from playwright.sync_api import sync_playwright
from websockets.sync.server import serve

from jupyter_workdeck.apps_api import app_session_response
from jupyter_workdeck.apps_ui import build_apps
from jupyter_workdeck.browser_api import browser_api_response
from jupyter_workdeck.browser_ui import build_browser

WIDTH, HEIGHT = 1600, 1000


def check(browser, root, kind):
    apps = kind == "apps"
    markup = (
        build_apps(mode="jupyter", session_id="example") if apps else build_browser(mode="jupyter")
    )
    common = dict(ok=True, running=True, mode="jupyter", width=WIDTH, height=HEIGHT)
    if apps:
        data = app_session_response(
            dict(
                common,
                app_id="sample",
                session_id="example",
                app={"title": "Sample"},
                application_region=dict(available=True, x=300, y=200, width=800, height=400),
            )
        )
    else:
        data = browser_api_response(dict(common, browser_id="example", url="about:blank"))
    events = []

    def intercept(route):
        path = urlparse(route.request.url).path
        prefix = "/workdeck/apps/assets/" if apps else "/workdeck/browser_proxy/"
        if path.startswith(prefix):
            asset = (root / path[len(prefix) :]).resolve()
            if asset.is_relative_to(root) and asset.is_file():
                route.fulfill(content_type="application/javascript", path=asset)
            else:
                route.abort()
        elif path.startswith("/workdeck/browser/api/v1/"):
            route.fulfill(json=data)
        elif path == "/workdeck/apps/api/v1/sessions":
            route.fulfill(json={"ok": True, "sessions": [data]})
        elif path == "/workdeck/apps/api/v1/sessions/example":
            route.fulfill(json=data)
        elif path == "/workdeck/apps/api/v1/catalog":
            route.fulfill(json={"ok": True, "apps": []})
        else:
            route.abort()

    def transport(sock):
        sock.send(b"RFB 003.008\n")
        assert sock.recv()[:3] == b"RFB"
        sock.send(bytes([1, 1]))
        assert sock.recv() == b"\x01"
        sock.send(bytes(4))
        assert sock.recv() == b"\x01"
        sock.send(
            struct.pack(">HHBBBBHHHBBB3xI", WIDTH, HEIGHT, 32, 24, 0, 1, 255, 255, 255, 16, 8, 0, 4)
            + b"Test"
        )
        for msg in sock:
            if len(msg) == 6 and msg[0] == 5:
                events.append(struct.unpack(">BBHH", msg)[1:])

    def http(conn, request):
        if request.path == "/workdeck/" + kind + "/":
            response = conn.respond(200, markup)
            del response.headers["Content-Type"]
            response.headers["Content-Type"] = "text/html; charset=utf-8"
            return response

    with serve(transport, "127.0.0.1", 0, process_request=http) as server:
        port = server.socket.getsockname()[1]
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        p = browser.new_page(viewport={"width": 1200, "height": 750})
        p.set_default_timeout(6500)
        p.route("**/apps/assets/**" if apps else "**/browser_proxy/**", intercept)
        p.route("**/api/**", intercept)
        try:
            p.goto(f"http://127.0.0.1:{port}/workdeck/{kind}/")
            canvas = p.locator(".pda-rfb-screen canvas" if apps else ".pdb-screen canvas")
            canvas.wait_for()
            p.wait_for_function(
                "() => Array.from(document.querySelectorAll('canvas')).some(c=>c.width===1600)"
            )
            if apps:
                sizes = [
                    (800, 600, "fit"),
                    (1200, 750, "fit"),
                    (800, 600, "pixel"),
                    (1200, 750, "pixel"),
                    (1000, 700, "crop"),
                    (1160, 810, "fit"),
                ]
                selector = "data-lens"
                x, y = 700, 400
            else:
                sizes = [
                    (1200, 750, "fit"),
                    (780, 600, "fit"),
                    (1200, 750, "pixel"),
                    (1450, 820, "fit"),
                ]
                selector = "data-lens-mode"
                x, y = 800, 500
            for width, height, mode in sizes:
                p.set_viewport_size(dict(width=width, height=height))
                p.locator(f'[{selector}="{mode}"]').first.evaluate("button=>button.click()")
                p.wait_for_timeout(550)
                if width == 1160:
                    p.locator("#pda-fullscreen").click()
                    p.wait_for_function("()=>!!document.fullscreenElement")
                    p.wait_for_timeout(650)
                rect = canvas.bounding_box()
                scale = rect["width"] / WIDTH
                events.clear()
                p.mouse.click(rect["x"] + x * scale, rect["y"] + y * rect["height"] / HEIGHT)
                for _ in range(40):
                    if any(button for button, *_ in events):
                        break
                    p.wait_for_timeout(20)
                assert (1, x, y) in events, (kind, width, mode, scale, events)
                print(f"PASS  {kind}  {width}×{height}  {mode}  {scale:.4f}  ({x}, {y})")
        finally:
            p.close()
            server.shutdown()
            thread.join(3)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--novnc", required=True, type=Path, help="Directory containing core/rfb.js"
    )
    parser.add_argument("--chromium", help="Optional Chromium path")
    args = parser.parse_args()
    root = args.novnc.resolve()
    if not (root / "core" / "rfb.js").exists():
        parser.error("Missing noVNC core/rfb.js")
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=args.chromium, headless=True)
        for kind in ("apps", "browser"):
            check(browser, root, kind)
        browser.close()


if __name__ == "__main__":
    main()
