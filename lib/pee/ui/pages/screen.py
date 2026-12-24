"""Screen settings page: Monitors, Resolution/Hz/Scale/VRR, Night Light Schedule, Recording & Screenshot."""

from __future__ import annotations

import json
import shutil
import subprocess
from typing import Any, Callable

import gi  # type: ignore

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gtk  # type: ignore


def _detect_monitors() -> list[dict[str, Any]]:
    if shutil.which("hyprctl"):
        try:
            out = subprocess.check_output(["hyprctl", "monitors", "all", "-j"], text=True, stderr=subprocess.DEVNULL, timeout=3)
            data = json.loads(out)
            if isinstance(data, list) and data:
                return data
        except Exception:
            pass
    return [
        {
            "name": "eDP-1",
            "width": 1920,
            "height": 1080,
            "refreshRate": 60.0,
            "scale": 1.0,
            "x": 0,
            "y": 0,
            "transform": 0,
            "vrr": False,
            "availableModes": ["1920x1080@60.00Hz", "1920x1080@144.00Hz", "2560x1440@144.00Hz", "1280x720@60.00Hz"],
        }
    ]


def build_screen_page(
    settings: dict[str, Any],
    mark_dirty: Callable[[], None],
    notify_toast: Callable[[str], None],
    window: Gtk.Window,
) -> Gtk.Widget:
    page = Adw.PreferencesPage(title="Screen", icon_name="video-display-symbolic")
    screen = settings["screen"]
    monitors_cfg = screen.setdefault("monitors", {})

    # ── 1. Display & Monitor Layout ───────────────────────────────────────────
    mon_group = Adw.PreferencesGroup(
        title="Display & Monitors",
        description="Configure resolution, refresh rate, scale, rotation, and VRR (Adaptive Sync).",
    )
    detected = _detect_monitors()
    mon_names = [str(m.get("name", "eDP-1")) for m in detected]

    mon_picker = Adw.ComboRow(title="Monitor", model=Gtk.StringList.new(mon_names))
    mon_group.add(mon_picker)

    common_res = ["preferred", "3840x2160", "2560x1440", "1920x1080", "1600x900", "1366x768", "1280x720"]
    res_row = Adw.ComboRow(title="Resolution", model=Gtk.StringList.new(common_res))
    mon_group.add(res_row)

    hz_vals = ["", "60", "75", "100", "120", "144", "165", "240"]
    hz_labels = ["Auto", "60 Hz", "75 Hz", "100 Hz", "120 Hz", "144 Hz", "165 Hz", "240 Hz"]
    hz_row = Adw.ComboRow(title="Refresh Rate", model=Gtk.StringList.new(hz_labels))
    mon_group.add(hz_row)

    scale_adj = Gtk.Adjustment(value=1.0, lower=0.5, upper=3.0, step_increment=0.25)
    scale_row = Adw.SpinRow(title="Display Scale", adjustment=scale_adj, digits=2)
    mon_group.add(scale_row)

    pos_row = Adw.EntryRow(title="Position (e.g. auto, 0x0, 1920x0)", text="auto")
    mon_group.add(pos_row)

    rot_labels = ["Normal (0°)", "90°", "180°", "270°"]
    rot_row = Adw.ComboRow(title="Rotation", model=Gtk.StringList.new(rot_labels))
    mon_group.add(rot_row)

    vrr_row = Adw.SwitchRow(title="Adaptive Sync (VRR / FreeSync / G-Sync)", active=False)
    mon_group.add(vrr_row)

    loading_mon = [False]

    def load_selected_monitor() -> None:
        loading_mon[0] = True
        idx = mon_picker.get_selected()
        m_info = detected[idx]
        m_name = mon_names[idx]
        saved = monitors_cfg.get(m_name, {})

        res_val = str(saved.get("resolution", f"{m_info.get('width', 1920)}x{m_info.get('height', 1080)}"))
        if res_val not in common_res:
            res_val = "preferred"
        res_row.set_selected(common_res.index(res_val))

        hz_val = str(saved.get("refresh", ""))
        hz_row.set_selected(hz_vals.index(hz_val) if hz_val in hz_vals else 0)
        raw_scale = saved.get("scale", "auto")
        scale_row.set_value(float(raw_scale) if str(raw_scale) not in ("auto", "") else float(m_info.get("scale", 1.0)))
        pos_row.set_text(str(saved.get("position", "auto")))
        rot_row.set_selected(int(saved.get("transform", m_info.get("transform", 0))) % 4)
        vrr_row.set_active(bool(saved.get("vrr", m_info.get("vrr", False))))
        loading_mon[0] = False

    def save_selected_monitor(*_args: Any) -> None:
        if loading_mon[0]:
            return
        m_name = mon_names[mon_picker.get_selected()]
        monitors_cfg[m_name] = {
            "resolution": common_res[res_row.get_selected()],
            "refresh": hz_vals[hz_row.get_selected()],
            "scale": round(scale_row.get_value(), 2),
            "position": pos_row.get_text().strip() or "auto",
            "transform": rot_row.get_selected(),
            "vrr": vrr_row.get_active(),
            "disabled": False,
        }
        mark_dirty()

    load_selected_monitor()
    mon_picker.connect("notify::selected", lambda *_: load_selected_monitor())
    res_row.connect("notify::selected", save_selected_monitor)
    hz_row.connect("notify::selected", save_selected_monitor)
    scale_row.connect("notify::value", save_selected_monitor)
    pos_row.connect("changed", save_selected_monitor)
    rot_row.connect("notify::selected", save_selected_monitor)
    vrr_row.connect("notify::active", save_selected_monitor)
    page.add(mon_group)

    # ── 2. Blue Light Filter (hyprsunset) & Automatic Schedule ────────────────
    nl = screen["nightlight"]
    nl_group = Adw.PreferencesGroup(
        title="Blue Light Filter (Night Light)",
        description="Reduces blue light using hyprsunset. Can also be toggled quickly right from Waybar.",
    )
    nl_sw = Adw.SwitchRow(title="Enable Blue Light Filter Now", active=bool(nl.get("enabled", False)))
    nl_sw.connect("notify::active", lambda r, *_: (nl.__setitem__("enabled", r.get_active()), mark_dirty()))
    nl_group.add(nl_sw)

    temp_adj = Gtk.Adjustment(value=int(nl.get("temperature", 4200)), lower=2200, upper=6500, step_increment=100)
    temp_row = Adw.SpinRow(title="Color Temperature (Kelvin)", subtitle="Lower values are warmer (e.g. 4000K)", adjustment=temp_adj)
    temp_row.connect("notify::value", lambda r, *_: (nl.__setitem__("temperature", int(r.get_value())), mark_dirty()))
    nl_group.add(temp_row)

    sched_sw = Adw.SwitchRow(
        title="Automatic Blue Light Schedule",
        subtitle="Automatically enables the blue light filter between Start and End times",
        active=bool(nl.get("schedule_enabled", True)),
    )
    sched_sw.connect("notify::active", lambda r, *_: (nl.__setitem__("schedule_enabled", r.get_active()), mark_dirty()))
    nl_group.add(sched_sw)

    start_row = Adw.EntryRow(title="Start Time (24h HH:MM)", text=str(nl.get("start_time", "20:00")))
    start_row.connect("changed", lambda r: (nl.__setitem__("start_time", r.get_text().strip()), mark_dirty()))
    nl_group.add(start_row)

    end_row = Adw.EntryRow(title="End Time (24h HH:MM)", text=str(nl.get("end_time", "06:00")))
    end_row.connect("changed", lambda r: (nl.__setitem__("end_time", r.get_text().strip()), mark_dirty()))
    nl_group.add(end_row)
    page.add(nl_group)

    # ── 3. Screen Recording (Ctrl + Alt + R) ──────────────────────────────────
    rec = screen["recording"]
    rec_group = Adw.PreferencesGroup(
        title="Screen Recording (Ctrl + Alt + R)",
        description="Uses GPU Screen Recorder (near-zero CPU hit on low-end & high-end PCs) with wf-recorder fallback.",
    )
    backends = ["auto", "gpu-screen-recorder", "wf-recorder"]
    backend_labels = ["Auto (GPU Screen Recorder → wf-recorder)", "GPU Screen Recorder", "wf-recorder"]
    b_row = Adw.ComboRow(title="Recording Engine", model=Gtk.StringList.new(backend_labels))
    cur_b = str(rec.get("backend", "auto"))
    b_row.set_selected(backends.index(cur_b) if cur_b in backends else 0)
    b_row.connect("notify::selected", lambda r, *_: (rec.__setitem__("backend", backends[r.get_selected()]), mark_dirty()))
    rec_group.add(b_row)

    mic_sw = Adw.SwitchRow(title="Record Microphone", subtitle="Mix your microphone into screen recordings", active=bool(rec.get("record_mic", False)))
    mic_sw.connect("notify::active", lambda r, *_: (rec.__setitem__("record_mic", r.get_active()), mark_dirty()))
    rec_group.add(mic_sw)

    sys_audio_sw = Adw.SwitchRow(title="Record System Audio", active=bool(rec.get("record_system_audio", True)))
    sys_audio_sw.connect("notify::active", lambda r, *_: (rec.__setitem__("record_system_audio", r.get_active()), mark_dirty()))
    rec_group.add(sys_audio_sw)

    fps_vals = [30, 60]
    fps_row = Adw.ComboRow(title="Framerate", model=Gtk.StringList.new(["30 FPS", "60 FPS"]))
    fps_row.set_selected(1 if int(rec.get("fps", 60)) >= 60 else 0)
    fps_row.connect("notify::selected", lambda r, *_: (rec.__setitem__("fps", fps_vals[r.get_selected()]), mark_dirty()))
    rec_group.add(fps_row)

    qual_vals = ["medium", "high", "very_high"]
    qual_row = Adw.ComboRow(title="Video Quality", model=Gtk.StringList.new(["Medium", "High", "Very High"]))
    cur_q = str(rec.get("quality", "high"))
    qual_row.set_selected(qual_vals.index(cur_q) if cur_q in qual_vals else 1)
    qual_row.connect("notify::selected", lambda r, *_: (rec.__setitem__("quality", qual_vals[r.get_selected()]), mark_dirty()))
    rec_group.add(qual_row)

    rec_dir_row = Adw.EntryRow(title="Recordings Folder", text=str(rec.get("output_dir", "")))
    rec_dir_row.connect("changed", lambda r: (rec.__setitem__("output_dir", r.get_text()), mark_dirty()))
    rec_group.add(rec_dir_row)
    page.add(rec_group)

    # ── 4. Screenshot Behavior (Super + Print) ────────────────────────────────
    sc = screen["screenshot"]
    sc_group = Adw.PreferencesGroup(
        title="Screenshot Behavior (Super + Print)",
        description="Powered by native grim + slurp + wl-clipboard.",
    )
    modes = ["full", "active", "region"]
    mode_labels = ["Full Desktop", "Active Application Only", "Region (Click, Hold & Release)"]
    mode_row = Adw.ComboRow(title="Capture Mode", model=Gtk.StringList.new(mode_labels))
    cur_m = str(sc.get("mode", "region"))
    mode_row.set_selected(modes.index(cur_m) if cur_m in modes else 2)
    mode_row.connect("notify::selected", lambda r, *_: (sc.__setitem__("mode", modes[r.get_selected()]), mark_dirty()))
    sc_group.add(mode_row)

    clip_sw = Adw.SwitchRow(
        title="Copy to Clipboard",
        subtitle="Can be toggled independently from Save to File",
        active=bool(sc.get("copy_to_clipboard", True)),
    )
    clip_sw.connect("notify::active", lambda r, *_: (sc.__setitem__("copy_to_clipboard", r.get_active()), mark_dirty()))
    sc_group.add(clip_sw)

    file_sw = Adw.SwitchRow(
        title="Save to File",
        subtitle="Can be toggled independently from Copy to Clipboard",
        active=bool(sc.get("save_to_file", True)),
    )
    file_sw.connect("notify::active", lambda r, *_: (sc.__setitem__("save_to_file", r.get_active()), mark_dirty()))
    sc_group.add(file_sw)

    satty_sw = Adw.SwitchRow(
        title="Open Lightweight Annotator (Satty) After Capture",
        active=bool(sc.get("open_annotator", False)),
    )
    satty_sw.connect("notify::active", lambda r, *_: (sc.__setitem__("open_annotator", r.get_active()), mark_dirty()))
    sc_group.add(satty_sw)

    sc_dir_row = Adw.EntryRow(title="Screenshots Folder", text=str(sc.get("output_dir", "")))
    sc_dir_row.connect("changed", lambda r: (sc.__setitem__("output_dir", r.get_text()), mark_dirty()))
    sc_group.add(sc_dir_row)
    page.add(sc_group)

    return page
