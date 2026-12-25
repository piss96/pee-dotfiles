"""About page: Clean Device Hero, Live Meters, 2-Column Hardware Grid, and Collapsible Maintenance & Credits."""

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
from ..widgets import add_row_icon, esc


def _make_meter_tile(title: str, headline: str, detail: str, fraction: float, badge_text: str = "") -> Gtk.Box:
    card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
    card.add_css_class("pee-stat-card")
    card.set_hexpand(True)

    top = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
    t_lbl = Gtk.Label(label=title, xalign=0)
    t_lbl.add_css_class("dim-label")
    t_lbl.set_hexpand(True)
    top.append(t_lbl)
    if badge_text:
        b = Gtk.Label(label=badge_text)
        b.add_css_class("pee-badge")
        b.add_css_class("pee-badge-live")
        top.append(b)
    card.append(top)

    val_lbl = Gtk.Label(label=headline, xalign=0)
    val_lbl.add_css_class("title-3")
    card.append(val_lbl)

    bar = Gtk.ProgressBar()
    bar.add_css_class("pee-meter")
    bar.set_fraction(max(0.0, min(1.0, fraction)))
    card.append(bar)

    sub = Gtk.Label(label=detail, xalign=0)
    sub.add_css_class("dim-label")
    sub.set_ellipsize(3)
    card.append(sub)
    return card


def _make_spec_cell(label: str, value: str) -> Gtk.Box:
    cell = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
    cell.add_css_class("pee-spec-cell")
    cell.set_hexpand(True)
    k = Gtk.Label(label=label, xalign=0)
    k.add_css_class("dim-label")
    v = Gtk.Label(label=value, xalign=0)
    v.add_css_class("heading")
    v.set_ellipsize(3)
    v.set_tooltip_text(value)
    cell.append(k)
    cell.append(v)
    return cell


def build_about_page(
    settings: dict[str, Any],
    mark_dirty: Callable[[], None],
    notify_toast: Callable[[str], None],
    window: Gtk.Window,
) -> Gtk.Widget:
    _ = (settings, mark_dirty, window)
    page = Adw.PreferencesPage(title="About", icon_name="help-about-symbolic")
    specs = get_system_specs()
    mem = specs["memory"]
    sto = specs["storage"]
    bat = specs.get("battery")

    # ── 1. Device Hero & Live Resource Gauges ─────────────────────────────────
    hero_group = Adw.PreferencesGroup()
    hero_wrap = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)

    hero_card = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=14)
    hero_card.add_css_class("pee-hero-card")

    ico = Gtk.Image.new_from_icon_name("computer-symbolic")
    ico.set_pixel_size(42)
    hero_card.append(ico)

    hero_txt = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=3)
    hero_txt.set_hexpand(True)
    h_title = Gtk.Label(label=specs["model"], xalign=0)
    h_title.add_css_class("title-2")
    h_title.set_ellipsize(3)
    h_sub = Gtk.Label(label=f"{specs['distro']}  •  {specs['os']}  •  {specs['user']}", xalign=0)
    h_sub.add_css_class("dim-label")
    h_sub.set_ellipsize(3)
    hero_txt.append(h_title)
    hero_txt.append(h_sub)
    hero_card.append(hero_txt)

    ver_badge = Gtk.Label(label=f"v{__version__}")
    ver_badge.add_css_class("pee-brand-pill")
    ver_badge.set_valign(Gtk.Align.CENTER)
    hero_card.append(ver_badge)
    hero_wrap.append(hero_card)

    meters_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
    meters_row.set_homogeneous(True)

    mem_total = max(0.1, float(mem.get("total_gb", 1.0)))
    mem_used = float(mem.get("used_gb", 0.0))
    meters_row.append(
        _make_meter_tile(
            "Memory",
            f"{mem_used} / {mem_total} GB",
            f"{int((mem_used / mem_total) * 100)}% used",
            mem_used / mem_total,
            badge_text="ZRAM" if mem.get("zram_active") else "",
        )
    )

    sto_pct = float(sto.get("percent", 0))
    meters_row.append(
        _make_meter_tile(
            "Storage",
            f"{sto['used_gb']} / {sto['total_gb']} GB",
            f"{sto_pct}% used",
            sto_pct / 100.0,
        )
    )

    if bat is not None:
        cap = int(bat.get("capacity", 0))
        b_detail = str(bat.get("status", "Unknown"))
        if bat.get("health_percent") is not None:
            b_detail += f" • Health {bat['health_percent']}%"
        if bat.get("cycles") is not None:
            b_detail += f" • {bat['cycles']} cycles"
        meters_row.append(
            _make_meter_tile(
                "Battery",
                f"{cap}%",
                b_detail,
                cap / 100.0,
                badge_text="Laptop",
            )
        )

    hero_wrap.append(meters_row)

    # Compact 2-column Hardware Grid (no redundant repetition of Memory/Storage/Battery!)
    hw_grid = Gtk.Grid()
    hw_grid.set_column_spacing(10)
    hw_grid.set_row_spacing(10)
    hw_grid.set_column_homogeneous(True)
    hw_items = [
        ("Processor", specs["cpu"]),
        ("Graphics", specs["gpu"]),
        ("Operating System", f"{specs['distro']} ({specs['os']})"),
        ("Dotfiles Build", f"{__repo__} • {get_repo_head()}"),
    ]
    for idx, (label, val) in enumerate(hw_items):
        hw_grid.attach(_make_spec_cell(label, val), idx % 2, idx // 2, 1, 1)
    hero_wrap.append(hw_grid)

    hero_group.add(hero_wrap)
    page.add(hero_group)

    # ── 2. Maintenance & Credits (Tidy Collapsible Drawers) ───────────────────
    maint_group = Adw.PreferencesGroup(title="Maintenance &amp; Credits")

    upd_row = Adw.ActionRow(title="Check for Updates", subtitle=esc(__repo_url__))
    add_row_icon(upd_row, "software-update-available-symbolic", accent=True)
    upd_btn = Gtk.Button(label="Check Updates")
    upd_btn.add_css_class("suggested-action")
    upd_btn.set_valign(Gtk.Align.CENTER)
    upd_btn.connect(
        "clicked",
        lambda *_: (subprocess.Popen(["pee-updater", "gui"]), notify_toast("Opening pee-dotfiles Updater...")),
    )
    upd_row.add_suffix(upd_btn)
    maint_group.add(upd_row)

    # Doctor Health Check (collapsed by default)
    doc_results = run_doctor()
    ok_cnt = sum(1 for c in doc_results if c["status"] == "ok")
    err_cnt = sum(1 for c in doc_results if c["status"] == "error")
    doc_exp = Adw.ExpanderRow(
        title="System Health Check (Doctor)",
        subtitle=f"{ok_cnt}/{len(doc_results)} passing" + (f" • {err_cnt} core missing" if err_cnt else " • All core ready"),
    )
    add_row_icon(doc_exp, "emblem-ok-symbolic")
    for chk in doc_results:
        row = Adw.ActionRow(title=esc(chk["name"]), subtitle=esc(f"{chk['category']} — {chk['detail']}"))
        badge = Gtk.Label(label={"ok": "OK", "warn": "OPTIONAL", "error": "MISSING"}.get(chk["status"], "?"))
        badge.add_css_class("pee-badge")
        badge.add_css_class({"ok": "pee-badge-live", "warn": "pee-badge-warn", "error": "pee-badge-err"}.get(chk["status"], ""))
        badge.set_valign(Gtk.Align.CENTER)
        row.add_suffix(badge)
        doc_exp.add_row(row)
    maint_group.add(doc_exp)

    # Config Snapshots & Rollback (collapsed by default)
    snaps_exp = Adw.ExpanderRow(
        title="Backups &amp; Rollback",
        subtitle=f"{len(list_backups())} snapshots available",
    )
    add_row_icon(snaps_exp, "document-revert-symbolic")

    snaps_holder = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
    snaps_holder.set_margin_top(8)
    snaps_holder.set_margin_bottom(8)
    snaps_holder.set_margin_start(12)
    snaps_holder.set_margin_end(12)

    bak_btn = Gtk.Button(label="Create Snapshot Now")
    bak_btn.set_halign(Gtk.Align.START)
    snaps_holder.append(bak_btn)

    snaps_list = Gtk.ListBox()
    snaps_list.set_selection_mode(Gtk.SelectionMode.NONE)
    snaps_list.add_css_class("boxed-list")
    snaps_holder.append(snaps_list)

    def rebuild_snaps() -> None:
        while (child := snaps_list.get_first_child()) is not None:
            snaps_list.remove(child)
        snaps = list_backups()
        snaps_exp.set_subtitle(f"{len(snaps)} snapshots available")
        if not snaps:
            snaps_list.append(Adw.ActionRow(title="No snapshots yet", subtitle="Click Create Snapshot Now to save a restore point."))
            return
        for s in snaps[:6]:
            sr = Adw.ActionRow(
                title=esc(s["name"]),
                subtitle=esc(f"Commit {s.get('repo_commit', '?')} • {', '.join(s.get('items', []))}"),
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
    rebuild_snaps()

    snaps_row = Gtk.ListBoxRow()
    snaps_row.set_selectable(False)
    snaps_row.set_activatable(False)
    snaps_row.set_child(snaps_holder)
    snaps_exp.add_row(snaps_row)
    maint_group.add(snaps_exp)

    # Credits (collapsed by default)
    cred_exp = Adw.ExpanderRow(title="Credits &amp; License", subtitle="Created by Pee (piss96) • MIT License")
    add_row_icon(cred_exp, "emblem-favorite-symbolic")
    cred_exp.add_row(
        Adw.ActionRow(
            title="Created by Pee (piss96)",
            subtitle="pee-dotfiles — Minimalist, daily-driver Hyprland dotfiles for Arch Linux.",
        )
    )
    cred_exp.add_row(
        Adw.ActionRow(
            title="Open-Source Ecosystem",
            subtitle="Hyprland, Waybar, GTK4 &amp; Libadwaita, awww, linux-wallpaperengine, SwayNC, Hyprlock, Hyprsunset, Cava, Matugen, grim/slurp, gpu-screen-recorder, cliphist, fcitx5-bamboo, Wine/UMU/DXVK &amp; CachyOS.",
        )
    )
    cred_exp.add_row(
        Adw.ActionRow(
            title="License",
            subtitle="MIT License — Free to customize, share, and contribute.",
        )
    )
    maint_group.add(cred_exp)

    page.add(maint_group)
    return page
