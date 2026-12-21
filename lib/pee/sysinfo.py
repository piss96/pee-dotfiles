"""System specs detection (conditional laptop battery) & anonymous IP weather."""

from __future__ import annotations

import getpass
import json
import os
import platform
import shutil
import socket
import subprocess
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

from .paths import WEATHER_CACHE_FILE

WMO_CODES: dict[int, tuple[str, str]] = {
    0: ("Clear sky", ""),
    1: ("Mainly clear", ""),
    2: ("Partly cloudy", ""),
    3: ("Overcast", ""),
    45: ("Foggy", ""),
    48: ("Depositing rime fog", ""),
    51: ("Light drizzle", ""),
    53: ("Moderate drizzle", ""),
    55: ("Dense drizzle", ""),
    61: ("Light rain", ""),
    63: ("Moderate rain", ""),
    65: ("Heavy rain", ""),
    71: ("Light snow", ""),
    73: ("Moderate snow", ""),
    75: ("Heavy snow", ""),
    80: ("Rain showers", ""),
    81: ("Moderate showers", ""),
    82: ("Heavy showers", ""),
    95: ("Thunderstorm", ""),
    96: ("Thunderstorm with hail", ""),
    99: ("Severe thunderstorm", ""),
}


def _read_first(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8", errors="ignore").strip()
    except OSError:
        return ""


def get_distro() -> str:
    os_release = Path("/etc/os-release")
    if os_release.exists():
        for line in os_release.read_text(encoding="utf-8", errors="ignore").splitlines():
            if line.startswith("PRETTY_NAME="):
                return line.split("=", 1)[1].strip().strip('"')
    return platform.system()


def get_device_model() -> str:
    dmi = Path("/sys/class/dmi/id")
    vendor = _read_first(dmi / "sys_vendor")
    name = _read_first(dmi / "product_name")
    board = _read_first(dmi / "board_name")
    combined = " ".join(p for p in (vendor, name) if p and p.lower() not in ("to be filled by o.e.m.", "default string"))
    if combined:
        return combined
    return board or platform.machine()


def get_cpu_info() -> dict[str, Any]:
    model = platform.processor() or "Unknown CPU"
    flags: set[str] = set()
    cores = os.cpu_count() or 1
    cpuinfo = Path("/proc/cpuinfo")
    if cpuinfo.exists():
        for line in cpuinfo.read_text(encoding="utf-8", errors="ignore").splitlines():
            if line.startswith("model name") and ":" in line:
                model = line.split(":", 1)[1].strip()
            elif line.startswith("flags") and ":" in line:
                flags = set(line.split(":", 1)[1].strip().split())
                break

    # Detect x86-64 microarchitecture level (helpful for CachyOS v3/v4 repos)
    level = "x86-64-v1"
    v2 = {"cx16", "lahf_lm", "popcnt", "sse4_1", "sse4_2", "ssse3"}
    v3 = v2 | {"avx", "avx2", "bmi1", "bmi2", "f16c", "fma", "abm", "movbe", "xsave"}
    v4 = v3 | {"avx512f", "avx512bw", "avx512cd", "avx512dq", "avx512vl"}
    if v4.issubset(flags):
        level = "x86-64-v4"
    elif v3.issubset(flags):
        level = "x86-64-v3"
    elif v2.issubset(flags):
        level = "x86-64-v2"

    return {"model": model, "threads": cores, "arch_level": level}


def get_gpus() -> list[str]:
    gpus: list[str] = []
    if shutil.which("lspci"):
        try:
            out = subprocess.check_output(["lspci", "-mm"], text=True, stderr=subprocess.DEVNULL, timeout=4)
            for line in out.splitlines():
                if any(k in line for k in ("VGA compatible controller", "3D controller", "Display controller")):
                    parts = [p.strip('"') for p in line.split('" "')]
                    if len(parts) >= 4:
                        gpus.append(f"{parts[2]} {parts[3]}".strip())
                    else:
                        gpus.append(line)
        except (OSError, subprocess.SubprocessError):
            pass
    return gpus or ["Unknown GPU"]


def get_memory_info() -> dict[str, Any]:
    mem_total = 0
    mem_avail = 0
    meminfo = Path("/proc/meminfo")
    if meminfo.exists():
        for line in meminfo.read_text(encoding="utf-8", errors="ignore").splitlines():
            if line.startswith("MemTotal:"):
                mem_total = int(line.split()[1]) * 1024
            elif line.startswith("MemAvailable:"):
                mem_avail = int(line.split()[1]) * 1024
    used = max(0, mem_total - mem_avail)
    zram_active = any(Path("/sys/block").glob("zram*")) if Path("/sys/block").exists() else False
    return {
        "total_bytes": mem_total,
        "used_bytes": used,
        "total_gb": round(mem_total / (1024**3), 2),
        "used_gb": round(used / (1024**3), 2),
        "zram_active": zram_active,
    }


def get_storage_info(mount: str = "/") -> dict[str, Any]:
    usage = shutil.disk_usage(mount)
    return {
        "mount": mount,
        "total_gb": round(usage.total / (1024**3), 1),
        "used_gb": round(usage.used / (1024**3), 1),
        "free_gb": round(usage.free / (1024**3), 1),
        "percent": round((usage.used / usage.total) * 100, 1) if usage.total else 0.0,
    }


def get_battery_info() -> dict[str, Any] | None:
    """Return laptop battery specs, or None on desktop PCs without a battery."""
    ps_dir = Path("/sys/class/power_supply")
    if not ps_dir.exists():
        return None
    bats = sorted(p for p in ps_dir.iterdir() if p.name.startswith("BAT"))
    if not bats:
        return None

    bat = bats[0]
    cap_str = _read_first(bat / "capacity")
    status = _read_first(bat / "status") or "Unknown"
    if not cap_str.isdigit():
        return None
    capacity = int(cap_str)

    # Calculate battery health if energy_full/charge_full & design exist
    health: float | None = None
    for full_name, design_name in (("energy_full", "energy_full_design"), ("charge_full", "charge_full_design")):
        f_val = _read_first(bat / full_name)
        d_val = _read_first(bat / design_name)
        if f_val.isdigit() and d_val.isdigit() and int(d_val) > 0:
            health = round(min(100.0, (int(f_val) / int(d_val)) * 100.0), 1)
            break

    cycles_str = _read_first(bat / "cycle_count")
    cycles = int(cycles_str) if cycles_str.isdigit() and int(cycles_str) > 0 else None

    return {
        "device": bat.name,
        "capacity": capacity,
        "status": status,
        "health_percent": health,
        "cycles": cycles,
    }


def get_system_specs() -> dict[str, Any]:
    """Gather full system specs for the About page."""
    cpu = get_cpu_info()
    return {
        "os": f"Linux {platform.release()} ({platform.machine()})",
        "distro": get_distro(),
        "user": f"{getpass.getuser()}@{socket.gethostname()}",
        "model": get_device_model(),
        "cpu": f"{cpu['model']} ({cpu['threads']} threads, {cpu['arch_level']})",
        "cpu_arch_level": cpu["arch_level"],
        "gpu": ", ".join(get_gpus()),
        "storage": get_storage_info("/"),
        "memory": get_memory_info(),
        "battery": get_battery_info(),  # None on desktops!
    }


def list_timezones() -> list[str]:
    if shutil.which("timedatectl"):
        try:
            out = subprocess.check_output(["timedatectl", "list-timezones"], text=True, stderr=subprocess.DEVNULL, timeout=5)
            zones = [z.strip() for z in out.splitlines() if z.strip()]
            if zones:
                return zones
        except (OSError, subprocess.SubprocessError):
            pass
    return [
        "Asia/Ho_Chi_Minh",
        "UTC",
        "America/New_York",
        "America/Los_Angeles",
        "Europe/London",
        "Australia/Sydney",
        "Asia/Tokyo",
        "Asia/Singapore",
    ]


def get_current_timezone() -> str:
    if shutil.which("timedatectl"):
        try:
            out = subprocess.check_output(
                ["timedatectl", "show", "-p", "Timezone", "--value"],
                text=True,
                stderr=subprocess.DEVNULL,
                timeout=3,
            ).strip()
            if out:
                return out
        except (OSError, subprocess.SubprocessError):
            pass
    tz_file = Path("/etc/timezone")
    if tz_file.exists():
        return tz_file.read_text(encoding="utf-8", errors="ignore").strip()
    return "UTC"


def _http_get_json(url: str, timeout: float = 5.0) -> Any:
    req = urllib.request.Request(url, headers={"User-Agent": "pee-dotfiles/1.0"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def fetch_anonymous_weather(unit: str = "C", force_refresh: bool = False) -> dict[str, Any]:
    """Fetch anonymous weather using IP geolocation + Open-Meteo (zero tracking/keys)."""
    if not force_refresh and WEATHER_CACHE_FILE.exists():
        try:
            cached = json.loads(WEATHER_CACHE_FILE.read_text(encoding="utf-8"))
            if (
                time.time() - float(cached.get("timestamp", 0)) < 900
                and cached.get("unit") == unit
            ):
                return cached
        except (OSError, json.JSONDecodeError, ValueError):
            pass

    temp_unit = "fahrenheit" if unit.upper() == "F" else "celsius"
    symbol = "°F" if unit.upper() == "F" else "°C"

    try:
        geo = _http_get_json("https://get.geojs.io/v1/ip/geo.json", timeout=5.0)
        lat = float(geo["latitude"])
        lon = float(geo["longitude"])
        city = str(geo.get("city") or geo.get("region") or geo.get("country") or "Local")
        country = str(geo.get("country_code") or "")
        location_label = f"{city}, {country}".strip(", ")

        wx = _http_get_json(
            f"https://api.open-meteo.com/v1/forecast?latitude={lat:.4f}&longitude={lon:.4f}"
            f"&current=temperature_2m,apparent_temperature,relative_humidity_2m,weather_code,wind_speed_10m"
            f"&temperature_unit={temp_unit}",
            timeout=5.0,
        )
        cur = wx["current"]
        code = int(cur.get("weather_code", 0))
        condition, icon = WMO_CODES.get(code, ("Clear", ""))

        result = {
            "ok": True,
            "timestamp": time.time(),
            "unit": unit.upper(),
            "symbol": symbol,
            "location": location_label,
            "temp": round(float(cur["temperature_2m"])),
            "feels_like": round(float(cur["apparent_temperature"])),
            "humidity": int(cur.get("relative_humidity_2m", 0)),
            "wind_kph": round(float(cur.get("wind_speed_10m", 0)), 1),
            "condition": condition,
            "icon": icon,
        }
        WEATHER_CACHE_FILE.parent.mkdir(parents=True, exist_ok=True)
        WEATHER_CACHE_FILE.write_text(json.dumps(result, indent=2), encoding="utf-8")
        return result
    except (urllib.error.URLError, KeyError, ValueError, TimeoutError, OSError) as exc:
        return {
            "ok": False,
            "timestamp": time.time(),
            "unit": unit.upper(),
            "symbol": symbol,
            "location": "Offline",
            "temp": None,
            "condition": f"Unavailable ({type(exc).__name__})",
            "icon": "",
        }
