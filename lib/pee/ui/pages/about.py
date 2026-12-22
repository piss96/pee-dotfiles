"""About page: Hero Device Dashboard, Live Resource Gauges, System Specs (with conditional laptop Battery), Doctor, Backup/Rollback, and Credits."""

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


def build_about_page(
    settings: dict[str, Any],
    mark_dirty: Callable[[], None],
    notify_toast: Callable[[str], None],
    window: Gtk.Window,
) -> Gtk.Widget:
    page = Adw.PreferencesPage(title="About", icon_name="help-about-symbolic")
    specs = get_system_specs()
    mem = specs["memory"]
    sto = specs["storage"]
    bat = specs.get("battery")

    # ── 0. Hero Device & Live Resource Gauges ─────────────────────────────────
    hero_group = Adw.PreferencesGroup()
    hero_wrap = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)

    hero_card = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=16)
    hero_card.add_css_class("pee-hero-card")

    ico = Gtk.Image.new_from_icon_name("computer-symbolic")
    ico.set_pixel_size(48)
    hero_card.append(ico)

    hero_txt = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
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

    ver_badge = Gtk.Label(label=f"pee-dotfiles v{__version__}")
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
            "Storage (/)",
            f"{sto['used_gb']} / {sto['total_gb']} GB",
            f"{sto_pct}% used",
            sto_pct / 100.0,
        )
    )

    # Battery tile ONLY shown on laptops with a detected battery
    if bat is not None:
        cap = int(bat.get("capacity", 0))
        b_detail = str(bat.get("status", "Unknown"))
        if bat.get("health_percent") is not None:
            b_detail += f" • Health {bat['health_percent']}%"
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
    hero_group.add(hero_wrap)
    page.add(hero_group)

    # ── 1. Detailed Hardware Specifications ───────────────────────────────────
    specs_group = Adw.PreferencesGroup(title="System Specifications")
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

    # Color-coded Doctor Health Check
    doc_results = run_doctor()
    ok_cnt = sum(1 for c in doc_results if c["status"] == "ok")
    err_cnt = sum(1 for c in doc_results if c["status"] == "error")
    doc_exp = Adw.ExpanderRow(
        title="Doctor (Health Check)",
        subtitle=f"{ok_cnt}/{len(doc_results)} checks passing" + (f" • {err_cnt} core missing" if err_cnt else " • All core healthy"),
    )
    for chk in doc_results:
        row = Adw.ActionRow(title=chk["name"], subtitle=f"{chk['category']} — {chk['detail']}")
        badge = Gtk.Label(label={"ok": "OK", "warn": "OPTIONAL", "error": "MISSING"}.get(chk["status"], "?"))
        badge.add_css_class("pee-badge")
        badge.add_css_class({"ok": "pee-badge-live", "warn": "pee-badge-warn", "error": "pee-badge-err"}.get(chk["status"], ""))
        badge.set_valign(Gtk.Align.CENTER)
        row.add_suffix(badge)
        doc_exp.add_row(row)
    maint_group.add(doc_exp)

    # Backup & Rollback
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
            subtitle="Hyprland, Waybar, GTK4 & Libadwaita, gtk4-layer-shell, awww / swww, linux-wallpaperengine, SwayNC, Hyprlock, Hyprsunset, Cava, Matugen, grim/slurp, gpu-screen-recorder, cliphist, fcitx5-bamboo, Papirus Icons, Wine/UMU/DXVK, and CachyOS tuning.",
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
