#!/bin/sh
# Production start.
#
#   ./start.sh                prepare what changed, then run and keep running
#   ./start.sh check          prepare and check everything, without running
#   ./start.sh stop           stop the running robot
#   ./start.sh autostart on   start when the Pi's desktop starts (off to undo)
#   ./start.sh desktop        put Robot, Stop Robot and Robot Control on the desktop
cd "$(dirname "$0")" || exit 1
root="$PWD"
entry="${XDG_CONFIG_HOME:-$HOME/.config}/autostart/robot.desktop"

# icon FILE NAME ICON [ARGUMENT]
icon() {
    printf '[Desktop Entry]\nType=Application\nName=%s\nIcon=%s\nExec="%s/start.sh" %s\nTerminal=false\n' \
        "$2" "$3" "$root" "$4" > "$1"
}

case "${1:-run}" in
run | check) ;;
stop) exec python3 deploy/supervise.py stop ;;
desktop)
    desktop="$(xdg-user-dir DESKTOP 2>/dev/null || echo "$HOME/Desktop")"
    mkdir -p "$desktop"
    icon "$desktop/Robot.desktop" Robot media-playback-start ""
    icon "$desktop/Stop Robot.desktop" "Stop Robot" media-playback-stop stop
    printf '[Desktop Entry]\nType=Application\nName=Robot Control\nIcon=input-gaming\nExec=python3 "%s/tools/control_panel.py"\nTerminal=false\n' \
        "$root" > "$desktop/Robot Control.desktop"
    echo "Icons are on the desktop."
    exit 0 ;;
autostart)
    case "$2" in
    on)
        mkdir -p "$(dirname "$entry")"
        printf '[Desktop Entry]\nType=Application\nName=Robot\nExec="%s/start.sh"\n' "$root" > "$entry"
        echo "The robot will start with the desktop." ;;
    off) rm -f "$entry"; echo "The robot will not start by itself." ;;
    *) echo "usage: ./start.sh autostart on|off"; exit 2 ;;
    esac
    exit 0 ;;
*) sed -n '2,8p' "$0"; exit 2 ;;
esac

if ! ./install.sh; then
    # Offline, say: the last good install still works
    [ -f deps/.stamp ] || { echo "Install failed and there is nothing to fall back on."; exit 1; }
    echo "WARNING: update failed; running with what was installed before."
fi
exec python3 deploy/supervise.py "${1:-run}"
