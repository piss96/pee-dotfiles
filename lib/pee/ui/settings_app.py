"""Main GTK4 + Libadwaita Settings Application (`pee-settings`, Super + H)."""

from __future__ import annotations

import importlib
from typing import Any

import gi  # type: ignore

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gdk, Gio, GLib, Gtk  # type: ignore

from .. import __version__
from ..settings import load_settings, save_settings
from .theme import apply_css, resolve_theme_accent


def _load_page_builder(mod_name: str, fn_name: str) -> Any:
    """Lazy-import a settings page module on first navigation (saves ~260ms at startup)."""
    mod = importlib.import_module(f".pages.{mod_name}", package=__package__)
    return getattr(mod, fn_name)


TOP_SECTION: tuple[str, str, str, str] = (
    "home",
    "Home",
    "user-home-symbolic",
    "profile avatar fastfetch weather timezone language keyboard telex touchpad trackpad power shortcuts keybinds",
)

SIDEBAR_GROUPS: list[tuple[str, str, list[tuple[str, str, str, str]]]] = [
    (
        "Personalize",
        "applications-graphics-symbolic",
        [
            ("appearance", "Appearance", "applications-graphics-symbolic", "theme accent matugen blur opacity glass rounding corners border smart gaps low ram"),
            ("wallpaper", "Wallpapers", "preferences-desktop-wallpaper-symbolic", "wallpaper engine steam gif picture lockscreen hyprlock greeter pause fullscreen whitelist"),
            ("screen", "Display & Capture", "video-display-symbolic", "monitor resolution refresh scale rotation vrr nightlight blue light hyprsunset record screenshot"),
        ],
    ),
    (
        "Desktop",
        "view-grid-symbolic",
        [
            ("waybar", "Bar", "view-continuous-symbolic", "waybar height position float fill autohide transparency workspaces modules weather clock cpu ram gpu cava"),
            ("dock", "Dock", "view-app-grid-symbolic", "dock floating autohide pinned apps animations"),
            ("launcher", "Launcher", "system-search-symbolic", "launcher position center top bottom left right width height clipboard history apps"),
            ("tray", "System Tray", "preferences-desktop-apps-symbolic", "tray icons network bluetooth fcitx udiskie"),
            ("notifications", "Notifications", "preferences-system-notifications-symbolic", "swaync popup position dnd sleep mode alerts github updates"),
            ("sounds", "Sound Effects", "audio-volume-high-symbolic", "sound audio pipewire volume startup shutter error"),
        ],
    ),
    (
        "System",
        "emblem-system-symbolic",
        [
            ("windows_apps", "Windows Apps", "application-x-executable-symbolic", "wine umu proton exe msi office word excel powerpoint dxvk gamemode"),
            ("software", "Software", "system-software-install-symbolic", "packages yay aur flatpak install remove search"),
            ("performance", "Performance", "power-profile-performance-symbolic", "cpupower governor clock limit ignore_ppc zram sysctl earlyoom ananicy sched_ext cachyos"),
        ],
    ),
]

FOOTER_SECTION: tuple[str, str, str, str] = (
    "about",
    "About",
    "help-about-symbolic",
    "specs cpu gpu memory storage battery doctor backup rollback credits version",
)

SIDEBAR_SECTIONS: list[tuple[str, str, str]] = (
    [(TOP_SECTION[0], TOP_SECTION[1], TOP_SECTION[2])]
    + [(sec_id, label, icon) for _grp, _gico, items in SIDEBAR_GROUPS for sec_id, label, icon, _kw in items]
    + [(FOOTER_SECTION[0], FOOTER_SECTION[1], FOOTER_SECTION[2])]
)


def open_settings_window(app: Adw.Application, initial_page: str = "home") -> Adw.ApplicationWindow:
    """Build and present the pee-dotfiles Settings window inside any Adw.Application (standalone or pee-ui-daemon)."""
    settings: dict[str, Any] = load_settings()
    dirty = [False]

    win = Adw.ApplicationWindow(application=app, title="pee-dotfiles Settings")
    win.add_css_class("pee-app-window")
    win.set_default_size(880, 600)
    cur_accent = [resolve_theme_accent(settings)]
    apply_css(win.get_display(), cur_accent[0])

    def preview_accent(hex_val: str) -> None:
        cur_accent[0] = hex_val
        apply_css(win.get_display(), hex_val)

    # Live-sync Settings accent automatically whenever Matugen updates colors on wallpaper change
    matugen_timer: list[int] = [0]

    def _poll_matugen_accent() -> bool:
        if win.in_destruction() or not win.get_visible():
            matugen_timer[0] = 0
            return False
        if settings.get("home", {}).get("auto_theme_matugen", True):
            fresh = resolve_theme_accent(settings)
            if fresh != cur_accent[0]:
                preview_accent(fresh)
        return True

    matugen_timer[0] = GLib.timeout_add(1500, _poll_matugen_accent)

    apply_watchdog: list[int] = [0]

    def _clear_watchdog() -> None:
        wid = apply_watchdog[0]
        if wid:
            apply_watchdog[0] = 0
            try:
                GLib.source_remove(wid)
            except Exception:
                pass

    def _stop_timers(*_a: Any) -> bool:
        tid = matugen_timer[0]
        if tid:
            matugen_timer[0] = 0
            try:
                GLib.source_remove(tid)
            except Exception:
                pass
        _clear_watchdog()
        return False

    win.connect("close-request", _stop_timers)

    toast_overlay = Adw.ToastOverlay()

    def notify_toast(msg: str) -> None:
        toast_overlay.add_toast(Adw.Toast(title=GLib.markup_escape_text(msg), timeout=3))

    # Calm top-right Apply button: subtle when clean, highlights in accent when changes are pending
    apply_btn = Gtk.Button(label="Apply", tooltip_text="Save & apply changes live (Ctrl+S)")
    apply_btn.add_css_class("pee-apply-idle")
    status_lbl = Gtk.Label(label="")
    status_lbl.add_css_class("pee-status-saved")
    status_lbl.set_visible(False)

    def mark_dirty() -> None:
        if not dirty[0]:
            dirty[0] = True
            status_lbl.set_label("Unsaved")
            status_lbl.remove_css_class("pee-status-saved")
            status_lbl.add_css_class("pee-status-dirty")
            status_lbl.set_visible(True)
            apply_btn.remove_css_class("pee-apply-idle")
            apply_btn.add_css_class("suggested-action")
            apply_btn.set_label("Apply Changes")

    def save_only() -> None:
        save_settings(settings)

    applying = [False]
    rerun_apply = [False]
    apply_gen = [0]

    def _finish_apply(gen: int, timed_out: bool = False) -> bool:
        if not applying[0] or gen != apply_gen[0]:
            return False
        if timed_out:
            apply_watchdog[0] = 0
        else:
            _clear_watchdog()
        applying[0] = False
        if win.in_destruction():
            return False
        apply_btn.set_sensitive(True)
        if rerun_apply[0] and not timed_out:
            rerun_apply[0] = False
            do_apply()
            return False
        rerun_apply[0] = False
        preview_accent(resolve_theme_accent(settings))
        dirty[0] = False
        status_lbl.set_visible(False)
        apply_btn.remove_css_class("suggested-action")
        apply_btn.add_css_class("pee-apply-idle")
        apply_btn.set_label("Apply")
        notify_toast("Settings saved (reloading in background)" if timed_out else "Changes saved & applied")
        return False

    def do_apply() -> None:
        import copy
        import threading
        from ..generators import apply_all

        save_settings(settings)
        preview_accent(resolve_theme_accent(settings))
        if applying[0]:
            rerun_apply[0] = True
            return
        applying[0] = True
        apply_gen[0] += 1
        my_gen = apply_gen[0]
        apply_btn.set_sensitive(False)
        apply_btn.set_label("Applying...")
        snap = copy.deepcopy(settings)

        # Hard safety watchdog so the button can NEVER stay stuck on "Applying..."
        _clear_watchdog()
        apply_watchdog[0] = GLib.timeout_add_seconds(10, lambda g=my_gen: _finish_apply(g, timed_out=True))

        def worker() -> None:
            try:
                apply_all(snap, reload_services=True)
            except Exception:
                pass
            finally:
                GLib.idle_add(lambda g=my_gen: _finish_apply(g, timed_out=False))

        threading.Thread(target=worker, daemon=True).start()

    apply_btn.connect("clicked", lambda *_: do_apply())

    split = Adw.NavigationSplitView()
    split.set_min_sidebar_width(196)
    split.set_max_sidebar_width(218)

    # ── Serpantinum-Style Minimalist Sidebar ──────────────────────────────
    sidebar_toolbar = Adw.ToolbarView()
    sidebar_toolbar.add_css_class("pee-sidebar-pane")

    sidebar_hdr = Adw.HeaderBar()
    sidebar_hdr.set_show_title(False)
    sidebar_hdr.set_show_end_title_buttons(False)
    sidebar_hdr.set_show_start_title_buttons(False)

    brand_lbl = Gtk.Label(label="Settings", xalign=0)
    brand_lbl.add_css_class("title-4")
    brand_lbl.set_margin_start(8)
    sidebar_hdr.pack_start(brand_lbl)

    search_toggle = Gtk.ToggleButton(icon_name="system-search-symbolic", tooltip_text="Search settings (Ctrl+F)")
    search_toggle.add_css_class("flat")
    search_toggle.add_css_class("pee-sidebar-search-btn")
    search_toggle.set_valign(Gtk.Align.CENTER)
    sidebar_hdr.pack_end(search_toggle)
    sidebar_toolbar.add_top_bar(sidebar_hdr)

    sidebar_body = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)

    search_revealer = Gtk.Revealer()
    search_revealer.set_transition_duration(150)
    search_revealer.set_transition_type(Gtk.RevealerTransitionType.SLIDE_DOWN)
    search_entry = Gtk.SearchEntry(placeholder_text="Search settings...")
    search_entry.add_css_class("pee-sidebar-search")
    search_revealer.set_child(search_entry)
    search_revealer.set_reveal_child(False)
    sidebar_body.append(search_revealer)

    sidebar_list = Gtk.ListBox()
    sidebar_list.set_selection_mode(Gtk.SelectionMode.SINGLE)
    sidebar_list.add_css_class("navigation-sidebar")

    row_map: dict[str, Gtk.ListBoxRow] = {}
    group_state: list[dict[str, Any]] = []

    def _make_nav_row(sec_id: str, label: str, icon_name: str, indent: int = 10) -> Gtk.ListBoxRow:
        row = Gtk.ListBoxRow()
        row._section_id = sec_id  # type: ignore[attr-defined]
        box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        box.set_margin_top(4)
        box.set_margin_bottom(4)
        box.set_margin_start(indent)
        box.set_margin_end(8)
        ico = Gtk.Image.new_from_icon_name(icon_name)
        ico.set_pixel_size(15)
        box.append(ico)
        lbl = Gtk.Label(label=label, xalign=0)
        lbl.set_hexpand(True)
        lbl.set_ellipsize(3)
        box.append(lbl)
        row.set_child(box)
        row_map[sec_id] = row
        return row

    # Top-level Home row
    home_row = _make_nav_row(TOP_SECTION[0], TOP_SECTION[1], TOP_SECTION[2], indent=8)
    home_hay = f"{TOP_SECTION[1]} {TOP_SECTION[3]}".lower()
    sidebar_list.append(home_row)

    for grp_name, grp_icon, items in SIDEBAR_GROUPS:
        sep_row = Gtk.ListBoxRow()
        sep_row.set_selectable(False)
        sep_row.set_activatable(False)
        sep_row.add_css_class("pee-sidebar-sep-row")
        sep = Gtk.Separator(orientation=Gtk.Orientation.HORIZONTAL)
        sep.add_css_class("pee-sidebar-sep")
        sep_row.set_child(sep)
        sidebar_list.append(sep_row)

        cat_row = Gtk.ListBoxRow()
        cat_row.set_selectable(False)
        cat_row.set_activatable(False)
        cat_row.add_css_class("pee-sidebar-cat")

        cat_btn = Gtk.Button()
        cat_btn.add_css_class("flat")
        cat_btn.add_css_class("pee-sidebar-cat-btn")
        cat_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        g_ico = Gtk.Image.new_from_icon_name(grp_icon)
        g_ico.set_pixel_size(13)
        g_lbl = Gtk.Label(label=grp_name, xalign=0)
        g_lbl.set_hexpand(True)
        chev = Gtk.Image.new_from_icon_name("pan-down-symbolic")
        chev.set_pixel_size(12)
        cat_box.append(g_ico)
        cat_box.append(g_lbl)
        cat_box.append(chev)
        cat_btn.set_child(cat_box)
        cat_row.set_child(cat_btn)
        sidebar_list.append(cat_row)

        child_rows: list[tuple[Gtk.ListBoxRow, str]] = []
        for sec_id, label, icon_name, keywords in items:
            row = _make_nav_row(sec_id, label, icon_name, indent=16)
            sidebar_list.append(row)
            child_rows.append((row, f"{label} {keywords}".lower()))

        ginfo: dict[str, Any] = {
            "expanded": True,
            "sep_row": sep_row,
            "cat_row": cat_row,
            "chev": chev,
            "children": child_rows,
        }
        group_state.append(ginfo)

        def on_toggle_cat(_b: Gtk.Button, st: dict[str, Any] = ginfo) -> None:
            st["expanded"] = not st["expanded"]
            st["chev"].set_from_icon_name("pan-down-symbolic" if st["expanded"] else "pan-end-symbolic")
            apply_sidebar_filter()

        cat_btn.connect("clicked", on_toggle_cat)

    # Pinned footer About button (Serpantinum style)
    footer_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
    footer_box.add_css_class("pee-sidebar-footer")
    about_btn = Gtk.Button()
    about_btn.add_css_class("flat")
    about_btn.add_css_class("pee-sidebar-footer-btn")
    ab_inner = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
    ab_ico = Gtk.Image.new_from_icon_name(FOOTER_SECTION[2])
    ab_ico.set_pixel_size(15)
    ab_lbl = Gtk.Label(label=FOOTER_SECTION[1], xalign=0)
    ab_lbl.set_hexpand(True)
    ab_ver = Gtk.Label(label=f"v{__version__}")
    ab_ver.add_css_class("dim-label")
    ab_inner.append(ab_ico)
    ab_inner.append(ab_lbl)
    ab_inner.append(ab_ver)
    about_btn.set_child(ab_inner)
    footer_box.append(about_btn)

    def apply_sidebar_filter() -> None:
        q = search_entry.get_text().strip().lower()
        home_row.set_visible(True if not q else (q in home_hay))
        for g in group_state:
            any_vis = False
            for row, hay in g["children"]:
                vis = (q in hay) if q else bool(g["expanded"])
                row.set_visible(vis)
                if vis:
                    any_vis = True
            show_hdr = True if not q else any_vis
            g["cat_row"].set_visible(show_hdr)
            if g["sep_row"] is not None:
                g["sep_row"].set_visible(show_hdr)

    def on_search_toggled(tb: Gtk.ToggleButton) -> None:
        active = tb.get_active()
        search_revealer.set_reveal_child(active)
        if active:
            search_entry.grab_focus()
        else:
            search_entry.set_text("")
            apply_sidebar_filter()

    search_toggle.connect("toggled", on_search_toggled)
    search_entry.connect("search-changed", lambda *_: apply_sidebar_filter())
    search_entry.connect("stop-search", lambda *_: search_toggle.set_active(False))

    key_ctrl = Gtk.EventControllerKey()
    key_ctrl.set_propagation_phase(Gtk.PropagationPhase.CAPTURE)

    def on_key(_c: Any, keyval: int, _kc: int, state: Gdk.ModifierType) -> bool:
        if (state & Gdk.ModifierType.CONTROL_MASK) and keyval in (Gdk.KEY_s, Gdk.KEY_S):
            do_apply()
            return True
        if (state & Gdk.ModifierType.CONTROL_MASK) and keyval in (Gdk.KEY_f, Gdk.KEY_F):
            search_toggle.set_active(True)
            search_entry.grab_focus()
            return True
        if keyval == Gdk.KEY_Escape and search_toggle.get_active():
            search_toggle.set_active(False)
            return True
        if (state & Gdk.ModifierType.CONTROL_MASK) and keyval in (Gdk.KEY_q, Gdk.KEY_Q):
            win.close()
            return True
        return False

    key_ctrl.connect("key-pressed", on_key)
    win.add_controller(key_ctrl)

    sidebar_scroll = Gtk.ScrolledWindow()
    sidebar_scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
    sidebar_scroll.set_vexpand(True)
    sidebar_scroll.set_child(sidebar_list)
    sidebar_body.append(sidebar_scroll)
    sidebar_body.append(footer_box)
    sidebar_toolbar.set_content(sidebar_body)
    split.set_sidebar(Adw.NavigationPage(child=sidebar_toolbar, title="Settings"))

    # ── Content Stack ─────────────────────────────────────────────────────
    content_toolbar = Adw.ToolbarView()
    content_hdr = Adw.HeaderBar()
    content_hdr.set_show_end_title_buttons(True)
    page_title = Gtk.Label(label="Home")
    page_title.add_css_class("title-3")
    content_hdr.set_title_widget(page_title)
    content_hdr.pack_end(apply_btn)
    content_hdr.pack_end(status_lbl)
    content_toolbar.add_top_bar(content_hdr)

    stack = Gtk.Stack()
    stack.set_transition_type(Gtk.StackTransitionType.CROSSFADE)
    stack.set_transition_duration(90)

    built_pages: set[str] = set()
    title_lookup = {s[0]: s[1] for s in SIDEBAR_SECTIONS}
    navigating = [False]

    def navigate_to(sec_id: str) -> None:
        if sec_id not in builders:
            sec_id = "home"
        navigating[0] = True
        if sec_id == "about":
            sidebar_list.unselect_all()
            about_btn.add_css_class("pee-footer-active")
        else:
            about_btn.remove_css_class("pee-footer-active")
            if sec_id in row_map:
                sidebar_list.select_row(row_map[sec_id])
        navigating[0] = False

        if sec_id not in built_pages:
            stack.add_named(builders[sec_id](), sec_id)
            built_pages.add(sec_id)
        stack.set_visible_child_name(sec_id)
        page_title.set_label(title_lookup.get(sec_id, sec_id.title()))

    builders = {
        "home": lambda: _load_page_builder("home", "build_home_page")(
            settings,
            mark_dirty,
            notify_toast,
            win,
            on_accent_change=preview_accent,
            on_navigate=navigate_to,
        ),
        "appearance": lambda: _load_page_builder("appearance", "build_appearance_page")(
            settings, mark_dirty, notify_toast, win, on_accent_change=preview_accent
        ),
        "wallpaper": lambda: _load_page_builder("wallpaper", "build_wallpaper_page")(settings, mark_dirty, notify_toast, win),
        "screen": lambda: _load_page_builder("screen", "build_screen_page")(settings, mark_dirty, notify_toast, win),
        "dock": lambda: _load_page_builder("dock", "build_dock_page")(settings, mark_dirty, notify_toast, win),
        "waybar": lambda: _load_page_builder("waybar", "build_waybar_page")(settings, mark_dirty, notify_toast, do_apply, win),
        "tray": lambda: _load_page_builder("tray", "build_tray_page")(settings, mark_dirty, notify_toast, win),
        "launcher": lambda: _load_page_builder("launcher", "build_launcher_page")(settings, mark_dirty, notify_toast, win),
        "notifications": lambda: _load_page_builder("notifications", "build_notifications_page")(settings, mark_dirty, notify_toast, win),
        "sounds": lambda: _load_page_builder("sounds", "build_sounds_page")(settings, mark_dirty, notify_toast, win),
        "windows_apps": lambda: _load_page_builder("windows_apps", "build_windows_apps_page")(settings, mark_dirty, notify_toast, win),
        "software": lambda: _load_page_builder("software", "build_software_page")(settings, mark_dirty, notify_toast, win),
        "performance": lambda: _load_page_builder("performance", "build_performance_page")(settings, mark_dirty, notify_toast, save_only, win),
        "about": lambda: _load_page_builder("about", "build_about_page")(settings, mark_dirty, notify_toast, win),
    }

    def on_row_selected(_lb: Gtk.ListBox, row: Gtk.ListBoxRow | None) -> None:
        if navigating[0] or row is None:
            return
        if hasattr(row, "_section_id"):
            navigate_to(getattr(row, "_section_id", "home"))

    sidebar_list.connect("row-selected", on_row_selected)
    about_btn.connect("clicked", lambda *_: navigate_to("about"))

    content_toolbar.set_content(stack)
    split.set_content(Adw.NavigationPage(child=content_toolbar, title="Preferences"))

    initial = initial_page if initial_page in builders else "home"
    navigate_to(initial)

    toast_overlay.set_child(split)
    win.set_content(toast_overlay)
    win._navigate_to = navigate_to  # type: ignore[attr-defined]
    win._apply_btn = apply_btn  # type: ignore[attr-defined]
    if initial == "about":
        win.set_focus(about_btn)
    win.present()
    return win


class PeeSettingsApp(Adw.Application):
    def __init__(self, initial_page: str = "home") -> None:
        super().__init__(
            application_id="dev.piss96.pee.Settings",
            flags=Gio.ApplicationFlags.HANDLES_COMMAND_LINE,
        )
        self.initial_page = initial_page

    def do_command_line(self, command_line: Gio.ApplicationCommandLine) -> int:
        args = list(command_line.get_arguments())[1:]
        page = self.initial_page or "home"
        i = 0
        while i < len(args):
            arg = args[i]
            if arg == "--page" and i + 1 < len(args):
                page = args[i + 1] or "home"
                i += 2
            elif arg.startswith("--page="):
                page = arg.split("=", 1)[1] or "home"
                i += 1
            else:
                i += 1
        self.initial_page = page or "home"
        self.activate()
        return 0

    def do_activate(self) -> None:
        existing = self.get_active_window()
        if existing is None:
            wins = self.get_windows()
            if wins:
                existing = wins[0]
        if existing is not None and not existing.in_destruction():
            nav = getattr(existing, "_navigate_to", None)
            if callable(nav) and self.initial_page:
                nav(self.initial_page)
            existing.present()
            return
        open_settings_window(self, initial_page=self.initial_page)


def launch_settings(initial_page: str = "home") -> int:
    GLib.set_prgname("dev.piss96.pee.Settings")
    GLib.set_application_name("pee-dotfiles Settings")
    app = PeeSettingsApp(initial_page=initial_page)
    return app.run(["pee-settings", "--page", initial_page or "home"])
