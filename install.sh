#!/usr/bin/env bash
# pee-dotfiles Ultra-Fast Installer for Arch-based Linux + Hyprland (Liquid Glass Edition)
# Safe, non-destructive: backs up existing configs before linking and preserves user settings.json across updates.

set -euo pipefail

REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
NON_INTERACTIVE=0
INSTALL_PKGS=1
INSTALL_WALLPAPERS=1
INSTALL_GREETER=1
SELECTED_KEYBOARDS="us"
IME_PACKAGES=""

# Heavy optional stacks default OFF so core desktop installs in ~45s with ZERO AUR builds.
# Enable upfront in the TUI (Item 5: Optional Extras), via --with-* flags, or anytime later inside Settings!
INSTALL_WINDOWS=0
INSTALL_WALLPAPER_ENGINE=0
INSTALL_PERF=0
INSTALL_FLATPAK=0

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
        --with-windows) INSTALL_WINDOWS=1 ;;
        --no-windows) INSTALL_WINDOWS=0 ;;
        --with-wallpaper-engine) INSTALL_WALLPAPER_ENGINE=1 ;;
        --no-wallpaper-engine) INSTALL_WALLPAPER_ENGINE=0 ;;
        --with-perf) INSTALL_PERF=1 ;;
        --no-perf) INSTALL_PERF=0 ;;
        --with-flatpak) INSTALL_FLATPAK=1 ;;
        --no-flatpak) INSTALL_FLATPAK=0 ;;
        --full)
            INSTALL_WINDOWS=1
            INSTALL_PERF=1
            INSTALL_FLATPAK=1
            ;;
        -h|--help)
            cat <<'EOF'
Usage: ./install.sh [OPTIONS]
  --yes, --non-interactive  Skip interactive pre-install menu and use defaults/flags
  --skip-packages           Skip pacman/yay package installation (configs & scripts only)
  --no-wallpapers           Skip installing bundled minimalist starter wallpaper pack
  --no-greeter              Skip installing & enabling the Liquid Glass greetd login screen
  --keyboards IDS           Comma-separated keyboard layout IDs (default: us; e.g. us,bamboo,jp)
  --with-windows            Include Windows (.exe) Wine/Winetricks/UMU stack (~1.2 GB)
  --with-perf               Include advanced CachyOS scx-scheds & rules (zram/earlyoom already in Core)
  --with-flatpak            Include Flatpak + Flathub setup
  --with-wallpaper-engine   Include AUR linux-wallpaperengine-git (compiles C++ source, ~8 min)
  --full                    Enable Windows .exe + Advanced Perf + Flatpak
EOF
            exit 0
            ;;
    esac
    shift
done

info() { printf "\033[1;33m[pee-dotfiles]\033[0m %s\n" "$*"; }
warn() { printf "\033[1;31m[warning]\033[0m %s\n" "$*"; }
ok()   { printf "\033[1;32m[ok]\033[0m %s\n" "$*"; }

# ── 0. Interactive Pre-Install Menu (All choices made once upfront!) ──────────
if [ "$NON_INTERACTIVE" -eq 0 ] && [ -t 0 ] && [ -t 1 ] && command -v python3 >/dev/null 2>&1; then
    CHOICE_FILE="$(mktemp)"
    set +e
    python3 "$REPO_DIR/lib/pee/installer_tui.py" \
        --out "$CHOICE_FILE" \
        --install-packages "$INSTALL_PKGS" \
        --install-wallpapers "$INSTALL_WALLPAPERS" \
        --install-greeter "$INSTALL_GREETER" \
        --install-windows "$INSTALL_WINDOWS" \
        --install-perf "$INSTALL_PERF" \
        --install-flatpak "$INSTALL_FLATPAK" \
        --install-wallpaper-engine "$INSTALL_WALLPAPER_ENGINE" \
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
print(f"INSTALL_WINDOWS={1 if data.get('install_windows', False) else 0}")
print(f"INSTALL_PERF={1 if data.get('install_perf', False) else 0}")
print(f"INSTALL_FLATPAK={1 if data.get('install_flatpak', False) else 0}")
print(f"INSTALL_WALLPAPER_ENGINE={1 if data.get('install_wallpaper_engine', False) else 0}")
print(f"SELECTED_KEYBOARDS={shlex.quote(','.join(data.get('keyboards', ['us'])))}")
print(f"IME_PACKAGES={shlex.quote(' '.join(data.get('ime_packages', [])))}")
PY
)"
    fi
    rm -f "$CHOICE_FILE"
else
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

# ── 1. Ultra-Fast Single-Pass Arch Package Installation ───────────────────────
AUR_HELPER=""
if command -v yay >/dev/null 2>&1; then
    AUR_HELPER="yay"
elif command -v paru >/dev/null 2>&1; then
    AUR_HELPER="paru"
fi

# Filters candidate official repo targets against live sync DBs so ONE renamed/missing package
# can NEVER abort the batch, then installs everything in ONE fast parallel pacman transaction.
# If a single conflicting package (e.g., swww vs awww, pulseaudio vs pipewire-pulse) aborts
# the batch, automatically refreshes DBs and installs remaining missing packages individually.
pacman_install_safe() {
    local available_list pkg
    local valid=() missing=() still_missing=()

    sudo pacman -Sy --noconfirm >/dev/null 2>&1 || true
    available_list="$(pacman -Slq 2>/dev/null || true; pacman -Sgq 2>/dev/null || true)"
    if [ -z "$available_list" ]; then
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

    declare -A seen=()
    for pkg in "$@"; do
        [ -n "${seen[$pkg]:-}" ] && continue
        seen["$pkg"]=1
        # Avoid silent conflict aborts if user already has legacy swww or pulseaudio installed
        if [ "$pkg" = "awww" ] && pacman -Qq swww >/dev/null 2>&1 && ! pacman -Qq awww >/dev/null 2>&1; then
            continue
        fi
        if [ "$pkg" = "pipewire-pulse" ] && pacman -Qq pulseaudio >/dev/null 2>&1 && ! pacman -Qq pipewire-pulse >/dev/null 2>&1; then
            continue
        fi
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
        if ! sudo pacman -S --needed --noconfirm "${valid[@]}"; then
            warn "Batch pacman transaction hit a conflict/error — retrying missing packages individually so core UI deps always install..."
            for pkg in "${valid[@]}"; do
                pacman -Qq "$pkg" >/dev/null 2>&1 && continue
                still_missing+=("$pkg")
            done
            for pkg in "${still_missing[@]}"; do
                sudo pacman -S --needed --noconfirm "$pkg" || warn "Skipped conflicting/unavailable package '$pkg'."
            done
        fi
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
    # Speed boost: enable ParallelDownloads = 8 in /etc/pacman.conf if currently commented out
    if [ -f /etc/pacman.conf ] && grep -q '^#ParallelDownloads' /etc/pacman.conf; then
        info "Enabling ParallelDownloads = 8 in /etc/pacman.conf for 4-6x faster downloads..."
        sudo sed -i 's/^#ParallelDownloads.*/ParallelDownloads = 8/' /etc/pacman.conf || true
    fi

    # Enable [multilib] upfront ONLY if Windows (.exe) support was selected
    if [ "$INSTALL_WINDOWS" -eq 1 ] && [ -f /etc/pacman.conf ] && grep -q '^#\[multilib\]' /etc/pacman.conf; then
        info "Enabling [multilib] repository for Windows (.exe) support..."
        sudo sed -i '/^#\[multilib\]/,/^#Include = \/etc\/pacman.d\/mirrorlist/ s/^#//' /etc/pacman.conf || true
        sudo pacman -Sy --noconfirm || warn "pacman -Sy failed; continuing."
    fi

    # Lean, zero-bloat Core Desktop stack (100% official Arch prebuilt binaries — installs in ~45s!)
    ALL_PACMAN_PKGS=(
        # Hyprland core & desktop utilities
        hyprland hyprlock hypridle hyprsunset hyprpolkitagent
        waybar awww swaync cava matugen
        kitty nautilus
        grim slurp wl-clipboard cliphist satty
        gpu-screen-recorder wf-recorder
        pipewire wireplumber pipewire-pulse
        network-manager-applet blueman pavucontrol
        cpupower fastfetch
        # Lightweight low-RAM & responsiveness daemons (<2 MB total!)
        zram-generator earlyoom ananicy-cpp
        # Portals, Keyring & lightweight Nautilus polish (no 250MB sushi/WebKit or Samba bloat!)
        xdg-desktop-portal xdg-desktop-portal-hyprland xdg-desktop-portal-gtk
        gnome-keyring libsecret
        gvfs gvfs-mtp ffmpegthumbnailer webp-pixbuf-loader file-roller
        # GTK4 / Libadwaita / Layer-Shell UI runtime & crisp icons
        python python-gobject python-cairo python-pillow
        gtk4 libadwaita gtk4-layer-shell
        papirus-icon-theme adwaita-icon-theme
        # Input Methods (Fcitx5 core)
        fcitx5 fcitx5-gtk fcitx5-qt fcitx5-configtool
        playerctl libnotify
        # Crisp essential fonts (~45 MB instead of ~700 MB!)
        ttf-jetbrains-mono-nerd inter-font
        noto-fonts noto-fonts-emoji ttf-liberation
        git curl jq which
    )

    # Only pull 310MB CJK font pack if user actually chose Japanese, Korean, or Chinese!
    if [[ ",$SELECTED_KEYBOARDS," == *",jp,"* || ",$SELECTED_KEYBOARDS," == *",kr,"* || ",$SELECTED_KEYBOARDS," == *",zh_pinyin,"* ]]; then
        ALL_PACMAN_PKGS+=(noto-fonts-cjk)
    fi

    ALL_AUR_PKGS=()
    for ime_pkg in $IME_PACKAGES; do
        if pacman -Si "$ime_pkg" >/dev/null 2>&1; then
            ALL_PACMAN_PKGS+=("$ime_pkg")
        else
            ALL_AUR_PKGS+=("$ime_pkg")
        fi
    done

    if [ "$INSTALL_GREETER" -eq 1 ]; then
        ALL_PACMAN_PKGS+=(greetd greetd-regreet)
    fi

    if [ "$INSTALL_WINDOWS" -eq 1 ]; then
        ALL_PACMAN_PKGS+=(
            wine-staging winetricks icoutils umu-launcher
            lib32-vulkan-icd-loader lib32-pipewire lib32-gnutls
            gamemode lib32-gamemode
        )
        ALL_AUR_PKGS+=(dxvk-bin vkd3d-proton-bin)
    fi

    if [ "$INSTALL_PERF" -eq 1 ]; then
        ALL_PACMAN_PKGS+=(gamemode scx-scheds)
        ALL_AUR_PKGS+=(cachyos-ananicy-rules)
    fi

    if [ "$INSTALL_FLATPAK" -eq 1 ]; then
        ALL_PACMAN_PKGS+=(flatpak)
    fi

    if [ "$INSTALL_WALLPAPER_ENGINE" -eq 1 ]; then
        ALL_AUR_PKGS+=(linux-wallpaperengine-git)
    fi

    info "Installing ${#ALL_PACMAN_PKGS[@]} official Arch binary packages in a single parallel pass..."
    pacman_install_safe "${ALL_PACMAN_PKGS[@]}"

    # Apply lightweight CachyOS low-RAM sysctl + ZRAM + earlyoom + ananicy-cpp + cpupower clock-unlock immediately (<1s)
    sudo install -Dm644 "$REPO_DIR/system/99-pee-perf.conf" /etc/sysctl.d/99-pee-perf.conf 2>/dev/null || true
    sudo install -Dm644 "$REPO_DIR/system/zram-generator.conf" /etc/systemd/zram-generator.conf 2>/dev/null || true
    sudo install -Dm644 "$REPO_DIR/system/earlyoom.conf" /etc/default/earlyoom 2>/dev/null || true
    sudo install -Dm755 "$REPO_DIR/system/pee-cpupower-helper" /usr/local/bin/pee-cpupower-helper 2>/dev/null || true
    if [ -x /usr/local/bin/pee-cpupower-helper ]; then
        sudo tee /etc/sudoers.d/99-pee-cpupower >/dev/null <<EOF
%wheel ALL=(root) NOPASSWD: /usr/local/bin/pee-cpupower-helper performance, /usr/local/bin/pee-cpupower-helper balanced, /usr/local/bin/pee-cpupower-helper power-saver, /usr/local/bin/pee-cpupower-helper status
${USER} ALL=(root) NOPASSWD: /usr/local/bin/pee-cpupower-helper performance, /usr/local/bin/pee-cpupower-helper balanced, /usr/local/bin/pee-cpupower-helper power-saver, /usr/local/bin/pee-cpupower-helper status
EOF
        sudo chmod 0440 /etc/sudoers.d/99-pee-cpupower 2>/dev/null || true
        if command -v visudo >/dev/null 2>&1 && ! sudo visudo -cf /etc/sudoers.d/99-pee-cpupower >/dev/null 2>&1; then
            sudo rm -f /etc/sudoers.d/99-pee-cpupower 2>/dev/null || true
        fi
        sudo mkdir -p /etc/modprobe.d 2>/dev/null || true
        printf 'options processor ignore_ppc=1\n' | sudo tee /etc/modprobe.d/99-pee-cpupower.conf >/dev/null 2>&1 || true
        sudo systemctl disable --now power-profiles-daemon.service 2>/dev/null || true
        sudo systemctl mask power-profiles-daemon.service 2>/dev/null || true
        if pacman -Q power-profiles-daemon >/dev/null 2>&1; then
            sudo pacman -R --noconfirm power-profiles-daemon 2>/dev/null || true
        fi
        sudo /usr/local/bin/pee-cpupower-helper performance >/dev/null 2>&1 || true
    fi
    sudo sysctl --system >/dev/null 2>&1 || true
    sudo systemctl daemon-reload 2>/dev/null || true
    sudo systemctl enable --now earlyoom ananicy-cpp cpupower.service 2>/dev/null || true

    # ONLY build yay-bin / touch AUR when an AUR package was actually requested!
    if [ "${#ALL_AUR_PKGS[@]}" -gt 0 ]; then
        if [ -z "$AUR_HELPER" ]; then
            info "Installing prebuilt yay-bin for selected AUR extras (${ALL_AUR_PKGS[*]})..."
            if pacman_install_safe base-devel git; then
                tmpdir="$(mktemp -d)"
                if git clone --depth 1 https://aur.archlinux.org/yay-bin.git "$tmpdir/yay-bin" && (cd "$tmpdir/yay-bin" && makepkg -si --noconfirm); then
                    AUR_HELPER="yay"
                else
                    warn "Failed to build yay-bin; skipping AUR extras."
                fi
                rm -rf "$tmpdir"
            fi
        fi
        if [ -n "$AUR_HELPER" ]; then
            info "Installing selected AUR extras: ${ALL_AUR_PKGS[*]}..."
            aur_install_safe "$AUR_HELPER" "${ALL_AUR_PKGS[@]}"
        fi
    else
        ok "Zero AUR builds needed — skipped slow source compilation!"
    fi

    if [ "$INSTALL_FLATPAK" -eq 1 ] && command -v flatpak >/dev/null 2>&1; then
        flatpak remote-add --if-not-exists flathub https://dl.flathub.org/repo/flathub.flatpakrepo || true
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
ln -sfn "$REPO_DIR/config/matugen/templates/pee-colors.json" "$HOME/.config/matugen/templates/pee-colors.json"
ln -sfn "$REPO_DIR/config/matugen/templates/swaync.css" "$HOME/.config/matugen/templates/swaync.css"

for unit in pee-updater.service pee-updater.timer pee-nightlight.service pee-nightlight.timer; do
    cp -f "$REPO_DIR/config/systemd/user/$unit" "$HOME/.config/systemd/user/$unit"
done

# ── 6. Install Liquid Glass Greeter (greetd + pee-liquid-greeter + fallback) ──
if [ "$INSTALL_GREETER" -eq 1 ] && command -v pacman >/dev/null 2>&1; then
    info "Configuring Liquid Glass Wayland Login Screen (greetd + pee-liquid-greeter)..."
    if sudo mkdir -p /etc/greetd /usr/share/backgrounds/pee-dotfiles /var/cache/pee-greeter && \
       sudo install -Dm755 "$REPO_DIR/bin/pee-liquid-greeter" /usr/local/bin/pee-liquid-greeter && \
       sudo install -Dm644 "$REPO_DIR/config/greetd/config.toml" /etc/greetd/config.toml && \
       sudo install -Dm644 "$REPO_DIR/config/greetd/hyprland-greeter.lua" /etc/greetd/hyprland-greeter.lua && \
       sudo install -Dm644 "$REPO_DIR/config/greetd/regreet.toml" /etc/greetd/regreet.toml && \
       sudo install -Dm644 "$REPO_DIR/config/greetd/regreet.css" /etc/greetd/regreet.css; then
        sudo rm -f /etc/greetd/hyprland-greeter.conf || true
        sudo chown greeter:greeter /var/cache/pee-greeter 2>/dev/null || sudo chmod 777 /var/cache/pee-greeter 2>/dev/null || true
        if [ -f "$REPO_DIR/assets/wallpapers/01_midnight_peak.jpg" ] && [ ! -f /usr/share/backgrounds/pee-dotfiles/greeter.jpg ]; then
            sudo install -Dm644 "$REPO_DIR/assets/wallpapers/01_midnight_peak.jpg" /usr/share/backgrounds/pee-dotfiles/greeter.jpg || true
        fi
        for av_src in "$HOME/.config/pee-dotfiles/avatar.png" "$HOME/.face"; do
            if [ -f "$av_src" ]; then
                sudo install -Dm644 "$av_src" /usr/share/backgrounds/pee-dotfiles/avatar.png || true
                break
            fi
        done
        # Write default greeter theme JSON (pre-selecting current user + Hyprland!)
        sudo tee /etc/greetd/pee-greeter.json >/dev/null <<EOF
{
  "accent_color": "#89b4fa",
  "glass_opacity": 0.30,
  "wallpaper": "/usr/share/backgrounds/pee-dotfiles/greeter.jpg",
  "avatar": "/usr/share/backgrounds/pee-dotfiles/avatar.png",
  "default_user": "${USER}",
  "default_session": "Hyprland"
}
EOF
        for dm in sddm gdm lightdm lxdm ly; do
            sudo systemctl is-enabled "${dm}.service" >/dev/null 2>&1 && sudo systemctl disable "${dm}.service" || true
        done
        sudo systemctl enable greetd.service 2>/dev/null || warn "Could not enable greetd.service automatically."
        ok "Liquid Glass Greeter installed! (Profile Picture + press any key to unlock)"
    else
        warn "Could not write /etc/greetd configs (run 'pee-greeter apply --enable' later)."
    fi
fi

# ── 7. Install Desktop Entries & Register .exe / .msi MIME Handler ────────────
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

# ── 8. Generate User Configs from settings.json & Enable Background Timers ────
info "Generating personalized configs from settings.json..."
if command -v hyprctl >/dev/null 2>&1 && [ -n "${HYPRLAND_INSTANCE_SIGNATURE:-}" ]; then
    pee-apply || pee-apply --no-reload
else
    pee-apply --no-reload
fi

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

# ── 9. Live-Apply Into The Running Session (no reboot needed) ─────────────────
if command -v hyprctl >/dev/null 2>&1 && [ -n "${HYPRLAND_INSTANCE_SIGNATURE:-}" ]; then
    info "Syncing running session daemons (wallpaper, watchers, bar & notifications)..."
    # Start any user daemons that a fresh session would have spawned without a logout:
    if ! pgrep -x "pee-wallpaper-daemon" >/dev/null 2>&1; then
        "$HOME/.local/bin/pee-wallpaper-daemon" restore >/dev/null 2>&1 &
    fi
    pkill -f "pee-wallpaper-watcher" >/dev/null 2>&1 || true
    "$HOME/.local/bin/pee-wallpaper-watcher" >/dev/null 2>&1 &
    "$HOME/.local/bin/pee-ui-daemon" >/dev/null 2>&1 &
    if ! pgrep -x "pee-syswatcher" >/dev/null 2>&1; then
        "$HOME/.local/bin/pee-syswatcher" >/dev/null 2>&1 &
    fi
    if ! pgrep -x "hypridle" >/dev/null 2>&1; then
        hypridle >/dev/null 2>&1 &
    fi
    pgrep -x waybar >/dev/null || "$HOME/.local/bin/pee-waybar-start" >/dev/null 2>&1 &
    pgrep -x swaync >/dev/null || swaync >/dev/null 2>&1 &
    disown -a 2>/dev/null || true
fi

ok "pee-dotfiles installed successfully!"
echo ""
echo "Installed Configuration:"
echo "  Keyboards : $SELECTED_KEYBOARDS"
echo "  Wallpapers: $([ "$INSTALL_WALLPAPERS" -eq 1 ] && echo "Starter pack installed in ~/Pictures/Wallpapers" || echo "Skipped")"
echo "  Greeter   : $([ "$INSTALL_GREETER" -eq 1 ] && echo "Liquid Glass Greeter (greetd)" || echo "Skipped")"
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
