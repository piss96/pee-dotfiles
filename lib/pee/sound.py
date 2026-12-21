"""Lightweight PipeWire/PulseAudio sound effects player."""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

from .settings import load_settings


def play_file(sound_path: str | Path, volume: int = 80, blocking: bool = False) -> bool:
    """Play an audio file via pw-play, paplay, or aplay."""
    p = Path(sound_path).expanduser()
    if not p.is_file():
        return False

    vol_clamped = max(0, min(100, int(volume)))
    cmd: list[str] | None = None

    if shutil.which("pw-play"):
        cmd = ["pw-play", f"--volume={vol_clamped / 100.0:.2f}", str(p)]
    elif shutil.which("paplay"):
        pa_vol = int((vol_clamped / 100.0) * 65536)
        cmd = ["paplay", f"--volume={pa_vol}", str(p)]
    elif shutil.which("aplay"):
        cmd = ["aplay", "-q", str(p)]

    if not cmd:
        return False

    try:
        if blocking:
            return subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=10).returncode == 0
        subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
        return True
    except (OSError, subprocess.SubprocessError):
        return False


def play_event(event_id: str, blocking: bool = False) -> bool:
    """Play the configured sound for an event if sound effects are enabled."""
    settings = load_settings()
    sounds = settings.get("sounds", {})
    if not sounds.get("enabled", True):
        return False
    ev = sounds.get("events", {}).get(event_id)
    if not isinstance(ev, dict) or not ev.get("enabled", True):
        return False
    fpath = str(ev.get("file", "")).strip()
    if not fpath:
        return False
    return play_file(fpath, volume=int(sounds.get("volume", 80)), blocking=blocking)
