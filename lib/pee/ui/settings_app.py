"""Main GTK4 + Libadwaita Settings Application (`pee-settings`, Super + H)."""

from __future__ import annotations

from typing import Any

import gi  # type: ignore

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gdk, GLib, Gtk  # type: ignore

from .. import __version__
from ..generators import apply_all
from ..settings import load_settings, save_settings
from .pages.about import build_about_page
from .pages.appearance import build_appearance_page
from .pages.dock import build_dock_page
from .pages.home import build_home_page
from .pages.launcher import build_launcher_page
from .pages.notifications import build_notifications_page
from .pages.performance import build_performance_page
from .pages.screen import build_screen_page
from .pages.software import build_software_page
from .pages.sounds import build_sounds_page
from .pages.tray import build_tray_page
from .pages.wallpaper import build_wallpaper_page
from .pages.waybar import build_waybar_page
from .pages.windows_apps import build_windows_apps_page
from .theme import apply_css, resolve_theme_accent


TOP_SECTION: tuple[str, str, str, str] = (
    "home",
    "Home",
    "user-home-symbolic",
    "profile avatar fastfetch weather timezone language keyboard telex power shortcuts keybinds",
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


class PeeSettingsApp(Adw.Application):
    def __init__(self, initial_page: str = "home") -> None:
        super().__init__(application_id="dev.piss96.pee.Settings")
        self.initial_page = initial_page
        self.settings: dict[str, Any] = load_settings()
        self.dirty = False

    def do_activate(self) -> None:
        existing = self.get_active_window()
        if existing is not None:
            existing.present()
            return

        win = Adw.ApplicationWindow(application=self, title="pee-dotfiles Settings")
        win.add_css_class("pee-app-window")
        win.set_default_size(880, 600)
        cur_accent = [resolve_theme_accent(self.settings)]
        apply_css(win.get_display(), cur_accent[0])

        def preview_accent(hex_val: str) -> None:
            cur_accent[0] = hex_val
            apply_css(win.get_display(), hex_val)

        # Live-sync Settings accent automatically whenever Matugen updates colors on wallpaper change
        def _poll_matugen_accent() -> bool:
            if not win.get_visible():
                return False
            if self.settings.get("home", {}).get("auto_theme_matugen", True):
                fresh = resolve_theme_accent(self.settings)
                if fresh != cur_accent[0]:
                    preview_accent(fresh)
            return True

        matugen_timer_id = GLib.timeout_add(1500, _poll_matugen_accent)
        win.connect("close-request", lambda *_: (GLib.source_remove(matugen_timer_id) if matugen_timer_id else None, False)[1])

        toast_overlay = Adw.ToastOverlay()

        def notify_toast(msg: str) -> None:
            toast_overlay.add_toast(Adw.Toast(title=msg, timeout=3))

        # Calm top-right Apply button: subtle when clean, highlights in accent when changes are pending
        apply_btn = Gtk.Button(label="Apply", tooltip_text="Save & apply changes live (Ctrl+S)")
        apply_btn.add_css_class("pee-apply-idle")
        status_lbl = Gtk.Label(label="")
        status_lbl.add_css_class("pee-status-saved")
        status_lbl.set_visible(False)

        def mark_dirty() -> None:
            if not self.dirty:
                self.dirty = True
                status_lbl.set_label("Unsaved")
                status_lbl.remove_css_class("pee-status-saved")
                status_lbl.add_css_class("pee-status-dirty")
                status_lbl.set_visible(True)
                apply_btn.remove_css_class("pee-apply-idle")
                apply_btn.add_css_class("suggested-action")
                apply_btn.set_label("Apply Changes")

        def save_only() -> None:
            save_settings(self.settings)

        def do_apply() -> None:
            save_settings(self.settings)
            apply_all(self.settings, reload_services=True)
            preview_accent(resolve_theme_accent(self.settings))
            self.dirty = False
            status_lbl.set_visible(False)
            apply_btn.remove_css_class("suggested-action")
            apply_btn.add_css_class("pee-apply-idle")
            apply_btn.set_label("Apply")
            notify_toast("Changes saved & applied")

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

        key_ctrl = Gtk.EventControllerKey()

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
            "home": lambda: build_home_page(
                self.settings,
                mark_dirty,
                notify_toast,
                win,
                on_accent_change=preview_accent,
                on_navigate=navigate_to,
            ),
            "appearance": lambda: build_appearance_page(
                self.settings, mark_dirty, notify_toast, win, on_accent_change=preview_accent
            ),
            "wallpaper": lambda: build_wallpaper_page(self.settings, mark_dirty, notify_toast, win),
            "screen": lambda: build_screen_page(self.settings, mark_dirty, notify_toast, win),
            "dock": lambda: build_dock_page(self.settings, mark_dirty, notify_toast, win),
            "waybar": lambda: build_waybar_page(self.settings, mark_dirty, notify_toast, do_apply, win),
            "tray": lambda: build_tray_page(self.settings, mark_dirty, notify_toast, win),
            "launcher": lambda: build_launcher_page(self.settings, mark_dirty, notify_toast, win),
            "notifications": lambda: build_notifications_page(self.settings, mark_dirty, notify_toast, win),
            "sounds": lambda: build_sounds_page(self.settings, mark_dirty, notify_toast, win),
            "windows_apps": lambda: build_windows_apps_page(self.settings, mark_dirty, notify_toast, win),
            "software": lambda: build_software_page(self.settings, mark_dirty, notify_toast, win),
            "performance": lambda: build_performance_page(self.settings, mark_dirty, notify_toast, save_only, win),
            "about": lambda: build_about_page(self.settings, mark_dirty, notify_toast, win),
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

        initial = self.initial_page if self.initial_page in builders else "home"
        navigate_to(initial)

        toast_overlay.set_child(split)
        win.set_content(toast_overlay)
        if initial == "about":
            win.set_focus(about_btn)
        win.present()


def launch_settings(initial_page: str = "home") -> int:
    app = PeeSettingsApp(initial_page=initial_page)
    return app.run(None)
