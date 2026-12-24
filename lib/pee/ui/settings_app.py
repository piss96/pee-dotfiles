"""Main GTK4 + Libadwaita Settings Application (`pee-settings`, Super + H)."""

from __future__ import annotations

from typing import Any

import gi  # type: ignore

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gdk, Gtk  # type: ignore

from .. import __version__
from ..generators import apply_all
from ..settings import load_settings, save_settings
from .pages.about import build_about_page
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
from .theme import apply_css


SIDEBAR_GROUPS: list[tuple[str, list[tuple[str, str, str]]]] = [
    (
        "PERSONAL",
        [
            ("home", "Home", "user-home-symbolic"),
            ("wallpaper", "Wallpaper", "preferences-desktop-wallpaper-symbolic"),
            ("screen", "Screen", "video-display-symbolic"),
        ],
    ),
    (
        "WORKSPACE",
        [
            ("dock", "Dock", "view-grid-symbolic"),
            ("waybar", "Waybar", "view-continuous-symbolic"),
            ("tray", "System Tray", "preferences-desktop-apps-symbolic"),
            ("launcher", "Launcher", "system-search-symbolic"),
        ],
    ),
    (
        "EXPERIENCE",
        [
            ("notifications", "Notifications", "preferences-system-notifications-symbolic"),
            ("sounds", "Sound Effects", "audio-volume-high-symbolic"),
        ],
    ),
    (
        "APPS & SYSTEM",
        [
            ("windows_apps", "Windows Apps (.exe)", "application-x-executable-symbolic"),
            ("software", "Software", "system-software-install-symbolic"),
            ("performance", "Performance", "speedometer-symbolic"),
            ("about", "About", "help-about-symbolic"),
        ],
    ),
]

SIDEBAR_SECTIONS: list[tuple[str, str, str]] = [item for _grp, items in SIDEBAR_GROUPS for item in items]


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
        win.set_default_size(1120, 740)
        accent = str(self.settings.get("home", {}).get("accent_color", "#89b4fa"))
        apply_css(win.get_display(), accent)

        def preview_accent(hex_val: str) -> None:
            apply_css(win.get_display(), hex_val)

        key_ctrl = Gtk.EventControllerKey()

        def on_key(_c: Any, keyval: int, _kc: int, state: Gdk.ModifierType) -> bool:
            if (state & Gdk.ModifierType.CONTROL_MASK) and keyval in (Gdk.KEY_s, Gdk.KEY_S):
                do_apply()
                return True
            if (state & Gdk.ModifierType.CONTROL_MASK) and keyval in (Gdk.KEY_q, Gdk.KEY_Q):
                win.close()
                return True
            return False

        key_ctrl.connect("key-pressed", on_key)
        win.add_controller(key_ctrl)

        toast_overlay = Adw.ToastOverlay()

        def notify_toast(msg: str) -> None:
            toast_overlay.add_toast(Adw.Toast(title=msg, timeout=3))

        apply_btn = Gtk.Button(label="Apply", tooltip_text="Save & apply all changes live (Ctrl+S)")
        apply_btn.add_css_class("suggested-action")
        status_lbl = Gtk.Label(label="Saved")
        status_lbl.add_css_class("pee-status-saved")

        def mark_dirty() -> None:
            self.dirty = True
            status_lbl.set_label("Unsaved")
            status_lbl.remove_css_class("pee-status-saved")
            status_lbl.add_css_class("pee-status-dirty")
            apply_btn.set_label("Apply Changes")

        def save_only() -> None:
            save_settings(self.settings)

        def do_apply() -> None:
            save_settings(self.settings)
            apply_all(self.settings, reload_services=True)
            preview_accent(str(self.settings.get("home", {}).get("accent_color", "#89b4fa")))
            self.dirty = False
            status_lbl.set_label("Applied")
            status_lbl.remove_css_class("pee-status-dirty")
            status_lbl.add_css_class("pee-status-saved")
            apply_btn.set_label("Apply")
            notify_toast("Settings saved and applied live!")

        apply_btn.connect("clicked", lambda *_: do_apply())

        split = Adw.NavigationSplitView()
        split.set_min_sidebar_width(236)
        split.set_max_sidebar_width(272)

        # ── Grouped Liquid Glass Sidebar ──────────────────────────────────────
        sidebar_toolbar = Adw.ToolbarView()
        sidebar_hdr = Adw.HeaderBar()
        sidebar_hdr.set_show_end_title_buttons(False)

        brand_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        brand_box.set_valign(Gtk.Align.CENTER)
        brand_lbl = Gtk.Label(label="pee-dotfiles")
        brand_lbl.add_css_class("title-4")
        ver_pill = Gtk.Label(label=f"v{__version__}")
        ver_pill.add_css_class("pee-brand-pill")
        brand_box.append(brand_lbl)
        brand_box.append(ver_pill)
        sidebar_hdr.set_title_widget(brand_box)
        sidebar_toolbar.add_top_bar(sidebar_hdr)

        sidebar_list = Gtk.ListBox()
        sidebar_list.set_selection_mode(Gtk.SelectionMode.SINGLE)
        sidebar_list.add_css_class("navigation-sidebar")

        row_map: dict[str, Gtk.ListBoxRow] = {}
        for grp_name, items in SIDEBAR_GROUPS:
            hdr_row = Gtk.ListBoxRow()
            hdr_row.set_selectable(False)
            hdr_row.set_activatable(False)
            hdr_row.add_css_class("pee-sidebar-header")
            hdr_lbl = Gtk.Label(label=grp_name, xalign=0)
            hdr_lbl.set_margin_start(8)
            hdr_row.set_child(hdr_lbl)
            sidebar_list.append(hdr_row)

            for sec_id, label, icon_name in items:
                row = Gtk.ListBoxRow()
                row._section_id = sec_id  # type: ignore[attr-defined]
                box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=11)
                box.set_margin_top(7)
                box.set_margin_bottom(7)
                box.set_margin_start(10)
                box.set_margin_end(10)
                ico = Gtk.Image.new_from_icon_name(icon_name)
                ico.set_pixel_size(17)
                box.append(ico)
                lbl = Gtk.Label(label=label, xalign=0)
                lbl.set_hexpand(True)
                box.append(lbl)
                row.set_child(box)
                sidebar_list.append(row)
                row_map[sec_id] = row

        sidebar_scroll = Gtk.ScrolledWindow()
        sidebar_scroll.set_child(sidebar_list)
        sidebar_toolbar.set_content(sidebar_scroll)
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

        # Crossfade with a gentle slide gives page switches a modern feel and
        # keeps navigation context while still reading as a single surface
        stack = Gtk.Stack()
        stack.set_transition_type(Gtk.StackTransitionType.SLIDE_LEFT_RIGHT)
        stack.set_transition_duration(220)

        builders = {
            "home": lambda: build_home_page(self.settings, mark_dirty, notify_toast, win, on_accent_change=preview_accent),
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

        built_pages: set[str] = set()
        title_lookup = {s[0]: s[1] for s in SIDEBAR_SECTIONS}

        def show_section(sec_id: str) -> None:
            if sec_id not in built_pages and sec_id in builders:
                stack.add_named(builders[sec_id](), sec_id)
                built_pages.add(sec_id)
            stack.set_visible_child_name(sec_id)
            page_title.set_label(title_lookup.get(sec_id, sec_id.title()))

        def on_row_selected(_lb: Gtk.ListBox, row: Gtk.ListBoxRow | None) -> None:
            if row is not None:
                show_section(getattr(row, "_section_id", "home"))

        sidebar_list.connect("row-selected", on_row_selected)

        content_toolbar.set_content(stack)
        split.set_content(Adw.NavigationPage(child=content_toolbar, title="Preferences"))

        initial = self.initial_page if self.initial_page in row_map else "home"
        sidebar_list.select_row(row_map[initial])
        show_section(initial)

        toast_overlay.set_child(split)
        win.set_content(toast_overlay)
        win.present()


def launch_settings(initial_page: str = "home") -> int:
    app = PeeSettingsApp(initial_page=initial_page)
    return app.run(None)
