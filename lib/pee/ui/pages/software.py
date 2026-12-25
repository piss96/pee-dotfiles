"""Software page: Clean Arch / AUR / Flatpak package search with pill source filter & on-demand output."""

from __future__ import annotations

import subprocess
import threading
from typing import Any, Callable

import gi  # type: ignore

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, GLib, Gtk  # type: ignore

from ...pkg_manager import (
    PackageResult,
    build_install_command,
    build_remove_command,
    build_update_all_command,
    get_available_sources,
    list_installed_packages,
    search_packages,
)
from ..widgets import esc, make_empty_state, make_segmented_control


def build_software_page(
    settings: dict[str, Any],
    mark_dirty: Callable[[], None],
    notify_toast: Callable[[str], None],
    window: Gtk.Window,
) -> Gtk.Widget:
    _ = (settings, mark_dirty, window)
    page = Adw.PreferencesPage(title="Software", icon_name="system-software-install-symbolic")
    sources = get_available_sources()
    cur_source = ["all"]

    # ── 1. Search & Source Filter ─────────────────────────────────────────────
    ctrl_group = Adw.PreferencesGroup()

    card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
    card.add_css_class("pee-card")

    search_bar = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
    query_entry = Gtk.SearchEntry(placeholder_text="Search Arch, AUR, or Flatpak (e.g. firefox, vlc, obs)...")
    query_entry.set_hexpand(True)

    search_btn = Gtk.Button(label="Search")
    search_btn.add_css_class("suggested-action")
    search_bar.append(query_entry)
    search_bar.append(search_btn)
    card.append(search_bar)

    filter_bar = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
    src_seg = make_segmented_control(
        [("all", "All"), ("arch", "Arch"), ("aur", "AUR"), ("flatpak", "Flatpak")],
        "all",
        lambda val: cur_source.__setitem__(0, val),
        compact=True,
    )
    spacer = Gtk.Box()
    spacer.set_hexpand(True)

    installed_btn = Gtk.Button(label="Installed")
    update_btn = Gtk.Button(label="Update All")
    filter_bar.append(src_seg)
    filter_bar.append(spacer)
    filter_bar.append(installed_btn)
    filter_bar.append(update_btn)
    card.append(filter_bar)

    active_sources = [lbl for lbl, ok in (("Arch", sources["arch"]), ("AUR", sources["aur"]), ("Flatpak", sources["flatpak"])) if ok]
    src_hint = Gtk.Label(label="Available sources: " + (", ".join(active_sources) if active_sources else "None detected"), xalign=0)
    src_hint.add_css_class("dim-label")
    card.append(src_hint)

    ctrl_group.add(card)
    page.add(ctrl_group)

    # ── 2. Results & On-Demand Console Drawer ─────────────────────────────────
    res_group = Adw.PreferencesGroup(title="Packages")

    empty_res = make_empty_state(
        "system-software-install-symbolic",
        "Search or browse installed software",
        "Type a package name above and press Enter, or click Installed to manage packages.",
    )
    res_list = Gtk.ListBox()
    res_list.set_selection_mode(Gtk.SelectionMode.NONE)
    res_list.add_css_class("boxed-list")
    res_list.set_visible(False)

    res_group.add(empty_res)
    res_group.add(res_list)

    # Console output reveals only when running a package action
    log_rev = Gtk.Revealer()
    log_rev.set_transition_type(Gtk.RevealerTransitionType.SLIDE_DOWN)
    log_rev.set_transition_duration(180)
    log_rev.set_reveal_child(False)

    log_wrap = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
    log_wrap.set_margin_top(12)
    log_hdr = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
    log_title = Gtk.Label(label="Command Output", xalign=0)
    log_title.add_css_class("heading")
    log_title.set_hexpand(True)
    log_close = Gtk.Button(icon_name="window-close-symbolic", tooltip_text="Hide Output")
    log_close.add_css_class("flat")
    log_close.connect("clicked", lambda *_: log_rev.set_reveal_child(False))
    log_hdr.append(log_title)
    log_hdr.append(log_close)
    log_wrap.append(log_hdr)

    log_buf = Gtk.TextBuffer()
    log_view = Gtk.TextView(buffer=log_buf, editable=False, monospace=True, wrap_mode=Gtk.WrapMode.WORD_CHAR)
    log_scroll = Gtk.ScrolledWindow(min_content_height=130)
    log_scroll.set_child(log_view)
    log_scroll.add_css_class("pee-card")
    log_wrap.append(log_scroll)
    log_rev.set_child(log_wrap)
    res_group.add(log_rev)
    page.add(res_group)

    def append_log(text: str) -> None:
        GLib.idle_add(lambda: (log_buf.insert(log_buf.get_end_iter(), text), False)[1])

    def run_cmd_async(cmd: list[str] | str, label: str, shell: bool = False) -> None:
        log_buf.set_text(f"$ {cmd if isinstance(cmd, str) else ' '.join(cmd)}\n")
        log_rev.set_reveal_child(True)
        notify_toast(f"Running: {label}...")

        def worker() -> None:
            try:
                proc = subprocess.Popen(
                    cmd,
                    shell=shell,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.STDOUT,
                    text=True,
                )
                assert proc.stdout is not None
                for line in proc.stdout:
                    append_log(line)
                rc = proc.wait()
                GLib.idle_add(
                    lambda: (
                        notify_toast(f"{label} completed" if rc == 0 else f"{label} exited with code {rc}"),
                        False,
                    )[1]
                )
            except Exception as exc:
                append_log(f"Error: {exc}\n")

        threading.Thread(target=worker, daemon=True).start()

    def render_results(pkgs: list[PackageResult]) -> None:
        while (child := res_list.get_first_child()) is not None:
            res_list.remove(child)
        empty_res.set_visible(False)
        res_list.set_visible(True)
        if not pkgs:
            res_list.append(Adw.ActionRow(title="No matching packages found"))
            return
        for pkg in pkgs:
            sub = f"{pkg.source.upper()} • {pkg.version}"
            if pkg.description:
                sub += f" — {pkg.description}"
            row = Adw.ActionRow(title=esc(pkg.name), subtitle=esc(sub))
            btn = Gtk.Button(label="Remove" if pkg.installed else "Install")
            btn.set_valign(Gtk.Align.CENTER)
            if pkg.installed:
                btn.add_css_class("destructive-action")
                btn.connect("clicked", lambda _b, p=pkg: run_cmd_async(build_remove_command(p), f"Remove {p.name}"))
            else:
                btn.add_css_class("suggested-action")
                btn.connect("clicked", lambda _b, p=pkg: run_cmd_async(build_install_command(p), f"Install {p.name}"))
            row.add_suffix(btn)
            res_list.append(row)

    def do_search(*_args: Any) -> None:
        q = query_entry.get_text().strip()
        if len(q) < 2:
            notify_toast("Enter at least 2 characters to search")
            return
        src = cur_source[0]
        search_btn.set_sensitive(False)

        def worker() -> None:
            found = search_packages(q, source_filter=src)
            GLib.idle_add(lambda: (render_results(found), search_btn.set_sensitive(True), False)[2])

        threading.Thread(target=worker, daemon=True).start()

    def do_installed(*_args: Any) -> None:
        src = cur_source[0]
        installed_btn.set_sensitive(False)

        def worker() -> None:
            found = list_installed_packages(source_filter=src)
            GLib.idle_add(lambda: (render_results(found), installed_btn.set_sensitive(True), False)[2])

        threading.Thread(target=worker, daemon=True).start()

    search_btn.connect("clicked", do_search)
    query_entry.connect("activate", do_search)
    installed_btn.connect("clicked", do_installed)
    update_btn.connect("clicked", lambda *_: run_cmd_async(build_update_all_command(), "System Update", shell=True))

    return page
