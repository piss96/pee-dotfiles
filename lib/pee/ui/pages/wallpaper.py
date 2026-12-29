"""Wallpaper settings page: Clean 2-tab view (Wallpapers & Greeter | Live Wallpaper Behavior)."""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path
from typing import Any, Callable

import gi  # type: ignore

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gio, Gtk  # type: ignore

from ..widgets import add_row_icon, make_page_tabs, make_segmented_control, make_slider_row


def _get_running_hypr_classes() -> list[str]:
    if not shutil.which("hyprctl"):
        return []
    try:
        out = subprocess.check_output(["hyprctl", "clients", "-j"], text=True, stderr=subprocess.DEVNULL, timeout=2)
        clients = json.loads(out)
        return sorted({str(c.get("class") or "").strip() for c in clients if c.get("class")})
    except Exception:
        return []


def build_wallpaper_page(
    settings: dict[str, Any],
    mark_dirty: Callable[[], None],
    notify_toast: Callable[[str], None],
    window: Gtk.Window,
) -> Gtk.Widget:
    wp = settings["wallpaper"]
    live = wp["live"]

    # ── Tab 1: Wallpapers (Desktop Hero + Lockscreen / Greeter + Folders) ─────
    tab_wp = Adw.PreferencesPage(title="Wallpapers", icon_name="preferences-desktop-wallpaper-symbolic")

    targets_group = Adw.PreferencesGroup()
    desk_info = wp.get("desktop", {})
    desk_preview_path = str(desk_info.get("preview") or desk_info.get("source") or "")
    desk_kind = str(desk_info.get("type", "picture")).replace("_", " ").title()

    def _set_pic(pic: Gtk.Picture, path_str: str) -> None:
        if path_str and Path(path_str).expanduser().is_file():
            pic.set_filename(str(Path(path_str).expanduser()))
        elif desk_preview_path and Path(desk_preview_path).expanduser().is_file():
            pic.set_filename(str(Path(desk_preview_path).expanduser()))

    # Serpantinum-style Full-Width Desktop Wallpaper Hero Banner
    hero_overlay = Gtk.Overlay()
    hero_overlay.set_overflow(Gtk.Overflow.HIDDEN)
    hero_overlay.add_css_class("pee-wp-hero")
    hero_overlay.set_margin_bottom(12)

    hero_pic = Gtk.Picture()
    hero_pic.set_size_request(-1, 180)
    hero_pic.set_content_fit(Gtk.ContentFit.COVER)
    hero_pic.set_hexpand(True)
    _set_pic(hero_pic, desk_preview_path)
    hero_overlay.set_child(hero_pic)

    hero_bar = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
    hero_bar.add_css_class("pee-wp-hero-overlay")
    hero_bar.set_valign(Gtk.Align.END)
    hero_bar.set_hexpand(True)

    sel_btn = Gtk.Button(label="Select Wallpaper")
    sel_btn.add_css_class("suggested-action")
    sel_btn.set_valign(Gtk.Align.CENTER)
    sel_btn.set_tooltip_text("Open Wallpaper Selector (Super + W)")
    sel_btn.connect("clicked", lambda *_: subprocess.Popen(["pee-wallpaper-selector"]))
    hero_bar.append(sel_btn)

    hero_meta = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
    hero_meta.set_hexpand(True)
    hero_meta.set_valign(Gtk.Align.CENTER)
    hero_name = str(desk_info.get("title") or (Path(desk_preview_path).name if desk_preview_path else "No wallpaper selected"))
    hero_t = Gtk.Label(label=f"{hero_name}  •  {desk_kind}", xalign=1.0)
    hero_t.add_css_class("heading")
    hero_t.set_ellipsize(3)
    hero_p = Gtk.Label(label=desk_preview_path or "Press Super + W to browse Pictures, GIFs & Steam Workshop", xalign=1.0)
    hero_p.add_css_class("dim-label")
    hero_p.set_ellipsize(3)
    hero_meta.append(hero_t)
    hero_meta.append(hero_p)
    hero_bar.append(hero_meta)

    hero_overlay.add_overlay(hero_bar)
    targets_group.add(hero_overlay)

    # Lockscreen & Greeter Target Cards
    cards_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
    cards_row.set_homogeneous(True)
    cards_row.set_margin_bottom(10)

    def make_target_card(
        title: str,
        badge_txt: str,
        img_path: str,
        on_click: Callable[[Gtk.Button], None],
    ) -> tuple[Gtk.Box, Gtk.Picture, Gtk.Label]:
        card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=7)
        card.add_css_class("pee-stat-card")

        pic = Gtk.Picture()
        pic.set_size_request(160, 86)
        pic.set_content_fit(Gtk.ContentFit.COVER)
        pic.set_overflow(Gtk.Overflow.HIDDEN)
        pic.add_css_class("pee-wp-thumb")
        _set_pic(pic, img_path)
        card.append(pic)

        hdr = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        tl = Gtk.Label(label=title, xalign=0)
        tl.add_css_class("heading")
        tl.set_hexpand(True)
        bg = Gtk.Label(label=badge_txt)
        bg.add_css_class("pee-badge")
        hdr.append(tl)
        hdr.append(bg)
        card.append(hdr)

        sub = Gtk.Label(label=Path(img_path).name if img_path else "Matches desktop", xalign=0)
        sub.add_css_class("dim-label")
        sub.set_ellipsize(3)
        card.append(sub)

        btn = Gtk.Button(label="Choose Image")
        btn.connect("clicked", on_click)
        card.append(btn)
        return card, pic, sub

    lock_pic_ref: list[Gtk.Picture] = []
    lock_sub_ref: list[Gtk.Label] = []
    greet_pic_ref: list[Gtk.Picture] = []
    greet_sub_ref: list[Gtk.Label] = []

    def open_target_picker(title: str, key: str, daemon_cmd: str, pic_ref: list[Gtk.Picture], sub_ref: list[Gtk.Label]) -> None:
        dialog = Gtk.FileDialog(title=f"Select {title}")

        def done(dlg: Gtk.FileDialog, res: Gio.AsyncResult) -> None:
            try:
                f = dlg.open_finish(res)
                if f and f.get_path():
                    p = f.get_path()
                    wp[key] = p
                    if pic_ref:
                        _set_pic(pic_ref[0], p)
                    if sub_ref:
                        sub_ref[0].set_label(Path(p).name)
                    mark_dirty()
                    subprocess.Popen(["pee-wallpaper-daemon", daemon_cmd, p])
                    notify_toast(f"{title} updated")
            except Exception:
                pass

        dialog.open(window, None, done)

    lock_card, lock_pic, lock_sub = make_target_card(
        "Lockscreen",
        "Hyprlock",
        str(wp.get("lockscreen") or ""),
        lambda *_: open_target_picker("Lockscreen Wallpaper", "lockscreen", "set-lockscreen", lock_pic_ref, lock_sub_ref),
    )
    lock_pic_ref.append(lock_pic)
    lock_sub_ref.append(lock_sub)
    cards_row.append(lock_card)

    greet_card, greet_pic, greet_sub = make_target_card(
        "Login Screen",
        "Greeter",
        str(wp.get("greeter") or ""),
        lambda *_: open_target_picker("Greeter Wallpaper", "greeter", "set-greeter", greet_pic_ref, greet_sub_ref),
    )
    greet_pic_ref.append(greet_pic)
    greet_sub_ref.append(greet_sub)
    cards_row.append(greet_card)
    targets_group.add(cards_row)
    tab_wp.add(targets_group)

    # Greeter Glass & Folders (clean compact card)
    extra_group = Adw.PreferencesGroup(title="Login Screen &amp; Folders")
    extra_group.add(
        make_slider_row(
            "Greeter Glass Opacity",
            "Translucency of the login password pill",
            0.15,
            0.80,
            0.05,
            float(wp.get("greeter_glass_opacity", 0.30)),
            lambda v: (wp.__setitem__("greeter_glass_opacity", round(v, 2)), mark_dirty()),
            fmt=lambda v: f"{int(round(v * 100))}%",
            icon_name="system-lock-screen-symbolic",
        )
    )

    greeter_row = Adw.ActionRow(title="Liquid Glass Greeter", subtitle="Preview or apply login screen changes")
    add_row_icon(greeter_row, "preferences-desktop-display-symbolic")
    prev_btn = Gtk.Button(label="Preview")
    prev_btn.set_valign(Gtk.Align.CENTER)
    prev_btn.connect(
        "clicked",
        lambda *_: subprocess.Popen(
            [
                "pee-liquid-greeter",
                "--preview",
                "--accent",
                str(settings.get("home", {}).get("accent_color", "#89b4fa")),
                "--opacity",
                f"{float(wp.get('greeter_glass_opacity', 0.30)):.2f}",
            ]
        ),
    )
    sync_btn = Gtk.Button(label="Sync")
    sync_btn.add_css_class("suggested-action")
    sync_btn.set_valign(Gtk.Align.CENTER)
    sync_btn.connect(
        "clicked",
        lambda *_: (subprocess.Popen(["pee-greeter", "apply"]), notify_toast("Syncing Liquid Glass Greeter...")),
    )
    greeter_row.add_suffix(prev_btn)
    greeter_row.add_suffix(sync_btn)
    extra_group.add(greeter_row)

    dir_exp = Adw.ExpanderRow(
        title="Wallpaper Source Folders",
        subtitle=str(wp.get("pictures_dir", "~/Pictures/Wallpapers")),
    )
    add_row_icon(dir_exp, "folder-pictures-symbolic")
    pics_row = Adw.EntryRow(title="Pictures &amp; GIFs Folder", text=str(wp.get("pictures_dir", "")))
    pics_row.connect(
        "changed",
        lambda r: (wp.__setitem__("pictures_dir", r.get_text()), dir_exp.set_subtitle(r.get_text()), mark_dirty()),
    )
    dir_exp.add_row(pics_row)

    steam_row = Adw.EntryRow(title="Steam Workshop Folder (431960)", text=str(wp.get("steam_workshop_dir", "")))
    steam_row.connect("changed", lambda r: (wp.__setitem__("steam_workshop_dir", r.get_text()), mark_dirty()))
    dir_exp.add_row(steam_row)
    extra_group.add(dir_exp)
    tab_wp.add(extra_group)

    # ── Tab 2: Live Wallpaper Behavior (Wallpaper Engine & GIF) ───────────────
    tab_live = Adw.PreferencesPage(title="Live Behavior", icon_name="media-playback-start-symbolic")

    pause_group = Adw.PreferencesGroup(
        title="Smart Auto-Pause",
        description="Freezes Steam Wallpaper Engine &amp; GIFs at 0% CPU/GPU when hidden.",
    )
    sw_fs = Adw.SwitchRow(
        title="Pause on Fullscreen",
        subtitle="Stops animation whenever any app is fullscreen",
        active=bool(live.get("pause_on_fullscreen", True)),
    )
    add_row_icon(sw_fs, "view-fullscreen-symbolic")
    sw_fs.connect("notify::active", lambda r, *_: (live.__setitem__("pause_on_fullscreen", r.get_active()), mark_dirty()))
    pause_group.add(sw_fs)

    sw_focus = Adw.SwitchRow(
        title="Pause on Focused App",
        subtitle="Stops animation when working in any non-whitelisted window",
        active=bool(live.get("pause_on_focus", True)),
    )
    add_row_icon(sw_focus, "focus-windows-symbolic")
    sw_focus.connect("notify::active", lambda r, *_: (live.__setitem__("pause_on_focus", r.get_active()), mark_dirty()))
    pause_group.add(sw_focus)

    sw_lock = Adw.SwitchRow(title="Pause on Lockscreen", active=bool(live.get("pause_on_lock", True)))
    add_row_icon(sw_lock, "system-lock-screen-symbolic")
    sw_lock.connect("notify::active", lambda r, *_: (live.__setitem__("pause_on_lock", r.get_active()), mark_dirty()))
    pause_group.add(sw_lock)

    sw_bat = Adw.SwitchRow(
        title="Pause on Low Battery",
        subtitle="Saves laptop battery below your chosen percentage",
        active=bool(live.get("pause_on_battery_below", True)),
    )
    add_row_icon(sw_bat, "battery-low-symbolic")
    pause_group.add(sw_bat)

    bat_rev = Gtk.Revealer()
    bat_rev.set_transition_type(Gtk.RevealerTransitionType.SLIDE_DOWN)
    bat_rev.set_transition_duration(160)
    bat_rev.set_reveal_child(bool(live.get("pause_on_battery_below", True)))
    bat_box = Gtk.ListBox()
    bat_box.set_selection_mode(Gtk.SelectionMode.NONE)
    bat_box.add_css_class("boxed-list")
    bat_box.set_margin_top(6)
    bat_box.append(
        make_slider_row(
            "Battery Threshold",
            "Freeze live wallpaper below this level",
            5,
            80,
            5,
            int(live.get("battery_threshold", 25)),
            lambda v: (live.__setitem__("battery_threshold", int(round(v))), mark_dirty()),
            fmt=lambda v: f"{int(round(v))}%",
        )
    )
    bat_rev.set_child(bat_box)
    sw_bat.connect(
        "notify::active",
        lambda r, *_: (
            live.__setitem__("pause_on_battery_below", r.get_active()),
            bat_rev.set_reveal_child(r.get_active()),
            mark_dirty(),
        ),
    )

    delay_presets = [("1", "1 ms"), ("50", "50 ms"), ("250", "250 ms"), ("1000", "1 s"), ("3000", "3 s")]
    raw_ms = live.get("stop_delay_ms")
    if raw_ms is None:
        raw_ms = int(round(float(live.get("stop_delay_seconds", 0.001)) * 1000))
    cur_ms = int(raw_ms)
    closest_key = min((int(k) for k, _ in delay_presets), key=lambda k: abs(k - cur_ms))

    delay_row = Adw.ActionRow(
        title="Stop Delay",
        subtitle="Delay before freezing after switching to an app (default: 1 ms)",
    )
    add_row_icon(delay_row, "alarm-symbolic")

    def _on_delay_change(val: str) -> None:
        ms = max(1, int(val))
        live["stop_delay_ms"] = ms
        live["stop_delay_seconds"] = ms / 1000.0
        mark_dirty()

    delay_seg = make_segmented_control(delay_presets, str(closest_key), _on_delay_change, compact=True)
    delay_row.add_suffix(delay_seg)
    pause_group.add(delay_row)
    pause_group.add(bat_rev)
    tab_live.add(pause_group)

    # Playback quality & Audio
    play_group = Adw.PreferencesGroup(title="Playback &amp; Audio")

    fps_row = Adw.ActionRow(title="FPS Limit", subtitle="Lower FPS uses less GPU power")
    add_row_icon(fps_row, "video-display-symbolic")
    fps_seg = make_segmented_control(
        [("15", "15"), ("24", "24"), ("30", "30"), ("60", "60"), ("0", "Max")],
        str(int(live.get("fps", 30))),
        lambda v: (live.__setitem__("fps", int(v)), mark_dirty()),
        compact=True,
    )
    fps_row.add_suffix(fps_seg)
    play_group.add(fps_row)

    scale_row = Adw.ActionRow(title="Scaling")
    add_row_icon(scale_row, "zoom-fit-best-symbolic")
    scale_seg = make_segmented_control(
        [("fill", "Fill"), ("fit", "Fit"), ("stretch", "Stretch")],
        str(live.get("scaling", "fill")),
        lambda v: (live.__setitem__("scaling", v), mark_dirty()),
        compact=True,
    )
    scale_row.add_suffix(scale_seg)
    play_group.add(scale_row)

    play_group.add(
        make_slider_row(
            "Playback Speed",
            "Animation speed multiplier",
            0.25,
            2.0,
            0.25,
            float(live.get("playback_speed", 1.0)),
            lambda v: (live.__setitem__("playback_speed", round(v, 2)), mark_dirty()),
            fmt=lambda v: f"{v:.2f}×",
            icon_name="media-seek-forward-symbolic",
        )
    )

    mute_sw = Adw.SwitchRow(title="Mute Wallpaper Audio", active=bool(live.get("mute_audio", True)))
    add_row_icon(mute_sw, "audio-volume-muted-symbolic")
    play_group.add(mute_sw)

    vol_rev = Gtk.Revealer()
    vol_rev.set_transition_type(Gtk.RevealerTransitionType.SLIDE_DOWN)
    vol_rev.set_transition_duration(160)
    vol_rev.set_reveal_child(not bool(live.get("mute_audio", True)))
    vol_box = Gtk.ListBox()
    vol_box.set_selection_mode(Gtk.SelectionMode.NONE)
    vol_box.add_css_class("boxed-list")
    vol_box.set_margin_top(6)
    vol_box.append(
        make_slider_row(
            "Wallpaper Volume",
            "",
            0,
            100,
            5,
            int(live.get("volume", 30)),
            lambda v: (live.__setitem__("volume", int(round(v))), mark_dirty()),
            fmt=lambda v: f"{int(round(v))}%",
        )
    )
    vol_rev.set_child(vol_box)
    mute_sw.connect(
        "notify::active",
        lambda r, *_: (
            live.__setitem__("mute_audio", r.get_active()),
            vol_rev.set_reveal_child(not r.get_active()),
            mark_dirty(),
        ),
    )
    play_group.add(vol_rev)
    tab_live.add(play_group)

    # Whitelist (collapsible so it stays tidy)
    wl_group = Adw.PreferencesGroup()
    wl_exp = Adw.ExpanderRow(
        title="Always-Play App Whitelist",
        subtitle=f"{len(live.get('whitelist', []))} apps allowed to keep wallpaper playing",
    )
    add_row_icon(wl_exp, "emblem-ok-symbolic")

    wl_holder = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
    wl_holder.set_margin_top(8)
    wl_holder.set_margin_bottom(8)
    wl_holder.set_margin_start(12)
    wl_holder.set_margin_end(12)

    wl_listbox = Gtk.ListBox()
    wl_listbox.set_selection_mode(Gtk.SelectionMode.NONE)
    wl_listbox.add_css_class("boxed-list")

    def rebuild_whitelist() -> None:
        while (child := wl_listbox.get_first_child()) is not None:
            wl_listbox.remove(child)
        cur_list = list(live.get("whitelist", []))
        wl_exp.set_subtitle(f"{len(cur_list)} apps allowed to keep wallpaper playing")
        for app_cls in cur_list:
            row = Adw.ActionRow(title=app_cls)
            rm = Gtk.Button(icon_name="user-trash-symbolic", tooltip_text="Remove")
            rm.set_valign(Gtk.Align.CENTER)
            rm.add_css_class("flat")

            def on_rm(_b: Gtk.Button, target: str = app_cls) -> None:
                live["whitelist"] = [x for x in live.get("whitelist", []) if x != target]
                mark_dirty()
                rebuild_whitelist()

            rm.connect("clicked", on_rm)
            row.add_suffix(rm)
            wl_listbox.append(row)

    rebuild_whitelist()

    add_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
    add_entry = Gtk.Entry(placeholder_text="Window class (e.g. kitty, foot)")
    add_entry.set_hexpand(True)
    add_btn = Gtk.Button(label="Add")
    add_btn.add_css_class("suggested-action")

    def add_class(name: str) -> None:
        cleaned = name.strip()
        if not cleaned:
            return
        cur = list(live.get("whitelist", []))
        if cleaned not in cur:
            cur.append(cleaned)
            live["whitelist"] = cur
            mark_dirty()
            rebuild_whitelist()
        add_entry.set_text("")

    add_btn.connect("clicked", lambda *_: add_class(add_entry.get_text()))
    add_entry.connect("activate", lambda *_: add_class(add_entry.get_text()))
    add_box.append(add_entry)
    add_box.append(add_btn)

    running = _get_running_hypr_classes()
    if running:
        pick_run = Gtk.DropDown.new_from_strings(["Running app..."] + running)

        def on_pick_run(dd: Gtk.DropDown, _p: Any) -> None:
            idx = dd.get_selected()
            if idx > 0:
                add_class(running[idx - 1])
                dd.set_selected(0)

        pick_run.connect("notify::selected", on_pick_run)
        add_box.append(pick_run)

    wl_holder.append(wl_listbox)
    wl_holder.append(add_box)

    wl_row_wrap = Gtk.ListBoxRow()
    wl_row_wrap.set_selectable(False)
    wl_row_wrap.set_activatable(False)
    wl_row_wrap.set_child(wl_holder)
    wl_exp.add_row(wl_row_wrap)
    wl_group.add(wl_exp)
    tab_live.add(wl_group)

    return make_page_tabs(
        [
            ("wallpapers", "Wallpapers", "preferences-desktop-wallpaper-symbolic", tab_wp),
            ("live", "Live Behavior", "media-playback-start-symbolic", tab_live),
        ],
        initial_tab="wallpapers",
    )
