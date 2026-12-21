#!/usr/bin/env bash
# Safely uninstall pee-dotfiles symlinks and timers (optionally restoring your pre-install backup)

set -euo pipefail

echo "[pee-dotfiles] Disabling systemd user timers..."
if command -v systemctl >/dev/null 2>&1; then
    systemctl --user disable --now pee-updater.timer pee-nightlight.timer 2>/dev/null || true
fi

echo "[pee-dotfiles] Removing ~/.local/bin/pee-* symlinks..."
rm -f "$HOME"/.local/bin/pee-*

echo "[pee-dotfiles] Removing desktop entries..."
rm -f "$HOME/.local/share/applications/pee-settings.desktop" \
      "$HOME/.local/share/applications/pee-wallpaper-selector.desktop" \
      "$HOME/.local/share/applications/pee-exe-runner.desktop"

echo "[pee-dotfiles] Note: Your settings (~/.config/pee-dotfiles/settings.json) and backups (~/.local/share/pee-dotfiles/backups/) were preserved."
echo "To restore a backup snapshot manually, inspect ~/.local/share/pee-dotfiles/backups/."
