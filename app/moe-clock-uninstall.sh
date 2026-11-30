#!/usr/bin/env bash
# Removes the Moe Clock lock screen extension and its customizer app (installed by Tomo, 2026-11-30).
set -u
UUID=moe-clock@tomo.local
gnome-extensions disable "$UUID" 2>/dev/null || true
rm -rf "$HOME/.local/share/gnome-shell/extensions/$UUID"
rm -rf "$HOME/.local/share/moe-clock"
rm -f "$HOME/.local/share/applications/local.tomo.MoeClock.desktop"
rm -f "$HOME/.local/share/icons/hicolor/256x256/apps/local.tomo.MoeClock.png"
dconf reset -f /org/gnome/shell/extensions/moe-clock/ 2>/dev/null || true
update-desktop-database "$HOME/.local/share/applications" 2>/dev/null || true
gtk-update-icon-cache -f -t "$HOME/.local/share/icons/hicolor" 2>/dev/null || true
echo "Moe Clock removed. The lock screen clock goes back to normal now (or after the next log out/in)."
rm -f "$HOME/.local/bin/moe-clock-uninstall.sh"
