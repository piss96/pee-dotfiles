"""Home settings page: Calm Profile & Live Weather Hero, Fastfetch Logo, Power Mode, Region/Keyboard & Keybinds."""

from __future__ import annotations

import getpass
import shutil
import socket
import subprocess
import threading
from pathlib import Path
from typing import Any, Callable

import gi  # type: ignore

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gdk, Gio, GLib, Gtk  # type: ignore

from ...paths import AVATAR_FILE, FACE_FILE
from ...perf_manager import set_power_profile
from ...settings import KEYBIND_DEFINITIONS, KEYBOARD_LAYOUT_PRESETS, get_default_keybinds
from ...sysinfo import fetch_anonymous_weather, get_current_timezone, list_timezones
from ..widgets import add_row_icon, make_segmented_control

COMMON_LOCALES = [
    "en_US.UTF-8",
    "en_GB.UTF-8",
    "en_AU.UTF-8",
    "vi_VN.UTF-8",
    "ja_JP.UTF-8",
    "ko_KR.UTF-8",
    "de_DE.UTF-8",
    "fr_FR.UTF-8",
]


def build_home_page(
    settings: dict[str, Any],
    mark_dirty: Callable[[], None],
    notify_toast: Callable[[str], None],
    window: Gtk.Window,
    on_accent_change: Callable[[str], None] | None = None,
    on_navigate: Callable[[str], None] | None = None,
) -> Gtk.Widget:
    _ = on_accent_change
    page = Adw.PreferencesPage(title="Home", icon_name="user-home-symbolic")
    home = settings["home"]

    # ── 1. Calm Profile & Live Anonymous Weather Hero Card ────────────────────
    hero_group = Adw.PreferencesGroup()
    hero_card = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=16)
    hero_card.add_css_class("pee-hero-card")

    # Circular 1:1 avatar frame (never stretches into an oval)
    avatar_frame = Gtk.Box()
    avatar_frame.set_size_request(62, 62)
    avatar_frame.set_halign(Gtk.Align.CENTER)
    avatar_frame.set_valign(Gtk.Align.CENTER)
    avatar_frame.set_overflow(Gtk.Overflow.HIDDEN)
    avatar_frame.add_css_class("pee-avatar-frame")

    avatar_img = Gtk.Picture()
    avatar_img.set_content_fit(Gtk.ContentFit.COVER)
    avatar_img.set_halign(Gtk.Align.FILL)
    avatar_img.set_valign(Gtk.Align.FILL)
    avatar_img.set_hexpand(True)
    avatar_img.set_vexpand(True)
    avatar_img.add_css_class("pee-avatar")
    avatar_frame.append(avatar_img)

    def refresh_avatar_preview() -> None:
        p = Path(str(home.get("avatar_path") or "")).expanduser()
        if not p.is_file():
            p = AVATAR_FILE if AVATAR_FILE.is_file() else FACE_FILE
        if p.is_file():
            avatar_img.set_filename(str(p))

    refresh_avatar_preview()
    hero_card.append(avatar_frame)

    info_col = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
    info_col.set_hexpand(True)
    info_col.set_valign(Gtk.Align.CENTER)

    title_lbl = Gtk.Label(label=f"Welcome back, {getpass.getuser()}", xalign=0)
    title_lbl.add_css_class("title-3")
    title_lbl.set_ellipsize(3)
    sub_lbl = Gtk.Label(label=f"{socket.gethostname()}  •  Hyprland Desktop", xalign=0)
    sub_lbl.add_css_class("dim-label")
    sub_lbl.set_ellipsize(3)

    pick_avatar_btn = Gtk.Button(label="Change Avatar")
    pick_avatar_btn.set_halign(Gtk.Align.START)
    pick_avatar_btn.set_margin_top(4)

    def on_pick_avatar(_btn: Gtk.Button) -> None:
        dialog = Gtk.FileDialog(title="Select Profile Picture")
        img_filter = Gtk.FileFilter()
        img_filter.set_name("Images")
        for mime in ("image/png", "image/jpeg", "image/webp"):
            img_filter.add_mime_type(mime)
        filters = Gio.ListStore.new(Gtk.FileFilter)
        filters.append(img_filter)
        dialog.set_filters(filters)

        def done(dlg: Gtk.FileDialog, res: Gio.AsyncResult) -> None:
            try:
                f = dlg.open_finish(res)
                if f and f.get_path():
                    home["avatar_path"] = f.get_path()
                    refresh_avatar_preview()
                    mark_dirty()
                    notify_toast("Profile picture updated (click Apply to sync)")
            except Exception:
                pass

        dialog.open(window, None, done)

    pick_avatar_btn.connect("clicked", on_pick_avatar)
    info_col.append(title_lbl)
    info_col.append(sub_lbl)
    info_col.append(pick_avatar_btn)
    hero_card.append(info_col)

    # Compact live anonymous weather widget inside the Hero Card (no duplicate section!)
    wx_hero = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=3)
    wx_hero.add_css_class("pee-stat-card")
    wx_hero.set_valign(Gtk.Align.CENTER)
    wx_hero.set_size_request(186, -1)

    wx_top = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=4)
    wx_temp_lbl = Gtk.Label(label="--°", xalign=0)
    wx_temp_lbl.add_css_class("title-2")
    wx_temp_lbl.set_hexpand(True)

    wx_refresh_btn = Gtk.Button(icon_name="view-refresh-symbolic", tooltip_text="Refresh Weather")
    wx_refresh_btn.add_css_class("flat")

    wx_top.append(wx_temp_lbl)
    wx_top.append(wx_refresh_btn)

    wx_loc_lbl = Gtk.Label(label="Weather", xalign=0)
    wx_loc_lbl.add_css_class("heading")
    wx_loc_lbl.set_ellipsize(3)
    wx_cond_lbl = Gtk.Label(label="Anonymous IP lookup", xalign=0)
    wx_cond_lbl.add_css_class("dim-label")
    wx_cond_lbl.set_ellipsize(3)

    wx_hero.append(wx_top)
    wx_hero.append(wx_loc_lbl)
    wx_hero.append(wx_cond_lbl)

    def load_weather_async(force: bool = False) -> None:
        if not home.get("weather_enabled", True):
            wx_temp_lbl.set_label("Off")
            wx_loc_lbl.set_label("Weather Paused")
            wx_cond_lbl.set_label("Enable below to show")
            return
        wx_cond_lbl.set_label("Updating...")

        def worker() -> None:
            data = fetch_anonymous_weather(unit=str(home.get("weather_unit", "C")), force_refresh=force)

            def update_ui() -> bool:
                if data.get("ok"):
                    sym = data["symbol"]
                    wx_temp_lbl.set_label(f"{data['temp']}{sym}")
                    wx_loc_lbl.set_label(str(data["location"]))
                    wx_cond_lbl.set_label(f"{data['condition']} • {data['humidity']}% RH")
                else:
                    wx_temp_lbl.set_label("--°")
                    wx_loc_lbl.set_label("Offline")
                    wx_cond_lbl.set_label("Click refresh to retry")
                return False

            GLib.idle_add(update_ui)

        threading.Thread(target=worker, daemon=True).start()

    wx_refresh_btn.connect("clicked", lambda *_: load_weather_async(force=True))
    hero_card.append(wx_hero)
    hero_group.add(hero_card)
    page.add(hero_group)
    load_weather_async(force=False)

    # ── 2. Quick Essentials (Power, Fastfetch Logo, Weather, Appearance Link) ─
    ess_group = Adw.PreferencesGroup(title="Essentials")

    # CPU Power Profile (1-click segmented pills via cpupower)
    pp_row = Adw.ActionRow(title="CPU Power Mode", subtitle="Managed directly via cpupower")
    add_row_icon(pp_row, "power-profile-performance-symbolic", accent=True)

    def on_pp_pick(val: str) -> None:
        home["power_profile"] = val
        mark_dirty()
        threading.Thread(target=set_power_profile, args=(val,), daemon=True).start()

    pp_seg = make_segmented_control(
        [("power-saver", "Saver"), ("balanced", "Balanced"), ("performance", "Performance")],
        str(home.get("power_profile", "performance")),
        on_pp_pick,
        compact=True,
    )
    pp_row.add_suffix(pp_seg)
    ess_group.add(pp_row)

    auto_ps = Adw.SwitchRow(
        title="Auto Power Saver on Battery",
        subtitle="Switches to Saver when unplugged on laptops",
        active=bool(home.get("auto_power_saver_on_battery", True)),
    )
    add_row_icon(auto_ps, "battery-good-symbolic")
    auto_ps.connect("notify::active", lambda r, *_: (home.__setitem__("auto_power_saver_on_battery", r.get_active()), mark_dirty()))
    ess_group.add(auto_ps)

    # Fastfetch Custom Logo (compact single expander right below Profile/Power)
    ff_modes = ["default", "image", "ascii"]
    ff_labels = {"default": "Default Distro", "image": "Custom Image", "ascii": "Custom ASCII"}
    cur_ff_mode = str(home.get("fastfetch_logo_mode", "default"))
    cur_ff_path = str(home.get("fastfetch_logo_path", ""))
    ff_exp = Adw.ExpanderRow(
        title="Fastfetch Terminal Logo",
        subtitle=ff_labels.get(cur_ff_mode, "Default Distro") + (f" • {Path(cur_ff_path).name}" if cur_ff_path and cur_ff_mode != "default" else ""),
    )
    add_row_icon(ff_exp, "utilities-terminal-symbolic")

    ff_style_row = Adw.ActionRow(title="Logo Style")
    ff_seg = make_segmented_control(
        [("default", "Distro"), ("image", "Image"), ("ascii", "ASCII")],
        cur_ff_mode if cur_ff_mode in ff_modes else "default",
        lambda val: (
            home.__setitem__("fastfetch_logo_mode", val),
            ff_exp.set_subtitle(ff_labels.get(val, val)),
            mark_dirty(),
        ),
        compact=True,
    )
    ff_style_row.add_suffix(ff_seg)
    ff_exp.add_row(ff_style_row)

    ff_file_row = Adw.ActionRow(title="Logo File", subtitle=cur_ff_path or "No custom file selected")
    ff_browse = Gtk.Button(label="Choose File")
    ff_browse.set_valign(Gtk.Align.CENTER)

    def on_pick_ff(_btn: Gtk.Button) -> None:
        dialog = Gtk.FileDialog(title="Select Fastfetch Logo (Image or ASCII)")

        def done(dlg: Gtk.FileDialog, res: Gio.AsyncResult) -> None:
            try:
                f = dlg.open_finish(res)
                if f and f.get_path():
                    p = f.get_path()
                    home["fastfetch_logo_path"] = p
                    mode_val = "image" if p.lower().endswith((".png", ".jpg", ".jpeg", ".webp")) else "ascii"
                    home["fastfetch_logo_mode"] = mode_val
                    ff_file_row.set_subtitle(p)
                    ff_exp.set_subtitle(f"{ff_labels[mode_val]} • {Path(p).name}")
                    mark_dirty()
            except Exception:
                pass

        dialog.open(window, None, done)

    ff_browse.connect("clicked", on_pick_ff)
    ff_file_row.add_suffix(ff_browse)
    ff_exp.add_row(ff_file_row)
    ess_group.add(ff_exp)

    # Compact Weather toggle + Unit segmented pills
    wx_row = Adw.ActionRow(
        title="Anonymous Weather",
        subtitle="IP-based Open-Meteo lookup — zero saved coordinates",
    )
    add_row_icon(wx_row, "weather-few-clouds-symbolic")
    wx_unit_seg = make_segmented_control(
        [("C", "°C"), ("F", "°F")],
        str(home.get("weather_unit", "C")).upper(),
        lambda u: (home.__setitem__("weather_unit", u), mark_dirty(), load_weather_async(force=True)),
        compact=True,
    )
    wx_sw = Gtk.Switch(active=bool(home.get("weather_enabled", True)))
    wx_sw.set_valign(Gtk.Align.CENTER)
    wx_sw.connect(
        "notify::active",
        lambda s, *_: (home.__setitem__("weather_enabled", s.get_active()), mark_dirty(), load_weather_async(force=False)),
    )
    wx_row.add_suffix(wx_unit_seg)
    wx_row.add_suffix(wx_sw)
    ess_group.add(wx_row)

    # Quick jump to Appearance (Theme, Blur, Opacity & Rounding)
    if on_navigate is not None:
        app_sub = (
            f"{'Auto-Theme ON' if home.get('auto_theme_matugen', True) else home.get('accent_color', '#89b4fa')}"
            f" • {int(home.get('corner_rounding', 6))} px corners"
            f" • {'Blur ON' if home.get('blur_enabled', True) else 'Blur OFF'}"
        )
        app_link = Adw.ActionRow(title="Theme, Blur &amp; Window Corners", subtitle=app_sub, activatable=True)
        add_row_icon(app_link, "applications-graphics-symbolic")
        go_ico = Gtk.Image.new_from_icon_name("go-next-symbolic")
        go_ico.set_valign(Gtk.Align.CENTER)
        app_link.add_suffix(go_ico)
        app_link.connect("activated", lambda *_: on_navigate("appearance"))
        ess_group.add(app_link)

    page.add(ess_group)

    # ── 3. Region, Language & Keyboard (Clean Collapsible Expanders) ──────────
    region_group = Adw.PreferencesGroup(title="Region &amp; Input")

    active_kbs: list[str] = list(home.get("keyboard_layouts", ["us"]))
    label_by_id = {p["id"]: p["label"] for p in KEYBOARD_LAYOUT_PRESETS}

    def _kb_summary() -> str:
        names = [label_by_id.get(k, k) for k in home.get("keyboard_layouts", ["us"])]
        return ", ".join(names[:3]) + (f" +{len(names) - 3}" if len(names) > 3 else "")

    kb_exp = Adw.ExpanderRow(title="Keyboard Layouts &amp; Input Methods", subtitle=_kb_summary())
    add_row_icon(kb_exp, "input-keyboard-symbolic")
    kb_loaded = [False]

    def _populate_kb_exp(*_a: Any) -> None:
        if kb_loaded[0] or not kb_exp.get_expanded():
            return
        kb_loaded[0] = True
        preset_ids = [p["id"] for p in KEYBOARD_LAYOUT_PRESETS]
        preset_labels = [p["label"] for p in KEYBOARD_LAYOUT_PRESETS]
        def_kb_row = Adw.ComboRow(title="Default Layout", model=Gtk.StringList.new(preset_labels))
        cur_def = str(home.get("default_keyboard", "us"))
        def_kb_row.set_selected(preset_ids.index(cur_def) if cur_def in preset_ids else 0)
        def_kb_row.connect(
            "notify::selected",
            lambda r, *_: (home.__setitem__("default_keyboard", preset_ids[r.get_selected()]), mark_dirty()),
        )
        kb_exp.add_row(def_kb_row)

        cur_active = list(home.get("keyboard_layouts", ["us"]))
        for preset in KEYBOARD_LAYOUT_PRESETS:
            pid = preset["id"]
            sw = Adw.SwitchRow(title=preset["label"], active=(pid in cur_active))

            def on_kb_toggle(row: Adw.SwitchRow, _p: Any, layout_id: str = pid) -> None:
                cur = list(home.get("keyboard_layouts", []))
                if row.get_active():
                    if layout_id not in cur:
                        cur.append(layout_id)
                else:
                    if layout_id in cur and len(cur) > 1:
                        cur.remove(layout_id)
                    elif len(cur) <= 1:
                        row.set_active(True)
                        return
                home["keyboard_layouts"] = cur
                kb_exp.set_subtitle(_kb_summary())
                mark_dirty()

            sw.connect("notify::active", on_kb_toggle)
            kb_exp.add_row(sw)

    kb_exp.connect("notify::expanded", _populate_kb_exp)
    region_group.add(kb_exp)

    def _tp_summary() -> str:
        if not bool(home.get("touchpad_enabled", True)):
            return "Disabled"
        feats: list[str] = []
        if home.get("touchpad_disable_while_typing", True):
            feats.append("Palm guard")
        if home.get("touchpad_natural_scroll", True):
            feats.append("Natural scroll")
        if home.get("touchpad_tap_to_click", True):
            feats.append("Tap-to-click")
        return "Enabled" + (f"  •  {', '.join(feats)}" if feats else "")

    tp_exp = Adw.ExpanderRow(title="Touchpad", subtitle=_tp_summary())
    add_row_icon(tp_exp, "input-touchpad-symbolic")
    tp_loaded = [False]

    def _apply_tp_async() -> None:
        from ...generators import generate_hypr_input_and_fcitx5
        from ...settings import save_settings
        from ...touchpad import apply_touchpad_live

        def worker() -> None:
            try:
                apply_touchpad_live(settings)
                save_settings(settings)
                generate_hypr_input_and_fcitx5(settings)
            except Exception:
                pass

        threading.Thread(target=worker, daemon=True).start()

    def _populate_tp_exp(*_a: Any) -> None:
        if tp_loaded[0] or not tp_exp.get_expanded():
            return
        tp_loaded[0] = True

        cached_devs = [str(d) for d in home.get("touchpad_devices", []) if str(d).strip()]
        tp_sub = (
            f"{cached_devs[0]} — turns off laptop trackpad completely"
            if cached_devs
            else "Turns off laptop trackpad completely (auto-detects Hyprland device)"
        )
        disable_tp_row = Adw.SwitchRow(
            title="Disable Touchpad",
            subtitle=tp_sub,
            active=not bool(home.get("touchpad_enabled", True)),
        )

        dwt_row = Adw.SwitchRow(
            title="Disable While Typing",
            subtitle="Ignores accidental palm touches while typing",
            active=bool(home.get("touchpad_disable_while_typing", True)),
        )
        nat_row = Adw.SwitchRow(
            title="Natural Scrolling",
            subtitle="Two-finger swipe moves content directly",
            active=bool(home.get("touchpad_natural_scroll", True)),
        )
        tap_row = Adw.SwitchRow(
            title="Tap to Click",
            subtitle="Lightly tap the pad instead of pressing down",
            active=bool(home.get("touchpad_tap_to_click", True)),
        )

        def _sync_sub_sensitivity() -> None:
            en = bool(home.get("touchpad_enabled", True))
            for sub_r in (dwt_row, nat_row, tap_row):
                sub_r.set_sensitive(en)

        _sync_sub_sensitivity()

        def on_disable_tp(r: Adw.SwitchRow, _p: Any) -> None:
            home["touchpad_enabled"] = not r.get_active()
            tp_exp.set_subtitle(_tp_summary())
            _sync_sub_sensitivity()
            mark_dirty()
            _apply_tp_async()

        def on_tp_opt(key: str, r: Adw.SwitchRow) -> None:
            home[key] = r.get_active()
            tp_exp.set_subtitle(_tp_summary())
            mark_dirty()
            _apply_tp_async()

        disable_tp_row.connect("notify::active", on_disable_tp)
        dwt_row.connect("notify::active", lambda r, *_: on_tp_opt("touchpad_disable_while_typing", r))
        nat_row.connect("notify::active", lambda r, *_: on_tp_opt("touchpad_natural_scroll", r))
        tap_row.connect("notify::active", lambda r, *_: on_tp_opt("touchpad_tap_to_click", r))

        for row in (disable_tp_row, dwt_row, nat_row, tap_row):
            tp_exp.add_row(row)

        # Detect live touchpad device name off-thread so expanding stays instant
        def _detect_dev_worker() -> None:
            try:
                from ...touchpad import detect_touchpad_devices

                devs = detect_touchpad_devices()
                if devs:
                    home["touchpad_devices"] = devs
                    label_txt = f"{devs[0]} — turns off laptop trackpad completely"
                    GLib.idle_add(lambda: (disable_tp_row.set_subtitle(label_txt), False)[1])
            except Exception:
                pass

        threading.Thread(target=_detect_dev_worker, daemon=True).start()

    tp_exp.connect("notify::expanded", _populate_tp_exp)
    region_group.add(tp_exp)

    cur_tz = str(home.get("timezone") or get_current_timezone())
    cur_loc = str(home.get("locale", "en_US.UTF-8"))
    tz_exp = Adw.ExpanderRow(title="Timezone &amp; System Language", subtitle=f"{cur_tz}  •  {cur_loc}")
    add_row_icon(tz_exp, "preferences-system-time-symbolic")
    tz_loaded = [False]

    def _populate_tz_exp(*_a: Any) -> None:
        if tz_loaded[0] or not tz_exp.get_expanded():
            return
        tz_loaded[0] = True
        zones = list_timezones()
        tz_cur = str(home.get("timezone") or cur_tz)
        if tz_cur not in zones:
            zones.insert(0, tz_cur)
        tz_row = Adw.ComboRow(title="Timezone", model=Gtk.StringList.new(zones))
        tz_row.set_enable_search(True)
        tz_row.set_selected(zones.index(tz_cur))
        tz_apply_btn = Gtk.Button(label="Set")
        tz_apply_btn.set_valign(Gtk.Align.CENTER)

        def on_apply_tz(_btn: Gtk.Button) -> None:
            tz = zones[tz_row.get_selected()]
            home["timezone"] = tz
            tz_exp.set_subtitle(f"{tz}  •  {home.get('locale', cur_loc)}")
            mark_dirty()
            if shutil.which("timedatectl"):
                cmd = ["pkexec", "timedatectl", "set-timezone", tz] if shutil.which("pkexec") else ["timedatectl", "set-timezone", tz]
                subprocess.Popen(cmd)
                notify_toast(f"Timezone set to {tz}")

        tz_apply_btn.connect("clicked", on_apply_tz)
        tz_row.add_suffix(tz_apply_btn)
        tz_exp.add_row(tz_row)

        locales = list(COMMON_LOCALES)
        loc_cur = str(home.get("locale", cur_loc))
        if loc_cur not in locales:
            locales.insert(0, loc_cur)
        loc_row = Adw.ComboRow(title="System Language", model=Gtk.StringList.new(locales))
        loc_row.set_selected(locales.index(loc_cur))
        loc_apply_btn = Gtk.Button(label="Set")
        loc_apply_btn.set_valign(Gtk.Align.CENTER)

        def on_apply_locale(_btn: Gtk.Button) -> None:
            loc = locales[loc_row.get_selected()]
            home["locale"] = loc
            tz_exp.set_subtitle(f"{home.get('timezone', cur_tz)}  •  {loc}")
            mark_dirty()
            if shutil.which("localectl"):
                cmd = ["pkexec", "localectl", "set-locale", f"LANG={loc}"] if shutil.which("localectl") and shutil.which("pkexec") else ["localectl", "set-locale", f"LANG={loc}"]
                subprocess.Popen(cmd)
                notify_toast(f"System language updated to {loc}")

        loc_apply_btn.connect("clicked", on_apply_locale)
        loc_row.add_suffix(loc_apply_btn)
        tz_exp.add_row(loc_row)

    tz_exp.connect("notify::expanded", _populate_tz_exp)
    region_group.add(tz_exp)

    # ── 4. Keyboard Shortcuts (Collapsed & Lazy-Built to Keep Home Instant!) ─
    kb_map = home.setdefault("keybinds", get_default_keybinds())
    sc_exp = Adw.ExpanderRow(
        title="Keyboard Shortcuts",
        subtitle=f"{len(KEYBIND_DEFINITIONS)} customizable Hyprland shortcuts • Click to edit or record",
    )
    add_row_icon(sc_exp, "preferences-desktop-keyboard-shortcuts-symbolic")

    MODIFIER_KEYVALS = {
        Gdk.KEY_Shift_L, Gdk.KEY_Shift_R,
        Gdk.KEY_Control_L, Gdk.KEY_Control_R,
        Gdk.KEY_Alt_L, Gdk.KEY_Alt_R,
        Gdk.KEY_Super_L, Gdk.KEY_Super_R,
        Gdk.KEY_Meta_L, Gdk.KEY_Meta_R,
    }
    HYPR_KEY_MAP = {
        "Left": "left",
        "Right": "right",
        "Up": "up",
        "Down": "down",
        "Return": "Return",
        "KP_Enter": "Return",
        "Print": "Print",
        "space": "space",
    }

    recording_target: list[tuple[str, Gtk.Entry, Gtk.Button] | None] = [None]
    entries_by_id: dict[str, Gtk.Entry] = {}
    sc_loaded = [False]

    def stop_recording() -> None:
        cur = recording_target[0]
        if cur is not None:
            _kid, _ent, btn = cur
            btn.set_label("Record")
            btn.remove_css_class("suggested-action")
            recording_target[0] = None

    def on_window_key_capture(_ctrl: Any, keyval: int, _kc: int, state: Gdk.ModifierType) -> bool:
        cur = recording_target[0]
        if cur is None:
            return False
        if keyval == Gdk.KEY_Escape:
            stop_recording()
            return True
        if keyval in MODIFIER_KEYVALS:
            return True

        mods: list[str] = []
        if state & Gdk.ModifierType.SUPER_MASK:
            mods.append("SUPER")
        if state & Gdk.ModifierType.CONTROL_MASK:
            mods.append("CTRL")
        if state & Gdk.ModifierType.ALT_MASK:
            mods.append("ALT")
        if state & Gdk.ModifierType.SHIFT_MASK:
            mods.append("SHIFT")

        raw_name = Gdk.keyval_name(keyval) or ""
        key_name = HYPR_KEY_MAP.get(raw_name, raw_name.upper() if len(raw_name) == 1 else raw_name)
        combo = f"{' '.join(mods)}, {key_name}" if mods else f", {key_name}"

        kid, ent, _btn = cur
        kb_map[kid] = combo
        ent.set_text(combo)
        mark_dirty()
        stop_recording()
        notify_toast(f"Shortcut set to {combo}")
        return True

    def _populate_sc_exp(*_a: Any) -> None:
        if sc_loaded[0] or not sc_exp.get_expanded():
            return
        sc_loaded[0] = True
        capture_ctrl = Gtk.EventControllerKey()
        capture_ctrl.set_propagation_phase(Gtk.PropagationPhase.CAPTURE)
        capture_ctrl.connect("key-pressed", on_window_key_capture)
        window.add_controller(capture_ctrl)

        reset_row = Adw.ActionRow(title="Reset All Shortcuts", subtitle="Restore default Hyprland keybinds")
        reset_btn = Gtk.Button(label="Reset Defaults")
        reset_btn.set_valign(Gtk.Align.CENTER)

        def on_reset_defaults(_b: Gtk.Button) -> None:
            stop_recording()
            defaults = get_default_keybinds()
            for kid, val in defaults.items():
                kb_map[kid] = val
                if kid in entries_by_id:
                    entries_by_id[kid].set_text(val)
            mark_dirty()
            notify_toast("Keybinds reset to defaults")

        reset_btn.connect("clicked", on_reset_defaults)
        reset_row.add_suffix(reset_btn)
        sc_exp.add_row(reset_row)

        for kdef in KEYBIND_DEFINITIONS:
            kid = kdef["id"]
            row = Adw.ActionRow(title=kdef["label"])
            ent = Gtk.Entry(text=str(kb_map.get(kid, kdef["default"])))
            ent.set_width_chars(15)
            ent.set_valign(Gtk.Align.CENTER)
            entries_by_id[kid] = ent

            def on_text_changed(e: Gtk.Entry, key_id: str = kid) -> None:
                kb_map[key_id] = e.get_text().strip()
                mark_dirty()

            ent.connect("changed", on_text_changed)

            rec_btn = Gtk.Button(label="Record")
            rec_btn.set_valign(Gtk.Align.CENTER)

            def on_rec_click(_b: Gtk.Button, key_id: str = kid, e: Gtk.Entry = ent, btn: Gtk.Button = rec_btn) -> None:
                if recording_target[0] and recording_target[0][0] == key_id:
                    stop_recording()
                    return
                stop_recording()
                recording_target[0] = (key_id, e, btn)
                btn.set_label("Press keys...")
                btn.add_css_class("suggested-action")

            rec_btn.connect("clicked", on_rec_click)
            row.add_suffix(ent)
            row.add_suffix(rec_btn)
            sc_exp.add_row(row)

    sc_exp.connect("notify::expanded", _populate_sc_exp)
    region_group.add(sc_exp)
    page.add(region_group)
    return page
