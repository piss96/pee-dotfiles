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
from gi.repository import Adw, GdkPixbuf, Gio, GLib, Gtk  # type: ignore

from ...paths import AVATAR_FILE, FACE_FILE
from ...settings import KEYBOARD_LAYOUT_PRESETS
from ...sysinfo import fetch_anonymous_weather, get_current_timezone, list_timezones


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
) -> Gtk.Widget:
    page = Adw.PreferencesPage(title="Home", icon_name="user-home-symbolic")
    home = settings["home"]

    # ── 1. User Profile Picture ───────────────────────────────────────────────
    profile_group = Adw.PreferencesGroup(title="Profile", description="Your avatar syncs to Hyprlock and the greeter.")
    profile_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=16)
    profile_box.add_css_class("pee-card")

    avatar_img = Gtk.Picture()
    avatar_img.set_size_request(72, 72)
    avatar_img.set_content_fit(Gtk.ContentFit.COVER)
    avatar_img.add_css_class("pee-avatar")

    def refresh_avatar_preview() -> None:
        p = Path(str(home.get("avatar_path") or "")).expanduser()
        if not p.is_file():
            p = AVATAR_FILE if AVATAR_FILE.is_file() else FACE_FILE
        if p.is_file():
            avatar_img.set_filename(str(p))

    refresh_avatar_preview()
    profile_box.append(avatar_img)

    info_col = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
    info_col.set_hexpand(True)
    info_col.set_valign(Gtk.Align.CENTER)
    title_lbl = Gtk.Label(label="Profile Picture", xalign=0)
    title_lbl.add_css_class("title-3")
    sub_lbl = Gtk.Label(label=str(home.get("avatar_path") or "No custom avatar selected"), xalign=0)
    sub_lbl.add_css_class("dim-label")
    sub_lbl.set_ellipsize(3)
    info_col.append(title_lbl)
    info_col.append(sub_lbl)
    profile_box.append(info_col)

    pick_avatar_btn = Gtk.Button(label="Choose Image")
    pick_avatar_btn.set_valign(Gtk.Align.CENTER)
    pick_avatar_btn.add_css_class("suggested-action")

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
                    sub_lbl.set_label(f.get_path())
                    refresh_avatar_preview()
                    mark_dirty()
            except Exception:
                pass

        dialog.open(window, None, done)

    pick_avatar_btn.connect("clicked", on_pick_avatar)
    profile_box.append(pick_avatar_btn)
    profile_group.add(profile_box)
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
                else:
                    wx_card.set_title("Weather unavailable")
                    wx_card.set_subtitle(str(data.get("condition", "Check internet connection")))
                return False

            GLib.idle_add(update_ui)

        threading.Thread(target=worker, daemon=True).start()

    wx_refresh_btn.connect("clicked", lambda *_: load_weather_async(force=True))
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

    # Keyboard layouts & Vietnamese Telex IME
    kb_expander = Adw.ExpanderRow(
        title="Keyboard Layouts & Input Methods",
        subtitle="Enable Vietnamese Telex (fcitx5-bamboo) and English (US, UK, AU)",
    )
    active_kbs: list[str] = list(home.get("keyboard_layouts", ["us", "bamboo"]))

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
    def_kb_row.set_selected(preset_ids.index(cur_def) if cur_def in preset_ids else 1)
    def_kb_row.connect(
        "notify::selected",
        lambda r, *_: (home.__setitem__("default_keyboard", preset_ids[r.get_selected()]), mark_dirty()),
    )
    kb_expander.add_row(def_kb_row)
    region_group.add(kb_expander)
    page.add(region_group)

    # ── 5. Power Profile & Appearance / Low-RAM ───────────────────────────────
    sys_group = Adw.PreferencesGroup(title="Power Profile & Minimalist Theme")

    pp_ids = [p[0] for p in POWER_PROFILES]
    pp_labels = [p[1] for p in POWER_PROFILES]
    pp_row = Adw.ComboRow(
        title="Power Profile",
        subtitle="Also toggleable directly from the Battery icon on Waybar",
        model=Gtk.StringList.new(pp_labels),
    )
    cur_pp = str(home.get("power_profile", "balanced"))
    pp_row.set_selected(pp_ids.index(cur_pp) if cur_pp in pp_ids else 1)

    def on_pp_changed(r: Adw.ComboRow, _p: Any) -> None:
        val = pp_ids[r.get_selected()]
        home["power_profile"] = val
        mark_dirty()
        if shutil.which("powerprofilesctl"):
            subprocess.Popen(["powerprofilesctl", "set", val])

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
        subtitle="Automatically adapts Hyprland borders and Waybar accents to your active wallpaper",
        active=bool(home.get("auto_theme_matugen", False)),
    )
    matugen_sw.connect("notify::active", lambda r, *_: (home.__setitem__("auto_theme_matugen", r.get_active()), mark_dirty()))
    sys_group.add(matugen_sw)

    low_ram_sw = Adw.SwitchRow(
        title="Low-RAM Hyprland Mode",
        subtitle="Disables blur and drop shadows to minimize VRAM/RAM usage on low-end hardware",
        active=bool(home.get("low_ram_mode", False)),
    )
    low_ram_sw.connect("notify::active", lambda r, *_: (home.__setitem__("low_ram_mode", r.get_active()), mark_dirty()))
    sys_group.add(low_ram_sw)

    page.add(sys_group)
    return page
