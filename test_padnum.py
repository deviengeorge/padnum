#!/usr/bin/python3
"""Run: ./test_padnum.py  (no real touchpad grab, no typing)"""
import os, tempfile
from unittest import mock
import padnum as p

full = dict(p.DEFAULTS)
bare = {**full, **{name: False for name, _ in p.OPTIONS}}
assert p.zone(0, 0, full) == "volume" and p.zone(.2, .5, full) == "brightness"
assert p.zone(.31, 0, full) == "7" and p.zone(1, 0, full) == "backspace" and p.zone(1, 1, full) == "plus"
assert p.zone(0, 0, bare) == "7" and p.zone(1, 0, bare) == "9" and p.zone(.8, 1, bare) == "."
assert set(p.layout(bare)) == set("0123456789.")
assert p.level(0) == 100 and p.level(1) == 0 and p.level(.5) == 50

with tempfile.TemporaryDirectory() as d:
    path = os.path.join(d, "x", "config.json")
    assert p.load_conf(path) == p.DEFAULTS
    p.save_conf({**p.DEFAULTS, "plus": False}, path)
    assert p.load_conf(path)["plus"] is False
    with open(path, "w") as f:
        f.write('{"hold_key": "banana", "accent": "red", "hold_ms": "5", "minus": false}')
    assert p.load_conf(path) == {**p.DEFAULTS, "minus": False}

assert p.session({"XDG_SESSION_TYPE": "x11"}) == ("x11", "xdotool")
assert p.session({"WAYLAND_DISPLAY": "w", "XDG_CURRENT_DESKTOP": "ubuntu:GNOME"}) == ("x11", "uinput")
assert p.session({"WAYLAND_DISPLAY": "w", "XDG_CURRENT_DESKTOP": "KDE"}) == ("wayland", "uinput")
assert p.session({"WAYLAND_DISPLAY": "w", "XDG_CURRENT_DESKTOP": "Hyprland"}) == ("wayland", "wtype")
assert p.type_command("wtype", "minus") == ["wtype", "--", "-"]
assert p.type_command("xdotool", "backspace")[-1] == "BackSpace"
assert set(p.UINPUT_KEYS) == set(p.layout(full)) - set(p.SLIDERS)

# hold logic with fake key events
a = p.App()
a.win, a.area, a.fd, a.keyboards = mock.Mock(), mock.Mock(), -1, []
a.conf = {**p.DEFAULTS, "hold_key": "right-ctrl"}
a.grab = lambda: False
a.read_levels = lambda: None
caps = [False]
a.is_down = lambda code: caps[0]
r, w = os.pipe()


def key(code, value):
    os.write(w, p.EVENT.pack(0, 0, 1, code, value))
    a.read_keys(r, 0)


key(97, 1); assert a.timer and not a.on
a.hold_start(); assert a.on and a.held
key(97, 2); assert a.on
key(97, 0); assert not a.on and a.win.hide.called
key(97, 1); key(46, 1); assert a.timer is None and not a.on  # shortcut ignored
a.conf["hold_key"] = "caps-lock"
a.show_settings(); caps[0] = True; a.poll_caps(); a.hold_start(); assert a.on and not a.settings
caps[0] = False; a.poll_caps(); assert a.settings and not a.on
print("ok")
