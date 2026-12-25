"""CachyOS-inspired CPU & RAM Optimization page."""

from __future__ import annotations

import subprocess
from typing import Any, Callable

import gi  # type: ignore

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gtk  # type: ignore

from ...perf_manager import get_optimization_status, set_power_profile


def build_performance_page(
    settings: dict[str, Any],
    mark_dirty: Callable[[], None],
    notify_toast: Callable[[str], None],
    save_before_apply: Callable[[], None],
    window: Gtk.Window,
) -> Gtk.Widget:
    page = Adw.PreferencesPage(title="Performance", icon_name="speedometer-symbolic")
    perf = settings["performance"]
    home = settings["home"]
    status = get_optimization_status()

    # ── 1. Hardware & Optimization Status ─────────────────────────────────────
    mhz_desc = (
        f"  •  Clock ceiling: {status['cpu_max_mhz']} / {status['cpu_hw_max_mhz']} MHz"
        if status.get("cpu_hw_max_mhz")
        else ""
    )
    stat_group = Adw.PreferencesGroup(
        title="CPU Governor & CachyOS Memory Status",
        description=f"Detected CPU: {status['cpu_arch_level']} • Driver: {status['cpu_driver']}{mhz_desc}",
    )
    badges = Gtk.FlowBox()
    badges.set_selection_mode(Gtk.SelectionMode.NONE)
    badges.set_max_children_per_line(4)
    badges.set_column_spacing(6)
    badges.set_row_spacing(6)
    for label, active in (
        (f"Governor: {status['cpu_governor']}", status["cpu_governor"] == "performance"),
        ("Clock Limit Unlocked" if status["ignore_ppc"] else "ACPI _PPC Active", status["ignore_ppc"]),
        ("cpupower Ready" if status["cpupower_helper_installed"] else "cpupower Needs Apply", status["cpupower_helper_installed"]),
        (f"CPU {status['cpu_arch_level']}", True),
        ("ZRAM Active" if status["zram_active"] else "ZRAM Off", status["zram_active"]),
        ("Sysctl Tuned" if status["sysctl_installed"] else "Sysctl Default", status["sysctl_installed"]),
        ("EarlyOOM Active" if status["earlyoom_active"] else "EarlyOOM Off", status["earlyoom_active"]),
        ("Ananicy-CPP Active" if status["ananicy_active"] else "Ananicy-CPP Off", status["ananicy_active"]),
        (f"sched_ext: {status['scx_active']}", status["scx_active"] != "none"),
    ):
        b = Gtk.Label(label=label)
        b.add_css_class("pee-badge")
        b.add_css_class("pee-badge-live" if active else "pee-badge-warn")
        badges.append(b)
    stat_group.add(badges)
    page.add(stat_group)

    # ── 2. cpupower Governor & Hardware Clock-Limit Unlock ────────────────────
    cpupower_group = Adw.PreferencesGroup(
        title="cpupower Governor & Full Clock Unlock",
        description="Uses `cpupower frequency-set` + Intel/AMD EPP/EPB + kernel `ignore_ppc=1` to bypass firmware/BIOS CPU clock throttling.",
    )
    cp_sw = Adw.SwitchRow(
        title="Manage CPU Governor with cpupower",
        subtitle="Installs passwordless `/usr/local/bin/pee-cpupower-helper` and enables `cpupower.service` on boot",
        active=bool(perf.get("cpupower_enabled", True)),
    )
    cp_sw.connect("notify::active", lambda r, *_: (perf.__setitem__("cpupower_enabled", r.get_active()), mark_dirty()))
    cpupower_group.add(cp_sw)

    ppc_sw = Adw.SwitchRow(
        title="Bypass Hardware / BIOS CPU Clock Limit (ignore_ppc=1)",
        subtitle="Unlocks full `cpuinfo_max_freq`, enables Turbo Boost, and sets Energy Perf Bias = 0 in Performance mode",
        active=bool(perf.get("unlock_cpu_clock_limit", True)),
    )
    ppc_sw.connect(
        "notify::active",
        lambda r, *_: (perf.__setitem__("unlock_cpu_clock_limit", r.get_active()), mark_dirty()),
    )
    cpupower_group.add(ppc_sw)

    boost_row = Adw.ActionRow(
        title="Unlock Full Performance Now",
        subtitle="Applies `cpupower frequency-set -g performance`, Turbo Boost, and max clock ceiling immediately",
    )
    boost_btn = Gtk.Button(label="Set Performance")
    boost_btn.add_css_class("suggested-action")
    boost_btn.set_valign(Gtk.Align.CENTER)

    def on_boost_now(_b: Gtk.Button) -> None:
        home["power_profile"] = "performance"
        ok, detail = set_power_profile("performance")
        if ok:
            notify_toast(f"CPU governor unlocked: {detail}")
        else:
            notify_toast("Click 'Apply System Tweaks' once to install the passwordless cpupower helper")

    boost_btn.connect("clicked", on_boost_now)
    boost_row.add_suffix(boost_btn)
    cpupower_group.add(boost_row)
    page.add(cpupower_group)

    # ── 3. RAM & Responsiveness Tweaks ────────────────────────────────────────
    mem_group = Adw.PreferencesGroup(title="Memory & Zero-Freeze Optimizations")

    for key, title, sub in (
        ("zram_enabled", "ZRAM Compressed Memory (zstd)", "Compresses unused RAM in-memory so low-RAM PCs feel like they have 2x memory"),
        ("sysctl_tuning", "CachyOS Sysctl Kernel Tuning", "Optimizes vm.swappiness, vfs_cache_pressure, max_map_count (for Wine/games), and TCP BBR"),
        ("earlyoom_enabled", "EarlyOOM Freeze Protection", "Prevents total desktop lockups when an app leaks memory"),
        ("ananicy_enabled", "Ananicy-CPP Auto Process Priority", "Automatically boosts active apps/games and lowers background task priority"),
        ("gamemode_enabled", "Feral GameMode", "Auto-enables CPU performance governor for games and Windows .exe apps"),
    ):
        sw = Adw.SwitchRow(title=title, subtitle=sub, active=bool(perf.get(key, True)))
        sw.connect("notify::active", lambda r, _p, k=key: (perf.__setitem__(k, r.get_active()), mark_dirty()))
        mem_group.add(sw)

    low_ram = Adw.SwitchRow(
        title="Low-RAM Hyprland Mode",
        subtitle="Disables Hyprland blur & shadows to cut idle VRAM/RAM usage even further",
        active=bool(home.get("low_ram_mode", False)),
    )
    low_ram.connect("notify::active", lambda r, *_: (home.__setitem__("low_ram_mode", r.get_active()), mark_dirty()))
    mem_group.add(low_ram)
    page.add(mem_group)

    # ── 4. CPU Scheduler (sched_ext) & Apply Root Changes ─────────────────────
    cpu_group = Adw.PreferencesGroup(
        title="CPU Scheduler (sched_ext / CachyOS)",
        description="Requires a sched_ext-capable kernel (Linux 6.12+, linux-cachyos, or linux-zen) + `scx-scheds`.",
    )
    scx_ids = ["none", "scx_lavd", "scx_bpfland", "scx_rusty"]
    scx_labels = [
        "Default Linux Kernel Scheduler (EEVDF)",
        "scx_lavd (Best for Gaming & Interactive Desktop Latency)",
        "scx_bpfland (Snappy Low-Latency Desktop)",
        "scx_rusty (Balanced Multi-Core Throughput)",
    ]
    scx_row = Adw.ComboRow(title="sched_ext Scheduler", model=Gtk.StringList.new(scx_labels))
    cur_scx = str(perf.get("scx_scheduler", "none"))
    scx_row.set_selected(scx_ids.index(cur_scx) if cur_scx in scx_ids else 0)
    scx_row.connect("notify::selected", lambda r, *_: (perf.__setitem__("scx_scheduler", scx_ids[r.get_selected()]), mark_dirty()))
    cpu_group.add(scx_row)

    apply_row = Adw.ActionRow(
        title="Apply System-Level CPU & RAM Optimizations",
        subtitle="Installs cpupower clock-unlock helper, ignore_ppc=1, sysctl, zram, earlyoom, ananicy-cpp & scx (prompts via pkexec)",
    )
    apply_btn = Gtk.Button(label="Apply System Tweaks")
    apply_btn.add_css_class("suggested-action")
    apply_btn.set_valign(Gtk.Align.CENTER)

    def on_apply_perf(_b: Gtk.Button) -> None:
        save_before_apply()
        subprocess.Popen(["pee-perf", "apply"])
        notify_toast("Applying cpupower clock-unlock & CachyOS optimizations...")

    apply_btn.connect("clicked", on_apply_perf)
    apply_row.add_suffix(apply_btn)
    cpu_group.add(apply_row)
    page.add(cpu_group)

    return page
