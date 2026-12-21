"""CachyOS-inspired CPU & RAM optimization helpers for Arch-based distros."""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path
from typing import Any

from .paths import REPO_DIR
from .sysinfo import get_cpu_info


def get_optimization_status() -> dict[str, Any]:
    """Detect current state of CPU/RAM optimizations."""
    cpu = get_cpu_info()

    def svc_active(name: str) -> bool:
        if not shutil.which("systemctl"):
            return False
        res = subprocess.run(["systemctl", "is-active", name], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return res.returncode == 0

    zram_active = any(Path("/sys/block").glob("zram*")) if Path("/sys/block").exists() else False
    sysctl_installed = Path("/etc/sysctl.d/99-pee-perf.conf").exists()
    scx_state_file = Path("/sys/kernel/sched_ext/state")
    scx_ops_file = Path("/sys/kernel/sched_ext/root/ops")
    scx_supported = scx_state_file.exists()
    scx_active = scx_ops_file.read_text(encoding="utf-8", errors="ignore").strip() if scx_ops_file.exists() else "none"

    power_profile = "balanced"
    if shutil.which("powerprofilesctl"):
        try:
            power_profile = subprocess.check_output(
                ["powerprofilesctl", "get"], text=True, stderr=subprocess.DEVNULL, timeout=3
            ).strip()
        except (OSError, subprocess.SubprocessError):
            pass

    return {
        "cpu_arch_level": cpu["arch_level"],
        "zram_active": zram_active,
        "sysctl_installed": sysctl_installed,
        "earlyoom_active": svc_active("earlyoom"),
        "ananicy_active": svc_active("ananicy-cpp"),
        "gamemode_installed": bool(shutil.which("gamemoderun")),
        "scx_supported": scx_supported,
        "scx_active": scx_active or "none",
        "power_profile": power_profile,
    }


def cycle_power_profile() -> str:
    """Cycle power-profiles-daemon between power-saver -> balanced -> performance."""
    order = ["power-saver", "balanced", "performance"]
    if not shutil.which("powerprofilesctl"):
        return "unavailable"
    try:
        current = subprocess.check_output(["powerprofilesctl", "get"], text=True, timeout=3).strip()
    except (OSError, subprocess.SubprocessError):
        current = "balanced"
    next_idx = (order.index(current) + 1) % len(order) if current in order else 1
    target = order[next_idx]
    subprocess.run(["powerprofilesctl", "set", target], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return target


def build_apply_script(settings: dict[str, Any]) -> str:
    """Generate a single root shell script to apply selected CachyOS CPU/RAM tweaks via pkexec."""
    perf = settings.get("performance", {})
    sys_dir = REPO_DIR / "system"
    lines = ["#!/usr/bin/env bash", "set -euo pipefail"]

    if perf.get("sysctl_tuning", True):
        src = sys_dir / "99-pee-perf.conf"
        lines.append(f'install -Dm644 "{src}" /etc/sysctl.d/99-pee-perf.conf')
        lines.append("sysctl --system >/dev/null 2>&1 || true")
    else:
        lines.append("rm -f /etc/sysctl.d/99-pee-perf.conf")

    if perf.get("zram_enabled", True):
        src = sys_dir / "zram-generator.conf"
        lines.append(f'install -Dm644 "{src}" /etc/systemd/zram-generator.conf')
        lines.append("systemctl daemon-reload")
        lines.append("systemctl restart systemd-zram-setup@zram0.service 2>/dev/null || true")

    if perf.get("earlyoom_enabled", True):
        src = sys_dir / "earlyoom.conf"
        lines.append(f'install -Dm644 "{src}" /etc/default/earlyoom')
        lines.append("systemctl enable --now earlyoom 2>/dev/null || true")
    else:
        lines.append("systemctl disable --now earlyoom 2>/dev/null || true")

    if perf.get("ananicy_enabled", True):
        lines.append("systemctl enable --now ananicy-cpp 2>/dev/null || true")
    else:
        lines.append("systemctl disable --now ananicy-cpp 2>/dev/null || true")

    scx = str(perf.get("scx_scheduler", "none"))
    if scx in ("scx_lavd", "scx_bpfland", "scx_rusty"):
        lines.append(
            f'if [ -f /etc/default/scx ]; then sed -i "s/^SCX_SCHEDULER=.*/SCX_SCHEDULER={scx}/" /etc/default/scx; '
            f'else echo "SCX_SCHEDULER={scx}" > /etc/default/scx; fi'
        )
        lines.append("systemctl enable --now scx 2>/dev/null || true")
    else:
        lines.append("systemctl disable --now scx 2>/dev/null || true")

    return "\n".join(lines) + "\n"
