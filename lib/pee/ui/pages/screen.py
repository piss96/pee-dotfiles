"""Display & Capture settings page: 3 clean pill tabs (Display & Night Light | Screenshots | Recording)."""

from __future__ import annotations

import json
import shutil
import subprocess
from typing import Any, Callable

import gi  # type: ignore

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gtk  # type: ignore

from ..widgets import add_row_icon, make_page_tabs, make_segmented_control, make_slider_row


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
    _ = (notify_toast, window)
    screen = settings["screen"]
    monitors_cfg = screen.setdefault("monitors", {})

    # ── Tab 1: Display & Blue Light Filter ────────────────────────────────────
    tab_display = Adw.PreferencesPage(title="Display", icon_name="video-display-symbolic")

    scale_group = Adw.PreferencesGroup(
        title="Global Scaling",
        description="Controls scaling across all apps. Use 1.0× for crisp 1:1 sizing on 1080p–1440p screens.",
    )
    gscale_row = Adw.ActionRow(
        title="Display Scale",
        subtitle="1.0× native default (pick 1.25× or 1.5× for 4K HiDPI displays)",
    )
    add_row_icon(gscale_row, "zoom-original-symbolic", accent=True)

    raw_def_scale = str(screen.get("default_scale", "1")).strip().lower()
    try:
        cur_def_scale = f"{float(raw_def_scale):g}" if raw_def_scale not in ("auto", "") else "auto"
    except ValueError:
        cur_def_scale = "1"
    if cur_def_scale not in ("0.85", "1", "1.25", "1.5", "auto"):
        cur_def_scale = "1"

    mon_group = Adw.PreferencesGroup(title="Monitor")
    detected = _detect_monitors()
    mon_names = [str(m.get("name", "eDP-1")) for m in detected]

    mon_picker = Adw.ComboRow(title="Active Display", model=Gtk.StringList.new(mon_names))
    add_row_icon(mon_picker, "video-display-symbolic", accent=True)
    mon_group.add(mon_picker)

    common_res = ["preferred", "3840x2160", "2560x1440", "1920x1080", "1600x900", "1366x768", "1280x720"]
    res_row = Adw.ComboRow(title="Resolution", model=Gtk.StringList.new(common_res))
    add_row_icon(res_row, "view-fullscreen-symbolic")
    mon_group.add(res_row)

    hz_vals = ["", "60", "75", "100", "120", "144", "165", "240"]
    hz_labels = ["Auto", "60 Hz", "75 Hz", "100 Hz", "120 Hz", "144 Hz", "165 Hz", "240 Hz"]
    hz_row = Adw.ComboRow(title="Refresh Rate", model=Gtk.StringList.new(hz_labels))
    add_row_icon(hz_row, "power-profile-performance-symbolic")
    mon_group.add(hz_row)

    scale_adj = Gtk.Adjustment(value=1.0, lower=0.5, upper=3.0, step_increment=0.05)
    scale_row = Adw.SpinRow(title="Monitor Scale Override", subtitle="Fine-tune this display (0.85 = smaller, 1.00 = native)", adjustment=scale_adj, digits=2)
    add_row_icon(scale_row, "zoom-in-symbolic")
    mon_group.add(scale_row)

    vrr_row = Adw.SwitchRow(title="Adaptive Sync (VRR)", subtitle="FreeSync / G-Sync smooth framerate", active=False)
    add_row_icon(vrr_row, "media-playlist-repeat-symbolic")
    mon_group.add(vrr_row)

    # Rotation & Multi-monitor position tucked cleanly in an expander
    adv_mon = Adw.ExpanderRow(title="Rotation &amp; Multi-Monitor Position", subtitle="Default: Normal (0°) • auto")
    add_row_icon(adv_mon, "object-rotate-right-symbolic")
    rot_labels = ["Normal (0°)", "90°", "180°", "270°"]
    rot_row = Adw.ComboRow(title="Orientation", model=Gtk.StringList.new(rot_labels))
    adv_mon.add_row(rot_row)

    pos_row = Adw.EntryRow(title="Position (e.g. auto, 0x0, 1920x0)", text="auto")
    adv_mon.add_row(pos_row)
    mon_group.add(adv_mon)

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
        raw_scale = saved.get("scale", screen.get("default_scale", "1"))
        if str(raw_scale).strip().lower() in ("auto", ""):
            scale_val = float(m_info.get("scale", 1.0))
        else:
            try:
                scale_val = float(raw_scale)
            except (TypeError, ValueError):
                scale_val = 1.0
        scale_row.set_value(scale_val)
        pos_val = str(saved.get("position", "auto"))
        rot_idx = int(saved.get("transform", m_info.get("transform", 0))) % 4
        pos_row.set_text(pos_val)
        rot_row.set_selected(rot_idx)
        adv_mon.set_subtitle(f"{rot_labels[rot_idx]} • {pos_val}")
        vrr_row.set_active(bool(saved.get("vrr", m_info.get("vrr", False))))
        loading_mon[0] = False

    def on_global_scale_change(val: str) -> None:
        screen["default_scale"] = val
        # Sync any saved per-monitor overrides so clicking a global preset always takes effect
        parsed: str | float = val if val == "auto" else float(val)
        for cfg in monitors_cfg.values():
            if isinstance(cfg, dict):
                cfg["scale"] = parsed
        load_selected_monitor()
        mark_dirty()

    gscale_seg = make_segmented_control(
        [("0.85", "0.85×"), ("1", "1.0×"), ("1.25", "1.25×"), ("1.5", "1.5×"), ("auto", "Auto")],
        cur_def_scale,
        on_global_scale_change,
        compact=True,
    )
    gscale_row.add_suffix(gscale_seg)
    scale_group.add(gscale_row)
    tab_display.add(scale_group)

    def save_selected_monitor(*_args: Any) -> None:
        if loading_mon[0]:
            return
        m_name = mon_names[mon_picker.get_selected()]
        pos_val = pos_row.get_text().strip() or "auto"
        rot_idx = rot_row.get_selected()
        adv_mon.set_subtitle(f"{rot_labels[rot_idx]} • {pos_val}")
        monitors_cfg[m_name] = {
            "resolution": common_res[res_row.get_selected()],
            "refresh": hz_vals[hz_row.get_selected()],
            "scale": round(scale_row.get_value(), 2),
            "position": pos_val,
            "transform": rot_idx,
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
    tab_display.add(mon_group)

    # Blue Light Filter (Night Light)
    nl = screen["nightlight"]
    nl_group = Adw.PreferencesGroup(title="Blue Light Filter", description="Also toggleable anytime from Waybar.")

    nl_sw = Adw.SwitchRow(title="Enable Night Light Now", active=bool(nl.get("enabled", False)))
    add_row_icon(nl_sw, "weather-clear-night-symbolic")
    nl_sw.connect("notify::active", lambda r, *_: (nl.__setitem__("enabled", r.get_active()), mark_dirty()))
    nl_group.add(nl_sw)

    nl_group.add(
        make_slider_row(
            "Warmth (Kelvin)",
            "Lower values reduce more blue light",
            2200,
            6500,
            100,
            int(nl.get("temperature", 4200)),
            lambda v: (nl.__setitem__("temperature", int(round(v))), mark_dirty()),
            fmt=lambda v: f"{int(round(v))} K",
            icon_name="display-brightness-symbolic",
        )
    )

    sched_sw = Adw.SwitchRow(
        title="Automatic Night Schedule",
        subtitle=f"Active between {nl.get('start_time', '20:00')} and {nl.get('end_time', '06:00')}",
        active=bool(nl.get("schedule_enabled", True)),
    )
    add_row_icon(sched_sw, "alarm-symbolic")
    nl_group.add(sched_sw)

    sched_rev = Gtk.Revealer()
    sched_rev.set_transition_type(Gtk.RevealerTransitionType.SLIDE_DOWN)
    sched_rev.set_transition_duration(160)
    sched_rev.set_reveal_child(bool(nl.get("schedule_enabled", True)))

    sched_box = Gtk.ListBox()
    sched_box.set_selection_mode(Gtk.SelectionMode.NONE)
    sched_box.add_css_class("boxed-list")
    sched_box.set_margin_top(6)

    start_row = Adw.EntryRow(title="Start Time (24h HH:MM)", text=str(nl.get("start_time", "20:00")))
    end_row = Adw.EntryRow(title="End Time (24h HH:MM)", text=str(nl.get("end_time", "06:00")))

    def _sync_sched_sub() -> None:
        sched_sw.set_subtitle(f"Active between {nl.get('start_time', '20:00')} and {nl.get('end_time', '06:00')}")

    start_row.connect("changed", lambda r: (nl.__setitem__("start_time", r.get_text().strip()), _sync_sched_sub(), mark_dirty()))
    end_row.connect("changed", lambda r: (nl.__setitem__("end_time", r.get_text().strip()), _sync_sched_sub(), mark_dirty()))
    sched_box.append(start_row)
    sched_box.append(end_row)
    sched_rev.set_child(sched_box)

    sched_sw.connect(
        "notify::active",
        lambda r, *_: (
            nl.__setitem__("schedule_enabled", r.get_active()),
            sched_rev.set_reveal_child(r.get_active()),
            mark_dirty(),
        ),
    )
    nl_group.add(sched_rev)
    tab_display.add(nl_group)

    # ── Tab 2: Screenshots (Super + Print) ────────────────────────────────────
    tab_shot = Adw.PreferencesPage(title="Screenshots", icon_name="applets-screenshooter-symbolic")
    sc = screen["screenshot"]

    sc_group = Adw.PreferencesGroup(title="Screenshot Behavior", description="Shortcut: Super + Print")

    mode_row = Adw.ActionRow(title="Capture Mode", subtitle="Choose what gets captured when pressing Super + Print")
    add_row_icon(mode_row, "applets-screenshooter-symbolic", accent=True)
    mode_seg = make_segmented_control(
        [("region", "Region"), ("active", "Active App"), ("full", "Full Screen")],
        str(sc.get("mode", "region")),
        lambda val: (sc.__setitem__("mode", val), mark_dirty()),
        compact=True,
    )
    mode_row.add_suffix(mode_seg)
    sc_group.add(mode_row)

    clip_sw = Adw.SwitchRow(title="Copy to Clipboard", subtitle="Ready to paste immediately", active=bool(sc.get("copy_to_clipboard", True)))
    add_row_icon(clip_sw, "edit-paste-symbolic")
    clip_sw.connect("notify::active", lambda r, *_: (sc.__setitem__("copy_to_clipboard", r.get_active()), mark_dirty()))
    sc_group.add(clip_sw)

    file_sw = Adw.SwitchRow(title="Save to File", subtitle=str(sc.get("output_dir", "")), active=bool(sc.get("save_to_file", True)))
    add_row_icon(file_sw, "document-save-symbolic")
    file_sw.connect("notify::active", lambda r, *_: (sc.__setitem__("save_to_file", r.get_active()), mark_dirty()))
    sc_group.add(file_sw)

    satty_sw = Adw.SwitchRow(title="Open Annotator After Capture", subtitle="Quickly draw or crop in Satty", active=bool(sc.get("open_annotator", False)))
    add_row_icon(satty_sw, "document-edit-symbolic")
    satty_sw.connect("notify::active", lambda r, *_: (sc.__setitem__("open_annotator", r.get_active()), mark_dirty()))
    sc_group.add(satty_sw)

    sc_dir_exp = Adw.ExpanderRow(title="Output Folder", subtitle=str(sc.get("output_dir", "")))
    add_row_icon(sc_dir_exp, "folder-pictures-symbolic")
    sc_dir_row = Adw.EntryRow(title="Screenshots Folder", text=str(sc.get("output_dir", "")))
    sc_dir_row.connect(
        "changed",
        lambda r: (
            sc.__setitem__("output_dir", r.get_text()),
            sc_dir_exp.set_subtitle(r.get_text()),
            file_sw.set_subtitle(r.get_text()),
            mark_dirty(),
        ),
    )
    sc_dir_exp.add_row(sc_dir_row)
    sc_group.add(sc_dir_exp)
    tab_shot.add(sc_group)

    # ── Tab 3: Screen Recording (Ctrl + Alt + R) ──────────────────────────────
    tab_rec = Adw.PreferencesPage(title="Recording", icon_name="media-record-symbolic")
    rec = screen["recording"]

    rec_group = Adw.PreferencesGroup(title="Screen Recording", description="Shortcut: Ctrl + Alt + R")

    sys_audio_sw = Adw.SwitchRow(title="Record System Audio", subtitle="Capture desktop &amp; game sound", active=bool(rec.get("record_system_audio", True)))
    add_row_icon(sys_audio_sw, "audio-volume-high-symbolic", accent=True)
    sys_audio_sw.connect("notify::active", lambda r, *_: (rec.__setitem__("record_system_audio", r.get_active()), mark_dirty()))
    rec_group.add(sys_audio_sw)

    mic_sw = Adw.SwitchRow(title="Record Microphone", subtitle="Mix voice input into recordings", active=bool(rec.get("record_mic", False)))
    add_row_icon(mic_sw, "audio-input-microphone-symbolic")
    mic_sw.connect("notify::active", lambda r, *_: (rec.__setitem__("record_mic", r.get_active()), mark_dirty()))
    rec_group.add(mic_sw)

    fps_row = Adw.ActionRow(title="Framerate")
    add_row_icon(fps_row, "camera-video-symbolic")
    fps_seg = make_segmented_control(
        [("30", "30 FPS"), ("60", "60 FPS")],
        "60" if int(rec.get("fps", 60)) >= 60 else "30",
        lambda v: (rec.__setitem__("fps", int(v)), mark_dirty()),
        compact=True,
    )
    fps_row.add_suffix(fps_seg)
    rec_group.add(fps_row)

    qual_row = Adw.ActionRow(title="Video Quality")
    add_row_icon(qual_row, "emblem-default-symbolic")
    qual_seg = make_segmented_control(
        [("medium", "Medium"), ("high", "High"), ("very_high", "Ultra")],
        str(rec.get("quality", "high")),
        lambda v: (rec.__setitem__("quality", v), mark_dirty()),
        compact=True,
    )
    qual_row.add_suffix(qual_seg)
    rec_group.add(qual_row)

    rec_adv = Adw.ExpanderRow(title="Recording Engine &amp; Output Folder", subtitle=str(rec.get("output_dir", "")))
    add_row_icon(rec_adv, "folder-videos-symbolic")

    backends = ["auto", "gpu-screen-recorder", "wf-recorder"]
    backend_labels = ["Auto (GPU Screen Recorder → wf-recorder)", "GPU Screen Recorder", "wf-recorder"]
    b_row = Adw.ComboRow(title="Engine", model=Gtk.StringList.new(backend_labels))
    cur_b = str(rec.get("backend", "auto"))
    b_row.set_selected(backends.index(cur_b) if cur_b in backends else 0)
    b_row.connect("notify::selected", lambda r, *_: (rec.__setitem__("backend", backends[r.get_selected()]), mark_dirty()))
    rec_adv.add_row(b_row)

    rec_dir_row = Adw.EntryRow(title="Recordings Folder", text=str(rec.get("output_dir", "")))
    rec_dir_row.connect(
        "changed",
        lambda r: (rec.__setitem__("output_dir", r.get_text()), rec_adv.set_subtitle(r.get_text()), mark_dirty()),
    )
    rec_adv.add_row(rec_dir_row)
    rec_group.add(rec_adv)
    tab_rec.add(rec_group)

    return make_page_tabs(
        [
            ("display", "Display", "video-display-symbolic", tab_display),
            ("screenshots", "Screenshots", "applets-screenshooter-symbolic", tab_shot),
            ("recording", "Recording", "media-record-symbolic", tab_rec),
        ],
        initial_tab="display",
    )
