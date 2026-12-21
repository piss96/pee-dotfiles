#!/usr/bin/env bash
# pee-dotfiles Installer for Arch-based Linux + Hyprland
# Safe, non-destructive: backs up existing configs before linking and preserves user settings.json across updates.

set -euo pipefail

REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
NON_INTERACTIVE=0
INSTALL_WINDOWS=1
INSTALL_WALLPAPER_ENGINE=1
INSTALL_PERF=1
INSTALL_FLATPAK=1
SKIP_PKGS=0

for arg in "$@"; do
    case "$arg" in
        --yes|--non-interactive) NON_INTERACTIVE=1 ;;
        --skip-packages) SKIP_PKGS=1 ;;
        --no-windows) INSTALL_WINDOWS=0 ;;
        --no-wallpaper-engine) INSTALL_WALLPAPER_ENGINE=0 ;;
        --no-perf) INSTALL_PERF=0 ;;
        --no-flatpak) INSTALL_FLATPAK=0 ;;
        -h|--help)
            cat <<'EOF'
Usage: ./install.sh [OPTIONS]
  --yes, --non-interactive  Install without interactive prompts
  --skip-packages           Skip pacman/yay package installation (configs & scripts only)
  --no-windows              Skip Wine/Winetricks/UMU Windows .exe stack
  --no-wallpaper-engine     Skip AUR linux-wallpaperengine-git
  --no-perf                 Skip CachyOS CPU/RAM optimization packages & tweaks
  --no-flatpak              Skip Flatpak setup
EOF
            exit 0
            ;;
    esac
done

info() { printf "\033[1;34m[pee-dotfiles]\033[0m %s\n" "$*"; }
warn() { printf "\033[1;33m[warning]\033[0m %s\n" "$*"; }
ok()   { printf "\033[1;32m[ok]\033[0m %s\n" "$*"; }

ask_yn() {
    local prompt="$1" default="$2"
    if [ "$NON_INTERACTIVE" -eq 1 ]; then
        [ "$default" = "y" ] && return 0 || return 1
    fi
    local yn
    read -r -p "$prompt [$([ "$default" = "y" ] && echo "Y/n" || echo "y/N")]: " yn
    yn="${yn:-$default}"
    [[ "$yn" =~ ^[Yy]$ ]]
}

# ── 1. Verify Arch-based environment & AUR helper ─────────────────────────────
AUR_HELPER=""
if command -v yay >/dev/null 2>&1; then
    AUR_HELPER="yay"
elif command -v paru >/dev/null 2>&1; then
    AUR_HELPER="paru"
fi

if [ "$SKIP_PKGS" -eq 0 ] && command -v pacman >/dev/null 2>&1; then
    info "Installing lightweight core Hyprland & GTK4 stack..."

    CORE_PKGS=(
        hyprland hyprlock hypridle hyprsunset
        waybar swww swaync cava
        kitty nautilus
        grim slurp wl-clipboard cliphist satty
        pipewire wireplumber pipewire-pulse pipewire-utils
        polkit-gnome network-manager-applet blueman pavucontrol
        power-profiles-daemon fastfetch
        python python-gobject python-cairo python-pillow
        gtk4 libadwaita gtk4-layer-shell
        fcitx5 fcitx5-gtk fcitx5-qt fcitx5-configtool
        playerctl libnotify
        ttf-jetbrains-mono-nerd inter-font noto-fonts
        git curl jq
    )

    sudo pacman -S --needed --noconfirm "${CORE_PKGS[@]}" || warn "Some optional repo packages were unavailable; continuing."

    # Install yay if no AUR helper exists
    if [ -z "$AUR_HELPER" ]; then
        if ask_yn "No AUR helper found. Install 'yay' for AUR, Vietnamese Telex (fcitx5-bamboo), and Wallpaper Engine?" "y"; then
            sudo pacman -S --needed --noconfirm base-devel git
            tmpdir="$(mktemp -d)"
            git clone https://aur.archlinux.org/yay-bin.git "$tmpdir/yay-bin"
            (cd "$tmpdir/yay-bin" && makepkg -si --noconfirm)
            rm -rf "$tmpdir"
            AUR_HELPER="yay"
        fi
    fi

    if [ -n "$AUR_HELPER" ]; then
        info "Installing AUR desktop helpers (fcitx5-bamboo, gpu-screen-recorder, matugen)..."
        "$AUR_HELPER" -S --needed --noconfirm fcitx5-bamboo gpu-screen-recorder matugen-bin wf-recorder || warn "Some AUR packages skipped."

        if [ "$INSTALL_WALLPAPER_ENGINE" -eq 1 ] && ask_yn "Install Steam Wallpaper Engine backend (linux-wallpaperengine-git)?" "y"; then
            "$AUR_HELPER" -S --needed --noconfirm linux-wallpaperengine-git || warn "linux-wallpaperengine-git skipped."
        fi
    fi

    # Windows (.exe) auto-dependency stack
    if [ "$INSTALL_WINDOWS" -eq 1 ] && ask_yn "Install Windows (.exe) support stack (multilib, wine-staging, winetricks, dxvk, icoutils, umu-launcher)?" "y"; then
        if grep -q '^#\[multilib\]' /etc/pacman.conf; then
            info "Enabling [multilib] repository in /etc/pacman.conf..."
            sudo sed -i '/^#\[multilib\]/,/^#Include = \/etc\/pacman.d\/mirrorlist/ s/^#//' /etc/pacman.conf
            sudo pacman -Sy --noconfirm
        fi
        sudo pacman -S --needed --noconfirm \
            wine-staging winetricks icoutils \
            lib32-vulkan-icd-loader lib32-pipewire lib32-gnutls \
            gamemode lib32-gamemode || warn "Some Wine packages skipped."
        if [ -n "$AUR_HELPER" ]; then
            "$AUR_HELPER" -S --needed --noconfirm umu-launcher dxvk-bin vkd3d-proton-bin || warn "Some AUR Windows packages skipped."
        fi
    fi

    # CachyOS CPU & RAM Optimization stack
    if [ "$INSTALL_PERF" -eq 1 ] && ask_yn "Install CachyOS-style CPU & RAM optimizations (zram-generator, earlyoom, ananicy-cpp)?" "y"; then
        sudo pacman -S --needed --noconfirm zram-generator earlyoom gamemode || true
        if [ -n "$AUR_HELPER" ]; then
            "$AUR_HELPER" -S --needed --noconfirm ananicy-cpp cachyos-ananicy-rules-git scx-scheds || warn "Some optional CachyOS AUR packages skipped."
        fi
        sudo install -Dm644 "$REPO_DIR/system/99-pee-perf.conf" /etc/sysctl.d/99-pee-perf.conf
        sudo install -Dm644 "$REPO_DIR/system/zram-generator.conf" /etc/systemd/zram-generator.conf
        sudo install -Dm644 "$REPO_DIR/system/earlyoom.conf" /etc/default/earlyoom
        sudo sysctl --system >/dev/null 2>&1 || true
        sudo systemctl daemon-reload
        sudo systemctl enable --now earlyoom ananicy-cpp 2>/dev/null || true
    fi

    # Flatpak integration
    if [ "$INSTALL_FLATPAK" -eq 1 ] && ask_yn "Enable Flatpak + Flathub for the integrated Software manager?" "y"; then
        sudo pacman -S --needed --noconfirm flatpak || true
        flatpak remote-add --if-not-exists flathub https://dl.flathub.org/repo/flathub.flatpakrepo || true
    fi
fi

# ── 2. Safe Backup of Existing Configs ────────────────────────────────────────
info "Creating backup snapshot before linking configs..."
mkdir -p "$HOME/.local/bin" "$HOME/.config/hypr/conf.d" "$HOME/.config/kitty" "$HOME/.config/foot" \
         "$HOME/.config/cava" "$HOME/.config/matugen/templates" \
         "$HOME/.config/systemd/user" "$HOME/.local/share/applications" \
         "$HOME/Pictures/Wallpapers" "$HOME/Pictures/Screenshots" "$HOME/Videos/Recordings"

# Make all bin/ scripts executable and symlink into ~/.local/bin
for script in "$REPO_DIR"/bin/*; do
    [ -f "$script" ] || continue
    chmod +x "$script"
    ln -sfn "$script" "$HOME/.local/bin/$(basename "$script")"
done

export PATH="$HOME/.local/bin:$PATH"
pee-doctor backup --reason pre-install || true

# ── 3. Symlink Base Configs (User overrides in settings.json stay untouched) ──
info "Linking modular Hyprland, Kitty, Cava, Matugen, and systemd user configs..."

ln -sfn "$REPO_DIR/config/hypr/hyprland.conf" "$HOME/.config/hypr/hyprland.conf"
ln -sfn "$REPO_DIR/config/hypr/hypridle.conf" "$HOME/.config/hypr/hypridle.conf"
for base_conf in env.conf autostart.conf look.conf input.conf windowrules.conf; do
    ln -sfn "$REPO_DIR/config/hypr/conf.d/$base_conf" "$HOME/.config/hypr/conf.d/$base_conf"
done

ln -sfn "$REPO_DIR/config/kitty/kitty.conf" "$HOME/.config/kitty/kitty.conf"
ln -sfn "$REPO_DIR/config/foot/foot.ini" "$HOME/.config/foot/foot.ini"
ln -sfn "$REPO_DIR/config/cava/waybar.conf" "$HOME/.config/cava/waybar.conf"
ln -sfn "$REPO_DIR/config/matugen/config.toml" "$HOME/.config/matugen/config.toml"
ln -sfn "$REPO_DIR/config/matugen/templates/waybar.css" "$HOME/.config/matugen/templates/waybar.css"
ln -sfn "$REPO_DIR/config/matugen/templates/hyprland.conf" "$HOME/.config/matugen/templates/hyprland.conf"
ln -sfn "$REPO_DIR/config/matugen/templates/kitty.conf" "$HOME/.config/matugen/templates/kitty.conf"

for unit in pee-updater.service pee-updater.timer pee-nightlight.service pee-nightlight.timer; do
    cp -f "$REPO_DIR/config/systemd/user/$unit" "$HOME/.config/systemd/user/$unit"
done

# ── 4. Install Desktop Entries & Register .exe / .msi MIME Handler ────────────
info "Installing application launchers and Windows .exe/.msi file handler..."
for desk in "$REPO_DIR"/desktop/*.desktop; do
    cp -f "$desk" "$HOME/.local/share/applications/"
done
command -v update-desktop-database >/dev/null 2>&1 && update-desktop-database "$HOME/.local/share/applications" || true
if command -v xdg-mime >/dev/null 2>&1; then
    xdg-mime default pee-exe-runner.desktop application/x-ms-dos-executable || true
    xdg-mime default pee-exe-runner.desktop application/x-msdownload || true
    xdg-mime default pee-exe-runner.desktop application/vnd.microsoft.portable-executable || true
    xdg-mime default pee-exe-runner.desktop application/x-msi || true
fi

# ── 5. Generate User Configs from settings.json & Enable Background Timers ────
info "Generating personalized configs from settings.json..."
pee-apply --no-reload

if command -v systemctl >/dev/null 2>&1 && systemctl --user status >/dev/null 2>&1; then
    systemctl --user daemon-reload || true
    systemctl --user enable --now pee-updater.timer pee-nightlight.timer || true
fi

# Ensure ~/.local/bin is in user's shell rc
for rc in "$HOME/.bashrc" "$HOME/.zshrc"; do
    if [ -f "$rc" ] && ! grep -q '\.local/bin' "$rc"; then
        printf '\n# pee-dotfiles\nexport PATH="$HOME/.local/bin:$PATH"\n' >> "$rc"
    fi
done

ok "pee-dotfiles installed successfully!"
echo ""
echo "Quick Keybinds:"
echo "  Super + H       -> Settings App (Home, Wallpaper, Screen, Dock, Waybar, Windows Apps, Software, Performance)"
echo "  Super + W       -> Unified Wallpaper Selector (Steam Wallpaper Engine + GIF + Pictures)"
echo "  Super + D       -> 3-Tab Launcher (Applications / History / Clipboard)"
echo "  Super + 1..0    -> Switch Workspaces (up to 10, customizable in Waybar Settings)"
echo "  Ctrl + Alt + R  -> Start / Stop Screen Recording"
echo "  Super + Print   -> Capture Screenshot"
echo "  Alt + F4        -> Close Active Window"
echo ""
echo "Run 'pee-doctor' anytime to inspect system health or rollback snapshots."
