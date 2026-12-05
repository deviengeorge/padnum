#!/bin/sh
# Removes padnum for this user. Config (~/.config/padnum) and group membership are kept.
set -u

main() {
    data=${XDG_DATA_HOME:-$HOME/.local/share}
    conf=${XDG_CONFIG_HOME:-$HOME/.config}
    systemctl --user disable --now padnum.service 2>/dev/null
    pkill -f 'padnum --daemon' 2>/dev/null
    rm -f "$conf/systemd/user/padnum.service" "$conf/autostart/padnum.desktop" "$HOME/.local/bin/padnum" \
          "$data/applications/padnum.desktop" "$data/icons/hicolor/scalable/apps/padnum.svg"
    if [ -f /etc/udev/rules.d/60-padnum-uinput.rules ]; then
        sudo rm -f /etc/udev/rules.d/60-padnum-uinput.rules /etc/modules-load.d/padnum.conf
    fi
    rm -rf "$data/padnum"
    echo "padnum removed."
}

main "$@"
