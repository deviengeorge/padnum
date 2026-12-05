# padnum

Touchpad as numpad + volume/brightness sliders on Linux. One file: `padnum.py` (system Python, GTK3 via gi, no pip packages).

## Commands

- Test: `./test_padnum.py`
- Re-render README images: `./scripts/screenshots.py`
- Re-render mockups (after screenshots): `~/.venvs/playwright/bin/python scripts/mockups.py`, or any Python with Playwright
- Local install from this checkout: `PADNUM_SRC="$PWD" PADNUM_NO_DEPS=1 sh install.sh`
- Apply code changes: `systemctl --user restart padnum`

## Facts that are easy to break

- Overlay must never take keyboard focus, or typed digits go into the overlay.
- Touchpad is grabbed (`EVIOCGRAB`) only while the hold key is down, and never while a finger is on it (libinput gets stuck).
- Caps Lock state is polled with `EVIOCGKEY`: keyd grabs the real keyboard and reports Caps only on release.
- Launching `padnum` opens settings only. The pad appears only while the hold key is down, so it cannot get stuck on.
- `session()` picks overlay backend and typing tool per desktop. Only Hyprland is tested on real hardware.
- UI is flat graphite with one accent used for state. No gradients, glows or emoji.
- No backward compatibility for old config formats.
