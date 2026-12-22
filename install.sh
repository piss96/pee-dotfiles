#!/usr/bin/env bash
# pee-dotfiles Installer for Arch-based Linux + Hyprland
# Safe, non-destructive: backs up existing configs before linking and preserves user settings.json across updates.

set -euo pipefail

REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
NON_INTERACTIVE=0
INSTALL_PKGS=1
INSTALL_WALLPAPERS=1
INSTALL_GREETER=1
SELECTED_KEYBOARDS="us"
IME_PACKAGES=""

INSTALL_WINDOWS=1
INSTALL_WALLPAPER_ENGINE=1
INSTALL_PERF=1
INSTALL_FLATPAK=1

while [ $# -gt 0 ]; do
    case "$1" in
        --yes|--non-interactive) NON_INTERACTIVE=1 ;;
        --skip-packages) INSTALL_PKGS=0 ;;
        --no-wallpapers) INSTALL_WALLPAPERS=0 ;;
        --no-greeter) INSTALL_GREETER=0 ;;
        --keyboards)
            shift
            SELECTED_KEYBOARDS="${1:-us}"
            ;;
        --no-windows) INSTALL_WINDOWS=0 ;;
        --no-wallpaper-engine) INSTALL_WALLPAPER_ENGINE=0 ;;
        --no-perf) INSTALL_PERF=0 ;;
        --no-flatpak) INSTALL_FLATPAK=0 ;;
        -h|--help)
            cat <<'EOF'
Usage: ./install.sh [OPTIONS]
  --yes, --non-interactive  Skip interactive pre-install menu and use defaults/flags
  --skip-packages           Skip pacman/yay package installation (configs & scripts only)
  --no-wallpapers           Skip installing bundled minimalist starter wallpaper pack
  --no-greeter              Skip installing & enabling the minimalist greetd + ReGreet theme
  --keyboards IDS           Comma-separated keyboard layout IDs (default: us; e.g. us,bamboo,jp)
  --no-windows              Skip Wine/Winetricks/UMU Windows .exe stack
  --no-wallpaper-engine     Skip AUR linux-wallpaperengine-git
  --no-perf                 Skip CachyOS CPU/RAM optimization packages & tweaks
  --no-flatpak              Skip Flatpak setup
EOF
            exit 0
            ;;
    esac
    shift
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

# ── 0. Interactive Pre-Install Menu ───────────────────────────────────────────
if [ "$NON_INTERACTIVE" -eq 0 ] && [ -t 0 ] && [ -t 1 ] && command -v python3 >/dev/null 2>&1; then
    CHOICE_FILE="$(mktemp)"
    set +e
    python3 "$REPO_DIR/lib/pee/installer_tui.py" \
        --out "$CHOICE_FILE" \
        --install-packages "$INSTALL_PKGS" \
        --install-wallpapers "$INSTALL_WALLPAPERS" \
        --install-greeter "$INSTALL_GREETER" \
        --keyboards "$SELECTED_KEYBOARDS"
    TUI_RC=$?
    set -e

    if [ "$TUI_RC" -eq 10 ]; then
        rm -f "$CHOICE_FILE"
        info "Installation aborted by user. No files were changed."
        exit 0
    elif [ "$TUI_RC" -eq 0 ] && [ -s "$CHOICE_FILE" ]; then
        eval "$(python3 - "$CHOICE_FILE" <<'PY'
import json, shlex, sys
data = json.load(open(sys.argv[1], encoding="utf-8"))
print(f"INSTALL_PKGS={1 if data.get('install_packages', True) else 0}")
print(f"INSTALL_WALLPAPERS={1 if data.get('install_wallpapers', True) else 0}")
print(f"INSTALL_GREETER={1 if data.get('install_greeter', True) else 0}")
print(f"SELECTED_KEYBOARDS={shlex.quote(','.join(data.get('keyboards', ['us'])))}")
print(f"IME_PACKAGES={shlex.quote(' '.join(data.get('ime_packages', [])))}")
PY
)"
    fi
    rm -f "$CHOICE_FILE"
else
    # Resolve any required IME packages from --keyboards flag
    if command -v python3 >/dev/null 2>&1; then
        IME_PACKAGES="$(python3 - "$REPO_DIR" "$SELECTED_KEYBOARDS" <<'PY'
import sys
sys.path.insert(0, sys.argv[1] + "/lib")
from pee.settings import KEYBOARD_LAYOUT_PRESETS
pkg_map = {p["id"]: p.get("pkg", "") for p in KEYBOARD_LAYOUT_PRESETS}
kbs = [k.strip() for k in sys.argv[2].split(",") if k.strip()]
print(" ".join(sorted({pkg_map[k] for k in kbs if pkg_map.get(k)})))
PY
)"
    fi
fi

# ── 1. Verify Arch-based environment & Install Packages ───────────────────────
AUR_HELPER=""
if command -v yay >/dev/null 2>&1; then
    AUR_HELPER="yay"
elif command -v paru >/dev/null 2>&1; then
    AUR_HELPER="paru"
fi

# Safely install official repo packages: filters out any unavailable/renamed target
# so a single missing package can NEVER abort the entire pacman transaction.
pacman_install_safe() {
    local available_list pkg
    local valid=() missing=()
    available_list="$(pacman -Ssq 2>/dev/null || true; pacman -Sgq 2>/dev/null || true)"
    if [ -z "$available_list" ]; then
        sudo pacman -Sy --noconfirm >/dev/null 2>&1 || true
        available_list="$(pacman -Ssq 2>/dev/null || true; pacman -Sgq 2>/dev/null || true)"
    fi
    if [ -z "$available_list" ]; then
        sudo pacman -S --needed --noconfirm "$@" || warn "Some repo packages were unavailable; continuing."
        return 0
    fi

    declare -A avail=()
    while IFS= read -r pkg; do
        [ -n "$pkg" ] && avail["$pkg"]=1
    done <<< "$available_list"

    for pkg in "$@"; do
        if [ -n "${avail[$pkg]:-}" ]; then
            valid+=("$pkg")
        else
            missing+=("$pkg")
        fi
    done

    if [ "${#missing[@]}" -gt 0 ]; then
        warn "Skipping unavailable official repo package(s): ${missing[*]}"
    fi
    if [ "${#valid[@]}" -gt 0 ]; then
        sudo pacman -S --needed --noconfirm "${valid[@]}" || warn "pacman reported a non-fatal error; continuing."
    fi
}

aur_install_safe() {
    local helper="$1"
    shift
    local pkg
    for pkg in "$@"; do
        "$helper" -S --needed --noconfirm "$pkg" || warn "Optional AUR package '$pkg' skipped."
    done
}

if [ "$INSTALL_PKGS" -eq 1 ] && command -v pacman >/dev/null 2>&1; then
    info "Installing core Hyprland, Waybar, Wallpaper, Portals, Icons, Fonts & GTK4 stack (official Arch binaries)..."

    CORE_PKGS=(
        # Hyprland core & desktop utilities
        hyprland hyprlock hypridle hyprsunset hyprpolkitagent
        waybar awww swaync cava matugen
        kitty nautilus
        grim slurp wl-clipboard cliphist satty
        gpu-screen-recorder wf-recorder
        pipewire wireplumber pipewire-pulse
        polkit-gnome network-manager-applet blueman pavucontrol
        power-profiles-daemon fastfetch
        # Portals, Keyring & Nautilus polish (screen sharing, thumbnails, Trash, MTP phones, archives)
        xdg-desktop-portal xdg-desktop-portal-hyprland xdg-desktop-portal-gtk
        gnome-keyring libsecret
        gvfs gvfs-mtp gvfs-smb gvfs-afc
        ffmpegthumbnailer webp-pixbuf-loader file-roller sushi
        # GTK4 / Libadwaita / Python UI runtime & polished icon themes
        python python-gobject python-cairo python-pillow
        gtk4 libadwaita gtk4-layer-shell
        papirus-icon-theme adwaita-icon-theme
        # Input Methods (Fcitx5 core — official repo)
        fcitx5 fcitx5-gtk fcitx5-qt fcitx5-configtool
        playerctl libnotify
        # Essential fonts (Nerd icons, modern UI, full CJK/Vietnamese/Emoji & web/Office fallbacks)
        ttf-jetbrains-mono-nerd ttf-firacode-nerd inter-font
        noto-fonts noto-fonts-cjk noto-fonts-emoji noto-fonts-extra
        ttf-dejavu ttf-liberation
        git curl jq which
    )

    # Add selected IME packages (fcitx5-bamboo, fcitx5-mozc, fcitx5-hangul, etc. are in Arch extra!)
    AUR_IME_PKGS=()
    for ime_pkg in $IME_PACKAGES; do
        if pacman -Si "$ime_pkg" >/dev/null 2>&1; then
            CORE_PKGS+=("$ime_pkg")
        else
            AUR_IME_PKGS+=("$ime_pkg")
        fi
    done

    pacman_install_safe "${CORE_PKGS[@]}"

    # Install yay only if user wants AUR extras and no AUR helper exists
    if [ -z "$AUR_HELPER" ]; then
        if ask_yn "No AUR helper found. Install 'yay-bin' (prebuilt, ~10s) for optional AUR extras?" "y"; then
            if pacman_install_safe base-devel git; then
                tmpdir="$(mktemp -d)"
                if git clone https://aur.archlinux.org/yay-bin.git "$tmpdir/yay-bin" && (cd "$tmpdir/yay-bin" && makepkg -si --noconfirm); then
                    AUR_HELPER="yay"
                else
                    warn "Failed to build yay-bin; skipping AUR packages."
                fi
                rm -rf "$tmpdir"
            else
                warn "Could not install base-devel/git; skipping AUR packages."
            fi
        fi
    fi

    if [ -n "$AUR_HELPER" ]; then
        if [ "${#AUR_IME_PKGS[@]}" -gt 0 ]; then
            info "Installing AUR IME package(s): ${AUR_IME_PKGS[*]}..."
            aur_install_safe "$AUR_HELPER" "${AUR_IME_PKGS[@]}"
        fi

        if [ "$INSTALL_WALLPAPER_ENGINE" -eq 1 ] && ask_yn "Install Steam Wallpaper Engine backend (linux-wallpaperengine-git — builds from C++ source, ~5-10 min)?" "n"; then
            aur_install_safe "$AUR_HELPER" linux-wallpaperengine-git
        fi
    fi

    # Windows (.exe) auto-dependency stack
    if [ "$INSTALL_WINDOWS" -eq 1 ] && ask_yn "Install Windows (.exe) support stack (multilib, wine-staging, winetricks, umu-launcher, icoutils)?" "y"; then
        if grep -q '^#\[multilib\]' /etc/pacman.conf; then
            info "Enabling [multilib] repository in /etc/pacman.conf..."
            sudo sed -i '/^#\[multilib\]/,/^#Include = \/etc\/pacman.d\/mirrorlist/ s/^#//' /etc/pacman.conf || true
            sudo pacman -Sy --noconfirm || warn "pacman -Sy failed; continuing."
        fi
        pacman_install_safe \
            wine-staging winetricks icoutils umu-launcher \
            lib32-vulkan-icd-loader lib32-pipewire lib32-gnutls \
            gamemode lib32-gamemode
        if [ -n "$AUR_HELPER" ]; then
            aur_install_safe "$AUR_HELPER" dxvk-bin vkd3d-proton-bin
        fi
    fi

    # CachyOS CPU & RAM Optimization stack
    if [ "$INSTALL_PERF" -eq 1 ] && ask_yn "Install CachyOS-style CPU & RAM optimizations (zram-generator, earlyoom, ananicy-cpp, scx-scheds)?" "y"; then
        pacman_install_safe zram-generator earlyoom gamemode ananicy-cpp scx-scheds
        if [ -n "$AUR_HELPER" ]; then
            aur_install_safe "$AUR_HELPER" cachyos-ananicy-rules
        fi
        sudo install -Dm644 "$REPO_DIR/system/99-pee-perf.conf" /etc/sysctl.d/99-pee-perf.conf || warn "Could not install sysctl perf config."
        sudo install -Dm644 "$REPO_DIR/system/zram-generator.conf" /etc/systemd/zram-generator.conf || warn "Could not install zram-generator.conf."
        sudo install -Dm644 "$REPO_DIR/system/earlyoom.conf" /etc/default/earlyoom || warn "Could not install earlyoom.conf."
        sudo sysctl --system >/dev/null 2>&1 || true
        sudo systemctl daemon-reload || true
        sudo systemctl enable --now earlyoom ananicy-cpp 2>/dev/null || true
    fi

    # Flatpak integration
    if [ "$INSTALL_FLATPAK" -eq 1 ] && ask_yn "Enable Flatpak + Flathub for the integrated Software manager?" "y"; then
        pacman_install_safe flatpak
        flatpak remote-add --if-not-exists flathub https://dl.flathub.org/repo/flathub.flatpakrepo || true
    fi

    # Minimalist Greeter (greetd + ReGreet frosted-glass login screen)
    if [ "$INSTALL_GREETER" -eq 1 ]; then
        info "Installing minimalist Wayland login screen (greetd + greetd-regreet)..."
        pacman_install_safe greetd greetd-regreet
        if sudo mkdir -p /etc/greetd /usr/share/backgrounds/pee-dotfiles && \
           sudo install -Dm644 "$REPO_DIR/config/greetd/config.toml" /etc/greetd/config.toml && \
           sudo install -Dm644 "$REPO_DIR/config/greetd/hyprland-greeter.lua" /etc/greetd/hyprland-greeter.lua && \
           sudo install -Dm644 "$REPO_DIR/config/greetd/regreet.toml" /etc/greetd/regreet.toml && \
           sudo install -Dm644 "$REPO_DIR/config/greetd/regreet.css" /etc/greetd/regreet.css; then
            sudo rm -f /etc/greetd/hyprland-greeter.conf || true
            if [ -f "$REPO_DIR/assets/wallpapers/01_midnight_peak.jpg" ]; then
                sudo install -Dm644 "$REPO_DIR/assets/wallpapers/01_midnight_peak.jpg" /usr/share/backgrounds/pee-dotfiles/greeter.jpg || true
            fi
            for dm in sddm gdm lightdm lxdm ly; do
                sudo systemctl is-enabled "${dm}.service" >/dev/null 2>&1 && sudo systemctl disable "${dm}.service" || true
            done
            sudo systemctl enable greetd.service 2>/dev/null || warn "Could not enable greetd.service automatically."
            ok "Minimalist greetd + ReGreet login theme configured!"
        else
            warn "Could not write /etc/greetd configs (run 'sudo ~/.local/bin/pee-greeter apply --enable' later)."
        fi
    fi
fi

# ── 2. Safe Backup of Existing Configs ────────────────────────────────────────
info "Creating backup snapshot before linking configs..."
mkdir -p "$HOME/.local/bin" "$HOME/.config/hypr/lua" "$HOME/.config/kitty" "$HOME/.config/foot" \
         "$HOME/.config/cava" "$HOME/.config/matugen/templates" \
         "$HOME/.config/systemd/user" "$HOME/.local/share/applications" \
         "$HOME/Pictures/Wallpapers" "$HOME/Pictures/Screenshots" "$HOME/Videos/Recordings"

for script in "$REPO_DIR"/bin/*; do
    [ -f "$script" ] || continue
    chmod +x "$script"
    ln -sfn "$script" "$HOME/.local/bin/$(basename "$script")"
done

export PATH="$HOME/.local/bin:$PATH"
pee-doctor backup --reason pre-install || true

# ── 3. Install Bundled Starter Wallpaper Pack (if selected) ───────────────────
DEFAULT_STARTER_WP=""
if [ "$INSTALL_WALLPAPERS" -eq 1 ] && [ -d "$REPO_DIR/assets/wallpapers" ]; then
    info "Installing bundled minimalist starter wallpaper pack into ~/Pictures/Wallpapers..."
    cp -n "$REPO_DIR"/assets/wallpapers/* "$HOME/Pictures/Wallpapers/" 2>/dev/null || \
        cp -f "$REPO_DIR"/assets/wallpapers/* "$HOME/Pictures/Wallpapers/"
    if [ -f "$HOME/Pictures/Wallpapers/01_midnight_peak.jpg" ]; then
        DEFAULT_STARTER_WP="$HOME/Pictures/Wallpapers/01_midnight_peak.jpg"
    fi
    ok "Installed starter wallpapers into ~/Pictures/Wallpapers"
fi

# ── 4. Persist Installer Choices (Keyboard Layouts & Default Wallpaper) ───────
python3 - "$REPO_DIR" "$SELECTED_KEYBOARDS" "$DEFAULT_STARTER_WP" <<'PY'
import sys
from pathlib import Path

sys.path.insert(0, sys.argv[1] + "/lib")
from pee.settings import load_settings, save_settings

kbs = [k.strip() for k in sys.argv[2].split(",") if k.strip()] or ["us"]
starter_wp = sys.argv[3].strip()

settings = load_settings()
settings["home"]["keyboard_layouts"] = kbs
settings["home"]["default_keyboard"] = kbs[0]

if starter_wp and Path(starter_wp).is_file():
    desk = settings.setdefault("wallpaper", {}).setdefault("desktop", {})
    if not desk.get("source"):
        desk["type"] = "picture"
        desk["source"] = starter_wp
        desk["title"] = "Midnight Peak"
        desk["preview"] = starter_wp
    if not settings["wallpaper"].get("lockscreen"):
        settings["wallpaper"]["lockscreen"] = starter_wp

save_settings(settings)
PY

# ── 5. Symlink Base Configs (User overrides in settings.json stay untouched) ──
info "Linking modular Hyprland 0.57+ Lua, Kitty, Cava, Matugen, and systemd user configs..."

rm -f "$HOME/.config/hypr/hyprland.conf" "$HOME/.config/hypr/hyprland.lua"
ln -sfn "$REPO_DIR/config/hypr/hyprland.lua" "$HOME/.config/hypr/hyprland.lua"
ln -sfn "$REPO_DIR/config/hypr/hypridle.conf" "$HOME/.config/hypr/hypridle.conf"
for base_lua in env.lua autostart.lua look.lua input.lua keybinds.lua windowrules.lua; do
    ln -sfn "$REPO_DIR/config/hypr/lua/$base_lua" "$HOME/.config/hypr/lua/$base_lua"
done

ln -sfn "$REPO_DIR/config/kitty/kitty.conf" "$HOME/.config/kitty/kitty.conf"
ln -sfn "$REPO_DIR/config/foot/foot.ini" "$HOME/.config/foot/foot.ini"
ln -sfn "$REPO_DIR/config/cava/waybar.conf" "$HOME/.config/cava/waybar.conf"
ln -sfn "$REPO_DIR/config/matugen/config.toml" "$HOME/.config/matugen/config.toml"
ln -sfn "$REPO_DIR/config/matugen/templates/waybar.css" "$HOME/.config/matugen/templates/waybar.css"
rm -f "$HOME/.config/matugen/templates/hyprland.conf"
ln -sfn "$REPO_DIR/config/matugen/templates/hyprland.lua" "$HOME/.config/matugen/templates/hyprland.lua"
ln -sfn "$REPO_DIR/config/matugen/templates/kitty.conf" "$HOME/.config/matugen/templates/kitty.conf"

for unit in pee-updater.service pee-updater.timer pee-nightlight.service pee-nightlight.timer; do
    cp -f "$REPO_DIR/config/systemd/user/$unit" "$HOME/.config/systemd/user/$unit"
done

# ── 6. Install Desktop Entries & Register .exe / .msi MIME Handler ────────────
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

# ── 7. Generate User Configs from settings.json & Enable Background Timers ────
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
echo "Installed Configuration:"
echo "  Keyboards : $SELECTED_KEYBOARDS"
echo "  Wallpapers: $([ "$INSTALL_WALLPAPERS" -eq 1 ] && echo "Starter pack installed in ~/Pictures/Wallpapers" || echo "Skipped")"
echo ""
echo "Quick Keybinds (customizable in Settings -> Home -> Keybinds):"
echo "  Super + H       -> Settings App"
echo "  Super + W       -> Slanted Carousel Wallpaper Selector"
echo "  Super + D       -> 3-Tab Launcher (Applications / History / Clipboard)"
echo "  Super + Return  -> Kitty Terminal"
echo "  Super + E       -> Nautilus Files"
echo "  Super + 1..8    -> Switch Workspaces (customizable 1–10 in Waybar Settings)"
echo "  Ctrl + Alt + R  -> Start / Stop Screen Recording"
echo "  Super + Print   -> Capture Screenshot"
echo "  Alt + F4        -> Close Active Window"
echo ""
echo "Run 'pee-doctor' anytime to inspect system health or rollback snapshots."
