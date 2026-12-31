"""Bulletproof gtk4-layer-shell loader with automatic LD_PRELOAD bootstrap on Wayland."""

from __future__ import annotations

import ctypes
import os
import sys
from pathlib import Path
from typing import Any

_CANDIDATE_LIBS = (
    "/usr/lib/libgtk4-layer-shell.so.0",
    "/usr/lib/libgtk4-layer-shell.so",
    "/usr/lib64/libgtk4-layer-shell.so.0",
    "/usr/lib64/libgtk4-layer-shell.so",
    "/usr/local/lib/libgtk4-layer-shell.so.0",
    "/usr/local/lib/libgtk4-layer-shell.so",
)


def find_layer_shell_lib() -> str | None:
    """Return the first existing libgtk4-layer-shell shared library path on disk."""
    for path in _CANDIDATE_LIBS:
        if Path(path).exists():
            return path
    return None


def ensure_layer_shell_preloaded() -> None:
    """Re-exec once with LD_PRELOAD on Wayland so libgtk4-layer-shell interposes libwayland-client.

    gtk4-layer-shell requires being linked/loaded before libwayland-client.so. When running via
    Python + PyGObject, preloading it guarantees Gtk4LayerShell.is_supported() returns True.
    """
    if not os.environ.get("WAYLAND_DISPLAY"):
        return
    if os.environ.get("PEE_LS_PRELOADED") == "1":
        return
    existing = os.environ.get("LD_PRELOAD", "")
    if "libgtk4-layer-shell" in existing:
        os.environ["PEE_LS_PRELOADED"] = "1"
        return
    lib_path = find_layer_shell_lib()
    if not lib_path:
        return

    env = os.environ.copy()
    env["LD_PRELOAD"] = f"{lib_path}:{existing}" if existing else lib_path
    env["PEE_LS_PRELOADED"] = "1"
    try:
        os.execvpe(sys.executable, [sys.executable, *sys.argv], env)
    except OSError:
        pass


def clean_process_preload_env() -> None:
    """Remove libgtk4-layer-shell from current process LD_PRELOAD after it is mapped.

    ld-linux only reads LD_PRELOAD at execve() time, so clearing it post-load keeps
    layer-shell active in the current process while guaranteeing no child subprocess
    (GTK3/Electron/Steam/pavucontrol/etc.) can ever inherit it.
    """
    raw = os.environ.get("LD_PRELOAD", "")
    if not raw or "layer-shell" not in raw:
        return
    kept = [tok.strip() for tok in raw.replace(" ", ":").split(":") if tok.strip() and "layer-shell" not in tok]
    if kept:
        os.environ["LD_PRELOAD"] = ":".join(kept)
    else:
        os.environ.pop("LD_PRELOAD", None)


def send_ui_daemon_cmd(cmd: str, sock_path: Path | str | None = None, timeout: float = 0.45) -> bool:
    """Send a single-line command to the running pee-ui-daemon UNIX socket (~1ms)."""
    import socket as _sock

    if sock_path is None:
        rt = os.environ.get("XDG_RUNTIME_DIR") or f"/run/user/{os.getuid()}"
        path = os.path.join(rt, "pee-dotfiles", "ui-daemon.sock")
    else:
        path = str(sock_path)
    if not os.path.exists(path):
        return False
    try:
        with _sock.socket(_sock.AF_UNIX, _sock.SOCK_STREAM) as s:
            s.settimeout(timeout)
            s.connect(path)
            s.sendall((cmd.strip() + "\n").encode("utf-8"))
            reply = s.recv(64)
            return reply.startswith(b"OK")
    except OSError:
        return False


def load_layer_shell() -> Any | None:
    """Ensure libgtk4-layer-shell is preloaded and return the gi Gtk4LayerShell module, or None."""
    ensure_layer_shell_preloaded()
    for name in ("libgtk4-layer-shell.so.0", "libgtk4-layer-shell.so", *_CANDIDATE_LIBS):
        try:
            ctypes.CDLL(name, mode=ctypes.RTLD_GLOBAL)
            break
        except OSError:
            continue

    clean_process_preload_env()

    try:
        import gi  # type: ignore

        gi.require_version("Gtk", "4.0")
        gi.require_version("Gtk4LayerShell", "1.0")
        from gi.repository import Gtk4LayerShell  # type: ignore

        return Gtk4LayerShell
    except Exception:
        return None


def is_layer_shell_available(ls_mod: Any | None) -> bool:
    """Check whether gtk4-layer-shell is loaded and supported by the active Wayland compositor."""
    if ls_mod is None:
        return False
    try:
        return bool(ls_mod.is_supported())
    except Exception:
        return False


def clean_launch_env(base_env: dict[str, str] | None = None) -> dict[str, str]:
    """Return an environment stripped of gtk4-layer-shell LD_PRELOAD hooks.

    `libgtk4-layer-shell` links libgtk-4 and interposes libwayland-client. If child
    processes inherit that LD_PRELOAD, GTK3 / Electron / Chromium apps (Discord,
    VS Code, Spotify, Steam, Flatpaks) immediately abort on startup.
    """
    env = dict(os.environ if base_env is None else base_env)
    env.pop("PEE_LS_PRELOADED", None)

    raw_preload = env.get("LD_PRELOAD", "")
    if raw_preload:
        kept: list[str] = []
        for chunk in raw_preload.replace(" ", ":").split(":"):
            tok = chunk.strip()
            if not tok or "gtk4-layer-shell" in tok or "layer-shell" in tok:
                continue
            kept.append(tok)
        if kept:
            env["LD_PRELOAD"] = ":".join(kept)
        else:
            env.pop("LD_PRELOAD", None)
    return env


def spawn_detached(
    cmd: str | list[str],
    *,
    cwd: str | None = None,
    terminal: bool = False,
) -> bool:
    """Launch an application cleanly detached from any layer-shell parent process."""
    import shlex
    import shutil
    import subprocess
    from pathlib import Path as _Path

    env = clean_launch_env()
    run_cwd = cwd if (cwd and _Path(cwd).is_dir()) else None

    if isinstance(cmd, list):
        argv = list(cmd)
        raw_cmd = shlex.join(argv) if argv else ""
    else:
        raw_cmd = cmd.strip()
        if not raw_cmd:
            return False
        try:
            argv = shlex.split(raw_cmd)
        except ValueError:
            argv = []

    # Peel off leading KEY=VALUE environment assignments (common in .desktop Exec lines)
    while argv and "=" in argv[0] and not argv[0].startswith((".", "/", "-")):
        k, v = argv[0].split("=", 1)
        if k and k.replace("_", "").isalnum() and not k[0].isdigit():
            env[k] = v
            argv.pop(0)
        else:
            break

    if terminal and argv:
        term_bin = shutil.which("pee-terminal") or shutil.which("kitty") or "kitty"
        argv = [term_bin, "-e", *argv]

    popen_kwargs: dict[str, Any] = {
        "env": env,
        "cwd": run_cwd,
        "stdin": subprocess.DEVNULL,
        "stdout": subprocess.DEVNULL,
        "stderr": subprocess.DEVNULL,
        "close_fds": True,
        "start_new_session": True,
    }

    if argv:
        try:
            subprocess.Popen(argv, **popen_kwargs)
            return True
        except OSError:
            pass

    if raw_cmd:
        try:
            shell_cmd = raw_cmd
            if terminal:
                term_bin = shutil.which("pee-terminal") or shutil.which("kitty") or "kitty"
                subprocess.Popen([term_bin, "-e", "sh", "-c", shell_cmd], **popen_kwargs)
            else:
                subprocess.Popen(["sh", "-c", shell_cmd], **popen_kwargs)
            return True
        except OSError:
            return False
    return False

