"""Performance page: Clean cpupower profile hero, 1-click CachyOS preset & tucked advanced tweaks."""

from __future__ import annotations

import subprocess
import threading
from typing import Any, Callable

import gi  # type: ignore

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, GLib, Gtk  # type: ignore

from ...perf_manager import get_optimization_status, set_power_profile
from ..widgets import add_row_icon, make_icon_badge, make_segmented_control


def build_performance_page(
    settings: dict[str, Any],
    mark_dirty: Callable[[], None],
    notify_toast: Callable[[str], None],
    save_before_apply: Callable[[], None],
    window: Gtk.Window,
) -> Gtk.Widget:
    _ = window
    page = Adw.PreferencesPage(title="Performance", icon_name="power-profile-performance-symbolic")
    perf = settings["performance"]
    home = settings["home"]
    status = get_optimization_status()

    # ── 1. Calm Live CPU & cpupower Hero Card ─────────────────────────────────
    hero_group = Adw.PreferencesGroup()
    hero_card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
    hero_card.add_css_class("pee-hero-card")

    top_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
    top_row.append(make_icon_badge("power-profile-performance-symbolic", accent=True, size=20))

    meta_col = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
    meta_col.set_hexpand(True)
    mhz_txt = f"{status['cpu_max_mhz']} / {status['cpu_hw_max_mhz']} MHz" if status.get("cpu_hw_max_mhz") else status["cpu_arch_level"]
    title_lbl = Gtk.Label(label=f"CPU Governor: {status['cpu_governor'].title()}", xalign=0)
    title_lbl.add_css_class("title-3")
    sub_lbl = Gtk.Label(label=f"{status['cpu_driver']}  •  {mhz_txt}", xalign=0)
    sub_lbl.add_css_class("dim-label")
    meta_col.append(title_lbl)
    meta_col.append(sub_lbl)
    top_row.append(meta_col)

    ppc_badge = Gtk.Label(label="Clock Unlocked" if status["ignore_ppc"] else "Stock Limit")
    ppc_badge.add_css_class("pee-badge")
    ppc_badge.add_css_class("pee-badge-live" if status["ignore_ppc"] else "pee-badge-warn")
    ppc_badge.set_valign(Gtk.Align.CENTER)
    top_row.append(ppc_badge)
    hero_card.append(top_row)

    # 1-Click CPU Power Mode Selector
    def _on_pick_profile(val: str) -> None:
        home["power_profile"] = val
        mark_dirty()

        def worker() -> None:
            ok, detail = set_power_profile(val)
            msg = f"cpupower switched to {val}" if ok else f"{detail}"
            GLib.idle_add(lambda: (notify_toast(msg), False)[1])

        threading.Thread(target=worker, daemon=True).start()

    prof_seg = make_segmented_control(
        [("power-saver", "Power Saver"), ("balanced", "Balanced"), ("performance", "Full Performance")],
        str(home.get("power_profile", "performance")),
        _on_pick_profile,
    )
    prof_seg.set_halign(Gtk.Align.START)
    hero_card.append(prof_seg)

    hero_group.add(hero_card)
    page.add(hero_group)

    # ── 2. Essential Optimizations ────────────────────────────────────────────
    core_group = Adw.PreferencesGroup(title="System Tuning")

    apply_row = Adw.ActionRow(
        title="Apply CachyOS &amp; cpupower Preset",
        subtitle="Installs clock-limit unlock, ZRAM, EarlyOOM, Ananicy &amp; sysctl tweaks",
    )
    add_row_icon(apply_row, "emblem-system-symbolic", accent=True)
    apply_btn = Gtk.Button(label="Optimize Now")
    apply_btn.add_css_class("suggested-action")
    apply_btn.set_valign(Gtk.Align.CENTER)

    def on_apply_perf(_b: Gtk.Button) -> None:
        save_before_apply()
        subprocess.Popen(["pee-perf", "apply"])
        notify_toast("Applying cpupower & CachyOS optimizations...")

    apply_btn.connect("clicked", on_apply_perf)
    apply_row.add_suffix(apply_btn)
    core_group.add(apply_row)

    ppc_sw = Adw.SwitchRow(
        title="Unlock Hardware CPU Clock Limit",
        subtitle="Bypasses BIOS/ACPI frequency caps (ignore_ppc=1) &amp; enables Turbo Boost",
        active=bool(perf.get("unlock_cpu_clock_limit", True)),
    )
    add_row_icon(ppc_sw, "power-profile-performance-symbolic")
    ppc_sw.connect("notify::active", lambda r, *_: (perf.__setitem__("unlock_cpu_clock_limit", r.get_active()), mark_dirty()))
    core_group.add(ppc_sw)

    low_ram = Adw.SwitchRow(
        title="Low-RAM Visual Mode",
        subtitle="Disables Hyprland blur &amp; shadows to minimize idle RAM/VRAM",
        active=bool(home.get("low_ram_mode", False)),
    )
    add_row_icon(low_ram, "drive-harddisk-solidstate-symbolic")
    low_ram.connect("notify::active", lambda r, *_: (home.__setitem__("low_ram_mode", r.get_active()), mark_dirty()))
    core_group.add(low_ram)
    page.add(core_group)

    # ── 3. Collapsible Advanced System Tweaks ─────────────────────────────────
    adv_group = Adw.PreferencesGroup()
    active_count = sum(
        1
        for k in ("cpupower_enabled", "zram_enabled", "sysctl_tuning", "earlyoom_enabled", "ananicy_enabled", "gamemode_enabled")
        if perf.get(k, True)
    )
    adv_exp = Adw.ExpanderRow(
        title="Advanced Kernel &amp; Memory Tweaks",
        subtitle=f"{active_count} optimizations enabled • sched_ext: {status['scx_active']}",
    )
    add_row_icon(adv_exp, "preferences-system-symbolic")

    for key, title, sub in (
        ("cpupower_enabled", "cpupower Boot Service", "Manages CPU governor via cpupower on startup"),
        ("zram_enabled", "ZRAM Compressed Memory (zstd)", "Compresses idle pages in RAM to prevent swapping"),
        ("sysctl_tuning", "CachyOS Kernel Sysctl", "Tunes swappiness, cache pressure, map count &amp; TCP BBR"),
        ("earlyoom_enabled", "EarlyOOM Freeze Guard", "Prevents desktop lockups if an app leaks memory"),
        ("ananicy_enabled", "Ananicy-CPP Auto Priority", "Boosts active apps &amp; games over background jobs"),
        ("gamemode_enabled", "Feral GameMode", "Auto-boosts CPU governor when launching games or .exe apps"),
    ):
        sw = Adw.SwitchRow(title=title, subtitle=sub, active=bool(perf.get(key, True)))
        sw.connect("notify::active", lambda r, _p, k=key: (perf.__setitem__(k, r.get_active()), mark_dirty()))
        adv_exp.add_row(sw)

    scx_ids = ["none", "scx_lavd", "scx_bpfland", "scx_rusty"]
    scx_labels = [
        "Default Kernel Scheduler (EEVDF)",
        "scx_lavd (Gaming & Low Latency)",
        "scx_bpfland (Snappy Desktop)",
        "scx_rusty (Multi-Core Throughput)",
    ]
    scx_row = Adw.ComboRow(title="CPU Scheduler (sched_ext)", model=Gtk.StringList.new(scx_labels))
    cur_scx = str(perf.get("scx_scheduler", "none"))
    scx_row.set_selected(scx_ids.index(cur_scx) if cur_scx in scx_ids else 0)
    scx_row.connect("notify::selected", lambda r, *_: (perf.__setitem__("scx_scheduler", scx_ids[r.get_selected()]), mark_dirty()))
    adv_exp.add_row(scx_row)

    adv_group.add(adv_exp)
    page.add(adv_group)
    return page
