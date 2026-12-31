"""Persistent user settings schema, defaults, and atomic JSON I/O."""

from __future__ import annotations

import copy
import json
import os
import tempfile
from pathlib import Path
from typing import Any

from .paths import (
    DEFAULT_RECORDINGS_DIR,
    DEFAULT_SCREENSHOTS_DIR,
    DEFAULT_STEAM_WORKSHOP_DIR,
    DEFAULT_WALLPAPERS_DIR,
    REPO_DIR,
    SETTINGS_FILE,
    ensure_dirs,
)

# All draggable Waybar modules and their human-readable labels/icons
WAYBAR_MODULE_CATALOG: dict[str, dict[str, str]] = {
    "custom/search": {"label": "Search", "icon": "", "preview": ""},
    "custom/settings": {"label": "Settings", "icon": "", "preview": ""},
    "hyprland/workspaces": {"label": "Workspaces", "icon": "󰖯", "preview": "1  2  3"},
    "custom/weather": {"label": "Weather", "icon": "", "preview": "27°C"},
    "clock": {"label": "Time (Clock)", "icon": "", "preview": "14:30"},
    "tray": {"label": "System Tray", "icon": "󰀻", "preview": "󰀻"},
    "custom/keyboard": {"label": "Keyboard Layout", "icon": "", "preview": " US"},
    "wireplumber": {"label": "Volume", "icon": "", "preview": " 65%"},
    "bluetooth": {"label": "Bluetooth", "icon": "", "preview": ""},
    "network": {"label": "Wi-Fi / Network", "icon": "", "preview": ""},
    "battery": {"label": "Battery & Power Profile", "icon": "", "preview": " 88%"},
    "custom/notification": {"label": "Notifications", "icon": "", "preview": ""},
    "cpu": {"label": "CPU Usage", "icon": "", "preview": " 12%"},
    "memory": {"label": "RAM Usage", "icon": "", "preview": " 2.4G"},
    "custom/gpu": {"label": "GPU Usage", "icon": "󰢮", "preview": "󰢮 18%"},
    "mpris": {"label": "Media Player", "icon": "", "preview": "▶ Song"},
    "custom/cava": {"label": "Audio Visualizer (Cava)", "icon": "󰺢", "preview": "▂▅▇▃▆"},
    "custom/nightlight": {"label": "Blue Light Toggle", "icon": "", "preview": ""},
    "hyprland/window": {"label": "Active Window", "icon": "", "preview": "Kitty"},
    "custom/cpupower": {"label": "CPU Governor (cpupower)", "icon": "󰓅", "preview": "󰓅"},
    "custom/power": {"label": "Power Menu", "icon": "⏻", "preview": "⏻"},
}

SOUND_EVENTS: list[tuple[str, str, str]] = [
    ("startup", "Startup / Login", "startup.wav"),
    ("notification", "Notification", "notification.wav"),
    ("screenshot", "Screenshot Captured", "shutter.wav"),
    ("record_start", "Recording Started", "record_start.wav"),
    ("record_stop", "Recording Stopped", "record_stop.wav"),
    ("update", "Dotfiles Update Available", "update.wav"),
    ("charger_plug", "Charger Plugged In", "plug_in.wav"),
    ("charger_unplug", "Charger Unplugged", "plug_out.wav"),
    ("usb", "USB / Device Connected", "device.wav"),
    ("volume", "Volume Feedback", "tick.wav"),
    ("error", "Error / Warning", "error.wav"),
]

NOTIFICATION_POSITIONS: list[tuple[str, str]] = [
    ("top-left", "Top Left"),
    ("top-center", "Above Middle (Top Center)"),
    ("top-right", "Top Right"),
    ("center", "Middle (Center)"),
    ("bottom-left", "Bottom Left"),
    ("bottom-center", "Below Middle (Bottom Center)"),
    ("bottom-right", "Bottom Right"),
]

LAUNCHER_POSITIONS: list[tuple[str, str]] = [
    ("center", "Middle (Center)"),
    ("top-center", "Top Middle"),
    ("bottom-center", "Bottom Middle"),
    ("left-center", "Left Middle"),
    ("right-center", "Right Middle"),
]

KEYBOARD_LAYOUT_PRESETS: list[dict[str, str]] = [
    {"id": "us", "label": "English (US)", "xkb": "us", "variant": "", "im": "keyboard-us", "code": "US", "pkg": ""},
    {"id": "gb", "label": "English (UK)", "xkb": "gb", "variant": "", "im": "keyboard-gb", "code": "UK", "pkg": ""},
    {"id": "au", "label": "English (AU)", "xkb": "au", "variant": "", "im": "keyboard-au", "code": "AU", "pkg": ""},
    {"id": "bamboo", "label": "Vietnamese (Telex - Bamboo)", "xkb": "us", "variant": "", "im": "bamboo", "code": "VI", "pkg": "fcitx5-bamboo"},
    {"id": "vn", "label": "Vietnamese (XKB)", "xkb": "vn", "variant": "", "im": "keyboard-vn", "code": "VN", "pkg": ""},
    {"id": "jp", "label": "Japanese (Mozc)", "xkb": "jp", "variant": "", "im": "mozc", "code": "JP", "pkg": "fcitx5-mozc"},
    {"id": "kr", "label": "Korean (Hangul)", "xkb": "kr", "variant": "", "im": "hangul", "code": "KR", "pkg": "fcitx5-hangul"},
    {"id": "zh_pinyin", "label": "Chinese Simplified (Pinyin)", "xkb": "cn", "variant": "", "im": "pinyin", "code": "ZH", "pkg": "fcitx5-chinese-addons"},
    {"id": "fr", "label": "French (AZERTY)", "xkb": "fr", "variant": "", "im": "keyboard-fr", "code": "FR", "pkg": ""},
    {"id": "de", "label": "German (QWERTZ)", "xkb": "de", "variant": "", "im": "keyboard-de", "code": "DE", "pkg": ""},
    {"id": "es", "label": "Spanish", "xkb": "es", "variant": "", "im": "keyboard-es", "code": "ES", "pkg": ""},
    {"id": "pt", "label": "Portuguese (BR)", "xkb": "br", "variant": "", "im": "keyboard-br", "code": "PT", "pkg": ""},
    {"id": "ru", "label": "Russian", "xkb": "ru", "variant": "", "im": "keyboard-ru", "code": "RU", "pkg": ""},
    {"id": "it", "label": "Italian", "xkb": "it", "variant": "", "im": "keyboard-it", "code": "IT", "pkg": ""},
    {"id": "pl", "label": "Polish", "xkb": "pl", "variant": "", "im": "keyboard-pl", "code": "PL", "pkg": ""},
    {"id": "tr", "label": "Turkish (Q)", "xkb": "tr", "variant": "", "im": "keyboard-tr", "code": "TR", "pkg": ""},
    {"id": "th", "label": "Thai", "xkb": "th", "variant": "", "im": "keyboard-th", "code": "TH", "pkg": ""},
    {"id": "ar", "label": "Arabic", "xkb": "ara", "variant": "", "im": "keyboard-ara", "code": "AR", "pkg": ""},
]

ACCENT_COLOR_PRESETS: list[tuple[str, str]] = [
    ("Sky Blue", "#89b4fa"),
    ("Lavender", "#b4befe"),
    ("Mauve", "#cba6f7"),
    ("Mint", "#a6e3a1"),
    ("Teal", "#94e2d5"),
    ("Peach", "#fab387"),
    ("Rose", "#f38ba8"),
    ("Monochrome", "#cdd6f4"),
]

# Editable keybinds exposed in Home settings -> generates ~/.config/hypr/lua/user-keybinds.lua
KEYBIND_DEFINITIONS: list[dict[str, str]] = [
    {"id": "wallpaper_selector", "label": "Wallpaper Selector", "default": "SUPER, W", "dispatcher": "exec", "arg": "pee-wallpaper-selector"},
    {"id": "launcher", "label": "Launcher (Apps / History / Clipboard)", "default": "SUPER, D", "dispatcher": "exec", "arg": "pee-launcher"},
    {"id": "settings", "label": "Settings Menu", "default": "SUPER, H", "dispatcher": "exec", "arg": "pee-settings"},
    {"id": "kill_window", "label": "Kill / Close Active Window", "default": "ALT, F4", "dispatcher": "killactive", "arg": ""},
    {"id": "record_toggle", "label": "Start / Stop Screen Recording", "default": "CTRL ALT, R", "dispatcher": "exec", "arg": "pee-record toggle"},
    {"id": "screenshot", "label": "Capture Screenshot", "default": "SUPER, Print", "dispatcher": "exec", "arg": "pee-screenshot"},
    {"id": "terminal", "label": "Terminal (Kitty)", "default": "SUPER, Return", "dispatcher": "exec", "arg": "pee-terminal"},
    {"id": "file_manager", "label": "File Manager (Nautilus)", "default": "SUPER, E", "dispatcher": "exec", "arg": "nautilus"},
    {"id": "fullscreen", "label": "Toggle Fullscreen", "default": "SUPER, F", "dispatcher": "fullscreen", "arg": "0"},
    {"id": "maximize", "label": "Toggle Maximize (Zero-Gap)", "default": "SUPER, M", "dispatcher": "fullscreen", "arg": "1"},
    {"id": "toggle_floating", "label": "Toggle Floating Window", "default": "SUPER, V", "dispatcher": "togglefloating", "arg": ""},
    {"id": "lock_screen", "label": "Lock Screen", "default": "SUPER, L", "dispatcher": "exec", "arg": "hyprlock"},
    {"id": "power_menu", "label": "Power Menu (Lock/Suspend/Reboot)", "default": "SUPER, X", "dispatcher": "exec", "arg": "pee-power-menu"},
    {"id": "scratchpad_toggle", "label": "Toggle Scratchpad Workspace", "default": "SUPER, S", "dispatcher": "togglespecialworkspace", "arg": "magic"},
    {"id": "scratchpad_move", "label": "Send Window to Scratchpad", "default": "SUPER SHIFT, S", "dispatcher": "movetoworkspace", "arg": "special:magic"},
    {"id": "focus_left", "label": "Focus Window Left", "default": "SUPER, left", "dispatcher": "movefocus", "arg": "l"},
    {"id": "focus_right", "label": "Focus Window Right", "default": "SUPER, right", "dispatcher": "movefocus", "arg": "r"},
    {"id": "focus_up", "label": "Focus Window Up", "default": "SUPER, up", "dispatcher": "movefocus", "arg": "u"},
    {"id": "focus_down", "label": "Focus Window Down", "default": "SUPER, down", "dispatcher": "movefocus", "arg": "d"},
    {"id": "focus_left_vim", "label": "Focus Left (HJKL)", "default": "SUPER ALT, H", "dispatcher": "movefocus", "arg": "l"},
    {"id": "focus_down_vim", "label": "Focus Down (HJKL)", "default": "SUPER ALT, J", "dispatcher": "movefocus", "arg": "d"},
    {"id": "focus_up_vim", "label": "Focus Up (HJKL)", "default": "SUPER ALT, K", "dispatcher": "movefocus", "arg": "u"},
    {"id": "focus_right_vim", "label": "Focus Right (HJKL)", "default": "SUPER ALT, L", "dispatcher": "movefocus", "arg": "r"},
]


def get_default_keybinds() -> dict[str, str]:
    return {item["id"]: item["default"] for item in KEYBIND_DEFINITIONS}


def _default_sound_path(filename: str) -> str:
    return str(REPO_DIR / "assets" / "sounds" / filename)


def get_default_settings() -> dict[str, Any]:
    """Return a fresh deep copy of default settings."""
    return {
        "schema_version": 3,
        "home": {
            "avatar_path": "",
            "timezone": "Asia/Ho_Chi_Minh",
            "locale": "en_US.UTF-8",
            "keyboard_layouts": ["us"],
            "default_keyboard": "us",
            "touchpad_enabled": True,
            "touchpad_disable_while_typing": True,
            "touchpad_natural_scroll": True,
            "touchpad_tap_to_click": True,
            "touchpad_devices": [],
            "weather_enabled": True,
            "weather_unit": "C",
            "power_profile": "performance",
            "auto_power_saver_on_battery": True,
            "auto_theme_matugen": True,
            "accent_color": "#89b4fa",
            "low_ram_mode": False,
            "blur_enabled": True,
            "blur_size": 8,
            "blur_passes": 3,
            "blur_vibrancy": 0.24,
            "kitty_opacity": 0.80,
            "window_active_opacity": 1.00,
            "window_inactive_opacity": 1.00,
            "corner_rounding": 6,
            "border_size": 1,
            "smart_gaps": False,
            "ui_font_size": 9,
            "fastfetch_logo_mode": "default",  # default | image | ascii
            "fastfetch_logo_path": "",
            "keybinds": get_default_keybinds(),
        },
        "wallpaper": {
            "pictures_dir": str(DEFAULT_WALLPAPERS_DIR),
            "steam_workshop_dir": str(DEFAULT_STEAM_WORKSHOP_DIR),
            "desktop": {
                "type": "picture",  # picture | gif | wallpaper_engine
                "source": "",
                "title": "",
                "preview": "",
            },
            "lockscreen": "",
            "greeter": "",
            "greeter_glass_opacity": 0.30,
            "live": {
                "pause_on_fullscreen": True,
                "pause_on_focus": True,
                "pause_on_battery_below": True,
                "battery_threshold": 25,
                "pause_on_lock": True,
                "stop_delay_ms": 1,
                "stop_delay_seconds": 0.001,
                "whitelist": ["kitty", "foot", "alacritty", "waybar", "pee-dock"],
                "fps": 30,
                "playback_speed": 1.0,
                "scaling": "fill",  # fill | stretch | fit | default
                "mute_audio": True,
                "volume": 30,
            },
        },
        "screen": {
            "default_scale": "1",  # "0.85" | "1" | "1.25" | "1.5" | "auto"
            "monitors": {},  # name -> {resolution, refresh, scale, position, transform, vrr, disabled}
            "nightlight": {
                "enabled": False,
                "temperature": 4200,
                "schedule_enabled": True,
                "start_time": "20:00",
                "end_time": "06:00",
            },
            "recording": {
                "backend": "auto",  # auto | gpu-screen-recorder | wf-recorder
                "record_mic": False,
                "record_system_audio": True,
                "fps": 60,
                "quality": "high",  # medium | high | very_high
                "output_dir": str(DEFAULT_RECORDINGS_DIR),
            },
            "screenshot": {
                "mode": "region",  # full | active | region
                "copy_to_clipboard": True,
                "save_to_file": True,
                "open_annotator": False,
                "output_dir": str(DEFAULT_SCREENSHOTS_DIR),
            },
        },
        "dock": {
            "enabled": False,
            "floating": True,
            "autohide": False,
            "autohide_delay_ms": 400,
            "position": "bottom",  # bottom | left | right
            "icon_size": 36,
            "transparency": 0.58,
            "hover_animation": True,
            "click_animation": True,
            "items": [
                {"id": "terminal", "type": "app", "name": "Kitty", "icon": "kitty", "exec": "pee-terminal"},
                {"id": "files", "type": "app", "name": "Files", "icon": "org.gnome.Nautilus", "exec": "nautilus"},
                {"id": "browser", "type": "app", "name": "Browser", "icon": "web-browser", "exec": "xdg-open https://"},
                {"id": "wallpaper", "type": "shortcut", "name": "Wallpapers", "icon": "preferences-desktop-wallpaper", "exec": "pee-wallpaper-selector"},
                {"id": "clipboard", "type": "clipboard", "name": "Clipboard", "icon": "edit-paste", "exec": "pee-launcher --tab clipboard"},
                {"id": "settings", "type": "app", "name": "Settings", "icon": "preferences-system", "exec": "pee-settings"},
            ],
        },
        "waybar": {
            "position": "top",  # top | bottom | left | right
            "mode": "float",  # fill | float | autohide-float | autohide-fill
            "transparency": 0.78,
            "max_workspaces": 8,
            "height": 26,
            "width": 34,
            "modules_left": [
                "custom/search",
                "custom/settings",
                "hyprland/workspaces",
            ],
            "modules_center": [
                "custom/weather",
                "clock",
            ],
            "modules_right": [
                "tray",
                "custom/keyboard",
                "wireplumber",
                "bluetooth",
                "network",
                "battery",
                "custom/notification",
            ],
        },
        "tray": {
            "icon_size": 14,
            "spacing": 6,
            "reverse_direction": False,
            "show_network_applet": False,
            "show_bluetooth_applet": False,
            "show_fcitx_tray": True,
            "show_udiskie": False,
        },
        "launcher": {
            "default_tab": "applications",  # applications | history | clipboard
            "position": "top-center",  # center | top-center | bottom-center | left-center | right-center
            "show_applications": True,
            "show_history": True,
            "show_clipboard": True,
            "width": 460,
            "height": 340,
            "transparency": 0.92,
            "max_history_items": 40,
            "history_dirs": [
                str(Path.home() / "Documents"),
                str(Path.home() / "Downloads"),
                str(Path.home() / "Pictures"),
                str(Path.home() / "Desktop"),
            ],
            "max_clipboard_items": 60,
        },
        "notifications": {
            "position": "top-center",
            "timeout_seconds": 5,
            "max_popup_height": 220,
            "dnd_mode": "off",  # off | dnd | sleep | disabled
            "sleep_start": "23:00",
            "sleep_end": "07:00",
            "alerts": {
                "dotfiles_updates": True,
                "battery": True,
                "capture": True,
                "devices": True,
                "windows_apps": True,
                "system": True,
            },
            "muted_apps": [],
            "updates": {
                "auto_check": True,
                "check_interval_minutes": 60,
                "branch": "main",
            },
        },
        "sounds": {
            "enabled": True,
            "volume": 80,
            "events": {
                event_id: {
                    "enabled": True,
                    "file": _default_sound_path(default_wav),
                }
                for event_id, _label, default_wav in SOUND_EVENTS
            },
        },
        "windows_apps": {
            "default_runner": "auto",  # auto | umu | wine
            "default_preset": "general",
            "auto_create_shortcut": True,
            "default_dpi": 96,
            "enable_gamemode": True,
            "dxvk_hud": False,
        },
        "performance": {
            "cpupower_enabled": True,
            "unlock_cpu_clock_limit": True,
            "zram_enabled": True,
            "sysctl_tuning": True,
            "earlyoom_enabled": True,
            "ananicy_enabled": True,
            "gamemode_enabled": True,
            "scx_scheduler": "none",  # none | scx_lavd | scx_bpfland | scx_rusty
        },
    }


def _deep_merge(base: dict[str, Any], override: dict[str, Any]) -> dict[str, Any]:
    """Recursively merge override into a deep copy of base."""
    result = copy.deepcopy(base)
    for k, v in override.items():
        if isinstance(v, dict) and isinstance(result.get(k), dict):
            result[k] = _deep_merge(result[k], v)
        else:
            result[k] = copy.deepcopy(v)
    return result


def load_settings(path: Path | None = None) -> dict[str, Any]:
    """Load settings from disk, seamlessly filling any new defaults."""
    target = path or SETTINGS_FILE
    defaults = get_default_settings()
    if not target.exists():
        return defaults
    try:
        with target.open("r", encoding="utf-8") as fh:
            user_data = json.load(fh)
        if not isinstance(user_data, dict):
            return defaults
        old_ver = int(user_data.get("schema_version", 1) or 1)
        merged = _deep_merge(defaults, user_data)
        # Auto-migrate removed power-profiles-daemon Waybar module to cpupower
        wb = merged.get("waybar")
        if isinstance(wb, dict):
            for zone_key in ("modules_left", "modules_center", "modules_right"):
                mods = wb.get(zone_key)
                if isinstance(mods, list) and "power-profiles-daemon" in mods:
                    migrated: list[str] = []
                    for m in mods:
                        nm = "custom/cpupower" if m == "power-profiles-daemon" else m
                        if nm not in migrated:
                            migrated.append(nm)
                    wb[zone_key] = migrated

        # One-time schema v1 -> v2 migration for untouched legacy defaults
        if old_ver < 2:
            hm = merged.get("home")
            if isinstance(hm, dict):
                if hm.get("kitty_opacity") == 0.82:
                    hm["kitty_opacity"] = 0.80
                if hm.get("window_active_opacity") == 0.96:
                    hm["window_active_opacity"] = 1.00
                if hm.get("window_inactive_opacity") == 0.90:
                    hm["window_inactive_opacity"] = 1.00
            if isinstance(wb, dict) and wb.get("height") == 28:
                wb["height"] = 26
            ln = merged.get("launcher")
            if isinstance(ln, dict) and ln.get("position") == "center":
                ln["position"] = "top-center"
            nf = merged.get("notifications")
            if isinstance(nf, dict) and nf.get("position") == "top-right":
                nf["position"] = "top-center"
            merged["schema_version"] = 2

        # One-time schema v2 -> v3 migration: switch live wallpaper pause delay to 1 ms default
        if old_ver < 3:
            wp_user = user_data.get("wallpaper") if isinstance(user_data.get("wallpaper"), dict) else {}
            live_user = wp_user.get("live") if isinstance(wp_user.get("live"), dict) else {}
            live_merged = merged.get("wallpaper", {}).get("live")
            if isinstance(live_merged, dict) and "stop_delay_ms" not in live_user:
                old_sec = live_user.get("stop_delay_seconds")
                if old_sec is None or old_sec in (0, 1, 2, 0.0, 1.0, 2.0):
                    live_merged["stop_delay_ms"] = 1
                    live_merged["stop_delay_seconds"] = 0.001
                else:
                    try:
                        ms_val = max(1, int(round(float(old_sec) * 1000)))
                    except (TypeError, ValueError):
                        ms_val = 1
                    live_merged["stop_delay_ms"] = ms_val
                    live_merged["stop_delay_seconds"] = ms_val / 1000.0
            merged["schema_version"] = 3

        return merged
    except (OSError, json.JSONDecodeError):
        return defaults


def save_settings(settings: dict[str, Any], path: Path | None = None) -> Path:
    """Atomically write settings JSON to disk."""
    ensure_dirs()
    target = path or SETTINGS_FILE
    target.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=".settings-", suffix=".json", dir=str(target.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(settings, fh, indent=2, ensure_ascii=False)
            fh.write("\n")
        os.replace(tmp_name, target)
    except Exception:
        if os.path.exists(tmp_name):
            os.unlink(tmp_name)
        raise
    return target


def get_unused_waybar_modules(settings: dict[str, Any]) -> list[str]:
    """Return catalog modules not currently placed in left/center/right."""
    wb = settings.get("waybar", {})
    used = set(wb.get("modules_left", [])) | set(wb.get("modules_center", [])) | set(wb.get("modules_right", []))
    return [m for m in WAYBAR_MODULE_CATALOG if m not in used]
