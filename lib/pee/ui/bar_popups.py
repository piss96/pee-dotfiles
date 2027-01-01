"""Frosted Matugen-synced GTK4 layer-shell popup GUIs for all Waybar modules.

Supported panels (`pee-bar-popup <panel>`):
  - media         : Spinning vinyl album art, radial visualizer, wavy seekbar, synced Lyrics & Equalizer
  - wifi          : Wi-Fi toggle, active IP/signal chips, scan, 1-click connect & inline password input
  - bluetooth     : Bluetooth power toggle, 6s scan, paired/discovered connect & battery % chips
  - sound         : PipeWire/WirePlumber output/mic sliders + tabbed Output/Input Devices & App Volumes
  - battery       : Radial Cairo battery ring, cpupower profile switcher & Lock/Sleep/Restart/Shutdown
  - sysmon        : Shared live CPU / GPU / RAM radial ring gauges, telemetry chips & Top Processes
  - notifications : Right-side frosted drawer with Off / DND / Sleep / Disable strip & alert filters
"""

from __future__ import annotations

import hashlib
import io
import json
import math
import os
import re
import shutil
import signal
import subprocess
import threading
import time
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any, Callable

from ..paths import BAR_POPUP_PID_FILE, PEE_CACHE_DIR, ensure_dirs
from ..perf_manager import get_cpu_governor_info
from ..settings import load_settings, save_settings

VALID_PANELS = ("media", "wifi", "bluetooth", "sound", "battery", "sysmon", "notifications")

_EQ_PRESETS: dict[str, list[int]] = {
    "Flat": [50, 50, 50, 50, 50, 50, 50],
    "Bass": [82, 74, 62, 50, 48, 52, 56],
    "Vocal": [40, 46, 62, 76, 74, 62, 48],
    "Electronic": [78, 68, 48, 54, 66, 74, 78],
    "Acoustic": [58, 54, 52, 58, 64, 62, 54],
    "Night": [36, 44, 54, 58, 52, 42, 34],
}
_EQ_BANDS = ("60Hz", "170", "310", "600", "1k", "3k", "12k")


# ── Pure Helpers & Lightweight System Readers ────────────────────────────────


def _cmd_out(cmd: list[str], timeout: float = 3.0) -> str:
    try:
        return subprocess.check_output(cmd, text=True, stderr=subprocess.DEVNULL, timeout=timeout)
    except Exception:
        return ""


def _fmt_mmss(seconds: float) -> str:
    sec = max(0, int(round(seconds)))
    return f"{sec // 60:02d}:{sec % 60:02d}"


def parse_lrc_lyrics(text: str) -> list[tuple[float | None, str]]:
    """Parse LRC timestamped lyrics or plain-text lyrics into [(time_sec_or_None, line)]."""
    lines: list[tuple[float | None, str]] = []
    ts_re = re.compile(r"\[(\d{1,2}):(\d{2})(?:\.(\d{1,3}))?\]")
    for raw in text.splitlines():
        raw_s = raw.strip()
        if not raw_s:
            continue
        matches = list(ts_re.finditer(raw_s))
        if matches:
            lyric = ts_re.sub("", raw_s).strip()
            if not lyric:
                lyric = "♪"
            for m in matches:
                mm = int(m.group(1))
                ss = int(m.group(2))
                frac = m.group(3) or "0"
                ms = int(frac.ljust(3, "0")[:3]) / 1000.0
                lines.append((mm * 60.0 + ss + ms, lyric))
        elif not re.match(r"^\[[a-zA-Z]+:.*\]$", raw_s):
            lines.append((None, raw_s))
    if any(t is not None for t, _ in lines):
        lines.sort(key=lambda item: item[0] if item[0] is not None else 1e9)
    return lines


def fetch_synced_lyrics(title: str, artist: str, duration: float = 0.0) -> list[tuple[float | None, str]]:
    """Fetch synced LRC lyrics via free LRCLIB API with disk caching."""
    clean_t = title.strip()
    clean_a = artist.strip()
    if not clean_t or clean_t.lower() in ("nothing playing", "no media"):
        return []

    cache_dir = PEE_CACHE_DIR / "lyrics"
    cache_dir.mkdir(parents=True, exist_ok=True)
    key = hashlib.sha256(f"{clean_t.lower()}::{clean_a.lower()}".encode("utf-8")).hexdigest()[:16]
    cache_file = cache_dir / f"{key}.json"
    if cache_file.is_file():
        try:
            cached = json.loads(cache_file.read_text(encoding="utf-8"))
            txt = cached.get("syncedLyrics") or cached.get("plainLyrics") or ""
            if txt:
                return parse_lrc_lyrics(str(txt))
        except Exception:
            pass

    try:
        params: dict[str, str] = {"track_name": clean_t}
        if clean_a:
            params["artist_name"] = clean_a
        if duration > 5:
            params["duration"] = str(int(round(duration)))
        url = "https://lrclib.net/api/get?" + urllib.parse.urlencode(params)
        req = urllib.request.Request(url, headers={"User-Agent": "pee-dotfiles/1.0"})
        with urllib.request.urlopen(req, timeout=4) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        if isinstance(data, dict):
            cache_file.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
            txt = data.get("syncedLyrics") or data.get("plainLyrics") or ""
            if txt:
                return parse_lrc_lyrics(str(txt))
    except Exception:
        pass
    return []


def read_media_state(player: str | None = None) -> dict[str, Any]:
    """Read active MPRIS player metadata, playback status, position, and output sink label."""
    state: dict[str, Any] = {
        "available": False,
        "players": [],
        "player": "",
        "player_label": "No Player",
        "status": "Stopped",
        "title": "Nothing Playing",
        "artist": "Start music or video to control playback",
        "album": "",
        "art_url": "",
        "position": 0.0,
        "length": 0.0,
        "volume": 1.0,
        "output_label": "Speaker",
    }

    # Resolve friendly active audio output name (e.g. Speaker / Headphones / Bluetooth)
    if shutil.which("pactl"):
        def_sink = _cmd_out(["pactl", "get-default-sink"], timeout=1.5).strip()
        try:
            sinks = json.loads(_cmd_out(["pactl", "-f", "json", "list", "sinks"], timeout=1.5) or "[]")
            for s in sinks:
                if s.get("name") == def_sink:
                    desc = str(s.get("description") or "Speaker")
                    low = desc.lower()
                    if "headphone" in low or "headset" in low or "buds" in low or "airpods" in low:
                        state["output_label"] = "Headphones"
                    elif "hdmi" in low or "displayport" in low:
                        state["output_label"] = "HDMI"
                    elif "speaker" in low or "built-in" in low or "analog" in low:
                        state["output_label"] = "Speaker"
                    else:
                        state["output_label"] = desc.split()[0][:14]
                    break
        except Exception:
            pass

    if not shutil.which("playerctl"):
        return state

    players = [p.strip() for p in _cmd_out(["playerctl", "-l"], timeout=1.5).splitlines() if p.strip()]
    state["players"] = players
    if not players:
        return state

    chosen = player if (player and player in players) else players[0]
    state["available"] = True
    state["player"] = chosen
    nice_name = chosen.split(".")[0].replace("-", " ").replace("_", " ").strip()
    if nice_name.lower() == "firefox":
        nice_name = "Mozilla firefox"
    elif nice_name.lower() == "chromium":
        nice_name = "Chromium"
    else:
        nice_name = nice_name.title() if nice_name else "Media"
    state["player_label"] = nice_name

    fmt = "{{status}}\t{{title}}\t{{artist}}\t{{album}}\t{{mpris:artUrl}}\t{{mpris:length}}\t{{position}}\t{{volume}}"
    raw = _cmd_out(["playerctl", "-p", chosen, "metadata", "--format", fmt], timeout=1.5).strip()
    if raw:
        parts = raw.split("\t")
        while len(parts) < 8:
            parts.append("")
        state["status"] = parts[0] or "Stopped"
        state["title"] = parts[1] or "Unknown Track"
        state["artist"] = parts[2] or "Unknown Artist"
        state["album"] = parts[3]
        state["art_url"] = parts[4]
        try:
            state["length"] = max(0.0, int(parts[5]) / 1_000_000.0) if parts[5].isdigit() else 0.0
        except Exception:
            state["length"] = 0.0
        try:
            state["position"] = max(0.0, int(parts[6]) / 1_000_000.0) if parts[6].isdigit() else float(parts[6] or 0.0)
        except Exception:
            state["position"] = 0.0
        try:
            state["volume"] = max(0.0, min(1.0, float(parts[7]))) if parts[7] else 1.0
        except Exception:
            state["volume"] = 1.0
    return state


def resolve_art_file(art_url: str) -> Path | None:
    """Resolve file:// or cache https:// album artwork locally."""
    if not art_url:
        return None
    if art_url.startswith("file://"):
        p = Path(urllib.parse.unquote(art_url[7:]))
        return p if p.is_file() else None
    if art_url.startswith(("http://", "https://")):
        art_dir = PEE_CACHE_DIR / "album-art"
        art_dir.mkdir(parents=True, exist_ok=True)
        dst = art_dir / f"{hashlib.sha256(art_url.encode('utf-8')).hexdigest()[:16]}.img"
        if dst.is_file() and dst.stat().st_size > 128:
            return dst
        try:
            req = urllib.request.Request(art_url, headers={"User-Agent": "pee-dotfiles/1.0"})
            with urllib.request.urlopen(req, timeout=4) as resp:
                dst.write_bytes(resp.read())
            return dst if dst.stat().st_size > 128 else None
        except Exception:
            return None
    p = Path(art_url)
    return p if p.is_file() else None


def read_battery_info() -> dict[str, Any]:
    """Read live laptop battery metrics from /sys/class/power_supply."""
    ps_dir = Path("/sys/class/power_supply")
    if ps_dir.is_dir():
        for bat in sorted(ps_dir.glob("BAT*")):
            cap_f = bat / "capacity"
            if not cap_f.is_file():
                continue
            try:
                pct = int(cap_f.read_text(encoding="utf-8").strip())
            except Exception:
                pct = 0
            status = (bat / "status").read_text(encoding="utf-8").strip() if (bat / "status").is_file() else "Unknown"
            watts: float | None = None
            time_str = ""
            try:
                if (bat / "power_now").is_file():
                    pw = int((bat / "power_now").read_text(encoding="utf-8").strip())
                    if pw > 0:
                        watts = pw / 1_000_000.0
                        if (bat / "energy_now").is_file() and (bat / "energy_full").is_file():
                            en = int((bat / "energy_now").read_text(encoding="utf-8").strip())
                            ef = int((bat / "energy_full").read_text(encoding="utf-8").strip())
                            hrs = (en / pw) if status == "Discharging" else (max(0, ef - en) / pw if status == "Charging" else 0.0)
                            if hrs > 0.02:
                                h = int(hrs)
                                m = int(round((hrs - h) * 60))
                                time_str = f"{h}h {m:02d}m {'left' if status == 'Discharging' else 'to full'}"
                elif (bat / "current_now").is_file() and (bat / "voltage_now").is_file():
                    cur = int((bat / "current_now").read_text(encoding="utf-8").strip())
                    vol = int((bat / "voltage_now").read_text(encoding="utf-8").strip())
                    if cur > 0 and vol > 0:
                        watts = (cur * vol) / 1_000_000_000_000.0
            except Exception:
                pass
            return {
                "present": True,
                "name": bat.name,
                "percent": max(0, min(100, pct)),
                "status": status,
                "watts": watts,
                "time_str": time_str,
            }
    return {"present": False, "name": "AC", "percent": 100, "status": "AC Power", "watts": None, "time_str": ""}


def read_cpu_stat_sample() -> tuple[int, int]:
    """Return (idle_jiffies, total_jiffies) from /proc/stat."""
    try:
        line = Path("/proc/stat").read_text(encoding="utf-8").splitlines()[0]
        parts = [int(x) for x in line.split()[1:9]]
        idle = parts[3] + (parts[4] if len(parts) > 4 else 0)
        return idle, sum(parts)
    except Exception:
        return 0, 1


def read_cpu_freq_and_temp() -> tuple[int, float | None]:
    """Return (avg_mhz, temp_c)."""
    mhz = 0
    try:
        freqs = []
        for p in Path("/sys/devices/system/cpu").glob("cpu[0-9]*/cpufreq/scaling_cur_freq"):
            try:
                freqs.append(int(p.read_text(encoding="utf-8").strip()) // 1000)
            except Exception:
                pass
        if freqs:
            mhz = int(round(sum(freqs) / len(freqs)))
    except Exception:
        pass

    temp_c: float | None = None
    try:
        for hw in sorted(Path("/sys/class/hwmon").glob("hwmon*")):
            name = (hw / "name").read_text(encoding="utf-8").strip().lower() if (hw / "name").is_file() else ""
            if any(k in name for k in ("coretemp", "k10temp", "zenpower", "cpu", "acpitz")):
                tfile = hw / "temp1_input"
                if tfile.is_file():
                    val = int(tfile.read_text(encoding="utf-8").strip()) / 1000.0
                    if 5.0 < val < 125.0:
                        temp_c = val
                        break
        if temp_c is None:
            for tz in sorted(Path("/sys/class/thermal").glob("thermal_zone*/temp")):
                try:
                    val = int(tz.read_text(encoding="utf-8").strip()) / 1000.0
                    if 15.0 < val < 125.0:
                        temp_c = val
                        break
                except Exception:
                    pass
    except Exception:
        pass
    return mhz, temp_c


def read_memory_info() -> dict[str, float]:
    """Return RAM and Swap/ZRAM usage in GiB."""
    info: dict[str, int] = {}
    try:
        for line in Path("/proc/meminfo").read_text(encoding="utf-8").splitlines():
            if ":" not in line:
                continue
            k, v = line.split(":", 1)
            toks = v.strip().split()
            if toks and toks[0].isdigit():
                info[k] = int(toks[0])
    except Exception:
        pass
    mem_total = info.get("MemTotal", 1) / (1024 * 1024)
    mem_avail = info.get("MemAvailable", info.get("MemFree", 0)) / (1024 * 1024)
    mem_used = max(0.0, mem_total - mem_avail)
    swap_total = info.get("SwapTotal", 0) / (1024 * 1024)
    swap_free = info.get("SwapFree", 0) / (1024 * 1024)
    swap_used = max(0.0, swap_total - swap_free)
    return {
        "ram_used": mem_used,
        "ram_total": max(0.1, mem_total),
        "ram_pct": min(100.0, (mem_used / max(0.1, mem_total)) * 100.0),
        "swap_used": swap_used,
        "swap_total": swap_total,
        "swap_pct": min(100.0, (swap_used / swap_total) * 100.0) if swap_total > 0.01 else 0.0,
    }


def read_gpu_info() -> dict[str, Any]:
    """Read live GPU utilization, name, VRAM, and temperature (NVIDIA / AMD / Intel)."""
    if shutil.which("nvidia-smi"):
        out = _cmd_out(
            [
                "nvidia-smi",
                "--query-gpu=utilization.gpu,temperature.gpu,memory.used,memory.total,name",
                "--format=csv,noheader,nounits",
            ],
            timeout=2.0,
        ).strip()
        if out:
            parts = [p.strip() for p in out.splitlines()[0].split(",")]
            if len(parts) >= 5:
                return {
                    "available": True,
                    "percent": int(float(parts[0])),
                    "temp": float(parts[1]) if parts[1].replace(".", "").isdigit() else None,
                    "detail": f"{parts[2]} / {parts[3]} MiB",
                    "name": parts[4],
                }

    drm = Path("/sys/class/drm")
    if drm.is_dir():
        for busy in sorted(drm.glob("card*/device/gpu_busy_percent")):
            try:
                pct = int(busy.read_text(encoding="utf-8").strip())
                dev = busy.parent
                vram_u = dev / "mem_info_vram_used"
                vram_t = dev / "mem_info_vram_total"
                detail = f"{dev.parent.name}"
                if vram_u.is_file() and vram_t.is_file():
                    u_mb = int(vram_u.read_text().strip()) // (1024 * 1024)
                    t_mb = max(1, int(vram_t.read_text().strip()) // (1024 * 1024))
                    detail = f"{u_mb}/{t_mb} MiB"
                return {"available": True, "percent": max(0, min(100, pct)), "temp": None, "detail": detail, "name": "AMD GPU"}
            except Exception:
                continue

        for card in sorted(drm.glob("card*")):
            cur_f = card / "gt_cur_freq_mhz"
            max_f = card / "gt_max_freq_mhz"
            min_f = card / "gt_min_freq_mhz"
            if cur_f.is_file() and max_f.is_file():
                try:
                    c = int(cur_f.read_text().strip())
                    mx = int(max_f.read_text().strip())
                    mn = int(min_f.read_text().strip()) if min_f.is_file() else 0
                    pct = max(0, min(100, int(round(((c - mn) / max(1, mx - mn)) * 100))))
                    return {
                        "available": True,
                        "percent": pct,
                        "temp": None,
                        "detail": f"{c}/{mx} MHz",
                        "name": f"Intel ({card.name})",
                    }
                except Exception:
                    continue

    return {"available": False, "percent": 0, "temp": None, "detail": "No sensor", "name": "GPU"}


def read_top_processes(limit: int = 5) -> list[dict[str, str]]:
    out = _cmd_out(["ps", "-eo", "pid,comm,pcpu,pmem", "--sort=-pcpu", "--no-headers"], timeout=2.0)
    rows: list[dict[str, str]] = []
    for line in out.splitlines():
        parts = line.split()
        if len(parts) < 4:
            continue
        pid, comm, cpu, mem = parts[0], parts[1], parts[2], parts[3]
        if comm in ("ps", "pee-bar-popup"):
            continue
        rows.append({"pid": pid, "name": comm, "cpu": cpu, "mem": mem})
        if len(rows) >= limit:
            break
    return rows


def scan_wifi_networks(rescan: bool = False) -> dict[str, Any]:
    """Read Wi-Fi radio state, active connection, and nearby networks via nmcli."""
    if not shutil.which("nmcli"):
        return {"available": False, "enabled": False, "active": None, "networks": [], "ip": ""}

    enabled = _cmd_out(["nmcli", "radio", "wifi"]).strip().lower() == "enabled"
    if rescan and enabled:
        subprocess.run(["nmcli", "dev", "wifi", "rescan"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=5)

    saved_names = set(
        line.strip()
        for line in _cmd_out(["nmcli", "-t", "-f", "NAME", "connection", "show"]).splitlines()
        if line.strip()
    )

    ip_addr = ""
    for line in _cmd_out(["nmcli", "-t", "-f", "DEVICE,TYPE,STATE,CONNECTION", "dev"]).splitlines():
        parts = line.split(":")
        if len(parts) >= 4 and parts[2] == "connected":
            dev = parts[0]
            ip_out = _cmd_out(["nmcli", "-t", "-f", "IP4.ADDRESS", "dev", "show", dev])
            for il in ip_out.splitlines():
                if ":" in il:
                    ip_addr = il.split(":", 1)[1].split("/")[0].strip()
                    break
            break

    networks: list[dict[str, Any]] = []
    active: dict[str, Any] | None = None
    seen_ssids: set[str] = set()
    if enabled:
        out = _cmd_out(["nmcli", "-t", "-f", "IN-USE,SSID,SIGNAL,SECURITY", "dev", "wifi", "list", "--rescan", "no"], timeout=4.0)
        for line in out.splitlines():
            parts = re.split(r"(?<!\\):", line)
            if len(parts) < 4:
                continue
            in_use = parts[0].strip() == "*"
            ssid = parts[1].replace("\\:", ":").strip()
            if not ssid or ssid in seen_ssids:
                continue
            seen_ssids.add(ssid)
            try:
                sig = int(parts[2].strip() or "0")
            except ValueError:
                sig = 0
            sec = parts[3].replace("\\:", ":").strip()
            item = {
                "ssid": ssid,
                "signal": max(0, min(100, sig)),
                "security": sec,
                "secured": bool(sec and sec != "--"),
                "active": in_use,
                "saved": ssid in saved_names,
            }
            if in_use:
                active = item
            networks.append(item)
        networks.sort(key=lambda x: (not x["active"], -x["signal"]))

    return {"available": True, "enabled": enabled, "active": active, "networks": networks, "ip": ip_addr}


def scan_bluetooth_devices() -> dict[str, Any]:
    """Read Bluetooth controller power state and paired/discovered devices via bluetoothctl."""
    if not shutil.which("bluetoothctl"):
        return {"available": False, "powered": False, "devices": []}

    ctrl = _cmd_out(["bluetoothctl", "show"], timeout=2.5)
    powered = "Powered: yes" in ctrl
    devs_out = _cmd_out(["bluetoothctl", "devices"], timeout=2.5)
    devices: list[dict[str, Any]] = []
    for line in devs_out.splitlines():
        m = re.match(r"^Device\s+([0-9A-Fa-f:]{17})\s+(.+)$", line.strip())
        if not m:
            continue
        mac, name = m.group(1), m.group(2).strip()
        info = _cmd_out(["bluetoothctl", "info", mac], timeout=2.0)
        connected = "Connected: yes" in info
        paired = "Paired: yes" in info
        bat_m = re.search(r"Battery Percentage:.*?\((\d+)\)", info)
        battery = int(bat_m.group(1)) if bat_m else None
        devices.append({"mac": mac, "name": name, "connected": connected, "paired": paired, "battery": battery})
    devices.sort(key=lambda d: (not d["connected"], not d["paired"], d["name"].lower()))
    return {"available": True, "powered": powered, "devices": devices}


def read_audio_state() -> dict[str, Any]:
    """Read master PipeWire/WirePlumber output, mic, sinks/sources, and active app streams."""
    state: dict[str, Any] = {
        "out_vol": 50,
        "out_muted": False,
        "in_vol": 50,
        "in_muted": False,
        "sinks": [],
        "sources": [],
        "streams": [],
        "default_sink": "",
        "default_source": "",
    }

    if shutil.which("wpctl"):
        for target, vkey, mkey in (
            ("@DEFAULT_AUDIO_SINK@", "out_vol", "out_muted"),
            ("@DEFAULT_AUDIO_SOURCE@", "in_vol", "in_muted"),
        ):
            out = _cmd_out(["wpctl", "get-volume", target], timeout=2.0)
            m = re.search(r"Volume:\s*([0-9.]+)", out)
            if m:
                state[vkey] = max(0, min(150, int(round(float(m.group(1)) * 100))))
            state[mkey] = "[MUTED]" in out

    if shutil.which("pactl"):
        state["default_sink"] = _cmd_out(["pactl", "get-default-sink"], timeout=2.0).strip()
        state["default_source"] = _cmd_out(["pactl", "get-default-source"], timeout=2.0).strip()
        try:
            sinks_raw = json.loads(_cmd_out(["pactl", "-f", "json", "list", "sinks"], timeout=2.5) or "[]")
            for s in sinks_raw:
                name = str(s.get("name", ""))
                desc = str(s.get("description") or name)
                state["sinks"].append({"name": name, "label": desc, "active": name == state["default_sink"]})
        except Exception:
            pass
        try:
            srcs_raw = json.loads(_cmd_out(["pactl", "-f", "json", "list", "sources"], timeout=2.5) or "[]")
            for s in srcs_raw:
                name = str(s.get("name", ""))
                if ".monitor" in name:
                    continue
                desc = str(s.get("description") or name)
                state["sources"].append({"name": name, "label": desc, "active": name == state["default_source"]})
        except Exception:
            pass
        try:
            inputs_raw = json.loads(_cmd_out(["pactl", "-f", "json", "list", "sink-inputs"], timeout=2.5) or "[]")
            for inp in inputs_raw:
                props = inp.get("properties", {}) if isinstance(inp.get("properties"), dict) else {}
                app_name = str(props.get("application.name") or props.get("media.name") or "Audio Stream")
                idx = str(inp.get("index", ""))
                muted = bool(inp.get("mute", False))
                vol_pct = 100
                vol_map = inp.get("volume", {})
                if isinstance(vol_map, dict) and vol_map:
                    first = next(iter(vol_map.values()))
                    vp = str(first.get("value_percent", "100%")).rstrip("%")
                    if vp.isdigit():
                        vol_pct = int(vp)
                if idx:
                    state["streams"].append({"index": idx, "name": app_name, "volume": min(100, vol_pct), "muted": muted})
        except Exception:
            pass

    return state


def _toggle_existing_popup(requested_panel: str) -> bool:
    """Close any running popup; return True if the SAME panel was already open (toggle-off)."""
    ensure_dirs()
    if not BAR_POPUP_PID_FILE.is_file():
        return False
    try:
        raw = BAR_POPUP_PID_FILE.read_text(encoding="utf-8").strip()
        pid_s, prev_panel = (raw.split(":", 1) + [""])[:2]
        pid = int(pid_s)
        if pid == os.getpid():
            BAR_POPUP_PID_FILE.unlink(missing_ok=True)
            return False
        os.kill(pid, 0)
        os.kill(pid, signal.SIGTERM)
        BAR_POPUP_PID_FILE.unlink(missing_ok=True)
        for _ in range(15):
            try:
                os.kill(pid, 0)
                time.sleep(0.02)
            except ProcessLookupError:
                break
        return prev_panel == requested_panel
    except (ValueError, ProcessLookupError, OSError):
        BAR_POPUP_PID_FILE.unlink(missing_ok=True)
        return False


def _hex_to_rgb_f(hex_color: str) -> tuple[float, float, float]:
    h = str(hex_color or "#89b4fa").strip().lstrip("#")
    if len(h) != 6:
        h = "89b4fa"
    try:
        return int(h[0:2], 16) / 255.0, int(h[2:4], 16) / 255.0, int(h[4:6], 16) / 255.0
    except ValueError:
        return 0.54, 0.71, 0.98


def launch_bar_popup(panel: str) -> int:
    """Launch a frosted Matugen-synced Waybar popup (`media`, `wifi`, `bluetooth`, `sound`, `battery`, `sysmon`, `notifications`)."""
    if panel not in VALID_PANELS:
        panel = "sysmon"

    if _toggle_existing_popup(panel):
        return 0

    from .layer_shell import is_layer_shell_available, load_layer_shell, spawn_detached
    from .theme import apply_css, load_matugen_palette, resolve_theme_accent

    Gtk4LayerShell = load_layer_shell()

    import gi  # type: ignore

    gi.require_version("Gtk", "4.0")
    from gi.repository import Gdk, GdkPixbuf, Gio, GLib, Gtk  # type: ignore

    settings = load_settings()

    def _record_pid() -> None:
        try:
            ensure_dirs()
            BAR_POPUP_PID_FILE.write_text(f"{os.getpid()}:{panel}", encoding="utf-8")
        except OSError:
            pass

    def _clear_pid() -> None:
        try:
            if BAR_POPUP_PID_FILE.is_file() and BAR_POPUP_PID_FILE.read_text(encoding="utf-8").startswith(f"{os.getpid()}:"):
                BAR_POPUP_PID_FILE.unlink(missing_ok=True)
        except OSError:
            pass

    def _make_divider() -> Gtk.Box:
        d = Gtk.Box()
        d.add_css_class("bar-popup-divider")
        d.set_hexpand(True)
        return d

    def _make_chip(text: str, icon_name: str = "") -> Gtk.Box:
        box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=5)
        box.add_css_class("bar-popup-chip")
        if icon_name:
            ic = Gtk.Image.new_from_icon_name(icon_name)
            ic.set_pixel_size(12)
            box.append(ic)
        lbl = Gtk.Label(label=text)
        lbl.set_ellipsize(3)
        box.append(lbl)
        return box

    def _make_ring_gauge(
        size: int,
        color_rgb: tuple[float, float, float],
        state_ref: dict[str, Any],
        label_title: str,
    ) -> Gtk.DrawingArea:
        """Crisp Cairo circular radial ring gauge with glowing accent arc & centered value."""
        da = Gtk.DrawingArea()
        da.set_content_width(size)
        da.set_content_height(size)
        da.set_halign(Gtk.Align.CENTER)
        da.set_valign(Gtk.Align.CENTER)

        def _draw(_area: Gtk.DrawingArea, cr: Any, w: int, h: int) -> None:
            cx, cy = w / 2.0, h / 2.0
            radius = min(w, h) * 0.40
            lw = max(5.0, size * 0.075)
            frac = max(0.0, min(1.0, float(state_ref.get("fraction", 0.0))))
            val_txt = str(state_ref.get("text", "--"))
            r, g, b = color_rgb

            # Subtle dark inner disc
            cr.arc(cx, cy, radius - lw * 0.3, 0, math.tau)
            cr.set_source_rgba(0, 0, 0, 0.34)
            cr.fill()

            # Track ring
            cr.set_line_width(lw)
            cr.set_line_cap(1)  # CAIRO_LINE_CAP_ROUND
            cr.arc(cx, cy, radius, 0, math.tau)
            cr.set_source_rgba(1, 1, 1, 0.11)
            cr.stroke()

            # Soft outer glow + active accent arc
            if frac > 0.005:
                start_a = -math.pi / 2.0
                end_a = start_a + math.tau * frac
                cr.set_line_width(lw + 4.0)
                cr.arc(cx, cy, radius, start_a, end_a)
                cr.set_source_rgba(r, g, b, 0.22)
                cr.stroke()

                cr.set_line_width(lw)
                cr.arc(cx, cy, radius, start_a, end_a)
                cr.set_source_rgba(r, g, b, 0.98)
                cr.stroke()

            # Centered monospace value
            cr.select_font_face("JetBrainsMono Nerd Font", 0, 1)
            cr.set_font_size(size * 0.195)
            ext = cr.text_extents(val_txt)
            cr.set_source_rgba(1.0, 1.0, 1.0, 0.96)
            cr.move_to(cx - ext.width / 2.0 - ext.x_bearing, cy + (ext.height * 0.15))
            cr.show_text(val_txt)

            # Small caption underneath
            cr.select_font_face("JetBrainsMono Nerd Font", 0, 0)
            cr.set_font_size(size * 0.115)
            ext2 = cr.text_extents(label_title)
            cr.set_source_rgba(r, g, b, 0.88)
            cr.move_to(cx - ext2.width / 2.0 - ext2.x_bearing, cy + size * 0.21)
            cr.show_text(label_title)

        da.set_draw_func(_draw)
        return da

    class BarPopupApp(Gtk.Application):
        def __init__(self) -> None:
            super().__init__(application_id=f"dev.piss96.pee.BarPopup.{panel}")
            self.timers: list[int] = []

        def _cleanup(self) -> None:
            for tid in self.timers:
                try:
                    GLib.source_remove(tid)
                except Exception:
                    pass
            self.timers.clear()
            _clear_pid()

        def do_activate(self) -> None:
            existing = self.get_active_window()
            if existing is not None:
                existing.close()
                return

            _record_pid()
            accent = resolve_theme_accent(settings)
            palette = load_matugen_palette()
            acc_rgb = _hex_to_rgb_f(accent)
            sec_rgb = _hex_to_rgb_f(palette.get("secondary", "#a6e3a1"))
            ter_rgb = _hex_to_rgb_f(palette.get("tertiary", "#cba6f7"))
            wb_pos = str(settings.get("waybar", {}).get("position", "top"))

            win = Gtk.ApplicationWindow(application=self, title=f"pee-bar-popup-{panel}")
            win.add_css_class("bar-popup-window")
            win.set_decorated(False)
            apply_css(win.get_display(), accent)

            is_notif_drawer = panel == "notifications"
            card_w = 456 if panel == "media" else (344 if is_notif_drawer else (376 if panel == "sysmon" else 348))

            use_ls = is_layer_shell_available(Gtk4LayerShell)
            if use_ls and Gtk4LayerShell is not None:
                Gtk4LayerShell.init_for_window(win)
                Gtk4LayerShell.set_layer(win, Gtk4LayerShell.Layer.OVERLAY)
                Gtk4LayerShell.set_namespace(win, "pee-bar-popup")
                Gtk4LayerShell.set_keyboard_mode(win, Gtk4LayerShell.KeyboardMode.ON_DEMAND)
                for edge in (
                    Gtk4LayerShell.Edge.TOP,
                    Gtk4LayerShell.Edge.BOTTOM,
                    Gtk4LayerShell.Edge.LEFT,
                    Gtk4LayerShell.Edge.RIGHT,
                ):
                    Gtk4LayerShell.set_anchor(win, edge, True)
                Gtk4LayerShell.set_exclusive_zone(win, -1)
            else:
                win.set_default_size(card_w + 24, 460 if panel in ("media", "notifications") else 400)

            backdrop = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
            backdrop.add_css_class("bar-popup-backdrop")
            backdrop.set_hexpand(True)
            backdrop.set_vexpand(True)

            card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
            card.add_css_class("bar-popup-card")
            card.set_size_request(card_w, -1)

            if is_notif_drawer:
                card.set_halign(Gtk.Align.END)
                card.set_valign(Gtk.Align.FILL)
                card.set_vexpand(True)
                card.set_margin_top(34 if wb_pos == "top" else 10)
                card.set_margin_bottom(34 if wb_pos == "bottom" else 10)
                card.set_margin_end(38 if wb_pos == "right" else 8)
            elif panel == "media":
                card.set_halign(Gtk.Align.CENTER if wb_pos in ("top", "bottom") else (Gtk.Align.START if wb_pos == "left" else Gtk.Align.END))
                card.set_valign(Gtk.Align.END if wb_pos == "bottom" else Gtk.Align.START)
                card.set_margin_top(34 if wb_pos == "top" else 10)
                card.set_margin_bottom(34 if wb_pos == "bottom" else 10)
                card.set_margin_start(40 if wb_pos == "left" else 10)
                card.set_margin_end(40 if wb_pos == "right" else 10)
            else:
                card.set_halign(Gtk.Align.START if wb_pos == "left" else Gtk.Align.END)
                card.set_valign(Gtk.Align.END if wb_pos == "bottom" else Gtk.Align.START)
                card.set_margin_top(34 if wb_pos == "top" else 10)
                card.set_margin_bottom(34 if wb_pos == "bottom" else 10)
                card.set_margin_start(40 if wb_pos == "left" else 10)
                card.set_margin_end(40 if wb_pos == "right" else 8)

            def close_popup(*_a: Any) -> None:
                self._cleanup()
                win.close()

            click_ctrl = Gtk.GestureClick()

            def on_backdrop_click(_g: Gtk.GestureClick, _n: int, x: float, y: float) -> None:
                res = card.compute_bounds(backdrop)
                if res[0]:
                    rect = res[1]
                    if (
                        rect.origin.x <= x <= rect.origin.x + rect.size.width
                        and rect.origin.y <= y <= rect.origin.y + rect.size.height
                    ):
                        return
                close_popup()

            click_ctrl.connect("pressed", on_backdrop_click)
            backdrop.add_controller(click_ctrl)

            key_ctrl = Gtk.EventControllerKey()
            key_ctrl.set_propagation_phase(Gtk.PropagationPhase.CAPTURE)
            key_ctrl.connect("key-pressed", lambda _c, kv, _kc, _st: (close_popup(), True)[1] if kv == Gdk.KEY_Escape else False)
            win.add_controller(key_ctrl)
            win.connect("close-request", lambda *_: (self._cleanup(), False)[1])

            if panel == "media":
                self._build_media(card, win, acc_rgb)
            elif panel == "wifi":
                self._build_wifi(card, close_popup, spawn_detached)
            elif panel == "bluetooth":
                self._build_bluetooth(card, close_popup, spawn_detached)
            elif panel == "sound":
                self._build_sound(card, close_popup, spawn_detached)
            elif panel == "battery":
                self._build_battery(card, acc_rgb, close_popup, spawn_detached)
            elif panel == "sysmon":
                self._build_sysmon(card, acc_rgb, sec_rgb, ter_rgb)
            elif panel == "notifications":
                self._build_notifications(card, close_popup, spawn_detached)

            backdrop.append(card)
            win.set_child(backdrop)
            win.present()

        def _make_header(self, icon_name: str, title: str, subtitle: str = "") -> tuple[Gtk.Box, Gtk.Label]:
            hdr = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=9)
            ico_box = Gtk.CenterBox()
            ico_box.set_size_request(30, 30)
            ico_box.add_css_class("pee-icon-badge-accent")
            ico = Gtk.Image.new_from_icon_name(icon_name)
            ico.set_pixel_size(15)
            ico_box.set_center_widget(ico)
            hdr.append(ico_box)

            tcol = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=1)
            tcol.set_hexpand(True)
            tcol.set_valign(Gtk.Align.CENTER)
            tlbl = Gtk.Label(label=title, xalign=0)
            tlbl.add_css_class("bar-popup-title")
            tcol.append(tlbl)
            slbl = Gtk.Label(label=subtitle, xalign=0)
            slbl.add_css_class("bar-popup-sub")
            slbl.set_visible(bool(subtitle))
            tcol.append(slbl)
            hdr.append(tcol)
            return hdr, slbl

        # ── 0. Vinyl Media Player Popup (Spinning Art + Visualizer + Wavy Seek + Lyrics/EQ)
        def _build_media(self, card: Gtk.Box, win: Gtk.Window, acc_rgb: tuple[float, float, float]) -> None:
            mstate: dict[str, Any] = dict(read_media_state())
            art_surface: list[Any] = [None]
            loaded_art_url = [""]
            loaded_lyric_key = [""]
            lyrics_data: list[tuple[float | None, str]] = []
            spin_angle = [0.0]
            wave_phase = [0.0]
            active_player = [mstate.get("player") or None]
            r, g, b = acc_rgb

            # ── Hero Row: Spinning Vinyl + Radial Spectrum (left) | Track Info + Wavy Seek + Transport (right)
            hero = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=14)
            hero.set_valign(Gtk.Align.CENTER)

            vinyl_da = Gtk.DrawingArea()
            vinyl_da.set_content_width(136)
            vinyl_da.set_content_height(136)
            vinyl_da.set_halign(Gtk.Align.CENTER)
            vinyl_da.set_valign(Gtk.Align.CENTER)

            def _load_art_pixbuf(path: Path) -> None:
                try:
                    import cairo  # type: ignore

                    pb = GdkPixbuf.Pixbuf.new_from_file_at_scale(str(path), 160, 160, True)
                    ok, buf = pb.save_to_bufferv("png", [], [])
                    if ok and buf:
                        art_surface[0] = cairo.ImageSurface.create_from_png(io.BytesIO(buf))
                        vinyl_da.queue_draw()
                except Exception:
                    pass

            def _draw_vinyl(_area: Gtk.DrawingArea, cr: Any, w: int, h: int) -> None:
                cx, cy = w / 2.0, h / 2.0
                disc_r = min(w, h) * 0.39
                playing = mstate.get("status") == "Playing"
                ph = wave_phase[0]

                # Radial audio visualizer bars around the vinyl perimeter
                n_bars = 44
                for i in range(n_bars):
                    ang = (i / n_bars) * math.tau - math.pi / 2.0
                    if playing:
                        amp = 0.35 + 0.65 * abs(math.sin(ph * 1.9 + i * 0.62) * math.cos(ph * 0.9 - i * 0.27))
                    else:
                        amp = 0.14
                    bar_len = 2.0 + amp * 9.5
                    x1 = cx + math.cos(ang) * (disc_r + 2.5)
                    y1 = cy + math.sin(ang) * (disc_r + 2.5)
                    x2 = cx + math.cos(ang) * (disc_r + 2.5 + bar_len)
                    y2 = cy + math.sin(ang) * (disc_r + 2.5 + bar_len)
                    cr.set_line_width(2.2)
                    cr.set_line_cap(1)
                    cr.set_source_rgba(r, g, b, 0.32 + 0.58 * amp)
                    cr.move_to(x1, y1)
                    cr.line_to(x2, y2)
                    cr.stroke()

                # Soft glow halo behind vinyl
                cr.arc(cx, cy, disc_r + 2.0, 0, math.tau)
                cr.set_source_rgba(r, g, b, 0.16 if playing else 0.08)
                cr.fill()

                # Spinning clipped disc (album art or minimalist obsidian vinyl)
                cr.save()
                cr.arc(cx, cy, disc_r, 0, math.tau)
                cr.clip()
                cr.translate(cx, cy)
                cr.rotate(spin_angle[0])

                surf = art_surface[0]
                if surf is not None:
                    sw, sh = surf.get_width(), surf.get_height()
                    scale = (disc_r * 2.0) / max(1, min(sw, sh))
                    cr.save()
                    cr.scale(scale, scale)
                    cr.set_source_surface(surf, -sw / 2.0, -sh / 2.0)
                    cr.paint()
                    cr.restore()
                else:
                    cr.set_source_rgba(0.11, 0.12, 0.15, 1.0)
                    cr.paint()
                    cr.arc(0, 0, disc_r * 0.44, 0, math.tau)
                    cr.set_source_rgba(r, g, b, 0.85)
                    cr.fill()

                # Subtle concentric vinyl grooves
                for gr in (0.52, 0.66, 0.78, 0.90):
                    cr.arc(0, 0, disc_r * gr, 0, math.tau)
                    cr.set_line_width(0.8)
                    cr.set_source_rgba(1, 1, 1, 0.10)
                    cr.stroke()
                cr.restore()

                # Crisp outer vinyl rim
                cr.arc(cx, cy, disc_r, 0, math.tau)
                cr.set_line_width(1.2)
                cr.set_source_rgba(1, 1, 1, 0.22)
                cr.stroke()

                # Center vinyl spindle ring & hole (just like reference)
                cr.arc(cx, cy, disc_r * 0.23, 0, math.tau)
                cr.set_source_rgba(0.08, 0.09, 0.10, 0.96)
                cr.fill()
                cr.arc(cx, cy, disc_r * 0.18, 0, math.tau)
                cr.set_line_width(1.1)
                cr.set_source_rgba(1, 1, 1, 0.20)
                cr.stroke()
                cr.arc(cx, cy, disc_r * 0.075, 0, math.tau)
                cr.set_source_rgba(0.24, 0.25, 0.28, 0.95)
                cr.fill()

            vinyl_da.set_draw_func(_draw_vinyl)
            hero.append(vinyl_da)

            # Right column: Title, Artist, Chips, Wavy Seekbar, Timestamps, Transport Controls
            rcol = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
            rcol.set_hexpand(True)
            rcol.set_valign(Gtk.Align.CENTER)

            title_lbl = Gtk.Label(label=mstate["title"], xalign=0)
            title_lbl.add_css_class("bar-popup-title")
            title_lbl.set_ellipsize(3)
            artist_lbl = Gtk.Label(label=f"By {mstate['artist']}" if mstate["available"] else mstate["artist"], xalign=0)
            artist_lbl.add_css_class("bar-popup-sub")
            artist_lbl.set_ellipsize(3)
            rcol.append(title_lbl)
            rcol.append(artist_lbl)

            chips_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
            sink_chip = _make_chip(mstate["output_label"], "audio-speakers-symbolic")
            player_btn = Gtk.Button()
            player_btn.add_css_class("flat")
            player_btn.add_css_class("bar-popup-chip-btn")
            player_lbl = Gtk.Label(label=f"Via {mstate['player_label']}")
            player_btn.set_child(player_lbl)
            player_btn.set_tooltip_text("Click to switch active media player")
            chips_row.append(sink_chip)
            chips_row.append(player_btn)
            rcol.append(chips_row)

            # Custom wavy Cairo seekbar (clickable!)
            seek_da = Gtk.DrawingArea()
            seek_da.set_content_height(24)
            seek_da.set_hexpand(True)

            def _draw_seek(_area: Gtk.DrawingArea, cr: Any, w: int, h: int) -> None:
                pad = 8.0
                usable = max(10.0, w - pad * 2.0)
                cy = h / 2.0
                length = float(mstate.get("length", 0.0))
                pos = float(mstate.get("position", 0.0))
                frac = max(0.0, min(1.0, (pos / length) if length > 0.5 else 0.0))
                kx = pad + usable * frac
                playing = mstate.get("status") == "Playing"

                # Unplayed straight bar
                cr.set_line_width(4.5)
                cr.set_line_cap(1)
                cr.set_source_rgba(r, g, b, 0.26)
                cr.move_to(kx, cy)
                cr.line_to(pad + usable, cy)
                cr.stroke()

                # Played smooth wavy bar in Matugen primary
                cr.set_line_width(4.5)
                cr.set_line_cap(1)
                cr.set_source_rgba(r, g, b, 0.92)
                steps = max(2, int((kx - pad) / 3.0))
                amp = 2.6 if playing else 1.2
                for idx in range(steps + 1):
                    px = pad + (kx - pad) * (idx / steps)
                    py = cy + math.sin(px * 0.095 - wave_phase[0] * 1.8) * amp * min(1.0, (kx - px) / 14.0)
                    if idx == 0:
                        cr.move_to(px, py)
                    else:
                        cr.line_to(px, py)
                cr.stroke()

                # Glowing knob
                cr.arc(kx, cy, 8.5, 0, math.tau)
                cr.set_source_rgba(r, g, b, 0.25)
                cr.fill()
                cr.arc(kx, cy, 5.5, 0, math.tau)
                cr.set_source_rgba(r, g, b, 1.0)
                cr.fill()

            seek_da.set_draw_func(_draw_seek)

            def _seek_at_x(x: float) -> None:
                w = max(20.0, float(seek_da.get_width()))
                frac = max(0.0, min(1.0, (x - 8.0) / max(10.0, w - 16.0)))
                length = float(mstate.get("length", 0.0))
                if length > 0.5 and active_player[0] and shutil.which("playerctl"):
                    target_sec = length * frac
                    mstate["position"] = target_sec
                    subprocess.Popen(
                        ["playerctl", "-p", active_player[0], "position", f"{target_sec:.2f}"],
                        stdout=subprocess.DEVNULL,
                        stderr=subprocess.DEVNULL,
                    )
                    seek_da.queue_draw()

            seek_click = Gtk.GestureClick()
            seek_click.connect("pressed", lambda _g, _n, x, _y: _seek_at_x(x))
            seek_da.add_controller(seek_click)
            rcol.append(seek_da)

            time_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=4)
            pos_lbl = Gtk.Label(label=_fmt_mmss(mstate["position"]), xalign=0)
            pos_lbl.add_css_class("bar-popup-mono")
            pos_lbl.set_hexpand(True)
            len_lbl = Gtk.Label(label=_fmt_mmss(mstate["length"]), xalign=1)
            len_lbl.add_css_class("bar-popup-mono")
            time_row.append(pos_lbl)
            time_row.append(len_lbl)
            rcol.append(time_row)

            # Transport controls row (Previous | Play/Pause | Next)
            ctrl_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
            ctrl_row.set_halign(Gtk.Align.CENTER)
            prev_btn = Gtk.Button(icon_name="media-skip-backward-symbolic", tooltip_text="Previous")
            prev_btn.add_css_class("flat")
            prev_btn.add_css_class("bar-popup-transport-btn")
            play_btn = Gtk.Button(
                icon_name="media-playback-pause-symbolic" if mstate["status"] == "Playing" else "media-playback-start-symbolic",
                tooltip_text="Play / Pause",
            )
            play_btn.add_css_class("flat")
            play_btn.add_css_class("bar-popup-transport-main")
            next_btn = Gtk.Button(icon_name="media-skip-forward-symbolic", tooltip_text="Next")
            next_btn.add_css_class("flat")
            next_btn.add_css_class("bar-popup-transport-btn")

            def _pctl(cmd: str) -> None:
                if not shutil.which("playerctl"):
                    return
                args = ["playerctl"]
                if active_player[0]:
                    args.extend(["-p", active_player[0]])
                args.append(cmd)
                subprocess.Popen(args, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                GLib.timeout_add(160, lambda: (poll_media(), False)[1])

            prev_btn.connect("clicked", lambda *_: _pctl("previous"))
            play_btn.connect("clicked", lambda *_: _pctl("play-pause"))
            next_btn.connect("clicked", lambda *_: _pctl("next"))
            ctrl_row.append(prev_btn)
            ctrl_row.append(play_btn)
            ctrl_row.append(next_btn)
            rcol.append(ctrl_row)

            hero.append(rcol)
            card.append(hero)
            card.append(_make_divider())

            # ── Bottom Tab Strip: [Equalizer | Lyrics] + [Select a local file]
            tab_bar_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            tab_group = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=2)
            tab_group.add_css_class("bar-popup-tab-group")

            eq_tab = Gtk.ToggleButton(label="Equalizer")
            eq_tab.add_css_class("flat")
            eq_tab.add_css_class("bar-popup-tab-btn")
            lyr_tab = Gtk.ToggleButton(label="Lyrics")
            lyr_tab.add_css_class("flat")
            lyr_tab.add_css_class("bar-popup-tab-btn")
            lyr_tab.set_group(eq_tab)
            lyr_tab.set_active(True)
            tab_group.append(eq_tab)
            tab_group.append(lyr_tab)
            tab_bar_row.append(tab_group)

            spacer_h = Gtk.Box()
            spacer_h.set_hexpand(True)
            tab_bar_row.append(spacer_h)

            file_btn = Gtk.Button()
            file_btn.add_css_class("flat")
            file_btn.add_css_class("bar-popup-chip-btn")
            fb_in = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
            fb_ico = Gtk.Image.new_from_icon_name("document-open-symbolic")
            fb_ico.set_pixel_size(13)
            fb_in.append(fb_ico)
            fb_in.append(Gtk.Label(label="Select a local file"))
            file_btn.set_child(fb_in)
            tab_bar_row.append(file_btn)
            card.append(tab_bar_row)

            # Stack switching between Lyrics & Equalizer
            sub_stack = Gtk.Stack()
            sub_stack.set_transition_type(Gtk.StackTransitionType.CROSSFADE)
            sub_stack.set_transition_duration(140)

            # ── Lyrics Tab View ───────────────────────────────────────────────
            lyr_scroll = Gtk.ScrolledWindow()
            lyr_scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
            lyr_scroll.set_min_content_height(172)
            lyr_scroll.set_max_content_height(210)
            lyr_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=3)
            lyr_box.set_margin_top(4)
            lyr_box.set_margin_bottom(8)
            lyr_scroll.set_child(lyr_box)
            lyric_widgets: list[tuple[float | None, Gtk.Label]] = []
            last_active_idx = [-2]

            def render_lyrics(entries: list[tuple[float | None, str]], empty_msg: str = "") -> None:
                lyric_widgets.clear()
                last_active_idx[0] = -2
                while (c := lyr_box.get_first_child()) is not None:
                    lyr_box.remove(c)
                if not entries:
                    ph = Gtk.Label(
                        label=empty_msg or "Play a track to auto-load synced lyrics,\nor click 'Select a local file' to open a .lrc file.",
                        xalign=0,
                    )
                    ph.add_css_class("bar-popup-sub")
                    ph.set_wrap(True)
                    ph.set_margin_top(18)
                    lyr_box.append(ph)
                    return

                for ts, line_txt in entries:
                    row_btn = Gtk.Button()
                    row_btn.add_css_class("flat")
                    row_btn.add_css_class("bar-popup-lyric-row")
                    lbl = Gtk.Label(label=line_txt, xalign=0)
                    lbl.set_wrap(True)
                    lbl.add_css_class("bar-popup-lyric-near")
                    row_btn.set_child(lbl)
                    if ts is not None:
                        row_btn.connect(
                            "clicked",
                            lambda _b, sec=ts: subprocess.Popen(
                                ["playerctl", "-p", active_player[0], "position", f"{sec:.2f}"],
                                stdout=subprocess.DEVNULL,
                                stderr=subprocess.DEVNULL,
                            )
                            if (active_player[0] and shutil.which("playerctl"))
                            else None,
                        )
                    lyr_box.append(row_btn)
                    lyric_widgets.append((ts, lbl))
                update_active_lyric()

            def update_active_lyric() -> None:
                if not lyric_widgets:
                    return
                pos = float(mstate.get("position", 0.0))
                active_idx = -1
                for i, (ts, _lbl) in enumerate(lyric_widgets):
                    if ts is not None and ts <= pos + 0.35:
                        active_idx = i
                if active_idx == last_active_idx[0]:
                    return
                last_active_idx[0] = active_idx
                for i, (_ts, lbl) in enumerate(lyric_widgets):
                    for cls in ("bar-popup-lyric-active", "bar-popup-lyric-near", "bar-popup-lyric-far"):
                        lbl.remove_css_class(cls)
                    if active_idx < 0:
                        lbl.add_css_class("bar-popup-lyric-near")
                    elif i == active_idx:
                        lbl.add_css_class("bar-popup-lyric-active")
                    elif abs(i - active_idx) <= 2:
                        lbl.add_css_class("bar-popup-lyric-near")
                    else:
                        lbl.add_css_class("bar-popup-lyric-far")

                if active_idx >= 0:
                    adj = lyr_scroll.get_vadjustment()
                    frac = active_idx / max(1, len(lyric_widgets) - 1)
                    target = max(0.0, frac * max(0.0, adj.get_upper() - adj.get_page_size()))
                    adj.set_value(target)

            # ── Equalizer Tab View ────────────────────────────────────────────
            eq_root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
            eq_root.set_margin_top(4)
            preset_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=4)
            preset_row.set_halign(Gtk.Align.CENTER)
            eq_sliders: list[Gtk.Scale] = []

            def apply_eq_preset(vals: list[int]) -> None:
                for sc, v in zip(eq_sliders, vals):
                    sc.set_value(v)

            first_p: Gtk.ToggleButton | None = None
            for pname, pvals in _EQ_PRESETS.items():
                pb = Gtk.ToggleButton(label=pname)
                pb.add_css_class("flat")
                pb.add_css_class("bar-popup-tab-btn")
                if first_p is None:
                    first_p = pb
                    pb.set_active(True)
                else:
                    pb.set_group(first_p)
                pb.connect("toggled", lambda tb, v=pvals: apply_eq_preset(v) if tb.get_active() else None)
                preset_row.append(pb)
            eq_root.append(preset_row)

            bands_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            bands_box.set_homogeneous(True)
            bands_box.set_margin_top(4)
            for bname, init_v in zip(_EQ_BANDS, _EQ_PRESETS["Flat"]):
                bcol = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
                sc = Gtk.Scale.new_with_range(Gtk.Orientation.VERTICAL, 0, 100, 2)
                sc.set_inverted(True)
                sc.set_draw_value(False)
                sc.set_size_request(-1, 96)
                sc.add_css_class("bar-popup-scale")
                sc.set_value(init_v)
                bl = Gtk.Label(label=bname)
                bl.add_css_class("bar-popup-mono")
                bcol.append(sc)
                bcol.append(bl)
                bands_box.append(bcol)
                eq_sliders.append(sc)
            eq_root.append(bands_box)

            # Player volume row inside EQ tab
            pvol_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            pvol_row.append(Gtk.Image.new_from_icon_name("audio-volume-high-symbolic"))
            pvol_lbl = Gtk.Label(label="Player Volume", xalign=0)
            pvol_lbl.add_css_class("bar-popup-sub")
            pvol_sc = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, 0, 100, 2)
            pvol_sc.set_draw_value(False)
            pvol_sc.set_hexpand(True)
            pvol_sc.add_css_class("bar-popup-scale")
            pvol_sc.set_value(int(round(float(mstate.get("volume", 1.0)) * 100)))
            pvol_sc.connect(
                "value-changed",
                lambda s: subprocess.Popen(
                    ["playerctl", "-p", active_player[0], "volume", f"{s.get_value() / 100.0:.2f}"],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                )
                if (active_player[0] and shutil.which("playerctl"))
                else None,
            )
            pvol_row.append(pvol_lbl)
            pvol_row.append(pvol_sc)
            eq_root.append(pvol_row)

            sub_stack.add_named(eq_root, "eq")
            sub_stack.add_named(lyr_scroll, "lyrics")
            sub_stack.set_visible_child_name("lyrics")
            eq_tab.connect("toggled", lambda tb: sub_stack.set_visible_child_name("eq") if tb.get_active() else None)
            lyr_tab.connect("toggled", lambda tb: sub_stack.set_visible_child_name("lyrics") if tb.get_active() else None)
            card.append(sub_stack)

            # Select a local .lrc / .txt lyrics file (or local audio file)
            def _pick_local_file(*_a: Any) -> None:
                dlg = Gtk.FileDialog(title="Select Lyrics (.lrc/.txt) or Audio File")
                flt = Gtk.FileFilter()
                flt.set_name("Lyrics & Audio (*.lrc, *.txt, *.mp3, *.flac, *.ogg)")
                for pat in ("*.lrc", "*.txt", "*.mp3", "*.flac", "*.ogg", "*.wav", "*.m4a"):
                    flt.add_pattern(pat)
                store = Gio.ListStore.new(Gtk.FileFilter)
                store.append(flt)
                dlg.set_filters(store)

                def _done(d: Gtk.FileDialog, res: Any) -> None:
                    try:
                        f = d.open_finish(res)
                        if not f or not f.get_path():
                            return
                        p = Path(f.get_path())
                        if p.suffix.lower() in (".lrc", ".txt"):
                            entries = parse_lrc_lyrics(p.read_text(encoding="utf-8", errors="ignore"))
                            lyrics_data[:] = entries
                            render_lyrics(entries, f"Loaded empty file: {p.name}")
                            lyr_tab.set_active(True)
                        else:
                            subprocess.Popen(["xdg-open", str(p)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                    except Exception:
                        pass

                dlg.open(win, None, _done)

            file_btn.connect("clicked", _pick_local_file)

            def _cycle_player(*_a: Any) -> None:
                pls = mstate.get("players") or []
                if len(pls) > 1:
                    cur = active_player[0]
                    nxt = pls[(pls.index(cur) + 1) % len(pls)] if cur in pls else pls[0]
                    active_player[0] = nxt
                    poll_media()

            player_btn.connect("clicked", _cycle_player)

            def poll_media() -> bool:
                fresh = dict(read_media_state(active_player[0]))
                mstate.clear()
                mstate.update(fresh)
                active_player[0] = mstate.get("player") or None

                title_lbl.set_label(mstate["title"])
                artist_lbl.set_label(f"By {mstate['artist']}" if mstate["available"] else mstate["artist"])
                player_lbl.set_label(f"Via {mstate['player_label']}")
                play_btn.set_icon_name("media-playback-pause-symbolic" if mstate["status"] == "Playing" else "media-playback-start-symbolic")
                pos_lbl.set_label(_fmt_mmss(mstate["position"]))
                len_lbl.set_label(_fmt_mmss(mstate["length"]))

                # Load album artwork asynchronously when track art changes
                aurl = str(mstate.get("art_url") or "")
                if aurl != loaded_art_url[0]:
                    loaded_art_url[0] = aurl
                    if not aurl:
                        art_surface[0] = None
                        vinyl_da.queue_draw()
                    else:
                        def _art_worker(u: str = aurl) -> None:
                            ap = resolve_art_file(u)
                            if ap:
                                GLib.idle_add(lambda: (_load_art_pixbuf(ap), False)[1])
                        threading.Thread(target=_art_worker, daemon=True).start()

                # Fetch synced lyrics automatically when track changes
                lkey = f"{mstate['title']}::{mstate['artist']}"
                if mstate["available"] and lkey != loaded_lyric_key[0]:
                    loaded_lyric_key[0] = lkey
                    render_lyrics([], "Fetching synced lyrics...")

                    def _lyr_worker(t: str = mstate["title"], a: str = mstate["artist"], dur: float = mstate["length"]) -> None:
                        found = fetch_synced_lyrics(t, a, dur)
                        GLib.idle_add(
                            lambda: (
                                lyrics_data.__setitem__(slice(None), found),
                                render_lyrics(found, f"No synced lyrics found for {t}.\nClick 'Select a local file' to load a .lrc file."),
                                False,
                            )[2]
                        )

                    threading.Thread(target=_lyr_worker, daemon=True).start()
                elif not mstate["available"] and not lyrics_data:
                    render_lyrics([])

                update_active_lyric()
                seek_da.queue_draw()
                return True

            def anim_tick() -> bool:
                if mstate.get("status") == "Playing":
                    spin_angle[0] = (spin_angle[0] + 0.032) % math.tau
                    wave_phase[0] = (wave_phase[0] + 0.14) % (math.tau * 4.0)
                    mstate["position"] = min(
                        float(mstate.get("length", 0.0)) or 99999.0,
                        float(mstate.get("position", 0.0)) + 0.05,
                    )
                    pos_lbl.set_label(_fmt_mmss(mstate["position"]))
                    update_active_lyric()
                    vinyl_da.queue_draw()
                    seek_da.queue_draw()
                return True

            poll_media()
            self.timers.append(GLib.timeout_add(50, anim_tick))
            self.timers.append(GLib.timeout_add(1200, poll_media))

        # ── 1. Wi-Fi Popup ────────────────────────────────────────────────────
        def _build_wifi(self, card: Gtk.Box, close_popup: Any, spawn_detached: Any) -> None:
            hdr, sub_lbl = self._make_header("network-wireless-symbolic", "Wi-Fi", "Scanning networks...")
            scan_btn = Gtk.Button(icon_name="view-refresh-symbolic", tooltip_text="Rescan networks")
            scan_btn.add_css_class("flat")
            scan_btn.add_css_class("bar-popup-icon-btn")
            wifi_sw = Gtk.Switch()
            wifi_sw.set_valign(Gtk.Align.CENTER)
            hdr.append(scan_btn)
            hdr.append(wifi_sw)
            card.append(hdr)

            chips_bar = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
            chips_bar.set_visible(False)
            card.append(chips_bar)
            card.append(_make_divider())

            status_lbl = Gtk.Label(label="", xalign=0)
            status_lbl.add_css_class("bar-popup-sub")
            status_lbl.set_visible(False)
            card.append(status_lbl)

            scroll = Gtk.ScrolledWindow()
            scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
            scroll.set_min_content_height(200)
            scroll.set_max_content_height(270)
            net_list = Gtk.ListBox()
            net_list.set_selection_mode(Gtk.SelectionMode.NONE)
            net_list.add_css_class("bar-popup-list")
            scroll.set_child(net_list)
            card.append(scroll)

            pw_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
            pw_box.set_visible(False)
            pw_entry = Gtk.PasswordEntry()
            pw_entry.set_hexpand(True)
            pw_entry.set_property("placeholder-text", "Wi-Fi password...")
            pw_entry.add_css_class("bar-popup-entry")
            pw_go = Gtk.Button(label="Connect")
            pw_go.add_css_class("flat")
            pw_go.add_css_class("bar-popup-chip-btn")
            pw_box.append(pw_entry)
            pw_box.append(pw_go)
            card.append(pw_box)

            pending_ssid = [""]
            syncing_sw = [False]

            def set_status(msg: str) -> None:
                status_lbl.set_label(msg)
                status_lbl.set_visible(bool(msg))

            def connect_ssid(ssid: str, password: str | None = None) -> None:
                set_status(f"Connecting to {ssid}...")
                pw_box.set_visible(False)

                def _worker() -> None:
                    cmd = ["nmcli", "dev", "wifi", "connect", ssid]
                    if password:
                        cmd.extend(["password", password])
                    res = subprocess.run(cmd, capture_output=True, text=True, timeout=20)
                    ok = res.returncode == 0
                    err = (res.stderr or res.stdout or "").strip().splitlines()[-1] if not ok else ""
                    GLib.idle_add(lambda: (set_status(f"Connected to {ssid}" if ok else f"Failed: {err[:60]}"), refresh(False), False)[2])

                threading.Thread(target=_worker, daemon=True).start()

            pw_go.connect("clicked", lambda *_: connect_ssid(pending_ssid[0], pw_entry.get_text()) if pending_ssid[0] else None)
            pw_entry.connect("activate", lambda *_: connect_ssid(pending_ssid[0], pw_entry.get_text()) if pending_ssid[0] else None)

            def render_wifi(data: dict[str, Any]) -> None:
                while (c := net_list.get_first_child()) is not None:
                    net_list.remove(c)
                while (c := chips_bar.get_first_child()) is not None:
                    chips_bar.remove(c)
                if not data["available"]:
                    sub_lbl.set_label("NetworkManager (nmcli) not installed")
                    sub_lbl.set_visible(True)
                    chips_bar.set_visible(False)
                    return

                syncing_sw[0] = True
                wifi_sw.set_active(bool(data["enabled"]))
                syncing_sw[0] = False

                act = data.get("active")
                if not data["enabled"]:
                    sub_lbl.set_label("Radio turned off")
                    chips_bar.set_visible(False)
                elif act:
                    sub_lbl.set_label("Connected")
                    chips_bar.append(_make_chip(f"{act['ssid']} ({act['signal']}%)", "network-wireless-signal-excellent-symbolic"))
                    if data.get("ip"):
                        chips_bar.append(_make_chip(str(data["ip"])))
                    chips_bar.set_visible(True)
                else:
                    sub_lbl.set_label("Not connected")
                    chips_bar.set_visible(False)
                sub_lbl.set_visible(True)

                for net in data.get("networks", [])[:18]:
                    row = Gtk.ListBoxRow()
                    if net["active"]:
                        row.add_css_class("bar-popup-item-active")
                    rbox = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
                    sig = int(net["signal"])
                    ico_name = (
                        "network-wireless-signal-excellent-symbolic"
                        if sig >= 75
                        else ("network-wireless-signal-good-symbolic" if sig >= 50 else ("network-wireless-signal-ok-symbolic" if sig >= 25 else "network-wireless-signal-weak-symbolic"))
                    )
                    rbox.append(Gtk.Image.new_from_icon_name(ico_name))
                    lbl = Gtk.Label(label=net["ssid"], xalign=0)
                    lbl.set_hexpand(True)
                    lbl.set_ellipsize(3)
                    rbox.append(lbl)
                    if net["secured"]:
                        lock = Gtk.Image.new_from_icon_name("system-lock-screen-symbolic")
                        lock.set_pixel_size(12)
                        lock.set_opacity(0.65)
                        rbox.append(lock)

                    btn = Gtk.Button(label="Disconnect" if net["active"] else "Connect")
                    btn.add_css_class("flat")
                    btn.add_css_class("bar-popup-chip-btn")

                    def _on_net_click(_b: Gtk.Button, item: dict[str, Any] = net) -> None:
                        if item["active"]:
                            set_status(f"Disconnecting {item['ssid']}...")
                            threading.Thread(
                                target=lambda: (
                                    subprocess.run(["nmcli", "connection", "down", item["ssid"]], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL),
                                    GLib.idle_add(lambda: (set_status("Disconnected"), refresh(False), False)[2]),
                                ),
                                daemon=True,
                            ).start()
                        elif item["secured"] and not item["saved"]:
                            pending_ssid[0] = item["ssid"]
                            pw_entry.set_text("")
                            pw_box.set_visible(True)
                            pw_entry.grab_focus()
                            set_status(f"Enter password for {item['ssid']}")
                        else:
                            connect_ssid(item["ssid"])

                    btn.connect("clicked", _on_net_click)
                    rbox.append(btn)
                    row.set_child(rbox)
                    net_list.append(row)

            def refresh(rescan: bool = False) -> None:
                if rescan:
                    set_status("Scanning nearby networks...")

                def _w() -> None:
                    d = scan_wifi_networks(rescan=rescan)
                    GLib.idle_add(lambda: (render_wifi(d), set_status("") if rescan else None, False)[2])

                threading.Thread(target=_w, daemon=True).start()

            def on_toggle_wifi(sw: Gtk.Switch, *_a: Any) -> None:
                if syncing_sw[0]:
                    return
                val = "on" if sw.get_active() else "off"
                set_status(f"Turning Wi-Fi {val}...")
                threading.Thread(
                    target=lambda: (
                        subprocess.run(["nmcli", "radio", "wifi", val], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL),
                        time.sleep(0.5),
                        GLib.idle_add(lambda: (set_status(""), refresh(False), False)[2]),
                    ),
                    daemon=True,
                ).start()

            wifi_sw.connect("notify::active", on_toggle_wifi)
            scan_btn.connect("clicked", lambda *_: refresh(True))
            refresh(False)

            card.append(_make_divider())
            adv_btn = Gtk.Button(label="Advanced Network Editor")
            adv_btn.add_css_class("flat")
            adv_btn.add_css_class("bar-popup-action-tile")
            adv_btn.connect("clicked", lambda *_: (close_popup(), spawn_detached(["nm-connection-editor"] if shutil.which("nm-connection-editor") else ["pee-terminal", "-e", "nmtui"])))
            card.append(adv_btn)

        # ── 2. Bluetooth Popup ────────────────────────────────────────────────
        def _build_bluetooth(self, card: Gtk.Box, close_popup: Any, spawn_detached: Any) -> None:
            hdr, sub_lbl = self._make_header("bluetooth-active-symbolic", "Bluetooth", "Loading devices...")
            scan_btn = Gtk.Button(icon_name="view-refresh-symbolic", tooltip_text="Scan for Bluetooth devices (6s)")
            scan_btn.add_css_class("flat")
            scan_btn.add_css_class("bar-popup-icon-btn")
            bt_sw = Gtk.Switch()
            bt_sw.set_valign(Gtk.Align.CENTER)
            hdr.append(scan_btn)
            hdr.append(bt_sw)
            card.append(hdr)
            card.append(_make_divider())

            status_lbl = Gtk.Label(label="", xalign=0)
            status_lbl.add_css_class("bar-popup-sub")
            status_lbl.set_visible(False)
            card.append(status_lbl)

            scroll = Gtk.ScrolledWindow()
            scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
            scroll.set_min_content_height(200)
            scroll.set_max_content_height(270)
            dev_list = Gtk.ListBox()
            dev_list.set_selection_mode(Gtk.SelectionMode.NONE)
            dev_list.add_css_class("bar-popup-list")
            scroll.set_child(dev_list)
            card.append(scroll)

            syncing_sw = [False]

            def set_status(msg: str) -> None:
                status_lbl.set_label(msg)
                status_lbl.set_visible(bool(msg))

            def render_bt(data: dict[str, Any]) -> None:
                while (c := dev_list.get_first_child()) is not None:
                    dev_list.remove(c)
                if not data["available"]:
                    sub_lbl.set_label("bluetoothctl not available")
                    sub_lbl.set_visible(True)
                    return

                syncing_sw[0] = True
                bt_sw.set_active(bool(data["powered"]))
                syncing_sw[0] = False

                devs = data.get("devices", [])
                conn_cnt = sum(1 for d in devs if d["connected"])
                sub_lbl.set_label(
                    "Bluetooth off"
                    if not data["powered"]
                    else (f"{conn_cnt} connected • {len(devs)} known" if conn_cnt else f"On • {len(devs)} devices")
                )
                sub_lbl.set_visible(True)

                if not devs:
                    empty = Gtk.Label(label="No Bluetooth devices found.\nClick refresh to scan nearby devices.")
                    empty.add_css_class("bar-popup-sub")
                    empty.set_margin_top(24)
                    empty.set_justify(Gtk.Justification.CENTER)
                    dev_list.append(empty)
                    return

                for dev in devs:
                    row = Gtk.ListBoxRow()
                    if dev["connected"]:
                        row.add_css_class("bar-popup-item-active")
                    rbox = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
                    rbox.append(Gtk.Image.new_from_icon_name("bluetooth-active-symbolic" if dev["connected"] else "bluetooth-symbolic"))
                    col = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
                    col.set_hexpand(True)
                    nlbl = Gtk.Label(label=dev["name"], xalign=0)
                    nlbl.set_ellipsize(3)
                    col.append(nlbl)
                    meta = "Connected" if dev["connected"] else ("Paired" if dev["paired"] else "Discovered")
                    mlbl = Gtk.Label(label=meta, xalign=0)
                    mlbl.add_css_class("bar-popup-sub")
                    col.append(mlbl)
                    rbox.append(col)

                    if dev["battery"] is not None:
                        rbox.append(_make_chip(f"{dev['battery']}%"))

                    btn = Gtk.Button(label="Disconnect" if dev["connected"] else ("Connect" if dev["paired"] else "Pair"))
                    btn.add_css_class("flat")
                    btn.add_css_class("bar-popup-chip-btn")

                    def _on_dev_click(_b: Gtk.Button, item: dict[str, Any] = dev) -> None:
                        mac = item["mac"]
                        if item["connected"]:
                            set_status(f"Disconnecting {item['name']}...")
                            cmds = [["bluetoothctl", "disconnect", mac]]
                        elif item["paired"]:
                            set_status(f"Connecting to {item['name']}...")
                            cmds = [["bluetoothctl", "connect", mac]]
                        else:
                            set_status(f"Pairing {item['name']}...")
                            cmds = [["bluetoothctl", "pair", mac], ["bluetoothctl", "trust", mac], ["bluetoothctl", "connect", mac]]

                        def _w() -> None:
                            for c in cmds:
                                subprocess.run(c, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=12)
                            GLib.idle_add(lambda: (set_status(""), refresh(False), False)[2])

                        threading.Thread(target=_w, daemon=True).start()

                    btn.connect("clicked", _on_dev_click)
                    rbox.append(btn)
                    row.set_child(rbox)
                    dev_list.append(row)

            def refresh(scan: bool = False) -> None:
                if scan:
                    set_status("Scanning nearby devices (6s)...")

                def _w() -> None:
                    if scan and shutil.which("bluetoothctl"):
                        subprocess.run(["bluetoothctl", "--timeout", "6", "scan", "on"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                    d = scan_bluetooth_devices()
                    GLib.idle_add(lambda: (render_bt(d), set_status("") if scan else None, False)[2])

                threading.Thread(target=_w, daemon=True).start()

            def on_bt_toggle(sw: Gtk.Switch, *_a: Any) -> None:
                if syncing_sw[0]:
                    return
                val = "on" if sw.get_active() else "off"
                set_status(f"Turning Bluetooth {val}...")
                threading.Thread(
                    target=lambda: (
                        subprocess.run(["bluetoothctl", "power", val], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL),
                        time.sleep(0.4),
                        GLib.idle_add(lambda: (set_status(""), refresh(False), False)[2]),
                    ),
                    daemon=True,
                ).start()

            bt_sw.connect("notify::active", on_bt_toggle)
            scan_btn.connect("clicked", lambda *_: refresh(True))
            refresh(False)

            card.append(_make_divider())
            adv_btn = Gtk.Button(label="Open Bluetooth Manager")
            adv_btn.add_css_class("flat")
            adv_btn.add_css_class("bar-popup-action-tile")
            adv_btn.connect("clicked", lambda *_: (close_popup(), spawn_detached(["blueman-manager"] if shutil.which("blueman-manager") else ["pee-terminal", "-e", "bluetoothctl"])))
            card.append(adv_btn)

        # ── 3. Sound / Audio Popup (Sliders + Tabbed Devices / Apps) ──────────
        def _build_sound(self, card: Gtk.Box, close_popup: Any, spawn_detached: Any) -> None:
            data = read_audio_state()
            hdr, _ = self._make_header("audio-volume-high-symbolic", "Sound & Audio", "PipeWire / WirePlumber")
            card.append(hdr)

            # Master Output + Mic sliders
            sliders_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
            sliders_box.add_css_class("bar-popup-section")
            muted_state = [bool(data["out_muted"]), bool(data["in_muted"])]

            def _make_vol_block(
                label: str,
                val: int,
                muted: bool,
                ico_on: str,
                ico_off: str,
                idx: int,
                target: str,
            ) -> Gtk.Box:
                blk = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
                top = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
                mbtn = Gtk.Button(icon_name=ico_off if muted else ico_on)
                mbtn.add_css_class("flat")
                mbtn.add_css_class("bar-popup-icon-btn")
                lbl = Gtk.Label(label=label, xalign=0)
                lbl.set_hexpand(True)
                vlbl = Gtk.Label(label="Muted" if muted else f"{val}%")
                vlbl.add_css_class("bar-popup-chip")
                top.append(mbtn)
                top.append(lbl)
                top.append(vlbl)
                blk.append(top)

                sc = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, 0, 100, 1)
                sc.set_draw_value(False)
                sc.add_css_class("bar-popup-scale")
                sc.set_value(min(100, val))
                blk.append(sc)

                def _on_v(s: Gtk.Scale) -> None:
                    pct = int(round(s.get_value()))
                    vlbl.set_label(f"{pct}%")
                    if shutil.which("wpctl"):
                        subprocess.Popen(["wpctl", "set-volume", "-l", "1.0", target, f"{pct}%"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

                def _on_m(*_a: Any) -> None:
                    muted_state[idx] = not muted_state[idx]
                    mbtn.set_icon_name(ico_off if muted_state[idx] else ico_on)
                    vlbl.set_label("Muted" if muted_state[idx] else f"{int(round(sc.get_value()))}%")
                    if shutil.which("wpctl"):
                        subprocess.Popen(["wpctl", "set-mute", target, "toggle"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

                sc.connect("value-changed", _on_v)
                mbtn.connect("clicked", _on_m)
                return blk

            sliders_box.append(
                _make_vol_block("Output Volume", data["out_vol"], data["out_muted"], "audio-volume-high-symbolic", "audio-volume-muted-symbolic", 0, "@DEFAULT_AUDIO_SINK@")
            )
            sliders_box.append(_make_divider())
            sliders_box.append(
                _make_vol_block("Microphone", data["in_vol"], data["in_muted"], "audio-input-microphone-symbolic", "microphone-sensitivity-muted-symbolic", 1, "@DEFAULT_AUDIO_SOURCE@")
            )
            card.append(sliders_box)
            card.append(_make_divider())

            # Tab strip matching Media Player: [Devices | Apps] + [Mixer]
            trow = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            tgrp = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=2)
            tgrp.add_css_class("bar-popup-tab-group")
            dev_tab = Gtk.ToggleButton(label="Devices")
            dev_tab.add_css_class("flat")
            dev_tab.add_css_class("bar-popup-tab-btn")
            dev_tab.set_active(True)
            app_tab = Gtk.ToggleButton(label=f"Apps ({len(data['streams'])})")
            app_tab.add_css_class("flat")
            app_tab.add_css_class("bar-popup-tab-btn")
            app_tab.set_group(dev_tab)
            tgrp.append(dev_tab)
            tgrp.append(app_tab)
            trow.append(tgrp)

            sp = Gtk.Box()
            sp.set_hexpand(True)
            trow.append(sp)

            mix_btn = Gtk.Button(label="Mixer")
            mix_btn.add_css_class("flat")
            mix_btn.add_css_class("bar-popup-chip-btn")
            mix_btn.connect("clicked", lambda *_: (close_popup(), spawn_detached(["pwvucontrol"] if shutil.which("pwvucontrol") else ["pavucontrol"])))
            trow.append(mix_btn)
            card.append(trow)

            st = Gtk.Stack()
            st.set_transition_type(Gtk.StackTransitionType.CROSSFADE)
            st.set_transition_duration(130)

            # Devices tab
            dev_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=5)
            sink_btns: list[tuple[str, Gtk.Button]] = []
            if data["sinks"]:
                for s in data["sinks"][:5]:
                    b = Gtk.Button()
                    b.add_css_class("flat")
                    b.add_css_class("bar-popup-action-tile")
                    if s["active"]:
                        b.add_css_class("bar-popup-item-active")
                    bl = Gtk.Label(label=s["label"], xalign=0)
                    bl.set_ellipsize(3)
                    b.set_child(bl)

                    def _pick(_btn: Gtk.Button, sname: str = s["name"]) -> None:
                        if shutil.which("pactl"):
                            subprocess.Popen(["pactl", "set-default-sink", sname], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                        for nm, ob in sink_btns:
                            if nm == sname:
                                ob.add_css_class("bar-popup-item-active")
                            else:
                                ob.remove_css_class("bar-popup-item-active")

                    b.connect("clicked", _pick)
                    sink_btns.append((s["name"], b))
                    dev_box.append(b)
            else:
                el = Gtk.Label(label="Default system audio device active", xalign=0)
                el.add_css_class("bar-popup-sub")
                dev_box.append(el)

            # Apps tab
            app_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
            if data["streams"]:
                for st_item in data["streams"][:5]:
                    arow = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
                    nm = Gtk.Label(label=st_item["name"], xalign=0)
                    nm.set_size_request(100, -1)
                    nm.set_ellipsize(3)
                    sc = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, 0, 100, 2)
                    sc.set_draw_value(False)
                    sc.set_hexpand(True)
                    sc.add_css_class("bar-popup-scale")
                    sc.set_value(st_item["volume"])
                    sc.connect(
                        "value-changed",
                        lambda s, idx=st_item["index"]: subprocess.Popen(
                            ["pactl", "set-sink-input-volume", idx, f"{int(round(s.get_value()))}%"],
                            stdout=subprocess.DEVNULL,
                            stderr=subprocess.DEVNULL,
                        )
                        if shutil.which("pactl")
                        else None,
                    )
                    arow.append(nm)
                    arow.append(sc)
                    app_box.append(arow)
            else:
                el2 = Gtk.Label(label="No apps currently playing audio", xalign=0)
                el2.add_css_class("bar-popup-sub")
                app_box.append(el2)

            st.add_named(dev_box, "dev")
            st.add_named(app_box, "apps")
            dev_tab.connect("toggled", lambda tb: st.set_visible_child_name("dev") if tb.get_active() else None)
            app_tab.connect("toggled", lambda tb: st.set_visible_child_name("apps") if tb.get_active() else None)
            card.append(st)

        # ── 4. Battery & Power Popup (Radial Ring + cpupower + Lock/Sleep/Restart/Shutdown)
        def _build_battery(
            self,
            card: Gtk.Box,
            acc_rgb: tuple[float, float, float],
            close_popup: Any,
            spawn_detached: Any,
        ) -> None:
            bat = read_battery_info()
            gov_info = get_cpu_governor_info()
            cur_prof = str(gov_info.get("inferred_profile") or settings.get("home", {}).get("power_profile", "performance"))

            hero = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=14)
            hero.set_valign(Gtk.Align.CENTER)

            bat_state = {
                "fraction": (bat["percent"] / 100.0) if bat["present"] else 1.0,
                "text": f"{bat['percent']}%" if bat["present"] else "AC",
            }
            ring = _make_ring_gauge(94, acc_rgb, bat_state, "BAT" if bat["present"] else "PWR")
            hero.append(ring)

            rcol = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=5)
            rcol.set_hexpand(True)
            rcol.set_valign(Gtk.Align.CENTER)
            tl = Gtk.Label(label="Battery & Power", xalign=0)
            tl.add_css_class("bar-popup-title")
            sl = Gtk.Label(label=bat["status"] + (f" • {bat['time_str']}" if bat["time_str"] else ""), xalign=0)
            sl.add_css_class("bar-popup-sub")
            rcol.append(tl)
            rcol.append(sl)

            chips = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
            gov_chip_lbl = Gtk.Label(label=str(gov_info.get("governor", cur_prof)))
            gov_chip = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=5)
            gov_chip.add_css_class("bar-popup-chip")
            g_ico = Gtk.Image.new_from_icon_name("power-profile-performance-symbolic")
            g_ico.set_pixel_size(12)
            gov_chip.append(g_ico)
            gov_chip.append(gov_chip_lbl)
            chips.append(gov_chip)
            if bat["watts"] is not None:
                chips.append(_make_chip(f"{bat['watts']:.1f} W"))
            rcol.append(chips)
            hero.append(rcol)
            card.append(hero)
            card.append(_make_divider())

            # Power Profile selector (cpupower) using matching pill tab strip
            p_lbl = Gtk.Label(label="Power Profile (cpupower)", xalign=0)
            p_lbl.add_css_class("bar-popup-sub")
            card.append(p_lbl)

            seg = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=2)
            seg.add_css_class("bar-popup-tab-group")
            seg.set_homogeneous(True)
            first_btn: Gtk.ToggleButton | None = None
            init_flag = [True]

            for pid, label in (("power-saver", "Saver"), ("balanced", "Balanced"), ("performance", "Performance")):
                tb = Gtk.ToggleButton(label=label)
                tb.add_css_class("flat")
                tb.add_css_class("bar-popup-tab-btn")
                if first_btn is None:
                    first_btn = tb
                else:
                    tb.set_group(first_btn)
                if pid == cur_prof:
                    tb.set_active(True)

                def _on_prof(b: Gtk.ToggleButton, target: str = pid) -> None:
                    if init_flag[0] or not b.get_active():
                        return
                    gov_chip_lbl.set_label(target)
                    threading.Thread(
                        target=lambda: (
                            subprocess.run(["pee-perf", "set-profile", target], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL),
                            GLib.idle_add(lambda: (gov_chip_lbl.set_label(str(get_cpu_governor_info().get("governor", target))), False)[1]),
                        ),
                        daemon=True,
                    ).start()

                tb.connect("toggled", _on_prof)
                seg.append(tb)

            init_flag[0] = False
            card.append(seg)
            card.append(_make_divider())

            # Power actions 2x2 grid: Lock Screen, Sleep, Restart, Shutdown
            grid = Gtk.Grid(column_spacing=8, row_spacing=8)
            grid.set_column_homogeneous(True)
            power_actions = [
                ("Lock Screen", "system-lock-screen-symbolic", ["hyprlock"], False, 0, 0),
                ("Sleep", "weather-clear-night-symbolic", ["systemctl", "suspend"], False, 1, 0),
                ("Restart", "system-reboot-symbolic", ["systemctl", "reboot"], False, 0, 1),
                ("Shutdown", "system-shutdown-symbolic", ["systemctl", "poweroff"], True, 1, 1),
            ]
            for label, icon, cmd, danger, col, row in power_actions:
                btn = Gtk.Button()
                btn.add_css_class("flat")
                btn.add_css_class("bar-popup-action-tile")
                if danger:
                    btn.add_css_class("bar-popup-action-danger")
                inner = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
                inner.set_halign(Gtk.Align.CENTER)
                ico = Gtk.Image.new_from_icon_name(icon)
                ico.set_pixel_size(18)
                inner.append(ico)
                inner.append(Gtk.Label(label=label))
                btn.set_child(inner)
                btn.connect("clicked", lambda _b, c=cmd: (close_popup(), spawn_detached(c)))
                grid.attach(btn, col, row, 1, 1)
            card.append(grid)

        # ── 5. Shared System Monitor Popup (3 Radial Gauges: CPU / GPU / RAM) ─
        def _build_sysmon(
            self,
            card: Gtk.Box,
            acc_rgb: tuple[float, float, float],
            sec_rgb: tuple[float, float, float],
            ter_rgb: tuple[float, float, float],
        ) -> None:
            hdr, sub_lbl = self._make_header("computer-symbolic", "System Monitor", "Live telemetry")
            card.append(hdr)

            # 3 side-by-side radial gauges (CPU, GPU, RAM)
            gauges_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            gauges_row.set_homogeneous(True)
            cpu_st: dict[str, Any] = {"fraction": 0.0, "text": "..."}
            gpu_st: dict[str, Any] = {"fraction": 0.0, "text": "--"}
            ram_st: dict[str, Any] = {"fraction": 0.0, "text": "--"}

            cpu_da = _make_ring_gauge(90, acc_rgb, cpu_st, "CPU")
            gpu_da = _make_ring_gauge(90, sec_rgb, gpu_st, "GPU")
            ram_da = _make_ring_gauge(90, ter_rgb, ram_st, "RAM")
            gauges_row.append(cpu_da)
            gauges_row.append(gpu_da)
            gauges_row.append(ram_da)
            card.append(gauges_row)

            # Compact monospace chips row for clock/temp/RAM/GPU details
            chips_flow = Gtk.FlowBox()
            chips_flow.set_selection_mode(Gtk.SelectionMode.NONE)
            chips_flow.set_max_children_per_line(3)
            chips_flow.set_column_spacing(6)
            chips_flow.set_row_spacing(6)
            card.append(chips_flow)
            card.append(_make_divider())

            plbl = Gtk.Label(label="Top Processes", xalign=0)
            plbl.add_css_class("bar-popup-sub")
            card.append(plbl)

            proc_list = Gtk.ListBox()
            proc_list.set_selection_mode(Gtk.SelectionMode.NONE)
            proc_list.add_css_class("bar-popup-list")
            card.append(proc_list)

            prev_cpu = list(read_cpu_stat_sample())
            first_sample = [True]

            def refresh_metrics() -> bool:
                idle, total = read_cpu_stat_sample()
                raw_dt = total - prev_cpu[1]
                d_idle = max(0, idle - prev_cpu[0])
                prev_cpu[0], prev_cpu[1] = idle, total
                cpu_pct = 0.0 if raw_dt <= 0 else max(0.0, min(100.0, (1.0 - d_idle / raw_dt) * 100.0))
                mhz, temp_c = read_cpu_freq_and_temp()
                gov = str(get_cpu_governor_info().get("governor", ""))

                cpu_st["fraction"] = cpu_pct / 100.0
                cpu_st["text"] = "..." if (first_sample[0] and raw_dt <= 0) else f"{cpu_pct:.0f}%"
                first_sample[0] = False

                gpu = read_gpu_info()
                gpu_st["fraction"] = (gpu["percent"] / 100.0) if gpu["available"] else 0.0
                gpu_st["text"] = f"{gpu['percent']}%" if gpu["available"] else "--"

                mem = read_memory_info()
                ram_st["fraction"] = mem["ram_pct"] / 100.0
                ram_st["text"] = f"{mem['ram_pct']:.0f}%"

                cpu_da.queue_draw()
                gpu_da.queue_draw()
                ram_da.queue_draw()

                sub_lbl.set_label(f"{mem['ram_used']:.1f} / {mem['ram_total']:.1f} GiB RAM" + (f" • {temp_c:.0f}°C" if temp_c else ""))

                while (c := chips_flow.get_first_child()) is not None:
                    chips_flow.remove(c)
                if mhz:
                    chips_flow.append(_make_chip(f"{mhz} MHz"))
                if gov and gov != "unknown":
                    chips_flow.append(_make_chip(gov))
                if gpu["available"]:
                    chips_flow.append(_make_chip(f"{gpu['name']}: {gpu['detail']}"))
                if mem["swap_total"] > 0.01:
                    chips_flow.append(_make_chip(f"ZRAM {mem['swap_used']:.1f}/{mem['swap_total']:.1f}G"))

                while (c := proc_list.get_first_child()) is not None:
                    proc_list.remove(c)
                for pr in read_top_processes(5):
                    r = Gtk.ListBoxRow()
                    hb = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
                    nm = Gtk.Label(label=pr["name"], xalign=0)
                    nm.set_hexpand(True)
                    nm.set_ellipsize(3)
                    st_l = Gtk.Label(label=f"{pr['cpu']}% • {pr['mem']}%")
                    st_l.add_css_class("bar-popup-mono")
                    kbtn = Gtk.Button(icon_name="window-close-symbolic", tooltip_text=f"End {pr['name']} (PID {pr['pid']})")
                    kbtn.add_css_class("flat")
                    kbtn.add_css_class("bar-popup-icon-btn")
                    kbtn.connect(
                        "clicked",
                        lambda _b, pid=pr["pid"]: (
                            subprocess.run(["kill", "-TERM", pid], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL),
                            refresh_metrics(),
                        ),
                    )
                    hb.append(nm)
                    hb.append(st_l)
                    hb.append(kbtn)
                    r.set_child(hb)
                    proc_list.append(r)
                return True

            refresh_metrics()
            one_shot_id = [0]

            def _initial_refresh() -> bool:
                if one_shot_id[0] in self.timers:
                    self.timers.remove(one_shot_id[0])
                refresh_metrics()
                return False

            one_shot_id[0] = GLib.timeout_add(120, _initial_refresh)
            self.timers.append(one_shot_id[0])
            self.timers.append(GLib.timeout_add(1500, refresh_metrics))

        # ── 6. Right-Side Notification Drawer (Off / DND / Sleep / Disable) ───
        def _build_notifications(self, card: Gtk.Box, close_popup: Any, spawn_detached: Any) -> None:
            notif = settings.setdefault("notifications", {})
            alerts = notif.setdefault("alerts", {})
            cur_mode = str(notif.get("dnd_mode", "off"))

            count_raw = _cmd_out(["swaync-client", "-c"], timeout=1.5).strip() if shutil.which("swaync-client") else "0"
            count_num = int(count_raw) if count_raw.isdigit() else 0

            hdr, sub_lbl = self._make_header(
                "preferences-system-notifications-symbolic",
                "Notifications",
                f"{count_num} unread" if count_num else "All caught up",
            )
            clear_btn = Gtk.Button(label="Clear")
            clear_btn.add_css_class("flat")
            clear_btn.add_css_class("bar-popup-chip-btn")
            clear_btn.connect(
                "clicked",
                lambda *_: (
                    subprocess.Popen(["swaync-client", "-C"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                    if shutil.which("swaync-client")
                    else None,
                    sub_lbl.set_label("All caught up"),
                ),
            )
            hdr.append(clear_btn)
            card.append(hdr)
            card.append(_make_divider())

            mode_desc = {
                "off": "Active — all notification banners enabled",
                "dnd": "Do Not Disturb — popups silenced",
                "sleep": f"Sleep Mode — quiet during {notif.get('sleep_start', '23:00')}–{notif.get('sleep_end', '07:00')}",
                "disabled": "Disabled — all desktop notifications muted",
            }
            mlbl = Gtk.Label(label="Mode", xalign=0)
            mlbl.add_css_class("bar-popup-sub")
            card.append(mlbl)

            seg = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=2)
            seg.add_css_class("bar-popup-tab-group")
            seg.set_homogeneous(True)
            desc_lbl = Gtk.Label(label=mode_desc.get(cur_mode, mode_desc["off"]), xalign=0)
            desc_lbl.add_css_class("bar-popup-sub")
            desc_lbl.set_wrap(True)

            first_tb: Gtk.ToggleButton | None = None
            init_flag = [True]
            for mid, label in (("off", "Off"), ("dnd", "DND"), ("sleep", "Sleep"), ("disabled", "Disable")):
                tb = Gtk.ToggleButton(label=label)
                tb.add_css_class("flat")
                tb.add_css_class("bar-popup-tab-btn")
                if first_tb is None:
                    first_tb = tb
                else:
                    tb.set_group(first_tb)
                if mid == cur_mode:
                    tb.set_active(True)

                def _on_mode(b: Gtk.ToggleButton, target: str = mid) -> None:
                    if init_flag[0] or not b.get_active():
                        return
                    notif["dnd_mode"] = target
                    save_settings(settings)
                    desc_lbl.set_label(mode_desc.get(target, ""))
                    if shutil.which("swaync-client"):
                        if target == "off":
                            subprocess.Popen(["swaync-client", "-df"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                        elif target in ("dnd", "disabled"):
                            subprocess.Popen(["swaync-client", "-dn"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                        elif target == "sleep" and shutil.which("pee-nightlight"):
                            subprocess.Popen(["pee-nightlight", "sync"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

                tb.connect("toggled", _on_mode)
                seg.append(tb)

            init_flag[0] = False
            card.append(seg)
            card.append(desc_lbl)
            card.append(_make_divider())

            flbl = Gtk.Label(label="Quick Alert Filters", xalign=0)
            flbl.add_css_class("bar-popup-sub")
            card.append(flbl)

            fsec = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=7)
            fsec.add_css_class("bar-popup-section")
            for akey, alabel in (
                ("dotfiles_updates", "Dotfiles Updates"),
                ("battery", "Battery & Power"),
                ("capture", "Screenshots & Recordings"),
                ("devices", "Devices & Bluetooth"),
            ):
                arow = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
                al = Gtk.Label(label=alabel, xalign=0)
                al.set_hexpand(True)
                asw = Gtk.Switch(active=bool(alerts.get(akey, True)))
                asw.set_valign(Gtk.Align.CENTER)
                asw.connect("notify::active", lambda s, _p, k=akey: (alerts.__setitem__(k, s.get_active()), save_settings(settings)))
                arow.append(al)
                arow.append(asw)
                fsec.append(arow)
            card.append(fsec)

            spacer = Gtk.Box()
            spacer.set_vexpand(True)
            card.append(spacer)
            card.append(_make_divider())

            fgrid = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            fgrid.set_homogeneous(True)
            hist_btn = Gtk.Button(label="SwayNC History")
            hist_btn.add_css_class("flat")
            hist_btn.add_css_class("bar-popup-action-tile")
            hist_btn.connect(
                "clicked",
                lambda *_: (
                    close_popup(),
                    spawn_detached(["swaync-client", "-t", "-sw"]) if shutil.which("swaync-client") else None,
                ),
            )
            cfg_btn = Gtk.Button(label="Settings")
            cfg_btn.add_css_class("flat")
            cfg_btn.add_css_class("bar-popup-action-tile")
            cfg_btn.connect("clicked", lambda *_: (close_popup(), spawn_detached(["pee-settings", "--page", "notifications"])))
            fgrid.append(hist_btn)
            fgrid.append(cfg_btn)
            card.append(fgrid)

    app = BarPopupApp()
    return app.run(None)
