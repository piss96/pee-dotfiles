"""Backup, 1-click Rollback, and Health Check ('Doctor') for pee-dotfiles."""

from __future__ import annotations

import datetime as dt
import json
import shutil
import subprocess
from pathlib import Path
from typing import Any

from .paths import (
    BACKUPS_DIR,
    FASTFETCH_DIR,
    FCITX5_DIR,
    FOOT_DIR,
    HYPR_DIR,
    KITTY_DIR,
    PEE_CONFIG_DIR,
    REPO_DIR,
    SWAYNC_DIR,
    WAYBAR_DIR,
)

MANAGED_CONFIG_DIRS: list[tuple[str, Path]] = [
    ("hypr", HYPR_DIR),
    ("waybar", WAYBAR_DIR),
    ("swaync", SWAYNC_DIR),
    ("fastfetch", FASTFETCH_DIR),
    ("fcitx5", FCITX5_DIR),
    ("kitty", KITTY_DIR),
    ("foot", FOOT_DIR),
    ("pee-dotfiles", PEE_CONFIG_DIR),
]


def get_repo_head() -> str:
    try:
        return subprocess.check_output(
            ["git", "-C", str(REPO_DIR), "rev-parse", "--short", "HEAD"],
            text=True,
            stderr=subprocess.DEVNULL,
            timeout=5,
        ).strip()
    except (OSError, subprocess.SubprocessError):
        return "unknown"


def create_backup(reason: str = "manual") -> Path:
    """Create a timestamped snapshot of managed configs + git commit SHA."""
    BACKUPS_DIR.mkdir(parents=True, exist_ok=True)
    stamp = dt.datetime.now().strftime("%Y%m%d-%H%M%S")
    snap_dir = BACKUPS_DIR / f"{stamp}-{reason}"
    snap_dir.mkdir(parents=True, exist_ok=True)

    backed_up: list[str] = []
    for name, src in MANAGED_CONFIG_DIRS:
        if src.exists():
            dst = snap_dir / name
            try:
                shutil.copytree(src, dst, symlinks=True, dirs_exist_ok=True)
                backed_up.append(name)
            except OSError:
                continue

    meta = {
        "timestamp": stamp,
        "reason": reason,
        "repo_commit": get_repo_head(),
        "items": backed_up,
    }
    (snap_dir / "metadata.json").write_text(json.dumps(meta, indent=2) + "\n", encoding="utf-8")
    return snap_dir


def list_backups() -> list[dict[str, Any]]:
    """Return available backups sorted newest first."""
    if not BACKUPS_DIR.exists():
        return []
    snaps: list[dict[str, Any]] = []
    for entry in sorted(BACKUPS_DIR.iterdir(), reverse=True):
        if not entry.is_dir():
            continue
        meta_file = entry / "metadata.json"
        meta: dict[str, Any] = {"timestamp": entry.name, "reason": "unknown", "repo_commit": "", "items": []}
        if meta_file.exists():
            try:
                meta = json.loads(meta_file.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                pass
        meta["path"] = str(entry)
        meta["name"] = entry.name
        snaps.append(meta)
    return snaps


def restore_backup(snapshot_path: str | Path) -> list[str]:
    """Restore configs from a snapshot directory after taking a safety backup first."""
    snap = Path(snapshot_path)
    if not snap.is_dir():
        raise FileNotFoundError(f"Snapshot not found: {snap}")

    create_backup(reason="pre-rollback")
    restored: list[str] = []
    target_map = dict(MANAGED_CONFIG_DIRS)
    for name, target in target_map.items():
        src = snap / name
        if src.is_dir():
            if target.exists():
                shutil.rmtree(target)
            shutil.copytree(src, target, symlinks=True)
            restored.append(name)
    return restored


def run_doctor() -> list[dict[str, Any]]:
    """Verify dependencies, optional tools, symlinks, and services."""
    checks: list[dict[str, Any]] = []

    def check_bin(binary: str, label: str, required: bool = True, hint: str = "") -> None:
        found = shutil.which(binary)
        checks.append(
            {
                "category": "Core" if required else "Optional",
                "name": label,
                "status": "ok" if found else ("error" if required else "warn"),
                "detail": found or (hint or f"Missing `{binary}`"),
            }
        )

    # Core Hyprland stack
    check_bin("Hyprland", "Hyprland Compositor", True, "Install `hyprland`")
    check_bin("kitty", "Kitty Terminal", True, "Install `kitty`")
    check_bin("nautilus", "Nautilus Files", True, "Install `nautilus gvfs ffmpegthumbnailer`")
    check_bin("gnome-keyring-daemon", "GNOME Keyring (Secrets)", False, "Install `gnome-keyring libsecret`")
    check_bin("ffmpegthumbnailer", "Video Thumbnails (Nautilus)", False, "Install `ffmpegthumbnailer`")
    check_bin("waybar", "Waybar", True, "Install `waybar`")
    wp_backend = shutil.which("awww") or shutil.which("swww")
    checks.append(
        {
            "category": "Core",
            "name": "Wallpaper Daemon (awww / swww)",
            "status": "ok" if wp_backend else "error",
            "detail": wp_backend or "Install `awww` (or `swww`)",
        }
    )
    check_bin("swaync", "SwayNC Notifications", True, "Install `swaync`")
    check_bin("hyprlock", "Hyprlock", True, "Install `hyprlock`")
    greeter_bin = Path("/usr/local/bin/pee-liquid-greeter")
    greetd_bin = shutil.which("greetd")
    checks.append(
        {
            "category": "Optional",
            "name": "Liquid Glass Greeter (greetd + pee-liquid-greeter)",
            "status": "ok" if (greetd_bin and greeter_bin.exists()) else "warn",
            "detail": (
                f"{greetd_bin} + {greeter_bin}"
                if (greetd_bin and greeter_bin.exists())
                else "Install `greetd` and run `pee-greeter apply --enable`"
            ),
        }
    )
    check_bin("hyprsunset", "Hyprsunset (Blue Light Filter)", False, "Install `hyprsunset`")
    check_bin("grim", "Grim (Screenshots)", True, "Install `grim`")
    check_bin("slurp", "Slurp (Region Selection)", True, "Install `slurp`")
    check_bin("wl-copy", "wl-clipboard", True, "Install `wl-clipboard`")
    check_bin("cliphist", "Cliphist (Clipboard History)", True, "Install `cliphist`")
    check_bin("gpu-screen-recorder", "GPU Screen Recorder", False, "Install `gpu-screen-recorder` (or fallback `wf-recorder`)")
    check_bin("wf-recorder", "wf-recorder (Fallback)", False, "Install `wf-recorder`")
    check_bin("linux-wallpaperengine", "Steam Wallpaper Engine", False, "Install AUR `linux-wallpaperengine-git`")
    check_bin("cava", "Cava Visualizer", False, "Install `cava`")
    check_bin("fcitx5", "Fcitx5 (Vietnamese Telex IME)", False, "Install `fcitx5 fcitx5-bamboo fcitx5-gtk`")
    check_bin("matugen", "Matugen Auto-Theming", False, "Install `matugen`")
    check_bin("fastfetch", "Fastfetch", False, "Install `fastfetch`")
    check_bin("pw-play", "PipeWire Sound Player", False, "Install `pipewire`")
    check_bin("cpupower", "cpupower (CPU Governor & Clock Unlock)", False, "Install `cpupower` and run `pee-perf apply`")
    check_bin("powerprofilesctl", "Power Profiles Daemon", False, "Install `power-profiles-daemon`")

    # Windows .exe support
    check_bin("wine", "Wine / Wine-Staging", False, "Install `wine-staging winetricks`")
    check_bin("winetricks", "Winetricks", False, "Install `winetricks`")
    check_bin("umu-run", "UMU Launcher (Proton)", False, "Install `umu-launcher` (multilib)")
    check_bin("wrestool", "Icoutils (EXE Icon Extractor)", False, "Install `icoutils`")

    # Package managers
    check_bin("yay", "AUR Helper (yay)", False, "Install `yay` or `paru`")
    check_bin("flatpak", "Flatpak", False, "Install `flatpak`")

    # Check GTK4 / Libadwaita Python bindings & gtk4-layer-shell
    try:
        import gi  # type: ignore

        gi.require_version("Gtk", "4.0")
        gi.require_version("Adw", "1")
        checks.append({"category": "UI", "name": "GTK4 + Libadwaita (Python)", "status": "ok", "detail": "Available"})
    except Exception as exc:
        checks.append(
            {
                "category": "UI",
                "name": "GTK4 + Libadwaita (Python)",
                "status": "error",
                "detail": f"Install `python-gobject gtk4 libadwaita` ({exc})",
            }
        )

    ls_found = any(
        Path(p).exists()
        for p in (
            "/usr/lib/libgtk4-layer-shell.so",
            "/usr/lib/libgtk4-layer-shell.so.0",
            "/usr/lib64/libgtk4-layer-shell.so",
        )
    )
    checks.append(
        {
            "category": "UI",
            "name": "GTK4 Layer Shell (Dock & Overlays)",
            "status": "ok" if ls_found else "error",
            "detail": "Available" if ls_found else "Install `gtk4-layer-shell`",
        }
    )

    papirus_ok = Path("/usr/share/icons/Papirus-Dark").is_dir() or (Path.home() / ".local/share/icons/Papirus-Dark").is_dir()
    checks.append(
        {
            "category": "UI",
            "name": "Papirus-Dark Icon Theme",
            "status": "ok" if papirus_ok else "warn",
            "detail": "Installed" if papirus_ok else "Install `papirus-icon-theme`",
        }
    )

    # Check ~/.local/bin scripts symlinked
    local_bin = Path.home() / ".local" / "bin" / "pee-settings"
    checks.append(
        {
            "category": "Install",
            "name": "pee-* CLI Scripts in ~/.local/bin",
            "status": "ok" if local_bin.exists() else "warn",
            "detail": str(local_bin) if local_bin.exists() else "Run `./install.sh` to link scripts",
        }
    )

    return checks
