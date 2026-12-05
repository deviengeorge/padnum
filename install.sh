#!/bin/sh
# padnum installer. Overrides: PADNUM_SRC=<local checkout> PADNUM_NO_DEPS=1 PADNUM_NO_SERVICE=1
set -eu

main() {
    repo=https://github.com/deviengeorge/padnum.git
    data=${XDG_DATA_HOME:-$HOME/.local/share}
    conf=${XDG_CONFIG_HOME:-$HOME/.config}
    bin=$HOME/.local/bin
    relogin=

    [ "$(uname -s)" = Linux ] || { echo "padnum supports Linux only." >&2; exit 1; }

    if [ -z "${PADNUM_NO_DEPS:-}" ]; then
        if command -v pacman >/dev/null; then
            sudo pacman -S --needed --noconfirm git python python-gobject python-cairo gtk3 gtk-layer-shell wtype xdotool brightnessctl libpulse
        elif command -v apt-get >/dev/null; then
            sudo apt-get install -y git python3 python3-gi python3-gi-cairo gir1.2-gtk-3.0 gir1.2-gtklayershell-0.1 wtype xdotool brightnessctl pulseaudio-utils
        elif command -v dnf >/dev/null; then
            sudo dnf install -y git python3 python3-gobject python3-cairo gtk3 gtk-layer-shell wtype xdotool brightnessctl pulseaudio-utils
        else
            echo "Unknown distro: install PyGObject, pycairo, GTK3, gtk-layer-shell, wtype/xdotool, brightnessctl yourself." >&2
        fi
    fi

    if [ -n "${PADNUM_SRC:-}" ]; then
        src=$PADNUM_SRC
    else
        src=$data/padnum
        if [ -d "$src/.git" ]; then git -C "$src" pull --ff-only; else git clone --depth 1 "$repo" "$src"; fi
    fi

    mkdir -p "$bin" "$data/applications" "$data/icons/hicolor/scalable/apps"
    ln -sf "$src/padnum.py" "$bin/padnum"
    cp "$src/assets/padnum.svg" "$data/icons/hicolor/scalable/apps/padnum.svg"
    cat > "$data/applications/padnum.desktop" <<DESKTOP
[Desktop Entry]
Type=Application
Name=Padnum Settings
Comment=Touchpad numpad: choose sliders, keys and the hold key
Exec=$bin/padnum
Icon=padnum
Terminal=false
Categories=Settings;
DESKTOP

    if ! id -nG | tr ' ' '\n' | grep -qx input; then
        sudo usermod -aG input "$(id -un)"
        relogin=1
    fi

    # GNOME and KDE on Wayland cannot be typed into with wtype: they need /dev/uinput
    case "${XDG_SESSION_TYPE:-}:${XDG_CURRENT_DESKTOP:-}" in
        wayland:*GNOME*|wayland:*KDE*)
            echo 'KERNEL=="uinput", GROUP="input", MODE="0660", OPTIONS+="static_node=uinput"' |
                sudo tee /etc/udev/rules.d/60-padnum-uinput.rules >/dev/null
            echo uinput | sudo tee /etc/modules-load.d/padnum.conf >/dev/null
            sudo modprobe uinput
            sudo udevadm control --reload
            sudo udevadm trigger --name-match=uinput ;;
    esac

    if [ -z "${PADNUM_NO_SERVICE:-}" ]; then
        if systemctl --user is-active -q graphical-session.target 2>/dev/null; then
            mkdir -p "$conf/systemd/user"
            cat > "$conf/systemd/user/padnum.service" <<UNIT
[Unit]
Description=padnum touchpad numpad
PartOf=graphical-session.target
After=graphical-session.target

[Service]
ExecStart=$bin/padnum --daemon
Restart=on-failure
RestartSec=3

[Install]
WantedBy=graphical-session.target
UNIT
            systemctl --user daemon-reload
            systemctl --user enable padnum.service
            [ -n "$relogin" ] || systemctl --user restart padnum.service
        else
            mkdir -p "$conf/autostart"
            printf '[Desktop Entry]\nType=Application\nName=padnum\nExec=%s --daemon\n' "$bin/padnum" > "$conf/autostart/padnum.desktop"
            [ -n "$relogin" ] || nohup "$bin/padnum" --daemon >/dev/null 2>&1 &
        fi
    fi

    echo "padnum installed."
    [ -z "$relogin" ] || echo "Log out and back in once (you were added to the 'input' group)."
    echo "Hold Caps Lock to use it. Settings: run 'padnum' or open 'Padnum Settings'."
}

main "$@"
