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


def load_layer_shell() -> Any | None:
    """Ensure libgtk4-layer-shell is preloaded and return the gi Gtk4LayerShell module, or None."""
    ensure_layer_shell_preloaded()
    for name in ("libgtk4-layer-shell.so.0", "libgtk4-layer-shell.so", *_CANDIDATE_LIBS):
        try:
            ctypes.CDLL(name, mode=ctypes.RTLD_GLOBAL)
            break
        except OSError:
            continue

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
