<img src="assets/padnum.svg" width="72" alt="padnum icon">

# padnum

Your laptop touchpad as a **numpad** with **volume** and **brightness** sliders.
Hold a key, tap digits, release. Linux only.

<img src="docs/hero.png" alt="Laptop showing the padnum overlay over a spreadsheet, finger on the 5 zone of the touchpad">

<img src="docs/steps.png" alt="Hold Caps Lock, tap digits, release">

<sub>Illustrations. The overlay in them is rendered by padnum itself.</sub>

## Install

```sh
curl -fsSL https://raw.githubusercontent.com/deviengeorge/padnum/main/install.sh | sh
```

The installer uses `sudo` for packages, for adding you to the `input` group, and (GNOME/KDE Wayland only) for a udev rule.
Read [install.sh](install.sh) first if you like.

## Use

<img src="docs/numpad.png" width="420" alt="padnum overlay with sliders and numpad">

1. Hold **Caps Lock** (about ¼ second). The overlay appears and the cursor freezes.
2. Tap digits, or drag the two sliders.
3. Release. The overlay disappears.

Settings: run `padnum`, or open **Padnum Settings** from your launcher.

| Settings | Digits only |
|---|---|
| <img src="docs/settings.png" width="360" alt="settings panel"> | <img src="docs/compact.png" width="360" alt="overlay with everything optional turned off"> |

## Stop Caps Lock from toggling

Caps Lock is the default hold key because it adds no modifier to what you type. To stop it switching case:

| Desktop | Setting |
|---|---|
| Hyprland | `kb_options = caps:none` |
| GNOME | `gsettings set org.gnome.desktop.input-sources xkb-options "['caps:none']"` |
| X11 | `setxkbmap -option caps:none` |
| keyd users | `overload_tap_timeout = 250` under `[global]` |

If you pick Ctrl or Alt as the hold key instead:

- Hyprland: set `input:virtualkeyboard:share_states = 0`, or digits arrive as shortcuts.
- GNOME/KDE Wayland: digits arrive as shortcuts. Keep Caps Lock.

## Config

`~/.config/padnum/config.json` (created when you change a setting). Restart after hand edits: `systemctl --user restart padnum`.

| Key | Default | Values |
|---|---|---|
| `volume`, `brightness`, `backspace`, `minus`, `plus` | `true` | show or hide each control |
| `hold_key` | `"caps-lock"` | `caps-lock`, `right-ctrl`, `left-ctrl`, `left-alt`, `off` |
| `hold_ms` | `250` | how long to hold before it appears |
| `accent` | `"#f5a83b"` | hex colour |
| `bottom_margin` | `60` | pixels from the bottom of the screen |
| `touchpad` | `"auto"` | or `/dev/input/eventN` |
| `typer` | `"auto"` | `wtype`, `xdotool`, `uinput` |

## Support

| Desktop | Overlay | Typing | Status |
|---|---|---|---|
| Hyprland | layer-shell | wtype | in daily use |
| Sway, other wlroots | layer-shell | wtype | untested |
| X11 | popup window | xdotool | untested |
| GNOME Wayland | XWayland popup | uinput | untested |
| KDE Wayland | layer-shell | uinput | untested |

Reports for the untested rows are welcome. Windows and macOS are not supported.

## Security

padnum reads input devices directly, so your user must be in the `input` group.
That lets **any** program running as you read keyboard input. Skip padnum if that is not acceptable.
padnum itself only watches for the hold key and reads the touchpad. It makes no network requests.

## Uninstall

```sh
sh ~/.local/share/padnum/uninstall.sh
```

## Credits

Idea inspired by a touchpad program shown by [@gojaehyun.go](https://www.instagram.com/gojaehyun.go/). MIT licence.
