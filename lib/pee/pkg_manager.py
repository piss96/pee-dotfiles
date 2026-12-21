"""Unified Package Manager backend for Arch repos (pacman), AUR (yay/paru), and Flatpak."""

from __future__ import annotations

import shutil
import subprocess
from dataclasses import dataclass
from typing import Any


@dataclass
class PackageResult:
    name: str
    version: str
    source: str  # arch | aur | flatpak
    description: str
    installed: bool = False
    pkg_id: str = ""  # Flatpak app-id or pacman/AUR pkgname


def get_aur_helper() -> str | None:
    for helper in ("yay", "paru"):
        if shutil.which(helper):
            return helper
    return None


def get_available_sources() -> dict[str, bool]:
    return {
        "arch": bool(shutil.which("pacman")),
        "aur": bool(get_aur_helper()),
        "flatpak": bool(shutil.which("flatpak")),
    }


def _parse_pacman_search(output: str, force_source: str | None = None) -> list[PackageResult]:
    results: list[PackageResult] = []
    lines = output.splitlines()
    i = 0
    while i < len(lines):
        header = lines[i]
        if "/" in header and not header.startswith(" "):
            parts = header.split()
            repo_pkg = parts[0]
            repo, pkg = repo_pkg.split("/", 1)
            ver = parts[1] if len(parts) > 1 else ""
            installed = "[installed" in header
            desc = lines[i + 1].strip() if (i + 1 < len(lines) and lines[i + 1].startswith(" ")) else ""
            src = force_source or ("aur" if repo == "aur" else "arch")
            results.append(
                PackageResult(
                    name=pkg,
                    version=ver,
                    source=src,
                    description=desc,
                    installed=installed,
                    pkg_id=pkg,
                )
            )
            i += 2
        else:
            i += 1
    return results


def search_packages(query: str, source_filter: str = "all", limit: int = 40) -> list[PackageResult]:
    """Search packages across official Arch repos, AUR (yay/paru), and Flatpak."""
    q = query.strip()
    if len(q) < 2:
        return []

    results: list[PackageResult] = []
    aur_helper = get_aur_helper()

    if source_filter in ("all", "arch", "aur"):
        if aur_helper and source_filter in ("all", "aur"):
            flag = "-Ssa" if source_filter == "aur" else "-Ss"
            try:
                out = subprocess.check_output(
                    [aur_helper, flag, "--color=never", q],
                    text=True,
                    stderr=subprocess.DEVNULL,
                    timeout=15,
                )
                results.extend(_parse_pacman_search(out)[:limit])
            except (OSError, subprocess.SubprocessError):
                pass
        elif shutil.which("pacman") and source_filter in ("all", "arch"):
            try:
                out = subprocess.check_output(
                    ["pacman", "-Ss", "--color=never", q],
                    text=True,
                    stderr=subprocess.DEVNULL,
                    timeout=10,
                )
                results.extend(_parse_pacman_search(out, force_source="arch")[:limit])
            except (OSError, subprocess.SubprocessError):
                pass

    if source_filter in ("all", "flatpak") and shutil.which("flatpak"):
        try:
            out = subprocess.check_output(
                ["flatpak", "search", "--columns=name,application,version,description", q],
                text=True,
                stderr=subprocess.DEVNULL,
                timeout=15,
            )
            installed_ids = set(list_flatpak_installed_ids())
            for line in out.splitlines()[:limit]:
                cols = line.split("\t")
                if len(cols) >= 2 and cols[1].strip():
                    app_id = cols[1].strip()
                    results.append(
                        PackageResult(
                            name=cols[0].strip(),
                            version=cols[2].strip() if len(cols) > 2 else "",
                            source="flatpak",
                            description=cols[3].strip() if len(cols) > 3 else app_id,
                            installed=app_id in installed_ids,
                            pkg_id=app_id,
                        )
                    )
        except (OSError, subprocess.SubprocessError):
            pass

    return results[: limit * 2]


def list_flatpak_installed_ids() -> list[str]:
    if not shutil.which("flatpak"):
        return []
    try:
        out = subprocess.check_output(
            ["flatpak", "list", "--app", "--columns=application"],
            text=True,
            stderr=subprocess.DEVNULL,
            timeout=6,
        )
        return [line.strip() for line in out.splitlines() if line.strip()]
    except (OSError, subprocess.SubprocessError):
        return []


def list_installed_packages(source_filter: str = "all", limit: int = 120) -> list[PackageResult]:
    """List explicitly installed Arch/AUR and Flatpak packages."""
    results: list[PackageResult] = []
    if source_filter in ("all", "arch", "aur") and shutil.which("pacman"):
        foreign: set[str] = set()
        try:
            out_m = subprocess.check_output(["pacman", "-Qmq"], text=True, stderr=subprocess.DEVNULL, timeout=5)
            foreign = {l.strip() for l in out_m.splitlines() if l.strip()}
        except (OSError, subprocess.SubprocessError):
            pass

        try:
            out = subprocess.check_output(["pacman", "-Qe"], text=True, stderr=subprocess.DEVNULL, timeout=5)
            for line in out.splitlines():
                parts = line.split()
                if not parts:
                    continue
                pkg = parts[0]
                ver = parts[1] if len(parts) > 1 else ""
                src = "aur" if pkg in foreign else "arch"
                if source_filter != "all" and src != source_filter:
                    continue
                results.append(PackageResult(name=pkg, version=ver, source=src, description="", installed=True, pkg_id=pkg))
        except (OSError, subprocess.SubprocessError):
            pass

    if source_filter in ("all", "flatpak") and shutil.which("flatpak"):
        try:
            out = subprocess.check_output(
                ["flatpak", "list", "--app", "--columns=name,application,version,description"],
                text=True,
                stderr=subprocess.DEVNULL,
                timeout=6,
            )
            for line in out.splitlines():
                cols = line.split("\t")
                if len(cols) >= 2:
                    results.append(
                        PackageResult(
                            name=cols[0].strip(),
                            version=cols[2].strip() if len(cols) > 2 else "",
                            source="flatpak",
                            description=cols[3].strip() if len(cols) > 3 else "",
                            installed=True,
                            pkg_id=cols[1].strip(),
                        )
                    )
        except (OSError, subprocess.SubprocessError):
            pass

    return results[:limit]


def build_install_command(pkg: PackageResult) -> list[str]:
    if pkg.source == "flatpak":
        return ["flatpak", "install", "-y", "flathub", pkg.pkg_id]
    helper = get_aur_helper()
    if pkg.source == "aur" and helper:
        return [helper, "-S", "--noconfirm", "--needed", pkg.pkg_id]
    if helper:
        return [helper, "-S", "--noconfirm", "--needed", pkg.pkg_id]
    return ["pkexec", "pacman", "-S", "--noconfirm", "--needed", pkg.pkg_id]


def build_remove_command(pkg: PackageResult) -> list[str]:
    if pkg.source == "flatpak":
        return ["flatpak", "uninstall", "-y", pkg.pkg_id]
    helper = get_aur_helper()
    if helper:
        return [helper, "-Rns", "--noconfirm", pkg.pkg_id]
    return ["pkexec", "pacman", "-Rns", "--noconfirm", pkg.pkg_id]


def build_update_all_command() -> str:
    parts: list[str] = []
    helper = get_aur_helper()
    if helper:
        parts.append(f"{helper} -Syu --noconfirm")
    elif shutil.which("pacman"):
        parts.append("pkexec pacman -Syu --noconfirm")
    if shutil.which("flatpak"):
        parts.append("flatpak update -y")
    return " && ".join(parts) if parts else "echo 'No supported package manager found'"
