"""Laptop touchpad auto-detection and live Hyprland 0.57+ Lua toggle helper."""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
from pathlib import Path
from typing import Any

# Known laptop touchpad device name tokens (lowercased)
_TOUCHPAD_TOKENS = (
    "touchpad",
    "trackpad",
    "synaptics",
    "synps/2",
    "alps",
    "bcm5974",
    "cirque",
    "elan",
    "gxtp",
    "ftcs",
    "pixa3854",
    "msft0001",
    "asue",
    "dll0",
    "dell0",
    "unfw",
    "cust0001",
)

# Linux input event constants for sysfs touchpad capability detection
_BTN_TOOL_FINGER_BIT = 325  # 0x145 — present on touchpads, absent on mice
_INPUT_PROP_DIRECT_BIT = 1  # present on touchscreens, absent on touchpads


def _bitmask_has_bit(hex_words_str: str, bit: int) -> bool:
    """Test whether a Linux sysfs space-separated hex bitmask string has `bit` set."""
    words = [w for w in hex_words_str.strip().split() if w]
    if not words:
        return False
    # Kernel prints most-significant long first; determine word width from sysfs (64-bit on x86_64/arm64)
    bits_per_word = 64 if os.uname().machine in ("x86_64", "aarch64", "riscv64", "ppc64le") else 32
    idx_from_lsb = bit // bits_per_word
    bit_in_word = bit % bits_per_word
    if idx_from_lsb >= len(words):
        return False
    try:
        word_val = int(words[len(words) - 1 - idx_from_lsb], 16)
    except ValueError:
        return False
    return bool(word_val & (1 << bit_in_word))


def _normalize_hypr_device_name(raw_name: str) -> str:
    """Match Hyprland's libinput device name normalization (lowercase, whitespace -> '-')."""
    return re.sub(r"\s+", "-", raw_name.strip().lower())


def _is_touchpad_name(name: str) -> bool:
    low = name.strip().lower()
    if not low:
        return False
    if "touchpad" in low or "trackpad" in low:
        return True
    if "mouse" in low or "keyboard" in low or "stylus" in low or "eraser" in low:
        return False
    return any(tok in low for tok in _TOUCHPAD_TOKENS)


def detect_sysfs_touchpad_names(sysfs_input_dir: Path = Path("/sys/class/input")) -> list[str]:
    """Detect laptop touchpads via Linux sysfs capabilities (BTN_TOOL_FINGER and not touchscreen)."""
    found: list[str] = []
    if not sysfs_input_dir.is_dir():
        return found
    try:
        entries = sorted(sysfs_input_dir.iterdir(), key=lambda p: p.name)
    except OSError:
        return found

    for ev in entries:
        if not ev.name.startswith("event"):
            continue
        dev_dir = ev / "device"
        name_f = dev_dir / "name"
        key_f = dev_dir / "capabilities" / "key"
        prop_f = dev_dir / "properties"
        try:
            if not name_f.is_file():
                continue
            raw_name = name_f.read_text(encoding="utf-8", errors="ignore").strip()
            if not raw_name:
                continue
            is_tp = _is_touchpad_name(raw_name)
            if not is_tp and key_f.is_file():
                key_mask = key_f.read_text(encoding="utf-8", errors="ignore")
                prop_mask = prop_f.read_text(encoding="utf-8", errors="ignore") if prop_f.is_file() else ""
                if _bitmask_has_bit(key_mask, _BTN_TOOL_FINGER_BIT) and not _bitmask_has_bit(prop_mask, _INPUT_PROP_DIRECT_BIT):
                    is_tp = True
            if is_tp:
                norm = _normalize_hypr_device_name(raw_name)
                if norm and norm not in found:
                    found.append(norm)
        except OSError:
            continue
    return found


def parse_hyprctl_touchpads(devices_payload: dict[str, Any], sysfs_names: list[str] | None = None) -> list[str]:
    """Extract exact Hyprland touchpad device names from `hyprctl devices -j` output."""
    sysfs_set = set(sysfs_names or [])
    mice = devices_payload.get("mice", []) if isinstance(devices_payload, dict) else []
    found: list[str] = []
    for item in mice:
        if not isinstance(item, dict):
            continue
        name = str(item.get("name", "")).strip()
        if not name:
            continue
        norm = _normalize_hypr_device_name(name)
        if _is_touchpad_name(name) or norm in sysfs_set:
            if name not in found:
                found.append(name)
    return found


def detect_touchpad_devices() -> list[str]:
    """Auto-detect all laptop touchpad device names for Hyprland."""
    sysfs_names = detect_sysfs_touchpad_names()
    if os.environ.get("HYPRLAND_INSTANCE_SIGNATURE") and shutil.which("hyprctl"):
        try:
            proc = subprocess.run(
                ["hyprctl", "devices", "-j"],
                capture_output=True,
                text=True,
                timeout=3,
            )
            if proc.returncode == 0 and proc.stdout.strip():
                payload = json.loads(proc.stdout)
                hypr_tps = parse_hyprctl_touchpads(payload, sysfs_names=sysfs_names)
                if hypr_tps:
                    return hypr_tps
        except Exception:
            pass
    return sysfs_names


def _lua_quote(value: str) -> str:
    return json.dumps(value)


def apply_touchpad_live(settings: dict[str, Any]) -> list[str]:
    """Apply touchpad enabled state and options live in Hyprland without a full reload."""
    home = settings.setdefault("home", {})
    enabled = bool(home.get("touchpad_enabled", True))
    dwt = bool(home.get("touchpad_disable_while_typing", True))
    nat_scroll = bool(home.get("touchpad_natural_scroll", True))
    tap = bool(home.get("touchpad_tap_to_click", True))

    detected = detect_touchpad_devices()
    cached = [str(d).strip() for d in home.get("touchpad_devices", []) if str(d).strip()]
    devices: list[str] = []
    for d in detected + cached:
        if d not in devices:
            devices.append(d)
    if detected:
        home["touchpad_devices"] = detected

    if not os.environ.get("HYPRLAND_INSTANCE_SIGNATURE") or not shutil.which("hyprctl"):
        return devices

    # 1. Update global input.touchpad flags live via Hyprland 0.57+ Lua eval (with keyword fallback)
    lua_cfg = (
        "hl.config({ input = { touchpad = { "
        f"disable_while_typing = {'true' if dwt else 'false'}, "
        f"natural_scroll = {'true' if nat_scroll else 'false'}, "
        f"tap_to_click = {'true' if tap else 'false'} "
        "} } })"
    )
    try:
        r = subprocess.run(["hyprctl", "eval", lua_cfg], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=3)
        if r.returncode != 0:
            for k, v in (
                ("input:touchpad:disable_while_typing", "true" if dwt else "false"),
                ("input:touchpad:natural_scroll", "true" if nat_scroll else "false"),
                ("input:touchpad:tap-to-click", "true" if tap else "false"),
            ):
                subprocess.run(["hyprctl", "keyword", k, v], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=2)
    except (OSError, subprocess.SubprocessError):
        pass

    # 2. Apply per-device enabled state for every detected touchpad
    en_lua = "true" if enabled else "false"
    for dev in devices:
        lua_dev = f"hl.device({{ name = {_lua_quote(dev)}, enabled = {en_lua} }})"
        try:
            r = subprocess.run(["hyprctl", "eval", lua_dev], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=3)
            if r.returncode != 0:
                subprocess.run(
                    ["hyprctl", "keyword", f"device[{dev}]:enabled", en_lua],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    timeout=2,
                )
        except (OSError, subprocess.SubprocessError):
            pass

    return devices
