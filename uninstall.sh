#!/data/data/com.termux/files/usr/bin/bash
# Removes WiiM View from Termux. Python and termux-services stay installed.
sv down wiim-view 2>/dev/null || true
rm -rf "$PREFIX/var/service/wiim-view" "$PREFIX/var/log/sv/wiim-view"
rm -f "$HOME/.termux/boot/wiim-view"
rm -rf "$HOME/wiim-view"
termux-wake-unlock 2>/dev/null || true
echo "WiiM View removed."
