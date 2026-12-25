"""Wallpaper settings page: Desktop/Lockscreen/Greeter pickers & Live Wallpaper Engine/GIF pause rules."""

from __future__ import annotations

import json
import shutil
import subprocess
from typing import Any, Callable

import gi  # type: ignore

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gio, Gtk  # type: ignore


def _get_running_hypr_classes() -> list[str]:
    if not shutil.which("hyprctl"):
        return []
    try:
        out = subprocess.check_output(["hyprctl", "clients", "-j"], text=True, stderr=subprocess.DEVNULL, timeout=2)
        clients = json.loads(out)
        classes = sorted({str(c.get("class") or "").strip() for c in clients if c.get("class")})
        return classes
    except Exception:
        return []


def build_wallpaper_page(
    settings: dict[str, Any],
    mark_dirty: Callable[[], None],
    notify_toast: Callable[[str], None],
    window: Gtk.Window,
) -> Gtk.Widget:
    page = Adw.PreferencesPage(title="Wallpaper", icon_name="preferences-desktop-wallpaper-symbolic")
    wp = settings["wallpaper"]
    live = wp["live"]

    # ── 1. Desktop, Lockscreen, & Greeter Wallpapers (with Live Visual Previews) ─
    from pathlib import Path

    targets_group = Adw.PreferencesGroup(
        title="Wallpaper Targets",
        description="Preview and configure wallpapers for Desktop (Steam Wallpaper Engine / GIF / Pictures), Lockscreen, and Liquid Glass Greeter.",
    )

    desk_info = wp.get("desktop", {})
    desk_preview_path = str(desk_info.get("preview") or desk_info.get("source") or "")
    desk_kind = str(desk_info.get("type", "picture")).replace("_", " ").title()

    def _set_pic(pic: Gtk.Picture, path_str: str) -> None:
        if path_str and Path(path_str).expanduser().is_file():
            pic.set_filename(str(Path(path_str).expanduser()))
        elif desk_preview_path and Path(desk_preview_path).expanduser().is_file():
            pic.set_filename(str(Path(desk_preview_path).expanduser()))

    # Serpantinum-inspired full-width Hero Desktop Wallpaper Banner
    hero_overlay = Gtk.Overlay()
    hero_overlay.set_overflow(Gtk.Overflow.HIDDEN)
    hero_overlay.add_css_class("pee-wp-hero")
    hero_overlay.set_margin_bottom(10)

    hero_pic = Gtk.Picture()
    hero_pic.set_size_request(-1, 168)
    hero_pic.set_content_fit(Gtk.ContentFit.COVER)
    hero_pic.set_hexpand(True)
    _set_pic(hero_pic, desk_preview_path)
    hero_overlay.set_child(hero_pic)

    hero_bar = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
    hero_bar.add_css_class("pee-wp-hero-overlay")
    hero_bar.set_valign(Gtk.Align.END)
    hero_bar.set_hexpand(True)

    sel_btn = Gtk.Button(label="Select Wallpaper (Super+W)")
    sel_btn.add_css_class("suggested-action")
    sel_btn.set_valign(Gtk.Align.CENTER)
    sel_btn.connect("clicked", lambda *_: subprocess.Popen(["pee-wallpaper-selector"]))
    hero_bar.append(sel_btn)

    hero_meta = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
    hero_meta.set_hexpand(True)
    hero_meta.set_valign(Gtk.Align.CENTER)
    hero_name = str(desk_info.get("title") or (Path(desk_preview_path).name if desk_preview_path else "No desktop wallpaper selected"))
    hero_t = Gtk.Label(label=f"{hero_name}  •  {desk_kind}", xalign=1.0)
    hero_t.add_css_class("heading")
    hero_t.set_ellipsize(3)
    hero_p = Gtk.Label(label=desk_preview_path or "Press Super + W to browse Wallpapers, GIFs & Steam Workshop", xalign=1.0)
    hero_p.add_css_class("dim-label")
    hero_p.set_ellipsize(3)
    hero_meta.append(hero_t)
    hero_meta.append(hero_p)
    hero_bar.append(hero_meta)

    hero_overlay.add_overlay(hero_bar)
    targets_group.add(hero_overlay)

    # Side-by-side Lockscreen & Greeter Target Cards
    cards_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
    cards_row.set_homogeneous(True)
    cards_row.set_margin_bottom(10)

    def make_target_card(
        title: str,
        badge_txt: str,
        img_path: str,
        btn_label: str,
        on_click: Callable[[Gtk.Button], None],
    ) -> tuple[Gtk.Box, Gtk.Picture, Gtk.Label]:
        card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=7)
        card.add_css_class("pee-stat-card")

        pic = Gtk.Picture()
        pic.set_size_request(160, 88)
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

        sub = Gtk.Label(label=Path(img_path).name if img_path else "Desktop fallback", xalign=0)
        sub.add_css_class("dim-label")
        sub.set_ellipsize(3)
        card.append(sub)

        btn = Gtk.Button(label=btn_label)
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
        "Choose Image",
        lambda *_: open_target_picker("Lockscreen Wallpaper", "lockscreen", "set-lockscreen", lock_pic_ref, lock_sub_ref),
    )
    lock_pic_ref.append(lock_pic)
    lock_sub_ref.append(lock_sub)
    cards_row.append(lock_card)

    greet_card, greet_pic, greet_sub = make_target_card(
        "Greeter",
        "Liquid Glass",
        str(wp.get("greeter") or ""),
        "Choose Image",
        lambda *_: open_target_picker("Greeter Wallpaper", "greeter", "set-greeter", greet_pic_ref, greet_sub_ref),
    )
    greet_pic_ref.append(greet_pic)
    greet_sub_ref.append(greet_sub)
    cards_row.append(greet_card)

    targets_group.add(cards_row)

    greeter_op_row = Adw.ActionRow(
        title="Liquid Glass Greeter Opacity",
        subtitle="Adjust glass translucency across the password capsule and User/Session selector pills",
    )
    greeter_scale = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, 0.15, 0.80, 0.05)
    greeter_scale.set_size_request(145, -1)
    greeter_scale.set_digits(2)
    greeter_scale.set_draw_value(True)
    greeter_scale.set_valign(Gtk.Align.CENTER)
    greeter_scale.set_value(float(wp.get("greeter_glass_opacity", 0.30)))
    greeter_scale.connect(
        "value-changed",
        lambda s: (wp.__setitem__("greeter_glass_opacity", round(s.get_value(), 2)), mark_dirty()),
    )
    greeter_op_row.add_suffix(greeter_scale)
    targets_group.add(greeter_op_row)

    greeter_theme_row = Adw.ActionRow(
        title="Liquid Glass Greeter (greetd)",
        subtitle="Wallpaper + centered avatar; press any key to slide up password & User/Session selectors below",
    )
    preview_greeter_btn = Gtk.Button(label="Preview")
    preview_greeter_btn.set_valign(Gtk.Align.CENTER)
    preview_greeter_btn.connect(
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
    sync_greeter_btn = Gtk.Button(label="Sync Greeter")
    sync_greeter_btn.add_css_class("suggested-action")
    sync_greeter_btn.set_valign(Gtk.Align.CENTER)
    sync_greeter_btn.connect(
        "clicked",
        lambda *_: (subprocess.Popen(["pee-greeter", "apply"]), notify_toast("Syncing Liquid Glass Greeter...")),
    )
    greeter_theme_row.add_suffix(preview_greeter_btn)
    greeter_theme_row.add_suffix(sync_greeter_btn)
    targets_group.add(greeter_theme_row)
    page.add(targets_group)

    # ── 2. Live Wallpaper (Steam Wallpaper Engine & GIF) Smart Pause Behavior ─
    live_group = Adw.PreferencesGroup(
        title="Live Wallpaper Behavior (Wallpaper Engine & GIF)",
        description="Uses Hyprland IPC events + SIGSTOP/SIGCONT to freeze live wallpapers at 0% CPU/GPU without flickering.",
    )

    sw_fs = Adw.SwitchRow(
        title="Pause on Fullscreen App",
        subtitle="Automatically freezes live wallpaper whenever a fullscreen window is active",
        active=bool(live.get("pause_on_fullscreen", True)),
    )
    sw_fs.connect("notify::active", lambda r, *_: (live.__setitem__("pause_on_fullscreen", r.get_active()), mark_dirty()))
    live_group.add(sw_fs)

    sw_focus = Adw.SwitchRow(
        title="Pause on Focused Application",
        subtitle="Freezes live wallpaper whenever any non-whitelisted window is focused",
        active=bool(live.get("pause_on_focus", True)),
    )
    sw_focus.connect("notify::active", lambda r, *_: (live.__setitem__("pause_on_focus", r.get_active()), mark_dirty()))
    live_group.add(sw_focus)

    sw_lock = Adw.SwitchRow(
        title="Pause When Screen is Locked",
        active=bool(live.get("pause_on_lock", True)),
    )
    sw_lock.connect("notify::active", lambda r, *_: (live.__setitem__("pause_on_lock", r.get_active()), mark_dirty()))
    live_group.add(sw_lock)

    sw_bat = Adw.SwitchRow(
        title="Pause When Battery is Below Threshold",
        subtitle="Saves laptop battery automatically while discharging",
        active=bool(live.get("pause_on_battery_below", True)),
    )
    sw_bat.connect("notify::active", lambda r, *_: (live.__setitem__("pause_on_battery_below", r.get_active()), mark_dirty()))
    live_group.add(sw_bat)

    bat_adj = Gtk.Adjustment(value=int(live.get("battery_threshold", 25)), lower=5, upper=80, step_increment=5)
    bat_row = Adw.SpinRow(title="Battery Threshold (%)", adjustment=bat_adj)
    bat_row.connect("notify::value", lambda r, *_: (live.__setitem__("battery_threshold", int(r.get_value())), mark_dirty()))
    live_group.add(bat_row)

    delay_adj = Gtk.Adjustment(value=int(live.get("stop_delay_seconds", 2)), lower=0, upper=30, step_increment=1)
    delay_row = Adw.SpinRow(
        title="Stop Delay (seconds)",
        subtitle="Grace period before freezing live wallpaper after switching windows",
        adjustment=delay_adj,
    )
    delay_row.connect("notify::value", lambda r, *_: (live.__setitem__("stop_delay_seconds", int(r.get_value())), mark_dirty()))
    live_group.add(delay_row)

    # Playback FPS, Speed, Scaling & Audio
    fps_vals = [15, 24, 30, 60, 0]
    fps_labels = ["15 FPS (Ultra Low Power)", "24 FPS", "30 FPS (Balanced)", "60 FPS (Smooth)", "Unlimited"]
    cur_fps = int(live.get("fps", 30))
    fps_row = Adw.ComboRow(title="FPS Limit", model=Gtk.StringList.new(fps_labels))
    fps_row.set_selected(fps_vals.index(cur_fps) if cur_fps in fps_vals else 2)
    fps_row.connect("notify::selected", lambda r, *_: (live.__setitem__("fps", fps_vals[r.get_selected()]), mark_dirty()))
    live_group.add(fps_row)

    speed_adj = Gtk.Adjustment(value=float(live.get("playback_speed", 1.0)), lower=0.25, upper=2.0, step_increment=0.25)
    speed_row = Adw.SpinRow(title="Playback Speed Multiplier", adjustment=speed_adj, digits=2)
    speed_row.connect("notify::value", lambda r, *_: (live.__setitem__("playback_speed", round(r.get_value(), 2)), mark_dirty()))
    live_group.add(speed_row)

    scaling_vals = ["fill", "fit", "stretch", "default"]
    scaling_row = Adw.ComboRow(title="Wallpaper Scaling", model=Gtk.StringList.new(["Fill", "Fit", "Stretch", "Default"]))
    cur_sc = str(live.get("scaling", "fill"))
    scaling_row.set_selected(scaling_vals.index(cur_sc) if cur_sc in scaling_vals else 0)
    scaling_row.connect("notify::selected", lambda r, *_: (live.__setitem__("scaling", scaling_vals[r.get_selected()]), mark_dirty()))
    live_group.add(scaling_row)

    mute_sw = Adw.SwitchRow(title="Mute Wallpaper Engine Audio", active=bool(live.get("mute_audio", True)))
    mute_sw.connect("notify::active", lambda r, *_: (live.__setitem__("mute_audio", r.get_active()), mark_dirty()))
    live_group.add(mute_sw)

    vol_adj = Gtk.Adjustment(value=int(live.get("volume", 30)), lower=0, upper=100, step_increment=5)
    vol_row = Adw.SpinRow(title="Wallpaper Engine Volume (%)", adjustment=vol_adj)
    vol_row.connect("notify::value", lambda r, *_: (live.__setitem__("volume", int(r.get_value())), mark_dirty()))
    live_group.add(vol_row)
    page.add(live_group)

    # ── 3. Application Whitelist (Keep Live Wallpaper Running!) ───────────────
    wl_group = Adw.PreferencesGroup(
        title="Always-Play Application Whitelist",
        description="Live wallpaper will NOT stop when these apps are focused, fullscreen, or on low battery (e.g., transparent terminals).",
    )
    wl_listbox = Gtk.ListBox()
    wl_listbox.set_selection_mode(Gtk.SelectionMode.NONE)
    wl_listbox.add_css_class("boxed-list")

    def rebuild_whitelist() -> None:
        while (child := wl_listbox.get_first_child()) is not None:
            wl_listbox.remove(child)
        for app_cls in list(live.get("whitelist", [])):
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
    add_box.set_margin_top(8)
    add_entry = Gtk.Entry(placeholder_text="Window class (e.g. kitty, foot, mpv)")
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

    # Quick-pick currently running Hyprland apps if available
    running = _get_running_hypr_classes()
    if running:
        pick_run = Gtk.DropDown.new_from_strings(["Pick running app..."] + running)

        def on_pick_run(dd: Gtk.DropDown, _p: Any) -> None:
            idx = dd.get_selected()
            if idx > 0:
                add_class(running[idx - 1])
                dd.set_selected(0)

        pick_run.connect("notify::selected", on_pick_run)
        add_box.append(pick_run)

    wl_group.add(wl_listbox)
    wl_group.add(add_box)
    page.add(wl_group)

    # ── 4. Wallpaper Source Directories ───────────────────────────────────────
    src_group = Adw.PreferencesGroup(title="Source Folders")
    pics_row = Adw.EntryRow(title="Pictures & GIFs Folder", text=str(wp.get("pictures_dir", "")))
    pics_row.connect("changed", lambda r: (wp.__setitem__("pictures_dir", r.get_text()), mark_dirty()))
    src_group.add(pics_row)

    steam_row = Adw.EntryRow(title="Steam Wallpaper Engine Workshop Folder (431960)", text=str(wp.get("steam_workshop_dir", "")))
    steam_row.connect("changed", lambda r: (wp.__setitem__("steam_workshop_dir", r.get_text()), mark_dirty()))
    src_group.add(steam_row)
    page.add(src_group)

    return page
