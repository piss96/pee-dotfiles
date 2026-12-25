"""CachyOS-inspired CPU & RAM optimization helpers with cpupower clock-limit unlock."""

from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path
from typing import Any

from .paths import REPO_DIR
from .sysinfo import get_cpu_info

CPUPOWER_HELPER = Path("/usr/local/bin/pee-cpupower-helper")
VALID_PROFILES = ("power-saver", "balanced", "performance")


def _read_text(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8", errors="ignore").strip()
    except OSError:
        return ""


def get_cpu_governor_info() -> dict[str, Any]:
    """Read live CPU frequency governor, EPP, clocks, and ACPI _PPC clock-limit bypass state."""
    pol0 = Path("/sys/devices/system/cpu/cpufreq/policy0")
    gov = _read_text(pol0 / "scaling_governor") or "unknown"
    epp = _read_text(pol0 / "energy_performance_preference") or "none"
    driver = _read_text(pol0 / "scaling_driver") or "unknown"

    def _mhz(p: Path) -> int:
        raw = _read_text(p)
        return int(raw) // 1000 if raw.isdigit() else 0

    cur_mhz = _mhz(pol0 / "scaling_cur_freq")
    max_mhz = _mhz(pol0 / "scaling_max_freq")
    hw_max_mhz = _mhz(pol0 / "cpuinfo_max_freq")
    ppc_raw = _read_text(Path("/sys/module/processor/parameters/ignore_ppc")).lower()
    ignore_ppc = ppc_raw in ("1", "y", "true")

    if gov == "performance":
        inferred = "performance"
    elif gov == "powersave" and epp in ("power", "balance_power"):
        inferred = "power-saver"
    elif gov in ("schedutil", "ondemand", "conservative", "powersave"):
        inferred = "balanced"
    else:
        inferred = "balanced"

    return {
        "governor": gov,
        "epp": epp,
        "driver": driver,
        "cur_mhz": cur_mhz,
        "max_mhz": max_mhz,
        "hw_max_mhz": hw_max_mhz,
        "ignore_ppc": ignore_ppc,
        "inferred_profile": inferred,
    }


def set_power_profile(profile: str) -> tuple[bool, str]:
    """Apply CPU power profile via `cpupower` + clock-limit unlock (fallback: powerprofilesctl)."""
    target = profile if profile in VALID_PROFILES else "performance"

    # Sync power-profiles-daemon first (if active) so it never overrides cpupower afterward
    ppd_ok = False
    if shutil.which("powerprofilesctl"):
        res = subprocess.run(
            ["powerprofilesctl", "set", target],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=4,
        )
        ppd_ok = res.returncode == 0

    # Preferred path: dedicated root helper invoking `cpupower frequency-set`, EPP/EPB,
    # turbo enable, and ACPI _PPC + scaling_max_freq hardware clock-limit unlock
    if CPUPOWER_HELPER.is_file():
        cmd = [str(CPUPOWER_HELPER), target] if os.geteuid() == 0 else ["sudo", "-n", str(CPUPOWER_HELPER), target]
        try:
            res = subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=5)
            if res.returncode == 0:
                return True, f"cpupower ({target})"
        except (OSError, subprocess.SubprocessError):
            pass

    # Fallback: direct cpupower if running as root or passwordless sudo allows it
    if shutil.which("cpupower"):
        gov = "performance" if target == "performance" else ("powersave" if target == "power-saver" else "schedutil")
        cmd = ["cpupower", "frequency-set", "-g", gov]
        if os.geteuid() != 0:
            cmd = ["sudo", "-n", *cmd]
        try:
            res = subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=5)
            if res.returncode == 0:
                return True, f"cpupower -g {gov}"
        except (OSError, subprocess.SubprocessError):
            pass

    if ppd_ok:
        return True, f"powerprofilesctl ({target})"
    return False, "unavailable (run 'pee-perf apply' to enable cpupower clock-unlock helper)"


def get_optimization_status() -> dict[str, Any]:
    """Detect current state of CPU/RAM optimizations and cpupower clock unlock."""
    cpu = get_cpu_info()
    gov_info = get_cpu_governor_info()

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

    power_profile = str(gov_info["inferred_profile"])
    if gov_info["governor"] == "unknown" and shutil.which("powerprofilesctl"):
        try:
            power_profile = subprocess.check_output(
                ["powerprofilesctl", "get"], text=True, stderr=subprocess.DEVNULL, timeout=3
            ).strip()
        except (OSError, subprocess.SubprocessError):
            pass

    return {
        "cpu_arch_level": cpu["arch_level"],
        "cpupower_installed": bool(shutil.which("cpupower")),
        "cpupower_helper_installed": CPUPOWER_HELPER.is_file(),
        "cpu_governor": gov_info["governor"],
        "cpu_epp": gov_info["epp"],
        "cpu_driver": gov_info["driver"],
        "cpu_cur_mhz": gov_info["cur_mhz"],
        "cpu_max_mhz": gov_info["max_mhz"],
        "cpu_hw_max_mhz": gov_info["hw_max_mhz"],
        "ignore_ppc": gov_info["ignore_ppc"],
        "zram_active": zram_active,
        "sysctl_installed": sysctl_installed,
        "earlyoom_active": svc_active("earlyoom"),
        "ananicy_active": svc_active("ananicy-cpp"),
        "gamemode_installed": bool(shutil.which("gamemoderun")),
        "scx_supported": scx_supported,
        "scx_active": scx_active or "none",
        "power_profile": power_profile,
    }


def cycle_power_profile(current_hint: str | None = None) -> str:
    """Cycle CPU power profile (power-saver -> balanced -> performance) using cpupower."""
    gov_info = get_cpu_governor_info()
    current = current_hint if current_hint in VALID_PROFILES else str(gov_info["inferred_profile"])
    if gov_info["governor"] == "unknown" and not current_hint and shutil.which("powerprofilesctl"):
        try:
            current = subprocess.check_output(["powerprofilesctl", "get"], text=True, timeout=3).strip()
        except (OSError, subprocess.SubprocessError):
            current = "balanced"
    next_idx = (VALID_PROFILES.index(current) + 1) % len(VALID_PROFILES) if current in VALID_PROFILES else 2
    target = VALID_PROFILES[next_idx]
    ok, _msg = set_power_profile(target)
    return target if ok else "unavailable"


def build_apply_script(settings: dict[str, Any]) -> str:
    """Generate a single root shell script to apply cpupower unlock & CachyOS CPU/RAM tweaks via pkexec."""
    perf = settings.get("performance", {})
    home = settings.get("home", {})
    profile = str(home.get("power_profile", "performance"))
    if profile not in VALID_PROFILES:
        profile = "performance"
    sys_dir = REPO_DIR / "system"
    lines = ["#!/usr/bin/env bash", "set -euo pipefail"]

    if perf.get("cpupower_enabled", True):
        helper_src = sys_dir / "pee-cpupower-helper"
        lines.extend(
            [
                f'install -Dm755 "{helper_src}" /usr/local/bin/pee-cpupower-helper',
                'TARGET_USER="${PKEXEC_UID:+$(id -nu "$PKEXEC_UID" 2>/dev/null || true)}"',
                'TARGET_USER="${TARGET_USER:-${SUDO_USER:-}}"',
                "cat > /etc/sudoers.d/99-pee-cpupower <<'SUDOEOF'",
                "%wheel ALL=(root) NOPASSWD: /usr/local/bin/pee-cpupower-helper performance, /usr/local/bin/pee-cpupower-helper balanced, /usr/local/bin/pee-cpupower-helper power-saver, /usr/local/bin/pee-cpupower-helper status",
                "SUDOEOF",
                'if [ -n "$TARGET_USER" ] && [ "$TARGET_USER" != "root" ]; then',
                '    printf \'%s ALL=(root) NOPASSWD: /usr/local/bin/pee-cpupower-helper performance, /usr/local/bin/pee-cpupower-helper balanced, /usr/local/bin/pee-cpupower-helper power-saver, /usr/local/bin/pee-cpupower-helper status\\n\' "$TARGET_USER" >> /etc/sudoers.d/99-pee-cpupower',
                "fi",
                "chmod 0440 /etc/sudoers.d/99-pee-cpupower",
                "if command -v visudo >/dev/null 2>&1 && ! visudo -cf /etc/sudoers.d/99-pee-cpupower >/dev/null 2>&1; then",
                "    rm -f /etc/sudoers.d/99-pee-cpupower",
                "fi",
            ]
        )
        if perf.get("unlock_cpu_clock_limit", True):
            lines.extend(
                [
                    "mkdir -p /etc/modprobe.d",
                    "printf 'options processor ignore_ppc=1\\n' > /etc/modprobe.d/99-pee-cpupower.conf",
                ]
            )
        else:
            lines.append("rm -f /etc/modprobe.d/99-pee-cpupower.conf")
        lines.extend(
            [
                f"/usr/local/bin/pee-cpupower-helper {profile} || true",
                "systemctl enable --now cpupower.service 2>/dev/null || true",
            ]
        )
    else:
        lines.extend(
            [
                "rm -f /etc/modprobe.d/99-pee-cpupower.conf /etc/sudoers.d/99-pee-cpupower",
                "systemctl disable --now cpupower.service 2>/dev/null || true",
            ]
        )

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

