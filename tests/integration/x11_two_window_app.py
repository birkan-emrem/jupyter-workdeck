"""Generated scientific-style X11 app used by the native integration test."""

from __future__ import annotations

import os
import signal
import sys
import time

from Xlib import X, Xatom, display

connection = display.Display()
screen = connection.screen()
root = screen.root
white = screen.white_pixel
black = screen.black_pixel


def window(title: str, geometry: tuple[int, int, int, int], role: str):
    x, y, width, height = geometry
    value = root.create_window(
        x,
        y,
        width,
        height,
        2,
        screen.root_depth,
        X.InputOutput,
        X.CopyFromParent,
        background_pixel=black if role == "viewport" else white,
        event_mask=X.ExposureMask | X.StructureNotifyMask,
    )
    value.set_wm_name(title)
    value.set_wm_class("workdeck-test", "WorkdeckScientificTest")
    value.change_property(connection.intern_atom("_NET_WM_PID"), Xatom.CARDINAL, 32, [os.getpid()])
    value.map()
    return value


primary = window("VMD Main", (-220, -120, 360, 460), "primary")
viewport = window("VMD OpenGL Display", (40, 10, 620, 520), "viewport")
dialog = window("Choose a molecule", (180, 120, 420, 260), "dialog")
dialog.set_wm_transient_for(primary)
dialog.change_property(connection.intern_atom("_NET_WM_WINDOW_TYPE"), Xatom.ATOM, 32, [connection.intern_atom("_NET_WM_WINDOW_TYPE_DIALOG")])
connection.sync()

if len(sys.argv) > 1:
    with open(sys.argv[1], "w", encoding="utf-8") as handle:
        handle.write(str(os.getpid()))


def stop(_signum, _frame):
    connection.close()
    raise SystemExit(0)


signal.signal(signal.SIGTERM, stop)
signal.signal(signal.SIGINT, stop)
while True:
    while connection.pending_events():
        connection.next_event()
    time.sleep(0.05)
