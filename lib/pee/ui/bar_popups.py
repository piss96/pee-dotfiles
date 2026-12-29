"""Compact, Matugen-synced GTK4 layer-shell popup GUIs for Waybar modules.

Supported panels (`pee-bar-popup <panel>`):
  - wifi          : Wi-Fi toggle, active network, scan, 1-click connect & inline password prompt
  - bluetooth     : Bluetooth power toggle, device scan, paired/discovered connect & battery %
  - sound         : PipeWire/WirePlumber master output/mic sliders, device switchers & app streams
  - battery       : Battery status, cpupower profile switcher & Lock/Sleep/Restart/Shutdown actions
  - sysmon        : Shared live CPU / GPU / RAM / ZRAM & top-process monitor (CPU, GPU & RAM clicks)
  - notifications : Right-side notification center with Off / DND / Sleep / Disable mode strip
"""

from __future__ import annotations

import json
import os
import re
import shutil
import signal
import subprocess
import threading
import time
from pathlib import Path
from typing import Any

from ..paths import BAR_POPUP_PID_FILE, ensure_dirs
from ..perf_manager import get_cpu_governor_info
from ..settings import load_settings, save_settings

VALID_PANELS = ("wifi", "bluetooth", "sound", "battery", "sysmon", "notifications")


# ── Lightweight System Readers (no external heavy daemons required) ──────────


def _cmd_out(cmd: list[str], timeout: float = 3.0) -> str:
    try:
        return subprocess.check_output(cmd, text=True, stderr=subprocess.DEVNULL, timeout=timeout)
    except Exception:
        return ""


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
                info[k] = int(toks[0])  # KiB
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
                    "detail": f"{parts[2]} / {parts[3]} MiB VRAM",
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
                detail = f"DRM {dev.parent.name}"
                if vram_u.is_file() and vram_t.is_file():
                    u_mb = int(vram_u.read_text().strip()) // (1024 * 1024)
                    t_mb = max(1, int(vram_t.read_text().strip()) // (1024 * 1024))
                    detail = f"{u_mb} / {t_mb} MiB VRAM"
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
                        "detail": f"{c} / {mx} MHz",
                        "name": f"Intel Graphics ({card.name})",
                    }
                except Exception:
                    continue

    return {"available": False, "percent": 0, "temp": None, "detail": "No GPU sensor detected", "name": "GPU"}


def read_top_processes(limit: int = 6) -> list[dict[str, str]]:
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
            # Unescape nmcli colon escapes carefully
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
        devices.append(
            {
                "mac": mac,
                "name": name,
                "connected": connected,
                "paired": paired,
                "battery": battery,
            }
        )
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
        os.kill(pid, 0)  # check alive
        os.kill(pid, signal.SIGTERM)
        BAR_POPUP_PID_FILE.unlink(missing_ok=True)
        # Brief wait so Wayland layer surface unmaps cleanly before replacement opens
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


def launch_bar_popup(panel: str) -> int:
    """Launch a Matugen-synced Waybar popup panel (`wifi`, `bluetooth`, `sound`, `battery`, `sysmon`, `notifications`)."""
    if panel not in VALID_PANELS:
        panel = "sysmon"

    # Clicking the same Waybar module while open toggles it off immediately
    if _toggle_existing_popup(panel):
        return 0

    from .layer_shell import is_layer_shell_available, load_layer_shell, spawn_detached
    from .theme import apply_css, resolve_theme_accent

    Gtk4LayerShell = load_layer_shell()

    import gi  # type: ignore

    gi.require_version("Gtk", "4.0")
    from gi.repository import Gdk, GLib, Gtk  # type: ignore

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
            wb_pos = str(settings.get("waybar", {}).get("position", "top"))

            win = Gtk.ApplicationWindow(application=self, title=f"pee-bar-popup-{panel}")
            win.add_css_class("bar-popup-window")
            win.set_decorated(False)
            apply_css(win.get_display(), accent)

            is_notif_drawer = panel == "notifications"
            card_w = 340 if is_notif_drawer else (360 if panel == "sysmon" else 332)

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
                win.set_default_size(card_w + 20, 440 if is_notif_drawer else 380)

            backdrop = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
            backdrop.add_css_class("bar-popup-backdrop")
            backdrop.set_hexpand(True)
            backdrop.set_vexpand(True)

            card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
            card.add_css_class("bar-popup-card")
            card.set_size_request(card_w, -1)

            # Anchor neatly to right side (for notifications drawer) or top-right / bar edge
            if is_notif_drawer:
                card.set_halign(Gtk.Align.END)
                card.set_valign(Gtk.Align.FILL)
                card.set_vexpand(True)
                card.set_margin_top(34 if wb_pos == "top" else 10)
                card.set_margin_bottom(34 if wb_pos == "bottom" else 10)
                card.set_margin_end(38 if wb_pos == "right" else 8)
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

            # Click outside card closes popup immediately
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

            # Escape closes popup immediately
            key_ctrl = Gtk.EventControllerKey()
            key_ctrl.connect("key-pressed", lambda _c, kv, _kc, _st: (close_popup(), True)[1] if kv == Gdk.KEY_Escape else False)
            win.add_controller(key_ctrl)
            win.connect("close-request", lambda *_: (self._cleanup(), False)[1])

            # Build requested panel body
            if panel == "wifi":
                self._build_wifi(card, close_popup, spawn_detached)
            elif panel == "bluetooth":
                self._build_bluetooth(card, close_popup, spawn_detached)
            elif panel == "sound":
                self._build_sound(card, close_popup, spawn_detached)
            elif panel == "battery":
                self._build_battery(card, close_popup, spawn_detached)
            elif panel == "sysmon":
                self._build_sysmon(card, close_popup)
            elif panel == "notifications":
                self._build_notifications(card, close_popup, spawn_detached)

            backdrop.append(card)
            win.set_child(backdrop)
            win.present()

        def _make_header(
            self,
            icon_name: str,
            title: str,
            subtitle: str = "",
        ) -> tuple[Gtk.Box, Gtk.Label]:
            hdr = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            ico_box = Gtk.CenterBox()
            ico_box.set_size_request(28, 28)
            ico_box.add_css_class("pee-icon-badge-accent")
            ico = Gtk.Image.new_from_icon_name(icon_name)
            ico.set_pixel_size(15)
            ico_box.set_center_widget(ico)
            hdr.append(ico_box)

            tcol = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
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

        # ── 1. Wi-Fi Popup ────────────────────────────────────────────────────
        def _build_wifi(self, card: Gtk.Box, close_popup: Any, spawn_detached: Any) -> None:
            hdr, sub_lbl = self._make_header("network-wireless-symbolic", "Wi-Fi", "Scanning networks...")
            scan_btn = Gtk.Button(icon_name="view-refresh-symbolic", tooltip_text="Rescan networks")
            scan_btn.add_css_class("bar-popup-icon-btn")
            wifi_sw = Gtk.Switch()
            wifi_sw.set_valign(Gtk.Align.CENTER)
            hdr.append(scan_btn)
            hdr.append(wifi_sw)
            card.append(hdr)

            status_lbl = Gtk.Label(label="", xalign=0)
            status_lbl.add_css_class("bar-popup-sub")
            status_lbl.set_visible(False)
            card.append(status_lbl)

            scroll = Gtk.ScrolledWindow()
            scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
            scroll.set_min_content_height(210)
            scroll.set_max_content_height(280)
            net_list = Gtk.ListBox()
            net_list.set_selection_mode(Gtk.SelectionMode.NONE)
            net_list.add_css_class("bar-popup-list")
            scroll.set_child(net_list)
            card.append(scroll)

            # Inline password bar (shown only when connecting to a new secured SSID)
            pw_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
            pw_box.set_visible(False)
            pw_entry = Gtk.PasswordEntry()
            pw_entry.set_hexpand(True)
            pw_entry.set_property("placeholder-text", "Wi-Fi password...")
            pw_entry.add_css_class("bar-popup-entry")
            pw_go = Gtk.Button(label="Connect")
            pw_go.add_css_class("bar-popup-icon-btn")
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
                if not data["available"]:
                    sub_lbl.set_label("NetworkManager (nmcli) not installed")
                    sub_lbl.set_visible(True)
                    return

                syncing_sw[0] = True
                wifi_sw.set_active(bool(data["enabled"]))
                syncing_sw[0] = False

                act = data.get("active")
                if not data["enabled"]:
                    sub_lbl.set_label("Wi-Fi is turned off")
                elif act:
                    ip_part = f" • {data['ip']}" if data.get("ip") else ""
                    sub_lbl.set_label(f"{act['ssid']} ({act['signal']}%){ip_part}")
                else:
                    sub_lbl.set_label("Not connected")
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
                    btn.add_css_class("bar-popup-icon-btn")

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

            footer = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
            adv_btn = Gtk.Button(label="Advanced Network Editor")
            adv_btn.set_hexpand(True)
            adv_btn.add_css_class("bar-popup-action-tile")
            adv_btn.connect("clicked", lambda *_: (close_popup(), spawn_detached(["nm-connection-editor"] if shutil.which("nm-connection-editor") else ["pee-terminal", "-e", "nmtui"])))
            footer.append(adv_btn)
            card.append(footer)

        # ── 2. Bluetooth Popup ────────────────────────────────────────────────
        def _build_bluetooth(self, card: Gtk.Box, close_popup: Any, spawn_detached: Any) -> None:
            hdr, sub_lbl = self._make_header("bluetooth-active-symbolic", "Bluetooth", "Loading devices...")
            scan_btn = Gtk.Button(icon_name="view-refresh-symbolic", tooltip_text="Scan for Bluetooth devices (6s)")
            scan_btn.add_css_class("bar-popup-icon-btn")
            bt_sw = Gtk.Switch()
            bt_sw.set_valign(Gtk.Align.CENTER)
            hdr.append(scan_btn)
            hdr.append(bt_sw)
            card.append(hdr)

            status_lbl = Gtk.Label(label="", xalign=0)
            status_lbl.add_css_class("bar-popup-sub")
            status_lbl.set_visible(False)
            card.append(status_lbl)

            scroll = Gtk.ScrolledWindow()
            scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
            scroll.set_min_content_height(200)
            scroll.set_max_content_height(280)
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
                    if dev["battery"] is not None:
                        meta += f" • {dev['battery']}%"
                    mlbl = Gtk.Label(label=meta, xalign=0)
                    mlbl.add_css_class("bar-popup-sub")
                    col.append(mlbl)
                    rbox.append(col)

                    btn = Gtk.Button(label="Disconnect" if dev["connected"] else ("Connect" if dev["paired"] else "Pair"))
                    btn.add_css_class("bar-popup-icon-btn")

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

            adv_btn = Gtk.Button(label="Open Bluetooth Manager")
            adv_btn.add_css_class("bar-popup-action-tile")
            adv_btn.connect("clicked", lambda *_: (close_popup(), spawn_detached(["blueman-manager"] if shutil.which("blueman-manager") else ["pee-terminal", "-e", "bluetoothctl"])))
            card.append(adv_btn)

        # ── 3. Sound / Audio Popup ────────────────────────────────────────────
        def _build_sound(self, card: Gtk.Box, close_popup: Any, spawn_detached: Any) -> None:
            data = read_audio_state()
            hdr, _ = self._make_header("audio-volume-high-symbolic", "Sound & Audio", "PipeWire / WirePlumber")
            card.append(hdr)

            # Output volume card
            out_sec = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
            out_sec.add_css_class("bar-popup-section")
            out_top = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            out_mute = Gtk.Button(icon_name="audio-volume-muted-symbolic" if data["out_muted"] else "audio-volume-high-symbolic")
            out_mute.add_css_class("bar-popup-icon-btn")
            out_lbl = Gtk.Label(label="Output Volume", xalign=0)
            out_lbl.set_hexpand(True)
            out_val = Gtk.Label(label="Muted" if data["out_muted"] else f"{data['out_vol']}%")
            out_val.add_css_class("pee-value-pill")
            out_top.append(out_mute)
            out_top.append(out_lbl)
            out_top.append(out_val)
            out_sec.append(out_top)

            out_scale = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, 0, 100, 1)
            out_scale.set_draw_value(False)
            out_scale.add_css_class("bar-popup-scale")
            out_scale.set_value(min(100, data["out_vol"]))
            out_sec.append(out_scale)

            muted_state = [bool(data["out_muted"]), bool(data["in_muted"])]

            def on_out_vol(sc: Gtk.Scale) -> None:
                pct = int(round(sc.get_value()))
                out_val.set_label(f"{pct}%")
                if shutil.which("wpctl"):
                    subprocess.Popen(["wpctl", "set-volume", "-l", "1.0", "@DEFAULT_AUDIO_SINK@", f"{pct}%"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

            def on_out_mute(*_a: Any) -> None:
                muted_state[0] = not muted_state[0]
                out_mute.set_icon_name("audio-volume-muted-symbolic" if muted_state[0] else "audio-volume-high-symbolic")
                out_val.set_label("Muted" if muted_state[0] else f"{int(round(out_scale.get_value()))}%")
                if shutil.which("wpctl"):
                    subprocess.Popen(["wpctl", "set-mute", "@DEFAULT_AUDIO_SINK@", "toggle"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

            out_scale.connect("value-changed", on_out_vol)
            out_mute.connect("clicked", on_out_mute)
            card.append(out_sec)

            # Output device selector
            if data["sinks"]:
                dev_sec = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
                dev_sec.add_css_class("bar-popup-section")
                dlbl = Gtk.Label(label="Output Device", xalign=0)
                dlbl.add_css_class("bar-popup-sub")
                dev_sec.append(dlbl)
                sink_btns: list[tuple[str, Gtk.Button]] = []
                for s in data["sinks"][:5]:
                    b = Gtk.Button()
                    b.add_css_class("bar-popup-action-tile")
                    if s["active"]:
                        b.add_css_class("bar-popup-item-active")
                    b_lbl = Gtk.Label(label=s["label"], xalign=0)
                    b_lbl.set_ellipsize(3)
                    b.set_child(b_lbl)

                    def _pick_sink(_btn: Gtk.Button, sname: str = s["name"]) -> None:
                        if shutil.which("pactl"):
                            subprocess.Popen(["pactl", "set-default-sink", sname], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                        for nm, ob in sink_btns:
                            if nm == sname:
                                ob.add_css_class("bar-popup-item-active")
                            else:
                                ob.remove_css_class("bar-popup-item-active")

                    b.connect("clicked", _pick_sink)
                    sink_btns.append((s["name"], b))
                    dev_sec.append(b)
                card.append(dev_sec)

            # Microphone volume card
            in_sec = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
            in_sec.add_css_class("bar-popup-section")
            in_top = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            in_mute = Gtk.Button(icon_name="microphone-sensitivity-muted-symbolic" if data["in_muted"] else "audio-input-microphone-symbolic")
            in_mute.add_css_class("bar-popup-icon-btn")
            in_lbl = Gtk.Label(label="Microphone", xalign=0)
            in_lbl.set_hexpand(True)
            in_val = Gtk.Label(label="Muted" if data["in_muted"] else f"{data['in_vol']}%")
            in_val.add_css_class("pee-value-pill")
            in_top.append(in_mute)
            in_top.append(in_lbl)
            in_top.append(in_val)
            in_sec.append(in_top)

            in_scale = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, 0, 100, 1)
            in_scale.set_draw_value(False)
            in_scale.add_css_class("bar-popup-scale")
            in_scale.set_value(min(100, data["in_vol"]))
            in_sec.append(in_scale)

            def on_in_vol(sc: Gtk.Scale) -> None:
                pct = int(round(sc.get_value()))
                in_val.set_label(f"{pct}%")
                if shutil.which("wpctl"):
                    subprocess.Popen(["wpctl", "set-volume", "-l", "1.0", "@DEFAULT_AUDIO_SOURCE@", f"{pct}%"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

            def on_in_mute(*_a: Any) -> None:
                muted_state[1] = not muted_state[1]
                in_mute.set_icon_name("microphone-sensitivity-muted-symbolic" if muted_state[1] else "audio-input-microphone-symbolic")
                in_val.set_label("Muted" if muted_state[1] else f"{int(round(in_scale.get_value()))}%")
                if shutil.which("wpctl"):
                    subprocess.Popen(["wpctl", "set-mute", "@DEFAULT_AUDIO_SOURCE@", "toggle"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

            in_scale.connect("value-changed", on_in_vol)
            in_mute.connect("clicked", on_in_mute)
            card.append(in_sec)

            # Active App Streams (if any playing)
            if data["streams"]:
                app_sec = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
                app_sec.add_css_class("bar-popup-section")
                albl = Gtk.Label(label="App Volumes", xalign=0)
                albl.add_css_class("bar-popup-sub")
                app_sec.append(albl)
                for st in data["streams"][:4]:
                    arow = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
                    nm = Gtk.Label(label=st["name"], xalign=0)
                    nm.set_size_request(96, -1)
                    nm.set_ellipsize(3)
                    sc = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, 0, 100, 2)
                    sc.set_draw_value(False)
                    sc.set_hexpand(True)
                    sc.add_css_class("bar-popup-scale")
                    sc.set_value(st["volume"])
                    sc.connect(
                        "value-changed",
                        lambda s, idx=st["index"]: subprocess.Popen(
                            ["pactl", "set-sink-input-volume", idx, f"{int(round(s.get_value()))}%"],
                            stdout=subprocess.DEVNULL,
                            stderr=subprocess.DEVNULL,
                        )
                        if shutil.which("pactl")
                        else None,
                    )
                    arow.append(nm)
                    arow.append(sc)
                    app_sec.append(arow)
                card.append(app_sec)

            mixer_btn = Gtk.Button(label="Full Audio Mixer")
            mixer_btn.add_css_class("bar-popup-action-tile")
            mixer_btn.connect("clicked", lambda *_: (close_popup(), spawn_detached(["pwvucontrol"] if shutil.which("pwvucontrol") else ["pavucontrol"])))
            card.append(mixer_btn)

        # ── 4. Battery & Power Popup (Battery + cpupower + Lock/Sleep/Restart/Shutdown)
        def _build_battery(self, card: Gtk.Box, close_popup: Any, spawn_detached: Any) -> None:
            bat = read_battery_info()
            gov_info = get_cpu_governor_info()
            cur_prof = str(gov_info.get("inferred_profile") or settings.get("home", {}).get("power_profile", "performance"))

            sub = f"{bat['status']}" + (f" • {bat['time_str']}" if bat["time_str"] else "")
            if bat["watts"] is not None:
                sub += f" • {bat['watts']:.1f} W"
            hdr, _ = self._make_header(
                "battery-good-charging-symbolic" if bat["status"] == "Charging" else "battery-full-symbolic",
                "Battery & Power",
                sub,
            )
            pct_pill = Gtk.Label(label=f"{bat['percent']}%" if bat["present"] else "AC")
            pct_pill.add_css_class("bar-popup-pill")
            pct_pill.set_valign(Gtk.Align.CENTER)
            hdr.append(pct_pill)
            card.append(hdr)

            if bat["present"]:
                bsec = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
                bsec.add_css_class("bar-popup-section")
                pb = Gtk.ProgressBar()
                pb.add_css_class("pee-meter")
                pb.set_fraction(bat["percent"] / 100.0)
                bsec.append(pb)
                card.append(bsec)

            # Power Profile selector (cpupower)
            psec = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
            psec.add_css_class("bar-popup-section")
            ptop = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
            plbl = Gtk.Label(label="Power Profile (cpupower)", xalign=0)
            plbl.set_hexpand(True)
            gov_lbl = Gtk.Label(label=str(gov_info.get("governor", cur_prof)))
            gov_lbl.add_css_class("bar-popup-sub")
            ptop.append(plbl)
            ptop.append(gov_lbl)
            psec.append(ptop)

            seg = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=2)
            seg.add_css_class("pee-seg-group")
            seg.set_homogeneous(True)
            first_btn: Gtk.ToggleButton | None = None
            init_flag = [True]

            for pid, label in (("power-saver", "Saver"), ("balanced", "Balanced"), ("performance", "Performance")):
                tb = Gtk.ToggleButton(label=label)
                tb.add_css_class("pee-seg-btn-compact")
                if first_btn is None:
                    first_btn = tb
                else:
                    tb.set_group(first_btn)
                if pid == cur_prof:
                    tb.set_active(True)

                def _on_prof(b: Gtk.ToggleButton, target: str = pid) -> None:
                    if init_flag[0] or not b.get_active():
                        return
                    gov_lbl.set_label(f"Switching to {target}...")
                    threading.Thread(
                        target=lambda: (
                            subprocess.run(["pee-perf", "set-profile", target], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL),
                            GLib.idle_add(lambda: (gov_lbl.set_label(str(get_cpu_governor_info().get("governor", target))), False)[1]),
                        ),
                        daemon=True,
                    ).start()

                tb.connect("toggled", _on_prof)
                seg.append(tb)

            init_flag[0] = False
            psec.append(seg)
            card.append(psec)

            # Power actions grid: Lock Screen, Sleep, Restart, Shutdown
            asec = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
            asec.add_css_class("bar-popup-section")
            albl = Gtk.Label(label="Power Actions", xalign=0)
            albl.add_css_class("bar-popup-sub")
            asec.append(albl)

            grid = Gtk.Grid(column_spacing=6, row_spacing=6)
            grid.set_column_homogeneous(True)
            power_actions = [
                ("Lock Screen", "system-lock-screen-symbolic", ["hyprlock"], False, 0, 0),
                ("Sleep", "weather-clear-night-symbolic", ["systemctl", "suspend"], False, 1, 0),
                ("Restart", "system-reboot-symbolic", ["systemctl", "reboot"], False, 0, 1),
                ("Shutdown", "system-shutdown-symbolic", ["systemctl", "poweroff"], True, 1, 1),
            ]
            for label, icon, cmd, danger, col, row in power_actions:
                btn = Gtk.Button()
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

            asec.append(grid)
            card.append(asec)

        # ── 5. Shared System Monitor Popup (CPU + GPU + RAM all open this) ────
        def _build_sysmon(self, card: Gtk.Box, close_popup: Any) -> None:
            _ = close_popup
            hdr, sub_lbl = self._make_header("computer-symbolic", "System Monitor", "CPU • GPU • Memory")
            card.append(hdr)

            def _make_metric_row(icon: str, title: str) -> tuple[Gtk.Box, Gtk.Label, Gtk.Label, Gtk.ProgressBar]:
                sec = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=5)
                sec.add_css_class("bar-popup-section")
                top = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
                top.append(Gtk.Image.new_from_icon_name(icon))
                tl = Gtk.Label(label=title, xalign=0)
                tl.set_hexpand(True)
                vl = Gtk.Label(label="--%")
                vl.add_css_class("pee-value-pill")
                top.append(tl)
                top.append(vl)
                sec.append(top)
                pb = Gtk.ProgressBar()
                pb.add_css_class("pee-meter")
                sec.append(pb)
                dl = Gtk.Label(label="", xalign=0)
                dl.add_css_class("bar-popup-sub")
                sec.append(dl)
                return sec, vl, dl, pb

            cpu_sec, cpu_val, cpu_det, cpu_bar = _make_metric_row("power-profile-performance-symbolic", "CPU Usage")
            gpu_sec, gpu_val, gpu_det, gpu_bar = _make_metric_row("video-display-symbolic", "GPU Usage")
            ram_sec, ram_val, ram_det, ram_bar = _make_metric_row("drive-harddisk-symbolic", "Memory & ZRAM")
            card.append(cpu_sec)
            card.append(gpu_sec)
            card.append(ram_sec)

            proc_sec = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
            proc_sec.add_css_class("bar-popup-section")
            plbl = Gtk.Label(label="Top Processes", xalign=0)
            plbl.add_css_class("bar-popup-sub")
            proc_sec.append(plbl)
            proc_list = Gtk.ListBox()
            proc_list.set_selection_mode(Gtk.SelectionMode.NONE)
            proc_list.add_css_class("bar-popup-list")
            proc_sec.append(proc_list)
            card.append(proc_sec)

            prev_cpu = list(read_cpu_stat_sample())
            first_sample = [True]

            def refresh_metrics() -> bool:
                idle, total = read_cpu_stat_sample()
                raw_dt = total - prev_cpu[1]
                d_idle = max(0, idle - prev_cpu[0])
                prev_cpu[0], prev_cpu[1] = idle, total
                if raw_dt <= 0:
                    cpu_pct = 0.0
                else:
                    cpu_pct = max(0.0, min(100.0, (1.0 - d_idle / raw_dt) * 100.0))
                mhz, temp_c = read_cpu_freq_and_temp()
                gov = str(get_cpu_governor_info().get("governor", ""))

                cpu_val.set_label("..." if (first_sample[0] and raw_dt <= 0) else f"{cpu_pct:.0f}%")
                cpu_bar.set_fraction(cpu_pct / 100.0)
                first_sample[0] = False
                cd_parts = []
                if mhz:
                    cd_parts.append(f"{mhz} MHz")
                if temp_c is not None:
                    cd_parts.append(f"{temp_c:.0f}°C")
                if gov:
                    cd_parts.append(gov)
                cpu_det.set_label(" • ".join(cd_parts) or "Live CPU telemetry")

                gpu = read_gpu_info()
                gpu_val.set_label(f"{gpu['percent']}%" if gpu["available"] else "--")
                gpu_bar.set_fraction((gpu["percent"] / 100.0) if gpu["available"] else 0.0)
                g_det = f"{gpu['name']} • {gpu['detail']}"
                if gpu.get("temp") is not None:
                    g_det += f" • {gpu['temp']:.0f}°C"
                gpu_det.set_label(g_det)

                mem = read_memory_info()
                ram_val.set_label(f"{mem['ram_pct']:.0f}%")
                ram_bar.set_fraction(mem["ram_pct"] / 100.0)
                swap_part = f" • ZRAM/Swap {mem['swap_used']:.1f}/{mem['swap_total']:.1f} GiB" if mem["swap_total"] > 0.01 else ""
                ram_det.set_label(f"{mem['ram_used']:.1f} / {mem['ram_total']:.1f} GiB{swap_part}")

                sub_lbl.set_label(f"CPU {cpu_pct:.0f}% • GPU {gpu['percent'] if gpu['available'] else '--'}% • RAM {mem['ram_pct']:.0f}%")

                while (c := proc_list.get_first_child()) is not None:
                    proc_list.remove(c)
                for pr in read_top_processes(5):
                    r = Gtk.ListBoxRow()
                    hb = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
                    nm = Gtk.Label(label=pr["name"], xalign=0)
                    nm.set_hexpand(True)
                    nm.set_ellipsize(3)
                    st = Gtk.Label(label=f"{pr['cpu']}% CPU • {pr['mem']}% RAM")
                    st.add_css_class("bar-popup-sub")
                    kbtn = Gtk.Button(icon_name="window-close-symbolic", tooltip_text=f"End {pr['name']} (PID {pr['pid']})")
                    kbtn.add_css_class("bar-popup-icon-btn")
                    kbtn.connect(
                        "clicked",
                        lambda _b, pid=pr["pid"]: (
                            subprocess.run(["kill", "-TERM", pid], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL),
                            refresh_metrics(),
                        ),
                    )
                    hb.append(nm)
                    hb.append(st)
                    hb.append(kbtn)
                    r.set_child(hb)
                    proc_list.append(r)
                return True

            refresh_metrics()
            self.timers.append(GLib.timeout_add(120, lambda: (refresh_metrics(), False)[1]))
            self.timers.append(GLib.timeout_add(1500, refresh_metrics))

        # ── 6. Right-Side Notification Center Popup (Off / DND / Sleep / Disable)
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
            clear_btn.add_css_class("bar-popup-icon-btn")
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

            # Quiet Mode Strip: Off | DND | Sleep | Disable
            msec = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=7)
            msec.add_css_class("bar-popup-section")
            mlbl = Gtk.Label(label="Notification Mode", xalign=0)
            mlbl.add_css_class("bar-popup-sub")
            msec.append(mlbl)

            mode_desc = {
                "off": "Active — all notification banners enabled",
                "dnd": "Do Not Disturb — popups silenced",
                "sleep": f"Sleep Mode — quiet during {notif.get('sleep_start', '23:00')}–{notif.get('sleep_end', '07:00')}",
                "disabled": "Disabled — all desktop notifications muted",
            }
            desc_lbl = Gtk.Label(label=mode_desc.get(cur_mode, mode_desc["off"]), xalign=0)
            desc_lbl.add_css_class("bar-popup-sub")
            desc_lbl.set_wrap(True)

            seg = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=2)
            seg.add_css_class("pee-seg-group")
            seg.set_homogeneous(True)
            first_tb: Gtk.ToggleButton | None = None
            init_flag = [True]

            for mid, label in (("off", "Off"), ("dnd", "DND"), ("sleep", "Sleep"), ("disabled", "Disable")):
                tb = Gtk.ToggleButton(label=label)
                tb.add_css_class("pee-seg-btn-compact")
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
            msec.append(seg)
            msec.append(desc_lbl)
            card.append(msec)

            # Quick System Alert Filters
            fsec = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
            fsec.add_css_class("bar-popup-section")
            flbl = Gtk.Label(label="Quick Alert Filters", xalign=0)
            flbl.add_css_class("bar-popup-sub")
            fsec.append(flbl)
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

            # Footer actions
            fgrid = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
            fgrid.set_homogeneous(True)
            hist_btn = Gtk.Button(label="SwayNC History")
            hist_btn.add_css_class("bar-popup-action-tile")
            hist_btn.connect(
                "clicked",
                lambda *_: (
                    close_popup(),
                    spawn_detached(["swaync-client", "-t", "-sw"]) if shutil.which("swaync-client") else None,
                ),
            )
            cfg_btn = Gtk.Button(label="Settings")
            cfg_btn.add_css_class("bar-popup-action-tile")
            cfg_btn.connect("clicked", lambda *_: (close_popup(), spawn_detached(["pee-settings", "--page", "notifications"])))
            fgrid.append(hist_btn)
            fgrid.append(cfg_btn)
            card.append(fgrid)

    app = BarPopupApp()
    return app.run(None)
