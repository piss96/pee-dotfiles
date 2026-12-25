"""Home settings page: Profile Picture, Fastfetch Logo, Anonymous Weather, Timezone, Locale, Keyboard/Telex, Power & Theme."""

from __future__ import annotations

import shutil
import subprocess
import threading
from pathlib import Path
from typing import Any, Callable

import gi  # type: ignore

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gdk, GdkPixbuf, Gio, GLib, Gtk  # type: ignore

from ...paths import AVATAR_FILE, FACE_FILE
from ...settings import ACCENT_COLOR_PRESETS, KEYBIND_DEFINITIONS, KEYBOARD_LAYOUT_PRESETS, get_default_keybinds
from ...sysinfo import fetch_anonymous_weather, get_current_timezone, list_timezones
from ..theme import load_css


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

POWER_PROFILES = [
    ("power-saver", "Power Saver"),
    ("balanced", "Balanced"),
    ("performance", "Performance"),
]


def build_home_page(
    settings: dict[str, Any],
    mark_dirty: Callable[[], None],
    notify_toast: Callable[[str], None],
    window: Gtk.Window,
    on_accent_change: Callable[[str], None] | None = None,
) -> Gtk.Widget:
    import getpass
    import socket

    page = Adw.PreferencesPage(title="Home", icon_name="user-home-symbolic")
    home = settings["home"]

    # ── 1. Hero Profile & Live Anonymous Weather Dashboard ────────────────────
    profile_group = Adw.PreferencesGroup()
    hero_card = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=18)
    hero_card.add_css_class("pee-hero-card")

    # Fixed-size circular frame: centered 1:1 square clipped via Gtk.Overflow.HIDDEN
    # so non-square avatars always render as a crisp circle (never an oval)
    avatar_frame = Gtk.Box()
    avatar_frame.set_size_request(80, 80)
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

    info_col = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=5)
    info_col.set_hexpand(True)
    info_col.set_valign(Gtk.Align.CENTER)

    user_name = getpass.getuser()
    host_name = socket.gethostname()
    title_lbl = Gtk.Label(label=f"Welcome back, {user_name}", xalign=0)
    title_lbl.add_css_class("title-2")
    title_lbl.set_ellipsize(3)
    sub_lbl = Gtk.Label(label=f"{host_name}  •  Hyprland Desktop  •  Avatar syncs to Hyprlock & Greeter", xalign=0)
    sub_lbl.add_css_class("dim-label")
    sub_lbl.set_ellipsize(3)

    hero_actions = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
    hero_actions.set_margin_top(4)
    pick_avatar_btn = Gtk.Button(label="Change Avatar")
    pick_avatar_btn.add_css_class("suggested-action")
    hero_actions.append(pick_avatar_btn)

    info_col.append(title_lbl)
    info_col.append(sub_lbl)
    info_col.append(hero_actions)
    hero_card.append(info_col)

    # Compact live weather pill right inside the Hero Dashboard
    wx_hero = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=3)
    wx_hero.add_css_class("pee-stat-card")
    wx_hero.set_valign(Gtk.Align.CENTER)
    wx_hero.set_size_request(184, -1)

    wx_hero_top = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
    wx_temp_lbl = Gtk.Label(label="--°", xalign=0)
    wx_temp_lbl.add_css_class("title-2")
    wx_temp_lbl.set_hexpand(True)
    wx_hero_refresh = Gtk.Button(icon_name="view-refresh-symbolic", tooltip_text="Refresh Anonymous Weather")
    wx_hero_refresh.add_css_class("flat")
    wx_hero_top.append(wx_temp_lbl)
    wx_hero_top.append(wx_hero_refresh)

    wx_loc_lbl = Gtk.Label(label="Detecting weather...", xalign=0)
    wx_loc_lbl.add_css_class("heading")
    wx_loc_lbl.set_ellipsize(3)
    wx_cond_lbl = Gtk.Label(label="Anonymous IP lookup", xalign=0)
    wx_cond_lbl.add_css_class("dim-label")
    wx_cond_lbl.set_ellipsize(3)

    wx_hero.append(wx_hero_top)
    wx_hero.append(wx_loc_lbl)
    wx_hero.append(wx_cond_lbl)
    hero_card.append(wx_hero)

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
    hero_wrap = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
    hero_wrap.append(hero_card)

    # Compact 4-Tile Quick Actions Strip
    from ..layer_shell import spawn_detached

    quick_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
    quick_row.set_homogeneous(True)
    for q_title, q_sub, q_icon, q_cmd in (
        ("Wallpapers", "Super + W", "preferences-desktop-wallpaper-symbolic", ["pee-wallpaper-selector"]),
        ("Launcher", "Super + D", "system-search-symbolic", ["pee-launcher"]),
        ("Preview Greeter", "Liquid Glass", "system-lock-screen-symbolic", ["pee-greeter", "preview"]),
        ("Check Updates", "GitHub Sync", "software-update-available-symbolic", ["pee-updater", "gui"]),
    ):
        qbtn = Gtk.Button()
        qbtn.add_css_class("pee-quick-tile")
        qb = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        qico = Gtk.Image.new_from_icon_name(q_icon)
        qico.set_pixel_size(20)
        qtxt = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=1)
        qt = Gtk.Label(label=q_title, xalign=0)
        qt.add_css_class("heading")
        qt.set_ellipsize(3)
        qs = Gtk.Label(label=q_sub, xalign=0)
        qs.add_css_class("dim-label")
        qs.set_ellipsize(3)
        qtxt.append(qt)
        qtxt.append(qs)
        qb.append(qico)
        qb.append(qtxt)
        qbtn.set_child(qb)
        qbtn.connect("clicked", lambda _b, c=q_cmd: spawn_detached(c))
        quick_row.append(qbtn)

    hero_wrap.append(quick_row)
    profile_group.add(hero_wrap)
    page.add(profile_group)

    # ── 2. Custom Fastfetch Logo (directly below Profile!) ────────────────────
    ff_group = Adw.PreferencesGroup(
        title="Fastfetch Custom Logo",
        description="Customize the logo shown in your terminal when running fastfetch.",
    )
    ff_modes = ["default", "image", "ascii"]
    ff_labels = ["Default Distro Logo", "Custom Image (PNG/JPG)", "Custom ASCII Text File"]
    ff_mode_row = Adw.ComboRow(title="Logo Style", model=Gtk.StringList.new(ff_labels))
    cur_ff_mode = str(home.get("fastfetch_logo_mode", "default"))
    ff_mode_row.set_selected(ff_modes.index(cur_ff_mode) if cur_ff_mode in ff_modes else 0)
    ff_mode_row.connect(
        "notify::selected",
        lambda r, *_: (home.__setitem__("fastfetch_logo_mode", ff_modes[r.get_selected()]), mark_dirty()),
    )
    ff_group.add(ff_mode_row)

    ff_file_row = Adw.ActionRow(
        title="Custom Logo File",
        subtitle=str(home.get("fastfetch_logo_path") or "Not selected"),
    )
    ff_browse = Gtk.Button(label="Browse")
    ff_browse.set_valign(Gtk.Align.CENTER)

    def on_pick_ff(_btn: Gtk.Button) -> None:
        dialog = Gtk.FileDialog(title="Select Fastfetch Logo (Image or ASCII text)")

        def done(dlg: Gtk.FileDialog, res: Gio.AsyncResult) -> None:
            try:
                f = dlg.open_finish(res)
                if f and f.get_path():
                    p = f.get_path()
                    home["fastfetch_logo_path"] = p
                    if p.lower().endswith((".png", ".jpg", ".jpeg", ".webp")):
                        home["fastfetch_logo_mode"] = "image"
                        ff_mode_row.set_selected(1)
                    else:
                        home["fastfetch_logo_mode"] = "ascii"
                        ff_mode_row.set_selected(2)
                    ff_file_row.set_subtitle(p)
                    mark_dirty()
            except Exception:
                pass

        dialog.open(window, None, done)

    ff_browse.connect("clicked", on_pick_ff)
    ff_file_row.add_suffix(ff_browse)
    ff_group.add(ff_file_row)
    page.add(ff_group)

    # ── 3. Anonymous Weather Report ───────────────────────────────────────────
    wx_group = Adw.PreferencesGroup(
        title="Weather Report (Anonymous)",
        description="Auto-detects approximate area via IP with Open-Meteo. Zero tracking or saved coordinates.",
    )
    wx_card = Adw.ActionRow(title="Checking current weather...", subtitle="Anonymous IP geolocation")
    wx_refresh_btn = Gtk.Button(icon_name="view-refresh-symbolic", tooltip_text="Refresh Weather")
    wx_refresh_btn.set_valign(Gtk.Align.CENTER)

    def load_weather_async(force: bool = False) -> None:
        wx_card.set_title("Fetching anonymous weather...")

        def worker() -> None:
            data = fetch_anonymous_weather(unit=str(home.get("weather_unit", "C")), force_refresh=force)

            def update_ui() -> bool:
                if data.get("ok"):
                    sym = data["symbol"]
                    wx_card.set_title(f"{data['location']} — {data['temp']}{sym} ({data['condition']})")
                    wx_card.set_subtitle(
                        f"Feels like {data['feels_like']}{sym} • Humidity {data['humidity']}% • Wind {data['wind_kph']} km/h"
                    )
                    wx_temp_lbl.set_label(f"{data['temp']}{sym}")
                    wx_loc_lbl.set_label(str(data["location"]))
                    wx_cond_lbl.set_label(f"{data['condition']} • {data['humidity']}% RH")
                else:
                    wx_card.set_title("Weather unavailable")
                    wx_card.set_subtitle(str(data.get("condition", "Check internet connection")))
                    wx_temp_lbl.set_label("--°")
                    wx_loc_lbl.set_label("Offline")
                    wx_cond_lbl.set_label("Click refresh to retry")
                return False

            GLib.idle_add(update_ui)

        threading.Thread(target=worker, daemon=True).start()

    wx_refresh_btn.connect("clicked", lambda *_: load_weather_async(force=True))
    wx_hero_refresh.connect("clicked", lambda *_: load_weather_async(force=True))
    wx_card.add_suffix(wx_refresh_btn)
    wx_group.add(wx_card)

    wx_enable = Adw.SwitchRow(title="Enable Weather Report", active=bool(home.get("weather_enabled", True)))
    wx_enable.connect("notify::active", lambda r, *_: (home.__setitem__("weather_enabled", r.get_active()), mark_dirty()))
    wx_group.add(wx_enable)

    unit_row = Adw.ComboRow(title="Temperature Unit", model=Gtk.StringList.new(["Celsius (°C)", "Fahrenheit (°F)"]))
    unit_row.set_selected(1 if str(home.get("weather_unit", "C")).upper() == "F" else 0)

    def on_unit_change(r: Adw.ComboRow, _pspec: Any) -> None:
        home["weather_unit"] = "F" if r.get_selected() == 1 else "C"
        mark_dirty()
        load_weather_async(force=True)

    unit_row.connect("notify::selected", on_unit_change)
    wx_group.add(unit_row)
    page.add(wx_group)
    if home.get("weather_enabled", True):
        load_weather_async(force=False)

    # ── 4. Region, Timezone, Language & Keyboard (Vietnamese Telex + EN US/UK/AU) ─
    region_group = Adw.PreferencesGroup(title="Region, Language & Keyboard")

    # Timezone
    zones = list_timezones()
    cur_tz = str(home.get("timezone") or get_current_timezone())
    if cur_tz not in zones:
        zones.insert(0, cur_tz)
    tz_row = Adw.ComboRow(title="Timezone", model=Gtk.StringList.new(zones))
    tz_row.set_enable_search(True)
    tz_row.set_selected(zones.index(cur_tz))
    tz_apply_btn = Gtk.Button(label="Set")
    tz_apply_btn.set_valign(Gtk.Align.CENTER)

    def on_apply_tz(_btn: Gtk.Button) -> None:
        tz = zones[tz_row.get_selected()]
        home["timezone"] = tz
        mark_dirty()
        if shutil.which("timedatectl"):
            cmd = ["pkexec", "timedatectl", "set-timezone", tz] if shutil.which("pkexec") else ["timedatectl", "set-timezone", tz]
            subprocess.Popen(cmd)
            notify_toast(f"Timezone set to {tz}")

    tz_apply_btn.connect("clicked", on_apply_tz)
    tz_row.add_suffix(tz_apply_btn)
    region_group.add(tz_row)

    # System Language
    cur_loc = str(home.get("locale", "en_US.UTF-8"))
    locales = list(COMMON_LOCALES)
    if cur_loc not in locales:
        locales.insert(0, cur_loc)
    loc_row = Adw.ComboRow(title="System Language", model=Gtk.StringList.new(locales))
    loc_row.set_selected(locales.index(cur_loc))
    loc_apply_btn = Gtk.Button(label="Set")
    loc_apply_btn.set_valign(Gtk.Align.CENTER)

    def on_apply_locale(_btn: Gtk.Button) -> None:
        loc = locales[loc_row.get_selected()]
        home["locale"] = loc
        mark_dirty()
        if shutil.which("localectl"):
            cmd = ["pkexec", "localectl", "set-locale", f"LANG={loc}"] if shutil.which("pkexec") else ["localectl", "set-locale", f"LANG={loc}"]
            subprocess.Popen(cmd)
            notify_toast(f"System language updated to {loc}")

    loc_apply_btn.connect("clicked", on_apply_locale)
    loc_row.add_suffix(loc_apply_btn)
    region_group.add(loc_row)

    # Keyboard layouts & Input Methods (English US default + 17 additional world/IME layouts)
    kb_expander = Adw.ExpanderRow(
        title="Keyboard Layouts & Input Methods",
        subtitle="Default: English (US) — toggle Vietnamese Telex, UK, AU, Japanese, Korean, Chinese & more",
    )
    active_kbs: list[str] = list(home.get("keyboard_layouts", ["us"]))

    for preset in KEYBOARD_LAYOUT_PRESETS:
        pid = preset["id"]
        sw = Adw.SwitchRow(title=preset["label"], active=(pid in active_kbs))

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
            mark_dirty()

        sw.connect("notify::active", on_kb_toggle)
        kb_expander.add_row(sw)

    preset_ids = [p["id"] for p in KEYBOARD_LAYOUT_PRESETS]
    preset_labels = [p["label"] for p in KEYBOARD_LAYOUT_PRESETS]
    def_kb_row = Adw.ComboRow(title="Default Keyboard", model=Gtk.StringList.new(preset_labels))
    cur_def = str(home.get("default_keyboard", "us"))
    def_kb_row.set_selected(preset_ids.index(cur_def) if cur_def in preset_ids else 0)
    def_kb_row.connect(
        "notify::selected",
        lambda r, *_: (home.__setitem__("default_keyboard", preset_ids[r.get_selected()]), mark_dirty()),
    )
    kb_expander.add_row(def_kb_row)
    region_group.add(kb_expander)
    page.add(region_group)

    # ── 5. Power Profile (cpupower) & Appearance / Low-RAM ────────────────────
    from ...perf_manager import set_power_profile

    sys_group = Adw.PreferencesGroup(title="CPU Power Profile & Minimalist Theme")

    pp_ids = [p[0] for p in POWER_PROFILES]
    pp_labels = [p[1] for p in POWER_PROFILES]
    pp_row = Adw.ComboRow(
        title="CPU Power Profile (cpupower)",
        subtitle="Uses cpupower governor & clock-limit unlock (also cycleable from the Battery pill on Waybar)",
        model=Gtk.StringList.new(pp_labels),
    )
    cur_pp = str(home.get("power_profile", "performance"))
    pp_row.set_selected(pp_ids.index(cur_pp) if cur_pp in pp_ids else 2)

    def on_pp_changed(r: Adw.ComboRow, _p: Any) -> None:
        val = pp_ids[r.get_selected()]
        home["power_profile"] = val
        mark_dirty()
        threading.Thread(target=set_power_profile, args=(val,), daemon=True).start()

    pp_row.connect("notify::selected", on_pp_changed)
    sys_group.add(pp_row)

    auto_ps = Adw.SwitchRow(
        title="Auto Power Saver on Battery",
        subtitle="Automatically switches to Power Saver when unplugged (laptops)",
        active=bool(home.get("auto_power_saver_on_battery", True)),
    )
    auto_ps.connect("notify::active", lambda r, *_: (home.__setitem__("auto_power_saver_on_battery", r.get_active()), mark_dirty()))
    sys_group.add(auto_ps)

    matugen_sw = Adw.SwitchRow(
        title="Auto-Theme from Wallpaper (Matugen)",
        subtitle="Automatically adapts Hyprland borders, Waybar, and Kitty accents to your active wallpaper",
        active=bool(home.get("auto_theme_matugen", True)),
    )
    matugen_sw.connect("notify::active", lambda r, *_: (home.__setitem__("auto_theme_matugen", r.get_active()), mark_dirty()))
    sys_group.add(matugen_sw)

    # Curated Accent Color Swatches (applies to 1px Hyprland border, Waybar, SwayNC & Greeter)
    accent_row = Adw.ActionRow(
        title="Accent Color",
        subtitle=f"Current: {home.get('accent_color', '#89b4fa')} (used when Matugen auto-theme is off)",
    )
    sw_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=5)
    sw_box.set_valign(Gtk.Align.CENTER)
    accent_btns: dict[str, Gtk.Button] = {}
    cur_acc = str(home.get("accent_color", "#89b4fa")).lower()

    def pick_accent(hex_val: str, name: str) -> None:
        home["accent_color"] = hex_val
        accent_row.set_subtitle(f"Current: {name} ({hex_val})")
        for hx, b in accent_btns.items():
            if hx == hex_val.lower():
                b.add_css_class("color-swatch-active")
            else:
                b.remove_css_class("color-swatch-active")
        if on_accent_change is not None:
            on_accent_change(hex_val)
        mark_dirty()

    for cname, chex in ACCENT_COLOR_PRESETS:
        btn = Gtk.Button(tooltip_text=f"{cname} ({chex})")
        btn.add_css_class("color-swatch")
        if chex.lower() == cur_acc:
            btn.add_css_class("color-swatch-active")
        prov = Gtk.CssProvider()
        load_css(prov, f"button {{ background-color: {chex}; }}")
        btn.get_style_context().add_provider(prov, Gtk.STYLE_PROVIDER_PRIORITY_USER)
        btn.connect("clicked", lambda _b, hx=chex, nm=cname: pick_accent(hx, nm))
        accent_btns[chex.lower()] = btn
        sw_box.append(btn)

    accent_row.add_suffix(sw_box)
    sys_group.add(accent_row)

    low_ram_sw = Adw.SwitchRow(
        title="Low-RAM Hyprland Mode",
        subtitle="Disables blur and drop shadows to minimize VRAM/RAM usage on low-end hardware",
        active=bool(home.get("low_ram_mode", False)),
    )
    low_ram_sw.connect("notify::active", lambda r, *_: (home.__setitem__("low_ram_mode", r.get_active()), mark_dirty()))
    sys_group.add(low_ram_sw)

    page.add(sys_group)

    # ── 5b. Window Layout, Blur & Transparency (Hyprland + Kitty Terminal) ────
    bt_group = Adw.PreferencesGroup(
        title="Window Scaling, Blur & Transparency",
        description="Zero-gap maximized scaling, blur, and opacity for Hyprland windows and Kitty terminal.",
    )

    smart_gaps_sw = Adw.SwitchRow(
        title="Zero-Gap Single Window (Smart Gaps)",
        subtitle="Removes the ultra-small 3px outer edge gap when only 1 window is open (maximized windows always use 0px)",
        active=bool(home.get("smart_gaps", False)),
    )
    smart_gaps_sw.connect("notify::active", lambda r, *_: (home.__setitem__("smart_gaps", r.get_active()), mark_dirty()))
    bt_group.add(smart_gaps_sw)

    blur_sw = Adw.SwitchRow(
        title="Window Background Blur",
        subtitle="Applies smooth Hyprland blur behind transparent surfaces (Kitty, Waybar, Dock)",
        active=bool(home.get("blur_enabled", True)),
    )
    blur_sw.connect("notify::active", lambda r, *_: (home.__setitem__("blur_enabled", r.get_active()), mark_dirty()))
    bt_group.add(blur_sw)

    def make_scale_row(
        title: str,
        subtitle: str,
        key: str,
        low: float,
        high: float,
        step: float,
        default: float,
        digits: int = 2,
        as_int: bool = False,
    ) -> Adw.ActionRow:
        row = Adw.ActionRow(title=title, subtitle=subtitle)
        sc = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, low, high, step)
        sc.set_size_request(145, -1)
        sc.set_digits(0 if as_int else digits)
        sc.set_draw_value(True)
        sc.set_valign(Gtk.Align.CENTER)
        sc.set_value(float(home.get(key, default)))
        sc.connect(
            "value-changed",
            lambda s, k=key: (
                home.__setitem__(k, int(round(s.get_value())) if as_int else round(s.get_value(), digits)),
                mark_dirty(),
            ),
        )
        row.add_suffix(sc)
        return row

    bt_group.add(
        make_scale_row(
            "Kitty Terminal Opacity",
            "Transparent by default (0.82) — keeps terminal text 100% crisp while blurring behind it",
            "kitty_opacity",
            0.40,
            1.00,
            0.02,
            0.82,
        )
    )
    bt_group.add(
        make_scale_row(
            "Blur Strength (Radius)",
            "Higher values create softer frosted glass",
            "blur_size",
            1,
            16,
            1,
            8,
            as_int=True,
        )
    )

    passes_adj = Gtk.Adjustment(value=int(home.get("blur_passes", 3)), lower=1, upper=4, step_increment=1)
    passes_row = Adw.SpinRow(
        title="Blur Smoothness (Passes)",
        subtitle="2–3 passes gives smooth glass at very low GPU cost",
        adjustment=passes_adj,
    )
    passes_row.connect("notify::value", lambda r, *_: (home.__setitem__("blur_passes", int(r.get_value())), mark_dirty()))
    bt_group.add(passes_row)

    bt_group.add(
        make_scale_row(
            "Active Window Opacity",
            "Opacity of the currently focused application window",
            "window_active_opacity",
            0.60,
            1.00,
            0.02,
            0.96,
        )
    )
    bt_group.add(
        make_scale_row(
            "Inactive Window Opacity",
            "Slightly dims & softens unfocused background windows",
            "window_inactive_opacity",
            0.50,
            1.00,
            0.02,
            0.90,
        )
    )

    round_adj = Gtk.Adjustment(value=int(home.get("corner_rounding", 6)), lower=0, upper=24, step_increment=1)
    round_row = Adw.SpinRow(
        title="Window Corner Rounding (px)",
        subtitle="Default: 6 px crisp subtle radius",
        adjustment=round_adj,
    )
    round_row.connect("notify::value", lambda r, *_: (home.__setitem__("corner_rounding", int(r.get_value())), mark_dirty()))
    bt_group.add(round_row)

    border_adj = Gtk.Adjustment(value=int(home.get("border_size", 1)), lower=0, upper=4, step_increment=1)
    border_row = Adw.SpinRow(title="Window Border Hairline Width (px)", subtitle="Default: 1 px subtle hairline", adjustment=border_adj)
    border_row.connect("notify::value", lambda r, *_: (home.__setitem__("border_size", int(r.get_value())), mark_dirty()))
    bt_group.add(border_row)

    page.add(bt_group)

    # ── 6. Configurable Keybinds (in Home Settings) ───────────────────────────
    kb_map = home.setdefault("keybinds", get_default_keybinds())
    kb_group = Adw.PreferencesGroup(
        title="Keybinds",
        description="Customize Hyprland shortcuts (format: MODIFIERS, Key — e.g. SUPER, H or CTRL ALT, R). Click Record to press a combo directly.",
    )

    reset_btn = Gtk.Button(label="Reset Defaults")
    reset_btn.add_css_class("flat")
    kb_group.set_header_suffix(reset_btn)

    kb_expander = Adw.ExpanderRow(
        title="Customize Shortcuts",
        subtitle="Click to expand all configurable Hyprland keybinds (click Apply to reload Hyprland)",
    )
    kb_expander.set_expanded(True)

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

    capture_ctrl = Gtk.EventControllerKey()
    capture_ctrl.set_propagation_phase(Gtk.PropagationPhase.CAPTURE)
    capture_ctrl.connect("key-pressed", on_window_key_capture)
    window.add_controller(capture_ctrl)

    for kdef in KEYBIND_DEFINITIONS:
        kid = kdef["id"]
        row = Adw.ActionRow(title=kdef["label"], subtitle=f"Default: {kdef['default']}")
        ent = Gtk.Entry(text=str(kb_map.get(kid, kdef["default"])))
        ent.set_width_chars(16)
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
        kb_expander.add_row(row)

    def on_reset_defaults(_b: Gtk.Button) -> None:
        stop_recording()
        defaults = get_default_keybinds()
        for kid, val in defaults.items():
            kb_map[kid] = val
            if kid in entries_by_id:
                entries_by_id[kid].set_text(val)
        mark_dirty()
        notify_toast("Keybinds reset to defaults (click Apply to reload)")

    reset_btn.connect("clicked", on_reset_defaults)
    kb_group.add(kb_expander)
    page.add(kb_group)
    return page
