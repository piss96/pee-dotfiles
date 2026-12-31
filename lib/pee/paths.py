"""Canonical XDG paths and repository discovery for pee-dotfiles."""

from __future__ import annotations

import os
import tempfile
from pathlib import Path

HOME = Path.home()
XDG_CONFIG_HOME = Path(os.environ.get("XDG_CONFIG_HOME", HOME / ".config"))
XDG_DATA_HOME = Path(os.environ.get("XDG_DATA_HOME", HOME / ".local/share"))
XDG_CACHE_HOME = Path(os.environ.get("XDG_CACHE_HOME", HOME / ".cache"))
XDG_STATE_HOME = Path(os.environ.get("XDG_STATE_HOME", HOME / ".local/state"))


def _resolve_runtime_dir() -> Path:
    env_rt = os.environ.get("XDG_RUNTIME_DIR")
    if env_rt:
        p = Path(env_rt)
        if p.is_dir() and os.access(p, os.W_OK):
            return p
    default_rt = Path(f"/run/user/{os.getuid()}")
    if default_rt.is_dir() and os.access(default_rt, os.W_OK):
        return default_rt
    return Path(tempfile.gettempdir()) / f"pee-runtime-{os.getuid()}"


XDG_RUNTIME_DIR = _resolve_runtime_dir()


def get_repo_dir() -> Path:
    """Locate the pee-dotfiles repository root."""
    env_repo = os.environ.get("PEE_DOTFILES_DIR")
    if env_repo:
        p = Path(env_repo).expanduser().resolve()
        if p.exists():
            return p
    # Resolve relative to this file: lib/pee/paths.py -> repo root
    here = Path(__file__).resolve().parent.parent.parent
    if (here / "install.sh").exists() or (here / "config").exists():
        return here
    default = XDG_DATA_HOME / "pee-dotfiles" / "repo"
    return default


REPO_DIR = get_repo_dir()

# User configuration & state directories (never overwritten by git pull)
PEE_CONFIG_DIR = XDG_CONFIG_HOME / "pee-dotfiles"
SETTINGS_FILE = PEE_CONFIG_DIR / "settings.json"
MATUGEN_COLORS_FILE = PEE_CONFIG_DIR / "matugen-colors.json"
AVATAR_FILE = PEE_CONFIG_DIR / "avatar.png"
FACE_FILE = HOME / ".face"

PEE_DATA_DIR = XDG_DATA_HOME / "pee-dotfiles"
BACKUPS_DIR = PEE_DATA_DIR / "backups"
WINE_PREFIXES_DIR = PEE_DATA_DIR / "wine-prefixes"
WINE_REGISTRY_FILE = PEE_DATA_DIR / "windows-apps.json"

PEE_CACHE_DIR = XDG_CACHE_HOME / "pee-dotfiles"
WALLPAPER_CACHE_FILE = PEE_CACHE_DIR / "wallpaper-index.json"
WALLPAPER_ITEMS_CACHE_FILE = PEE_CACHE_DIR / "wallpaper-items.json"
WALLPAPER_THUMBS_DIR = PEE_CACHE_DIR / "wp-thumbs"
APPS_CACHE_FILE = PEE_CACHE_DIR / "apps-cache.json"
WEATHER_CACHE_FILE = PEE_CACHE_DIR / "weather.json"
UPDATE_STATE_FILE = XDG_STATE_HOME / "pee-dotfiles" / "updater.json"
WALLPAPER_STATE_FILE = XDG_STATE_HOME / "pee-dotfiles" / "wallpaper-state.json"

# Target config directories
HYPR_DIR = XDG_CONFIG_HOME / "hypr"
HYPR_LUA_D = HYPR_DIR / "lua"
HYPR_CONF_D = HYPR_LUA_D
WAYBAR_DIR = XDG_CONFIG_HOME / "waybar"
SWAYNC_DIR = XDG_CONFIG_HOME / "swaync"
FASTFETCH_DIR = XDG_CONFIG_HOME / "fastfetch"
FCITX5_DIR = XDG_CONFIG_HOME / "fcitx5"
KITTY_DIR = XDG_CONFIG_HOME / "kitty"
FOOT_DIR = XDG_CONFIG_HOME / "foot"
MATUGEN_DIR = XDG_CONFIG_HOME / "matugen"
CAVA_DIR = XDG_CONFIG_HOME / "cava"
GTK3_DIR = XDG_CONFIG_HOME / "gtk-3.0"
GTK4_DIR = XDG_CONFIG_HOME / "gtk-4.0"
APPLICATIONS_DIR = XDG_DATA_HOME / "applications"
ICONS_DIR = XDG_DATA_HOME / "icons" / "pee-win"

# Default user media directories
DEFAULT_WALLPAPERS_DIR = HOME / "Pictures" / "Wallpapers"
DEFAULT_SCREENSHOTS_DIR = HOME / "Pictures" / "Screenshots"
DEFAULT_RECORDINGS_DIR = HOME / "Videos" / "Recordings"
DEFAULT_STEAM_WORKSHOP_DIR = XDG_DATA_HOME / "Steam" / "steamapps" / "workshop" / "content" / "431960"

# Runtime PID / socket paths
RUNTIME_DIR = XDG_RUNTIME_DIR / "pee-dotfiles"
RECORDING_PID_FILE = RUNTIME_DIR / "recording.pid"
RECORDING_FILE_TRACKER = RUNTIME_DIR / "recording.target"
WALLPAPER_ENGINE_PID_FILE = RUNTIME_DIR / "wallpaper-engine.pid"
DOCK_PID_FILE = RUNTIME_DIR / "dock.pid"
WAYBAR_AUTOHIDE_PID_FILE = RUNTIME_DIR / "waybar-autohide.pid"
BAR_POPUP_PID_FILE = RUNTIME_DIR / "bar-popup.pid"
UI_DAEMON_SOCK_FILE = RUNTIME_DIR / "ui-daemon.sock"
UI_DAEMON_PID_FILE = RUNTIME_DIR / "ui-daemon.pid"


def ensure_dirs() -> None:
    """Create standard user directories if missing."""
    for d in (
        PEE_CONFIG_DIR,
        PEE_DATA_DIR,
        BACKUPS_DIR,
        WINE_PREFIXES_DIR,
        PEE_CACHE_DIR,
        UPDATE_STATE_FILE.parent,
        RUNTIME_DIR,
        HYPR_CONF_D,
        WAYBAR_DIR,
        SWAYNC_DIR,
        FASTFETCH_DIR,
        FCITX5_DIR,
        KITTY_DIR,
        GTK3_DIR,
        GTK4_DIR,
        APPLICATIONS_DIR,
        ICONS_DIR,
    ):
        d.mkdir(parents=True, exist_ok=True)
