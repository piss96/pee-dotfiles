"""About page: System Specs (with conditional laptop Battery), Doctor, Backup/Rollback, and Credits."""

from __future__ import annotations

import subprocess
from typing import Any, Callable

import gi  # type: ignore

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gtk  # type: ignore

from ... import __repo__, __repo_url__, __version__
from ...backup import create_backup, get_repo_head, list_backups, restore_backup, run_doctor
from ...generators import apply_all
from ...settings import load_settings
from ...sysinfo import get_system_specs


def build_about_page(
    settings: dict[str, Any],
    mark_dirty: Callable[[], None],
    notify_toast: Callable[[str], None],
    window: Gtk.Window,
) -> Gtk.Widget:
    page = Adw.PreferencesPage(title="About", icon_name="help-about-symbolic")
    specs = get_system_specs()

    # ── 1. System Specifications ──────────────────────────────────────────────
    specs_group = Adw.PreferencesGroup(title="System Specifications")
    mem = specs["memory"]
    sto = specs["storage"]

    rows: list[tuple[str, str]] = [
        ("OS", specs["os"]),
        ("Distro", specs["distro"]),
        ("User", specs["user"]),
        ("Device Model", specs["model"]),
        ("CPU", specs["cpu"]),
        ("GPU", specs["gpu"]),
        ("Storage (/)", f"{sto['used_gb']} GB / {sto['total_gb']} GB ({sto['percent']}% used)"),
        (
            "Memory",
            f"{mem['used_gb']} GB / {mem['total_gb']} GB" + ("  •  ZRAM Active" if mem["zram_active"] else ""),
        ),
    ]

    # Battery is ONLY shown if running on a laptop with a detected battery!
    bat = specs.get("battery")
    if bat is not None:
        bat_desc = f"{bat['capacity']}% ({bat['status']})"
        if bat.get("health_percent") is not None:
            bat_desc += f"  •  Health: {bat['health_percent']}%"
        if bat.get("cycles") is not None:
            bat_desc += f"  •  Cycles: {bat['cycles']}"
        rows.append(("Battery Life & Health", bat_desc))

    for title, value in rows:
        r = Adw.ActionRow(title=title, subtitle=value)
        r.add_css_class("property")
        specs_group.add(r)
    page.add(specs_group)

    # ── 2. Dotfiles Maintenance: Updates, Doctor Health Check & Rollback ──────
    maint_group = Adw.PreferencesGroup(
        title="pee-dotfiles Maintenance",
        description=f"Version {__version__} • Commit {get_repo_head()} • {__repo__}",
    )

    upd_row = Adw.ActionRow(title="GitHub Updates", subtitle=f"Repository: {__repo_url__}")
    upd_btn = Gtk.Button(label="Check Updates")
    upd_btn.add_css_class("suggested-action")
    upd_btn.set_valign(Gtk.Align.CENTER)
    upd_btn.connect(
        "clicked",
        lambda *_: (subprocess.Popen(["pee-updater", "gui"]), notify_toast("Opening pee-dotfiles Updater...")),
    )
    upd_row.add_suffix(upd_btn)
    maint_group.add(upd_row)

    # Doctor Health Check
    doc_exp = Adw.ExpanderRow(title="Doctor (Health Check)", subtitle="Verify Arch/AUR tools, GTK4 bindings, and symlinks")
    for chk in run_doctor():
        sym = {"ok": "✓", "warn": "!", "error": "✗"}.get(chk["status"], "?")
        doc_exp.add_row(Adw.ActionRow(title=f"[{sym}] {chk['name']}", subtitle=f"{chk['category']} — {chk['detail']}"))
    maint_group.add(doc_exp)

    # Backup & Rollback (live-refreshable snapshot list!)
    bak_row = Adw.ActionRow(title="Config Snapshots & Rollback", subtitle="Auto-created before every install or GitHub update")
    bak_btn = Gtk.Button(label="Backup Now")
    bak_btn.set_valign(Gtk.Align.CENTER)

    snaps_list = Gtk.ListBox()
    snaps_list.set_selection_mode(Gtk.SelectionMode.NONE)
    snaps_list.add_css_class("boxed-list")

    def rebuild_snaps() -> None:
        while (child := snaps_list.get_first_child()) is not None:
            snaps_list.remove(child)
        snaps = list_backups()
        if not snaps:
            snaps_list.append(Adw.ActionRow(title="No snapshots yet", subtitle="Click 'Backup Now' to create a rollback point."))
            return
        for s in snaps[:6]:
            sr = Adw.ActionRow(
                title=s["name"],
                subtitle=f"Commit {s.get('repo_commit', '?')} • {', '.join(s.get('items', []))}",
            )
            rb = Gtk.Button(label="Restore")
            rb.add_css_class("destructive-action")
            rb.set_valign(Gtk.Align.CENTER)

            def do_restore(_b: Gtk.Button, path: str = s["path"], name: str = s["name"]) -> None:
                restore_backup(path)
                apply_all(load_settings(), reload_services=True)
                rebuild_snaps()
                notify_toast(f"Rolled back to {name}")

            rb.connect("clicked", do_restore)
            sr.add_suffix(rb)
            snaps_list.append(sr)

    def on_backup_now(_b: Gtk.Button) -> None:
        snap = create_backup("manual")
        rebuild_snaps()
        notify_toast(f"Backup created: {snap.name}")

    bak_btn.connect("clicked", on_backup_now)
    bak_row.add_suffix(bak_btn)
    maint_group.add(bak_row)
    rebuild_snaps()
    maint_group.add(snaps_list)
    page.add(maint_group)

    # ── 3. Credits ────────────────────────────────────────────────────────────
    cred_group = Adw.PreferencesGroup(title="Credits")
    cred_group.add(
        Adw.ActionRow(
            title="Created by Pee (piss96)",
            subtitle="pee-dotfiles — Clean, minimalist, daily-driver Hyprland dotfiles for Arch-based Linux.",
        )
    )
    cred_group.add(
        Adw.ActionRow(
            title="Open-Source Ecosystem",
            subtitle="Hyprland, Waybar, GTK4 & Libadwaita, swww, linux-wallpaperengine, SwayNC, Hyprlock, Hyprsunset, Cava, Matugen, grim/slurp, gpu-screen-recorder, cliphist, fcitx5-bamboo, Wine/UMU/DXVK, and CachyOS tuning.",
        )
    )
    cred_group.add(
        Adw.ActionRow(
            title="License",
            subtitle="MIT License — Free to customize, share, and contribute.",
        )
    )
    page.add(cred_group)

    return page
