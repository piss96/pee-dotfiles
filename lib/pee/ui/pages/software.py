"""Integrated Package Manager page: Official Arch Repos (pacman), AUR (yay/paru), and Flatpak."""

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


def build_software_page(
    settings: dict[str, Any],
    mark_dirty: Callable[[], None],
    notify_toast: Callable[[str], None],
    window: Gtk.Window,
) -> Gtk.Widget:
    page = Adw.PreferencesPage(title="Software", icon_name="system-software-install-symbolic")
    sources = get_available_sources()

    # ── 1. Search & Source Filter Bar ─────────────────────────────────────────
    ctrl_group = Adw.PreferencesGroup(
        title="Integrated Package Manager",
        description="Search, install, remove, and update software across Arch Repos, AUR (yay/paru), and Flatpak.",
    )

    badges = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
    for src_name, ok in (("Arch Repos (pacman)", sources["arch"]), ("AUR (yay/paru)", sources["aur"]), ("Flatpak", sources["flatpak"])):
        b = Gtk.Label(label=f"{'✓' if ok else '✗'} {src_name}")
        b.add_css_class("pee-badge")
        b.add_css_class("pee-badge-live" if ok else "pee-badge-warn")
        badges.append(b)
    ctrl_group.add(badges)

    search_bar = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
    search_bar.set_margin_top(10)
    query_entry = Gtk.SearchEntry(placeholder_text="Search Arch, AUR, or Flatpak (e.g. firefox, vlc, obs)...")
    query_entry.set_hexpand(True)

    src_vals = ["all", "arch", "aur", "flatpak"]
    src_dd = Gtk.DropDown.new_from_strings(["All Sources", "Arch Repos", "AUR", "Flatpak"])

    search_btn = Gtk.Button(label="Search")
    search_btn.add_css_class("suggested-action")
    installed_btn = Gtk.Button(label="Installed")
    update_btn = Gtk.Button(label="Update All")

    search_bar.append(query_entry)
    search_bar.append(src_dd)
    search_bar.append(search_btn)
    search_bar.append(installed_btn)
    search_bar.append(update_btn)
    ctrl_group.add(search_bar)
    page.add(ctrl_group)

    # ── 2. Results List & Live Output Drawer ──────────────────────────────────
    res_group = Adw.PreferencesGroup(title="Packages")
    res_list = Gtk.ListBox()
    res_list.set_selection_mode(Gtk.SelectionMode.NONE)
    res_list.add_css_class("boxed-list")
    res_list.append(Adw.ActionRow(title="Ready", subtitle="Type a package name and click Search, or click Installed."))
    res_group.add(res_list)

    log_buf = Gtk.TextBuffer()
    log_view = Gtk.TextView(buffer=log_buf, editable=False, monospace=True, wrap_mode=Gtk.WrapMode.WORD_CHAR)
    log_scroll = Gtk.ScrolledWindow(min_content_height=120)
    log_scroll.set_child(log_view)
    log_scroll.add_css_class("pee-card")
    log_scroll.set_margin_top(10)
    res_group.add(log_scroll)
    page.add(res_group)

    def append_log(text: str) -> None:
        GLib.idle_add(lambda: (log_buf.insert(log_buf.get_end_iter(), text), False)[1])

    def run_cmd_async(cmd: list[str] | str, label: str, shell: bool = False) -> None:
        log_buf.set_text(f"$ {cmd if isinstance(cmd, str) else ' '.join(cmd)}\n")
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
        if not pkgs:
            res_list.append(Adw.ActionRow(title="No matching packages found"))
            return
        for pkg in pkgs:
            sub = f"[{pkg.source.upper()}] {pkg.version}"
            if pkg.description:
                sub += f" — {pkg.description}"
            row = Adw.ActionRow(title=pkg.name, subtitle=sub)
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
        src = src_vals[src_dd.get_selected()]
        search_btn.set_sensitive(False)

        def worker() -> None:
            found = search_packages(q, source_filter=src)
            GLib.idle_add(lambda: (render_results(found), search_btn.set_sensitive(True), False)[2])

        threading.Thread(target=worker, daemon=True).start()

    def do_installed(*_args: Any) -> None:
        src = src_vals[src_dd.get_selected()]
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
