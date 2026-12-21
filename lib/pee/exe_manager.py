"""Windows (.exe / .msi) runner, auto-dependency manager, and .desktop shortcut creator."""

from __future__ import annotations

import json
import os
import re
import shutil
import struct
import subprocess
import time
from pathlib import Path
from typing import Any, Callable

from .paths import APPLICATIONS_DIR, ICONS_DIR, WINE_PREFIXES_DIR, WINE_REGISTRY_FILE, ensure_dirs

EXE_PRESETS: dict[str, dict[str, Any]] = {
    "general": {
        "name": "General Windows App (Auto)",
        "description": "VC++ 2022, Core Fonts, DirectX shader compiler, DXVK — works for most desktop apps.",
        "runner": "wine",
        "arch": "win64",
        "winver": "win10",
        "verbs": ["vcrun2022", "corefonts", "d3dcompiler_47", "dxvk"],
        "dll_overrides": {"d3d11": "native,builtin", "dxgi": "native,builtin"},
    },
    "office_legacy": {
        "name": "Microsoft Office Legacy (2010 / 2013 / 2016)",
        "description": "Pre-configured 32-bit compatible prefix with msxml6, riched20, gdiplus, corefonts & VC++.",
        "runner": "wine",
        "arch": "win32",
        "winver": "win7",
        "verbs": ["msxml6", "riched20", "gdiplus", "corefonts", "vcrun2015"],
        "dll_overrides": {"riched20": "native,builtin", "msxml6": "native,builtin", "usp10": "native,builtin"},
    },
    "game": {
        "name": "Game / DirectX (Proton / UMU + DXVK + VKD3D)",
        "description": "Uses umu-launcher (Proton) when available with DXVK, VKD3D-Proton, VC++ and GameMode.",
        "runner": "umu",
        "arch": "win64",
        "winver": "win10",
        "verbs": ["vcrun2022", "d3dcompiler_47", "dxvk", "vkd3d"],
        "dll_overrides": {},
    },
    "dotnet": {
        "name": ".NET Desktop Application",
        "description": "Installs .NET Framework 4.8, .NET Desktop Runtime, VC++ 2022 and Core Fonts.",
        "runner": "wine",
        "arch": "win64",
        "winver": "win10",
        "verbs": ["dotnet48", "vcrun2022", "corefonts"],
        "dll_overrides": {},
    },
    "minimal": {
        "name": "Minimal / Fast Prefix",
        "description": "Lightweight bare Wine prefix with Core Fonts only (fastest first launch).",
        "runner": "wine",
        "arch": "win64",
        "winver": "win10",
        "verbs": ["corefonts"],
        "dll_overrides": {},
    },
}


def slugify(name: str) -> str:
    s = re.sub(r"[^a-zA-Z0-9]+", "-", name.strip().lower()).strip("-")
    return s or f"winapp-{int(time.time())}"


def detect_pe_arch(exe_path: Path) -> str:
    """Inspect Windows PE header to detect 32-bit (win32) vs 64-bit (win64) binary."""
    try:
        with exe_path.open("rb") as fh:
            dos = fh.read(64)
            if len(dos) < 64 or dos[:2] != b"MZ":
                return "win64"
            pe_offset = struct.unpack_from("<I", dos, 60)[0]
            fh.seek(pe_offset)
            sig = fh.read(6)
            if len(sig) < 6 or sig[:4] != b"PE\x00\x00":
                return "win64"
            machine = struct.unpack_from("<H", sig, 4)[0]
            if machine == 0x014C:
                return "win32"
            return "win64"
    except OSError:
        return "win64"


# Binary DLL import & runtime markers -> winetricks verbs to auto-download
PE_DEP_SIGNATURES: list[tuple[tuple[bytes, ...], str]] = [
    ((b"mscoree.dll", b"mscorlib"), "dotnet48"),
    ((b"vcruntime140", b"msvcp140", b"vcruntime140_1"), "vcrun2022"),
    ((b"msvcr120.dll", b"msvcp120.dll"), "vcrun2013"),
    ((b"msvcr110.dll", b"msvcp110.dll"), "vcrun2012"),
    ((b"msvcr100.dll", b"msvcp100.dll"), "vcrun2010"),
    ((b"d3d12.dll",), "vkd3d"),
    ((b"d3d11.dll", b"d3d10.dll", b"d3d9.dll"), "dxvk"),
    ((b"d3dx9_",), "d3dx9"),
    ((b"d3dcompiler_47",), "d3dcompiler_47"),
    ((b"mfplat.dll", b"mfreadwrite.dll"), "mf"),
    ((b"msxml6.dll",), "msxml6"),
    ((b"riched20.dll",), "riched20"),
    ((b"gdiplus.dll",), "gdiplus"),
]


def scan_exe_dependencies(exe_path: Path, max_bytes: int = 8 * 1024 * 1024) -> list[str]:
    """Scan a Windows .exe/.msi binary for imported DLL signatures to auto-detect winetricks verbs."""
    detected: list[str] = []
    try:
        size = exe_path.stat().st_size
        with exe_path.open("rb") as fh:
            if size <= max_bytes:
                blob = fh.read().lower()
            else:
                half = max_bytes // 2
                head = fh.read(half)
                fh.seek(max(0, size - half))
                tail = fh.read(half)
                blob = (head + b"\n" + tail).lower()
    except OSError:
        return detected

    for markers, verb in PE_DEP_SIGNATURES:
        if any(m in blob for m in markers) and verb not in detected:
            detected.append(verb)
    return detected


def guess_preset_for_exe(exe_path: Path) -> str:
    """Heuristically guess the best dependency preset from filename/path and binary imports."""
    lower = str(exe_path).lower()
    if any(k in lower for k in ("office", "winword", "excel", "powerpnt", "word201", "office201")):
        return "office_legacy"
    if any(k in lower for k in ("game", "steam", "epic", "unity", "unreal", "dx11", "dx12", "launcher")):
        return "game"
    if any(k in lower for k in ("dotnet", "wpf", "winforms")):
        return "dotnet"
    scanned = scan_exe_dependencies(exe_path)
    if "vkd3d" in scanned:
        return "game"
    if "dotnet48" in scanned:
        return "dotnet"
    return "general"


def check_windows_stack() -> dict[str, bool]:
    """Check availability of Windows compatibility stack tools."""
    return {
        "wine": bool(shutil.which("wine")),
        "winetricks": bool(shutil.which("winetricks")),
        "umu": bool(shutil.which("umu-run")),
        "icoutils": bool(shutil.which("wrestool") and shutil.which("icotool")),
        "gamemode": bool(shutil.which("gamemoderun")),
    }


def load_registry() -> dict[str, Any]:
    if not WINE_REGISTRY_FILE.exists():
        return {"apps": {}}
    try:
        data = json.loads(WINE_REGISTRY_FILE.read_text(encoding="utf-8"))
        if isinstance(data, dict) and isinstance(data.get("apps"), dict):
            return data
    except (OSError, json.JSONDecodeError):
        pass
    return {"apps": {}}


def save_registry(data: dict[str, Any]) -> None:
    ensure_dirs()
    WINE_REGISTRY_FILE.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def extract_exe_icon(exe_path: Path, slug: str) -> Path | None:
    """Extract highest-resolution PNG icon from a Windows .exe using wrestool + icotool."""
    ICONS_DIR.mkdir(parents=True, exist_ok=True)
    out_png = ICONS_DIR / f"{slug}.png"
    if not exe_path.is_file() or not shutil.which("wrestool") or not shutil.which("icotool"):
        return None

    tmp_dir = ICONS_DIR / f".tmp-{slug}"
    if tmp_dir.exists():
        shutil.rmtree(tmp_dir)
    tmp_dir.mkdir(parents=True, exist_ok=True)

    try:
        ico_file = tmp_dir / "icon.ico"
        res = subprocess.run(
            ["wrestool", "-x", "-t", "14", str(exe_path), "-o", str(ico_file)],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=15,
        )
        if res.returncode != 0 or not ico_file.exists() or ico_file.stat().st_size == 0:
            return None
        subprocess.run(
            ["icotool", "-x", str(ico_file), "-o", str(tmp_dir)],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=15,
        )
        pngs = sorted(tmp_dir.glob("*.png"), key=lambda p: p.stat().st_size, reverse=True)
        if pngs:
            shutil.copy2(pngs[0], out_png)
            return out_png
    except (OSError, subprocess.SubprocessError):
        return None
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)
    return None


def find_installed_exes_in_prefix(prefix_dir: Path) -> list[Path]:
    """Scan Program Files inside a Wine prefix to discover newly installed executables."""
    candidates: list[Path] = []
    ignore_names = {"unins000.exe", "uninstall.exe", "uninst.exe", "setup.exe", "update.exe", "crashreporter.exe"}
    search_roots = [
        prefix_dir / "drive_c" / "Program Files",
        prefix_dir / "drive_c" / "Program Files (x86)",
        prefix_dir / "drive_c" / "users" / os.environ.get("USER", "antigravity") / "AppData" / "Local" / "Programs",
    ]
    for root in search_roots:
        if not root.is_dir():
            continue
        for p in root.rglob("*.exe"):
            low = p.name.lower()
            if low in ignore_names or "unins" in low or "redist" in low or "vcredist" in low:
                continue
            # Ignore built-in Wine stubs
            if any(part in ("Common Files", "Internet Explorer", "Windows Media Player", "Windows NT") for part in p.parts):
                continue
            candidates.append(p)
    candidates.sort(key=lambda p: p.stat().st_mtime if p.exists() else 0, reverse=True)
    return candidates


def create_desktop_shortcut(
    slug: str,
    name: str,
    exe_path: Path,
    icon_path: Path | None = None,
) -> Path:
    """Create a ~/.local/share/applications/pee-win-<slug>.desktop entry for Launcher & Dock."""
    APPLICATIONS_DIR.mkdir(parents=True, exist_ok=True)
    desktop_file = APPLICATIONS_DIR / f"pee-win-{slug}.desktop"
    icon_field = str(icon_path) if (icon_path and icon_path.exists()) else "application-x-ms-dos-executable"
    safe_name = name.replace("\n", " ").strip()
    content = f"""[Desktop Entry]
Type=Application
Name={safe_name}
Comment=Windows Application managed by pee-dotfiles
Exec=pee-exe-runner launch --app {slug}
Icon={icon_field}
Terminal=false
Categories=Wine;Utility;
Keywords=windows;exe;wine;{slug};
StartupNotify=true
"""
    desktop_file.write_text(content, encoding="utf-8")
    # Update desktop database silently if available
    if shutil.which("update-desktop-database"):
        subprocess.run(
            ["update-desktop-database", str(APPLICATIONS_DIR)],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
    return desktop_file


def _build_env(app_entry: dict[str, Any]) -> dict[str, str]:
    env = os.environ.copy()
    env["WINEPREFIX"] = str(app_entry["prefix"])
    env["WINEARCH"] = str(app_entry.get("arch", "win64"))
    env["WINEDEBUG"] = "-all"

    overrides = dict(app_entry.get("dll_overrides", {}))
    if overrides:
        pairs = [f"{k}={v}" for k, v in overrides.items()]
        existing = env.get("WINEDLLOVERRIDES", "")
        env["WINEDLLOVERRIDES"] = ";".join(([existing] if existing else []) + pairs)

    if app_entry.get("dxvk_hud"):
        env["DXVK_HUD"] = "fps,frametimes"
    return env


def setup_and_register_exe(
    exe_path: str | Path,
    preset_id: str = "auto",
    app_name: str = "",
    dpi: int = 96,
    create_shortcut: bool = True,
    log_cb: Callable[[str], None] | None = None,
) -> dict[str, Any]:
    """Create isolated prefix, install preset dependencies via winetricks, run .exe, and create shortcut."""
    ensure_dirs()
    exe = Path(exe_path).expanduser().resolve()
    if not exe.is_file():
        raise FileNotFoundError(f"Executable not found: {exe}")

    def log(msg: str) -> None:
        if log_cb:
            log_cb(msg)

    if preset_id == "auto":
        preset_id = guess_preset_for_exe(exe)
    preset = EXE_PRESETS.get(preset_id, EXE_PRESETS["general"])

    display_name = app_name.strip() or exe.stem.replace("_", " ").replace("-", " ").title()
    slug = slugify(display_name)
    prefix_dir = WINE_PREFIXES_DIR / slug
    prefix_dir.mkdir(parents=True, exist_ok=True)

    detected_arch = detect_pe_arch(exe)
    arch = preset.get("arch", detected_arch)
    if preset_id != "office_legacy" and detected_arch == "win32":
        arch = "win64"  # Modern Wine WoW64 handles 32-bit apps cleanly in 64-bit prefix

    runner = preset.get("runner", "wine")
    if runner == "umu" and not shutil.which("umu-run"):
        runner = "wine"

    # Merge binary-detected PE DLL imports into preset verbs so missing runtimes auto-download!
    scanned_verbs = scan_exe_dependencies(exe)
    merged_verbs = list(preset.get("verbs", []))
    for sv in scanned_verbs:
        if sv not in merged_verbs:
            merged_verbs.append(sv)
    if scanned_verbs:
        log(f"Auto-detected binary DLL dependencies: {', '.join(scanned_verbs)}")

    app_entry: dict[str, Any] = {
        "slug": slug,
        "name": display_name,
        "exe": str(exe),
        "prefix": str(prefix_dir),
        "preset": preset_id,
        "runner": runner,
        "arch": arch,
        "winver": preset.get("winver", "win10"),
        "dpi": int(dpi),
        "verbs": merged_verbs,
        "dll_overrides": dict(preset.get("dll_overrides", {})),
        "gamemode": preset_id == "game",
        "created_at": time.time(),
    }

    env = _build_env(app_entry)
    log(f"Preparing prefix: {prefix_dir} ({arch}, preset={preset_id})")

    # 1. Initialize prefix if first time
    if not (prefix_dir / "system.reg").exists() and shutil.which("wineboot"):
        log("Initializing Wine prefix (wineboot -u)...")
        subprocess.run(["wineboot", "-u"], env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    # 2. Apply DPI & Windows version + winetricks dependencies
    if shutil.which("winetricks"):
        verbs_to_run = [app_entry["winver"]] + [v for v in app_entry["verbs"] if v]
        if verbs_to_run:
            log(f"Installing Windows dependencies via winetricks: {', '.join(verbs_to_run)}")
            proc = subprocess.run(
                ["winetricks", "-q", *verbs_to_run],
                env=env,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
            )
            if proc.returncode != 0:
                log("Note: some winetricks verbs returned warnings (continuing).")

    # Set DPI scaling via registry if custom
    if dpi != 96 and shutil.which("wine"):
        log(f"Applying DPI scaling ({dpi} DPI)...")
        subprocess.run(
            [
                "wine",
                "reg",
                "add",
                r"HKCU\Control Panel\Desktop",
                "/v",
                "LogPixels",
                "/t",
                "REG_DWORD",
                "/d",
                str(int(dpi)),
                "/f",
            ],
            env=env,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )

    # Snapshot existing exes before running installer
    before_exes = set(find_installed_exes_in_prefix(prefix_dir))

    # 3. Launch installer / executable
    log(f"Launching {exe.name}...")
    launch_exe_entry(app_entry, wait=True)

    # 4. Detect newly installed main executable (if the input was a setup/installer .exe or .msi)
    after_exes = find_installed_exes_in_prefix(prefix_dir)
    new_exes = [p for p in after_exes if p not in before_exes]
    target_exe = exe
    is_installer = exe.suffix.lower() == ".msi" or any(
        tok in exe.stem.lower() for tok in ("setup", "install", "installer")
    )
    if new_exes and is_installer:
        target_exe = new_exes[0]
        app_entry["exe"] = str(target_exe)
        app_entry["name"] = target_exe.stem.replace("_", " ").replace("-", " ").title()
        log(f"Detected installed application: {target_exe}")

    # 5. Extract icon & create .desktop shortcut
    icon_path = extract_exe_icon(target_exe, slug)
    if icon_path:
        app_entry["icon"] = str(icon_path)

    if create_shortcut:
        shortcut = create_desktop_shortcut(slug, app_entry["name"], target_exe, icon_path)
        app_entry["desktop_file"] = str(shortcut)
        log(f"Created app shortcut: {shortcut} (now available in Launcher & Dock!)")

    reg = load_registry()
    reg["apps"][slug] = app_entry
    save_registry(reg)
    return app_entry


def launch_exe_entry(app_entry: dict[str, Any], wait: bool = False) -> subprocess.Popen[Any] | None:
    """Launch a registered Windows app using its configured runner (UMU/Wine) & prefix."""
    exe = Path(app_entry["exe"])
    if not exe.exists():
        return None

    env = _build_env(app_entry)
    runner = app_entry.get("runner", "wine")

    cmd: list[str] = []
    if app_entry.get("gamemode") and shutil.which("gamemoderun"):
        cmd.append("gamemoderun")

    if runner == "umu" and shutil.which("umu-run"):
        env["GAMEID"] = f"umu-{app_entry.get('slug', 'app')}"
        cmd.extend(["umu-run", str(exe)])
    elif exe.suffix.lower() == ".msi":
        cmd.extend(["wine", "msiexec", "/i", str(exe)])
    else:
        cmd.extend(["wine", str(exe)])

    proc = subprocess.Popen(cmd, env=env, cwd=str(exe.parent))
    if wait:
        proc.wait()
    return proc


def remove_exe_app(slug: str, delete_prefix: bool = True) -> bool:
    """Uninstall a managed Windows app, its desktop shortcut, icon, and optional prefix."""
    reg = load_registry()
    entry = reg["apps"].pop(slug, None)
    if not entry:
        return False

    desktop = APPLICATIONS_DIR / f"pee-win-{slug}.desktop"
    if desktop.exists():
        desktop.unlink()

    icon = ICONS_DIR / f"{slug}.png"
    if icon.exists():
        icon.unlink()

    if delete_prefix:
        prefix = Path(entry.get("prefix", ""))
        if prefix.is_dir() and WINE_PREFIXES_DIR in prefix.parents:
            shutil.rmtree(prefix, ignore_errors=True)

    save_registry(reg)
    return True
