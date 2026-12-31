#!/usr/bin/env bash
# Safely uninstall pee-dotfiles symlinks, timers, and background watchers
# Preserves settings.json and backups, and optionally restores your latest pre-install backup.

set -euo pipefail

echo "[pee-dotfiles] Stopping background helpers and disabling systemd user timers..."
for proc in pee-dock pee-wallpaper-watcher pee-syswatcher pee-waybar-autohide pee-ui-daemon; do
    pkill -f "$proc" 2>/dev/null || true
done

if command -v systemctl >/dev/null 2>&1; then
    systemctl --user disable --now pee-updater.timer pee-nightlight.timer 2>/dev/null || true
fi

if [ -t 0 ] && command -v pee-doctor >/dev/null 2>&1; then
    LATEST_BAK="$(ls -1dt "$HOME/.local/share/pee-dotfiles/backups"/*-pre-install 2>/dev/null | head -n 1 || true)"
    if [ -n "$LATEST_BAK" ]; then
        read -r -p "Restore your pre-install config backup ($(basename "$LATEST_BAK"))? [y/N]: " ans
        if [[ "${ans:-n}" =~ ^[Yy]$ ]]; then
            pee-doctor rollback "$(basename "$LATEST_BAK")" || true
        fi
    fi
fi

echo "[pee-dotfiles] Removing ~/.local/bin/pee-* symlinks..."
rm -f "$HOME"/.local/bin/pee-*

echo "[pee-dotfiles] Removing desktop entries..."
rm -f "$HOME/.local/share/applications/pee-settings.desktop" \
      "$HOME/.local/share/applications/pee-wallpaper-selector.desktop" \
      "$HOME/.local/share/applications/pee-exe-runner.desktop"

echo "[pee-dotfiles] Done! Your settings (~/.config/pee-dotfiles/settings.json) and backups (~/.local/share/pee-dotfiles/backups/) were kept safe."
