#!/usr/bin/python3
"""Render docs/*.png straight from the drawing code (no desktop capture)."""
import os, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import padnum as p

SHOTS = {
    "numpad": dict(on=True, hot="5"),
    "settings": dict(settings=True),
    "compact": dict(on=True, off=[name for name, _ in p.OPTIONS]),
}
for name, shot in SHOTS.items():
    app = p.App()
    app.conf = {**p.DEFAULTS, **{k: False for k in shot.get("off", [])}}
    app.on, app.settings, app.hot = shot.get("on", False), shot.get("settings", False), shot.get("hot")
    app.levels = {"volume": 62, "brightness": 80}
    surface = p.cairo.ImageSurface(p.cairo.FORMAT_ARGB32, p.TOTAL_W * 2, p.TOTAL_H * 2)
    cr = p.cairo.Context(surface)
    cr.scale(2, 2)
    app.draw(None, cr)
    surface.write_to_png(os.path.join(ROOT, "docs", name + ".png"))
