"""Unified wallpaper indexer: Steam Wallpaper Engine + GIFs + Pictures + dominant color."""

from __future__ import annotations

import colorsys
import json
import os
import subprocess
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from .paths import WALLPAPER_CACHE_FILE, WALLPAPER_ITEMS_CACHE_FILE

IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp", ".avif", ".bmp"}
GIF_EXTS = {".gif"}

COLOR_BUCKETS: list[tuple[str, str]] = [
    ("red", "#f03e1a"),
    ("orange", "#f59f00"),
    ("yellow", "#ffd43b"),
    ("green", "#37b24d"),
    ("blue", "#228be6"),
    ("purple", "#7950f2"),
    ("pink", "#f06595"),
    ("neutral", "#a6a8ad"),
]


@dataclass
class WallpaperItem:
    id: str
    title: str
    kind: str  # picture | gif | wallpaper_engine
    is_live: bool
    source: str  # file path OR Steam workshop ID
    preview: str  # preview image/gif path
    color_bucket: str
    dominant_hex: str
    mtime: float


def classify_rgb(r: int, g: int, b: int) -> str:
    """Classify an RGB triplet into one of the 8 pill-bar main color buckets."""
    h, s, v = colorsys.rgb_to_hsv(r / 255.0, g / 255.0, b / 255.0)
    if v < 0.22 or s < 0.16:
        return "neutral"
    deg = h * 360.0
    if deg < 18 or deg >= 342:
        return "red"
    if deg < 44:
        return "orange"
    if deg < 72:
        return "yellow"
    if deg < 165:
        return "green"
    if deg < 252:
        return "blue"
    if deg < 298:
        return "purple"
    return "pink"


def extract_dominant_color(image_path: Path) -> tuple[str, str]:
    """Extract (color_bucket, #hex) from an image with Pillow or ImageMagick fallback."""
    if not image_path.exists():
        return ("dark", "#1e1e2e")

    # Fast path: Pillow
    try:
        from PIL import Image  # type: ignore

        with Image.open(image_path) as im:
            im = im.convert("RGB").resize((24, 24))
            pixels = list(im.get_flattened_data() if hasattr(im, "get_flattened_data") else im.getdata())
            # Prefer moderately saturated pixels so accents stand out over dark borders
            weighted_r = weighted_g = weighted_b = total_w = 0.0
            for r, g, b in pixels:
                _h, s, v = colorsys.rgb_to_hsv(r / 255.0, g / 255.0, b / 255.0)
                w = 0.2 + s * 2.0 * (0.4 + v)
                weighted_r += r * w
                weighted_g += g * w
                weighted_b += b * w
                total_w += w
            if total_w > 0:
                ar = int(weighted_r / total_w)
                ag = int(weighted_g / total_w)
                ab = int(weighted_b / total_w)
                return (classify_rgb(ar, ag, ab), f"#{ar:02x}{ag:02x}{ab:02x}")
    except Exception:
        pass

    # Fallback: magick / convert (1x1 average)
    for tool in ("magick", "convert"):
        try:
            out = subprocess.check_output(
                [tool, f"{image_path}[0]", "-resize", "1x1!", "-format", "%[hex:u.p{0,0}]", "info:"],
                text=True,
                stderr=subprocess.DEVNULL,
                timeout=3,
            ).strip()
            if len(out) >= 6:
                hex_part = out[:6]
                r, g, b = int(hex_part[0:2], 16), int(hex_part[2:4], 16), int(hex_part[4:6], 16)
                return (classify_rgb(r, g, b), f"#{hex_part.lower()}")
        except Exception:
            continue

    return ("dark", "#1e1e2e")


def _load_cache() -> dict[str, dict[str, Any]]:
    if not WALLPAPER_CACHE_FILE.exists():
        return {}
    try:
        return json.loads(WALLPAPER_CACHE_FILE.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}


def _save_cache(cache: dict[str, dict[str, Any]]) -> None:
    try:
        WALLPAPER_CACHE_FILE.parent.mkdir(parents=True, exist_ok=True)
        WALLPAPER_CACHE_FILE.write_text(json.dumps(cache), encoding="utf-8")
    except OSError:
        pass


def discover_steam_workshop_dirs(configured_dir: str = "") -> list[Path]:
    """Auto-detect Steam Wallpaper Engine workshop directories across common mount paths."""
    candidates = []
    if configured_dir:
        candidates.append(Path(configured_dir).expanduser())
    home = Path.home()
    candidates.extend(
        [
            home / ".local/share/Steam/steamapps/workshop/content/431960",
            home / ".steam/steam/steamapps/workshop/content/431960",
            home / ".var/app/com.valvesoftware.Steam/.local/share/Steam/steamapps/workshop/content/431960",
        ]
    )
    seen: set[Path] = set()
    found: list[Path] = []
    for c in candidates:
        try:
            r = c.resolve()
        except OSError:
            r = c
        if r not in seen and c.is_dir():
            seen.add(r)
            found.append(c)
    return found


def scan_wallpapers(settings: dict[str, Any]) -> list[WallpaperItem]:
    """Auto-detect Steam Wallpaper Engine, GIFs, and static pictures into one unified list."""
    wp_cfg = settings.get("wallpaper", {})
    pics_dir = Path(wp_cfg.get("pictures_dir", "~/Pictures/Wallpapers")).expanduser()
    steam_cfg_dir = str(wp_cfg.get("steam_workshop_dir", ""))

    cache = _load_cache()
    cache_dirty = False
    items: list[WallpaperItem] = []

    def get_color(preview_path: Path, mtime: float) -> tuple[str, str]:
        nonlocal cache_dirty
        key = str(preview_path)
        entry = cache.get(key)
        if entry and abs(float(entry.get("mtime", 0)) - mtime) < 1.0:
            return (str(entry["bucket"]), str(entry["hex"]))
        bucket, hx = extract_dominant_color(preview_path)
        cache[key] = {"mtime": mtime, "bucket": bucket, "hex": hx}
        cache_dirty = True
        return (bucket, hx)

    # 1. Steam Wallpaper Engine workshop items
    seen_we_ids: set[str] = set()
    for workshop_dir in discover_steam_workshop_dirs(steam_cfg_dir):
        for entry in sorted(workshop_dir.iterdir()):
            if not entry.is_dir() or entry.name in seen_we_ids:
                continue
            proj = entry / "project.json"
            if not proj.exists():
                continue
            try:
                meta = json.loads(proj.read_text(encoding="utf-8", errors="ignore"))
            except (OSError, json.JSONDecodeError):
                meta = {}
            title = str(meta.get("title") or f"Workshop {entry.name}")
            preview_rel = str(meta.get("preview") or "preview.jpg")
            preview = entry / preview_rel
            if not preview.exists():
                for alt in ("preview.jpg", "preview.gif", "preview.png"):
                    if (entry / alt).exists():
                        preview = entry / alt
                        break
            mtime = preview.stat().st_mtime if preview.exists() else entry.stat().st_mtime
            bucket, hx = get_color(preview, mtime)
            seen_we_ids.add(entry.name)
            items.append(
                WallpaperItem(
                    id=f"we:{entry.name}",
                    title=title,
                    kind="wallpaper_engine",
                    is_live=True,
                    source=entry.name,
                    preview=str(preview) if preview.exists() else "",
                    color_bucket=bucket,
                    dominant_hex=hx,
                    mtime=mtime,
                )
            )

    # 2. Local Pictures & Animated GIFs
    if pics_dir.is_dir():
        for root, _dirs, files in os.walk(pics_dir):
            for fname in sorted(files):
                fpath = Path(root) / fname
                ext = fpath.suffix.lower()
                if ext not in IMAGE_EXTS and ext not in GIF_EXTS:
                    continue
                is_gif = ext in GIF_EXTS
                try:
                    mtime = fpath.stat().st_mtime
                except OSError:
                    continue
                bucket, hx = get_color(fpath, mtime)
                items.append(
                    WallpaperItem(
                        id=f"file:{fpath}",
                        title=fpath.stem.replace("_", " ").replace("-", " "),
                        kind="gif" if is_gif else "picture",
                        is_live=is_gif,
                        source=str(fpath),
                        preview=str(fpath),
                        color_bucket=bucket,
                        dominant_hex=hx,
                        mtime=mtime,
                    )
                )

    if cache_dirty:
        _save_cache(cache)

    # Sort live/newest nicely
    items.sort(key=lambda x: (0 if x.kind == "wallpaper_engine" else 1 if x.kind == "gif" else 2, x.title.lower()))

    # Persist fast item list cache for instant frame-0 open in Wallpaper Selector
    try:
        WALLPAPER_ITEMS_CACHE_FILE.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "pics_dir": str(pics_dir),
            "steam_cfg_dir": steam_cfg_dir,
            "items": [asdict(i) for i in items],
        }
        WALLPAPER_ITEMS_CACHE_FILE.write_text(json.dumps(payload), encoding="utf-8")
    except OSError:
        pass
    return items


def load_cached_wallpapers(settings: dict[str, Any]) -> list[WallpaperItem]:
    """Return cached WallpaperItem list in <1ms if it matches the configured directories."""
    if not WALLPAPER_ITEMS_CACHE_FILE.is_file():
        return []
    try:
        wp_cfg = settings.get("wallpaper", {})
        pics_dir = str(Path(wp_cfg.get("pictures_dir", "~/Pictures/Wallpapers")).expanduser())
        steam_cfg_dir = str(wp_cfg.get("steam_workshop_dir", ""))
        data = json.loads(WALLPAPER_ITEMS_CACHE_FILE.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            return []
        if data.get("pics_dir") != pics_dir or data.get("steam_cfg_dir") != steam_cfg_dir:
            return []
        raw_items = data.get("items")
        if not isinstance(raw_items, list):
            return []
        out: list[WallpaperItem] = []
        for d in raw_items:
            if not isinstance(d, dict):
                continue
            out.append(
                WallpaperItem(
                    id=str(d.get("id", "")),
                    title=str(d.get("title", "")),
                    kind=str(d.get("kind", "picture")),
                    is_live=bool(d.get("is_live", False)),
                    source=str(d.get("source", "")),
                    preview=str(d.get("preview", "")),
                    color_bucket=str(d.get("color_bucket", "neutral")),
                    dominant_hex=str(d.get("dominant_hex", "#1e1e2e")),
                    mtime=float(d.get("mtime", 0.0)),
                )
            )
        return out
    except Exception:
        return []


def filter_wallpapers(
    items: list[WallpaperItem],
    query: str = "",
    live_filter: str = "all",  # all | live | static | wallpaper_engine | gif | picture
    color_bucket: str = "all",
) -> list[WallpaperItem]:
    """Filter scanned wallpapers by text query, live/static/type, and main color."""
    q = query.strip().lower()
    out: list[WallpaperItem] = []
    for item in items:
        if live_filter == "live" and not item.is_live:
            continue
        if live_filter == "static" and item.is_live:
            continue
        if live_filter in ("wallpaper_engine", "gif", "picture") and item.kind != live_filter:
            continue
        if color_bucket != "all":
            if color_bucket == "neutral":
                if item.color_bucket not in ("neutral", "dark", "light"):
                    continue
            elif color_bucket == "blue":
                if item.color_bucket not in ("blue", "cyan"):
                    continue
            elif item.color_bucket != color_bucket:
                continue
        if q and q not in item.title.lower() and q not in item.source.lower():
            continue
        out.append(item)
    return out


def items_to_dicts(items: list[WallpaperItem]) -> list[dict[str, Any]]:
    return [asdict(i) for i in items]
