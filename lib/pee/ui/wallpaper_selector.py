"""Slanted Parallelogram Carousel Wallpaper Selector (`Super + W`).

Flagship studio-grade transparent Wayland layer-shell overlay:
  - Compact dark frosted pill bar centered above the active wallpaper:
      [All Grid] [Live Play ▶] [8 Rounded-Square Color Swatches] [Search 🔍]
  - Edge-to-edge slanted parallelogram strip with enlarged crisp center focus card & accent glow
  - Smooth 60fps easing, mouse wheel, arrow/HJKL, click-to-focus, click-center/Enter-to-apply
  - Auto-combines Steam Wallpaper Engine (431960), animated GIFs, and static Pictures
"""

from __future__ import annotations

import hashlib
import math
import os
import threading
from pathlib import Path
from typing import Any

from ..paths import WALLPAPER_THUMBS_DIR
from ..settings import load_settings
from ..wallpaper import (
    COLOR_BUCKETS,
    WallpaperItem,
    filter_wallpapers,
    load_cached_wallpapers,
    scan_wallpapers,
)

_WP_CSS_PROVIDERS: dict[int, Any] = {}
_WP_CSS_ACCENTS: dict[int, str] = {}
_THUMB_MAX_DIM = 560


def _hex_to_rgb_f(hex_color: str) -> tuple[float, float, float]:
    h = str(hex_color or "#89b4fa").strip().lstrip("#")
    if len(h) != 6:
        h = "89b4fa"
    try:
        return int(h[0:2], 16) / 255.0, int(h[2:4], 16) / 255.0, int(h[4:6], 16) / 255.0
    except ValueError:
        return 0.54, 0.71, 0.98


def _build_carousel_css(accent_hex: str) -> str:
    r, g, b = (int(c * 255) for c in _hex_to_rgb_f(accent_hex))
    swatch_rules = "\n".join(
        f".wp-swatch-{bucket} {{ background-color: {hex_color}; }}"
        for bucket, hex_color in COLOR_BUCKETS
    )
    return f"""
window.wp-selector-window,
window.wp-selector-window.background {{
    background-color: rgba(6, 7, 11, 0.30);
    background-image: none;
    box-shadow: none;
}}

.wp-pill-bar {{
    background-color: rgba(16, 20, 32, 0.56);
    background-image: linear-gradient(160deg, rgba(255, 255, 255, 0.20) 0%, rgba(255, 255, 255, 0.04) 50%, rgba(255, 255, 255, 0.10) 100%);
    border: 1px solid rgba(255, 255, 255, 0.26);
    border-radius: 9999px;
    padding: 7px 14px;
    box-shadow: inset 0 1.5px 0 rgba(255, 255, 255, 0.40), 0 16px 42px rgba(0, 0, 0, 0.48);
}}

.wp-pill-icon {{
    background-color: transparent;
    color: rgba(240, 244, 255, 0.88);
    border-radius: 9999px;
    border: 1.5px solid transparent;
    min-width: 32px;
    min-height: 32px;
    padding: 0 5px;
    transition: all 140ms ease;
}}

.wp-pill-icon:hover {{
    background-color: rgba(255, 255, 255, 0.16);
    color: #ffffff;
}}

.wp-pill-icon-active {{
    border: 1.5px solid rgba({r}, {g}, {b}, 0.90);
    background-color: rgba({r}, {g}, {b}, 0.26);
    color: #ffffff;
    box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.36);
}}

.wp-swatch {{
    min-width: 24px;
    min-height: 24px;
    border-radius: 8px;
    padding: 0;
    border: 2px solid rgba(255, 255, 255, 0.22);
    transition: transform 120ms ease, border-color 120ms ease;
}}

.wp-swatch:hover {{
    transform: scale(1.14);
}}

.wp-swatch-active {{
    border: 2.5px solid #ffffff;
    transform: scale(1.14);
}}

{swatch_rules}

.wp-search-pill {{
    background-color: rgba(16, 20, 32, 0.64);
    background-image: linear-gradient(155deg, rgba(255, 255, 255, 0.16) 0%, rgba(255, 255, 255, 0.03) 60%);
    border: 1px solid rgba({r}, {g}, {b}, 0.65);
    border-radius: 9999px;
    color: #ffffff;
    padding: 7px 16px;
    min-width: 300px;
    box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.34), 0 14px 34px rgba(0, 0, 0, 0.45);
}}

.wp-caption-pill {{
    background-color: rgba(16, 20, 32, 0.56);
    background-image: linear-gradient(160deg, rgba(255, 255, 255, 0.18) 0%, rgba(255, 255, 255, 0.03) 55%, rgba(255, 255, 255, 0.09) 100%);
    border: 1px solid rgba(255, 255, 255, 0.24);
    border-radius: 9999px;
    color: #f4f7fe;
    padding: 6px 18px;
    font-size: 12.5px;
    font-weight: 500;
    box-shadow: inset 0 1.5px 0 rgba(255, 255, 255, 0.36), 0 14px 36px rgba(0, 0, 0, 0.45);
}}

.wp-target-btn {{
    background-color: rgba({r}, {g}, {b}, 0.24);
    color: #ffffff;
    border-radius: 9999px;
    padding: 3px 12px;
    font-size: 11.5px;
    font-weight: 700;
    border: 1px solid rgba({r}, {g}, {b}, 0.55);
    box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.32);
}}

.wp-target-btn:hover {{
    background-color: rgba({r}, {g}, {b}, 0.34);
}}

.wp-hint-lbl {{
    color: rgba(205, 214, 244, 0.68);
    font-size: 11px;
}}
"""


def _apply_carousel_css(display: Any, accent_hex: str) -> None:
    from .theme import load_css
    import gi  # type: ignore

    gi.require_version("Gtk", "4.0")
    from gi.repository import Gtk  # type: ignore

    norm = str(accent_hex or "#89b4fa").strip().lower()
    key = id(display)
    prov = _WP_CSS_PROVIDERS.get(key)
    if prov is not None and _WP_CSS_ACCENTS.get(key) == norm:
        return
    if prov is None:
        prov = Gtk.CssProvider()
        Gtk.StyleContext.add_provider_for_display(display, prov, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
        _WP_CSS_PROVIDERS[key] = prov
    load_css(prov, _build_carousel_css(norm))
    _WP_CSS_ACCENTS[key] = norm


def _thumb_cache_path(src: Path, max_dim: int = _THUMB_MAX_DIM) -> Path | None:
    try:
        st = src.stat()
    except OSError:
        return None
    digest = hashlib.sha1(f"{src}|{st.st_mtime_ns}|{st.st_size}|{max_dim}".encode("utf-8")).hexdigest()
    return WALLPAPER_THUMBS_DIR / f"{digest}.png"


def load_wallpaper_thumbnail_surface(path: str, max_dim: int = _THUMB_MAX_DIM) -> Any | None:
    """Load a scaled Cairo ImageSurface via C-speed disk-cached PNG thumbnails.

    Warm hits bypass GdkPixbuf and Python pixel loops completely (~1-2ms in libpng/Cairo).
    Cold misses scale via native GdkPixbuf, persist an atomic PNG thumbnail, and load via Cairo.
    """
    p = Path(path)
    if not p.is_file():
        return None

    import cairo  # type: ignore

    thumb_path = _thumb_cache_path(p, max_dim=max_dim)
    if thumb_path is not None and thumb_path.is_file():
        try:
            return cairo.ImageSurface.create_from_png(str(thumb_path))
        except Exception:
            thumb_path.unlink(missing_ok=True)

    try:
        import gi  # type: ignore

        gi.require_version("GdkPixbuf", "2.0")
        from gi.repository import GdkPixbuf  # type: ignore

        scaled = GdkPixbuf.Pixbuf.new_from_file_at_scale(str(p), max_dim, max_dim, True)
        if scaled is None:
            return None
        sw, sh = scaled.get_width(), scaled.get_height()
        if sw <= 0 or sh <= 0:
            return None

        if thumb_path is not None:
            try:
                WALLPAPER_THUMBS_DIR.mkdir(parents=True, exist_ok=True)
                tmp_path = thumb_path.with_name(f".{thumb_path.name}.{os.getpid()}.{threading.get_ident()}.tmp")
                scaled.savev(str(tmp_path), "png", [], [])
                os.replace(tmp_path, thumb_path)
                return cairo.ImageSurface.create_from_png(str(thumb_path))
            except Exception:
                pass

        # Fallback if cache directory is unwritable
        if not scaled.get_has_alpha():
            scaled = scaled.add_alpha(False, 0, 0, 0)
        stride = cairo.ImageSurface.format_stride_for_width(cairo.FORMAT_ARGB32, sw)
        raw = scaled.get_pixels()
        rowstride = scaled.get_rowstride()
        buf = bytearray(stride * sh)
        for y in range(sh):
            src_row = raw[y * rowstride : y * rowstride + sw * 4]
            dst_off = y * stride
            buf[dst_off : dst_off + sw * 4 : 4] = src_row[2::4]
            buf[dst_off + 1 : dst_off + sw * 4 : 4] = src_row[1::4]
            buf[dst_off + 2 : dst_off + sw * 4 : 4] = src_row[0::4]
            buf[dst_off + 3 : dst_off + sw * 4 : 4] = src_row[3::4]
        return cairo.ImageSurface.create_for_data(buf, cairo.FORMAT_ARGB32, sw, sh, stride)
    except Exception:
        return None


def _items_signature(items: list[WallpaperItem]) -> list[tuple[str, str, str, str, str]]:
    return [(it.kind, it.source, it.title, it.preview, it.color_bucket) for it in items]


def open_wallpaper_window(
    app: Any,
    Gtk4LayerShell: Any | None,
    *,
    shared_state: dict[str, Any] | None = None,
) -> Any:
    """Build and present the Slanted Carousel Wallpaper Selector inside any Gtk/Adw Application."""
    from .layer_shell import is_layer_shell_available, spawn_detached
    from .theme import resolve_theme_accent

    import cairo  # type: ignore
    import gi  # type: ignore

    gi.require_version("Gtk", "4.0")
    gi.require_version("Gdk", "4.0")
    from gi.repository import Gdk, GLib, Gtk  # type: ignore

    settings = load_settings()
    accent = resolve_theme_accent(settings)

    if shared_state is not None:
        surface_cache: dict[str, Any] = shared_state.setdefault("surface_cache", {})
    else:
        surface_cache = {}

    def _draw_parallelogram(cr: cairo.Context, x: float, y: float, w: float, h: float, slant: float) -> None:
        cr.new_path()
        cr.move_to(x + slant, y)
        cr.line_to(x + w + slant, y)
        cr.line_to(x + w, y + h)
        cr.line_to(x, y + h)
        cr.close_path()

    def _draw_rounded_rect(cr: cairo.Context, x: float, y: float, w: float, h: float, r: float) -> None:
        cr.new_path()
        cr.arc(x + w - r, y + r, r, -math.pi / 2, 0)
        cr.arc(x + w - r, y + h - r, r, 0, math.pi / 2)
        cr.arc(x + r, y + h - r, r, math.pi / 2, math.pi)
        cr.arc(x + r, y + r, r, math.pi, 3 * math.pi / 2)
        cr.close_path()

    closed = [False]

    class SlantedCarousel(Gtk.DrawingArea):
        """High-FPS hardware-light Cairo slanted parallelogram carousel."""

        def __init__(
            self,
            accent_rgb: tuple[float, float, float],
            on_focus_changed: Any,
            on_apply: Any,
            on_close: Any,
        ) -> None:
            super().__init__()
            self.accent_rgb = accent_rgb
            self.on_focus_changed = on_focus_changed
            self.on_apply = on_apply
            self.on_close = on_close

            self.items: list[WallpaperItem] = []
            self.selected_idx: int = 0
            self.visual_pos: float = 0.0
            self.hover_idx: int | None = None
            self._anim_id: int | None = None
            self._hitboxes: list[tuple[int, float, float, float, float, float]] = []
            self._surface_cache = surface_cache
            self._loading: set[str] = set()

            self.set_hexpand(True)
            self.set_vexpand(True)
            self.set_draw_func(self._draw)

            scroll_ctrl = Gtk.EventControllerScroll(flags=Gtk.EventControllerScrollFlags.BOTH_AXES)
            scroll_ctrl.connect("scroll", self._on_scroll)
            self.add_controller(scroll_ctrl)

            motion = Gtk.EventControllerMotion()
            motion.connect("motion", self._on_motion)
            motion.connect("leave", lambda *_: (setattr(self, "hover_idx", None), self.queue_draw()))
            self.add_controller(motion)

            click = Gtk.GestureClick(button=1)
            click.connect("pressed", self._on_click)
            self.add_controller(click)

        def stop_anim(self) -> None:
            if self._anim_id is not None:
                try:
                    GLib.source_remove(self._anim_id)
                except Exception:
                    pass
                self._anim_id = None

        def set_items(self, items: list[WallpaperItem]) -> None:
            self.items = items
            self.selected_idx = min(self.selected_idx, max(0, len(items) - 1)) if items else 0
            self.visual_pos = float(self.selected_idx)
            self._notify_focus()
            self.queue_draw()

        def move_selection(self, delta: int) -> None:
            if not self.items:
                return
            new_idx = max(0, min(len(self.items) - 1, self.selected_idx + delta))
            if new_idx != self.selected_idx:
                self.selected_idx = new_idx
                self._notify_focus()
                self._start_anim()

        def select_index(self, idx: int) -> None:
            if not self.items:
                return
            idx = max(0, min(len(self.items) - 1, idx))
            if idx == self.selected_idx:
                self.on_apply(self.items[idx])
            else:
                self.selected_idx = idx
                self._notify_focus()
                self._start_anim()

        def get_selected(self) -> WallpaperItem | None:
            if 0 <= self.selected_idx < len(self.items):
                return self.items[self.selected_idx]
            return None

        def _notify_focus(self) -> None:
            self.on_focus_changed(self.get_selected(), self.selected_idx, len(self.items))

        def _start_anim(self) -> None:
            if self._anim_id is not None:
                return
            self._anim_id = GLib.timeout_add(16, self._tick)

        def _tick(self) -> bool:
            if closed[0]:
                self._anim_id = None
                return False
            diff = self.selected_idx - self.visual_pos
            if abs(diff) < 0.006:
                self.visual_pos = float(self.selected_idx)
                self._anim_id = None
                self.queue_draw()
                return False
            self.visual_pos += diff * 0.24
            self.queue_draw()
            return True

        def _on_scroll(self, _ctrl: Gtk.EventControllerScroll, dx: float, dy: float) -> bool:
            step = 1 if (dy > 0 or dx > 0) else -1
            self.move_selection(step)
            return True

        def _hit_test(self, px: float, py: float) -> int | None:
            for idx, x, y, w, h, slant in reversed(self._hitboxes):
                if y <= py <= y + h:
                    t = (py - y) / max(1.0, h)
                    left_edge = x + slant * (1.0 - t)
                    if left_edge <= px <= left_edge + w:
                        return idx
            return None

        def _on_motion(self, _ctrl: Gtk.EventControllerMotion, x: float, y: float) -> None:
            hit = self._hit_test(x, y)
            if hit != self.hover_idx:
                self.hover_idx = hit
                self.queue_draw()

        def _on_click(self, _gesture: Gtk.GestureClick, _n: int, x: float, y: float) -> None:
            hit = self._hit_test(x, y)
            if hit is not None:
                self.select_index(hit)
            else:
                self.on_close()

        def _ensure_surface_async(self, item: WallpaperItem) -> cairo.ImageSurface | None:
            key = item.preview or item.source
            if not key:
                return None
            if key in self._surface_cache:
                return self._surface_cache[key]
            if key not in self._loading:
                self._loading.add(key)

                def worker() -> None:
                    surf = load_wallpaper_thumbnail_surface(key, max_dim=_THUMB_MAX_DIM)

                    def done() -> bool:
                        if len(self._surface_cache) >= 48:
                            oldest = next(iter(self._surface_cache))
                            self._surface_cache.pop(oldest, None)
                        self._surface_cache[key] = surf
                        self._loading.discard(key)
                        if not closed[0]:
                            self.queue_draw()
                        return False

                    GLib.idle_add(done)

                threading.Thread(target=worker, daemon=True).start()
            return None

        def _draw(self, _area: Gtk.DrawingArea, cr: cairo.Context, width: int, height: int) -> None:
            self._hitboxes.clear()
            if not self.items:
                cr.set_source_rgba(0.92, 0.94, 0.98, 0.88)
                cr.select_font_face("Inter", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_NORMAL)
                cr.set_font_size(16)
                msg = "No wallpapers matched — add images/GIFs to ~/Pictures/Wallpapers or Steam Wallpaper Engine"
                ext = cr.text_extents(msg)
                cr.move_to((width - ext.width) / 2, height / 2)
                cr.show_text(msg)
                return

            ar, ag, ab = self.accent_rgb
            center_h = min(height * 0.82, 540.0)
            side_h = center_h * 0.90
            center_w = min(width * 0.32, center_h * 1.20)
            side_w = center_w * 0.36
            gap = 12.0
            slant_ratio = 0.27

            cx = width / 2.0
            cy = height / 2.0

            center_floor = int(round(self.visual_pos))
            max_neighbors = int(math.ceil((width / 2.0) / max(1.0, side_w + gap))) + 2
            indices = [
                i for i in range(center_floor - max_neighbors, center_floor + max_neighbors + 1)
                if 0 <= i < len(self.items)
            ]

            cards: list[tuple[float, int, float, float, float, float, float]] = []
            for i in indices:
                dist = i - self.visual_pos
                adist = abs(dist)
                focus = max(0.0, 1.0 - adist)
                focus_eased = focus * focus * (3.0 - 2.0 * focus)

                w = side_w + (center_w - side_w) * focus_eased
                h = side_h + (center_h - side_h) * focus_eased
                slant = h * slant_ratio

                if adist <= 1.0:
                    offset = dist * ((center_w + side_w) / 2.0 + gap)
                else:
                    sign = 1.0 if dist > 0 else -1.0
                    base = (center_w + side_w) / 2.0 + gap
                    offset = sign * (base + (adist - 1.0) * (side_w + gap))

                x = cx + offset - (w + slant) / 2.0
                y = cy - h / 2.0
                cards.append((adist, i, x, y, w, h, slant))

            cards.sort(key=lambda t: t[0], reverse=True)

            for adist, idx, x, y, w, h, slant in cards:
                item = self.items[idx]
                is_center = idx == self.selected_idx
                is_hover = idx == self.hover_idx
                self._hitboxes.append((idx, x, y, w, h, slant))

                # Multi-pass ambient shadow behind centered focus card
                if is_center:
                    for spread, alpha in ((14.0, 0.14), (8.0, 0.22), (3.0, 0.30)):
                        cr.save()
                        _draw_parallelogram(cr, x - spread * 0.3, y + spread * 0.55, w + spread * 0.6, h + spread * 0.3, slant)
                        cr.set_source_rgba(0.0, 0.0, 0.0, alpha)
                        cr.fill()
                        cr.restore()

                cr.save()
                _draw_parallelogram(cr, x, y, w, h, slant)
                cr.clip()

                cr.set_source_rgba(0.08, 0.09, 0.13, 0.94)
                cr.paint()

                surf = self._ensure_surface_async(item)
                if surf is not None:
                    sw, sh = surf.get_width(), surf.get_height()
                    box_w = w + slant
                    scale = max(box_w / sw, h / sh)
                    draw_w = sw * scale
                    draw_h = sh * scale
                    ox = x + (box_w - draw_w) / 2.0
                    oy = y + (h - draw_h) / 2.0
                    cr.save()
                    cr.translate(ox, oy)
                    cr.scale(scale, scale)
                    cr.set_source_surface(surf, 0, 0)
                    cr.paint()
                    cr.restore()

                if not is_center:
                    dim_alpha = 0.10 if is_hover else min(0.42, 0.24 + adist * 0.04)
                    cr.set_source_rgba(0.03, 0.04, 0.07, dim_alpha)
                    cr.paint()

                if item.is_live:
                    tag = "▶ WE" if item.kind == "wallpaper_engine" else "▶ GIF"
                    cr.select_font_face("Inter", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
                    cr.set_font_size(11)
                    ext = cr.text_extents(tag)
                    bx, by = x + 14, y + h - 32
                    bw, bh = ext.width + 16, 22
                    _draw_rounded_rect(cr, bx, by, bw, bh, 7.0)
                    cr.set_source_rgba(0.07, 0.08, 0.12, 0.84)
                    cr.fill()
                    cr.set_source_rgba(0.65, 0.89, 0.63, 0.98)
                    cr.move_to(bx + 8, by + 15)
                    cr.show_text(tag)

                cr.restore()

                # Soft accent glow + crisp specular rim on focused card
                cr.save()
                _draw_parallelogram(cr, x, y, w, h, slant)
                if is_center:
                    cr.set_source_rgba(ar, ag, ab, 0.34)
                    cr.set_line_width(5.5)
                    cr.stroke_preserve()
                    cr.set_source_rgba(1.0, 1.0, 1.0, 0.78)
                    cr.set_line_width(1.8)
                elif is_hover:
                    cr.set_source_rgba(1.0, 1.0, 1.0, 0.48)
                    cr.set_line_width(1.5)
                else:
                    cr.set_source_rgba(1.0, 1.0, 1.0, 0.16)
                    cr.set_line_width(1.0)
                cr.stroke()
                cr.restore()

    initial_items: list[WallpaperItem] = []
    if shared_state is not None and shared_state.get("items"):
        initial_items = list(shared_state["items"])
    else:
        cached = load_cached_wallpapers(settings)
        if cached:
            initial_items = cached

    state: dict[str, Any] = {
        "all_items": initial_items,
        "live_only": False,
        "color_filter": "all",
        "query": "",
        "apply_target": "desktop",
    }

    win = Gtk.ApplicationWindow(application=app, title="pee-wallpaper-selector")
    win.add_css_class("wp-selector-window")
    win.set_decorated(False)
    _apply_carousel_css(win.get_display(), accent)

    if is_layer_shell_available(Gtk4LayerShell) and Gtk4LayerShell is not None:
        Gtk4LayerShell.init_for_window(win)
        Gtk4LayerShell.set_layer(win, Gtk4LayerShell.Layer.OVERLAY)
        Gtk4LayerShell.set_namespace(win, "pee-wallpaper-selector")
        Gtk4LayerShell.set_keyboard_mode(win, Gtk4LayerShell.KeyboardMode.EXCLUSIVE)
        for edge in (
            Gtk4LayerShell.Edge.TOP,
            Gtk4LayerShell.Edge.BOTTOM,
            Gtk4LayerShell.Edge.LEFT,
            Gtk4LayerShell.Edge.RIGHT,
        ):
            Gtk4LayerShell.set_anchor(win, edge, True)
        Gtk4LayerShell.set_exclusive_zone(win, -1)
    else:
        win.set_default_size(1440, 760)

    outer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14)
    outer.set_valign(Gtk.Align.CENTER)
    outer.set_hexpand(True)
    outer.set_vexpand(True)

    # Top floating pill bar
    pill_holder = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
    pill_holder.set_halign(Gtk.Align.CENTER)

    pill = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
    pill.add_css_class("wp-pill-bar")

    all_btn = Gtk.Button(icon_name="view-grid-symbolic", tooltip_text="All Wallpapers (Pictures + GIF + Wallpaper Engine)")
    all_btn.add_css_class("wp-pill-icon")
    all_btn.add_css_class("wp-pill-icon-active")

    live_btn = Gtk.Button(icon_name="media-playback-start-symbolic", tooltip_text="Live Wallpapers Only (Steam Wallpaper Engine & GIF)")
    live_btn.add_css_class("wp-pill-icon")

    pill.append(all_btn)
    pill.append(live_btn)

    swatch_btns: dict[str, Gtk.Button] = {}
    for bucket, _hex_color in COLOR_BUCKETS:
        sw = Gtk.Button(tooltip_text=f"Filter by {bucket.title()} (click again to clear)")
        sw.add_css_class("wp-swatch")
        sw.add_css_class(f"wp-swatch-{bucket}")
        swatch_btns[bucket] = sw
        pill.append(sw)

    search_toggle_btn = Gtk.Button(icon_name="system-search-symbolic", tooltip_text="Search Wallpapers (/)")
    search_toggle_btn.add_css_class("wp-pill-icon")
    pill.append(search_toggle_btn)

    pill_holder.append(pill)

    search_revealer = Gtk.Revealer()
    search_revealer.set_transition_duration(140)
    search_revealer.set_transition_type(Gtk.RevealerTransitionType.SLIDE_DOWN)
    search_entry = Gtk.SearchEntry(placeholder_text="Search wallpapers by title...")
    search_entry.add_css_class("wp-search-pill")
    search_revealer.set_child(search_entry)
    pill_holder.append(search_revealer)

    outer.append(pill_holder)

    caption_lbl = Gtk.Label(label="Scanning wallpapers...")
    target_btn = Gtk.Button(label="Target: Desktop")
    target_btn.add_css_class("wp-target-btn")

    def on_focus_changed(item: WallpaperItem | None, idx: int, total: int) -> None:
        if item is None:
            caption_lbl.set_label("No wallpapers found")
        else:
            kind_str = "Steam Wallpaper Engine" if item.kind == "wallpaper_engine" else ("Animated GIF" if item.kind == "gif" else "Picture")
            caption_lbl.set_label(f"{item.title}  •  {kind_str}  ({idx + 1}/{total})")

    def apply_item(item: WallpaperItem) -> None:
        if closed[0]:
            return
        closed[0] = True
        if state["apply_target"] == "lockscreen":
            spawn_detached(["pee-wallpaper-daemon", "set-lockscreen", item.preview or item.source])
        elif state["apply_target"] == "greeter":
            spawn_detached(["pee-wallpaper-daemon", "set-greeter", item.preview or item.source])
        else:
            spawn_detached(
                [
                    "pee-wallpaper-daemon",
                    "set",
                    "--type",
                    item.kind,
                    "--source",
                    item.source,
                    "--title",
                    item.title,
                    "--preview",
                    item.preview,
                ]
            )
        win.close()

    carousel = SlantedCarousel(
        accent_rgb=_hex_to_rgb_f(accent),
        on_focus_changed=on_focus_changed,
        on_apply=apply_item,
        on_close=win.close,
    )
    carousel.set_size_request(-1, 480)
    outer.append(carousel)

    def _on_close_req(*_args: Any) -> bool:
        closed[0] = True
        carousel.stop_anim()
        return False

    win.connect("close-request", _on_close_req)

    bottom_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
    bottom_box.set_halign(Gtk.Align.CENTER)

    bottom_pill = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
    bottom_pill.set_halign(Gtk.Align.CENTER)
    bottom_pill.add_css_class("wp-caption-pill")
    bottom_pill.append(caption_lbl)
    bottom_pill.append(target_btn)
    bottom_box.append(bottom_pill)

    hint = Gtk.Label(label="← → / Scroll: Browse   •   Click Center / Enter: Apply   •   /: Search   •   Esc: Close")
    hint.add_css_class("wp-hint-lbl")
    bottom_box.append(hint)
    outer.append(bottom_box)

    targets = [("desktop", "Target: Desktop"), ("lockscreen", "Target: Lockscreen"), ("greeter", "Target: Greeter")]
    t_idx = [0]

    def cycle_target(_b: Gtk.Button) -> None:
        t_idx[0] = (t_idx[0] + 1) % len(targets)
        state["apply_target"] = targets[t_idx[0]][0]
        target_btn.set_label(targets[t_idx[0]][1])

    target_btn.connect("clicked", cycle_target)

    def refresh_filter() -> None:
        filtered = filter_wallpapers(
            state["all_items"],
            query=state["query"],
            live_filter="live" if state["live_only"] else "all",
            color_bucket=state["color_filter"],
        )
        carousel.set_items(filtered)

    def set_mode(live_only: bool) -> None:
        state["live_only"] = live_only
        if live_only:
            all_btn.remove_css_class("wp-pill-icon-active")
            live_btn.add_css_class("wp-pill-icon-active")
        else:
            live_btn.remove_css_class("wp-pill-icon-active")
            all_btn.add_css_class("wp-pill-icon-active")
        refresh_filter()

    all_btn.connect("clicked", lambda *_: set_mode(False))
    live_btn.connect("clicked", lambda *_: set_mode(not state["live_only"]))

    def toggle_color(bucket: str) -> None:
        state["color_filter"] = "all" if state["color_filter"] == bucket else bucket
        for k, b in swatch_btns.items():
            if k == state["color_filter"]:
                b.add_css_class("wp-swatch-active")
            else:
                b.remove_css_class("wp-swatch-active")
        refresh_filter()

    for bucket, sw in swatch_btns.items():
        sw.connect("clicked", lambda _b, k=bucket: toggle_color(k))

    def toggle_search() -> None:
        opening = not search_revealer.get_reveal_child()
        search_revealer.set_reveal_child(opening)
        if opening:
            search_toggle_btn.add_css_class("wp-pill-icon-active")
            search_entry.grab_focus()
        else:
            search_toggle_btn.remove_css_class("wp-pill-icon-active")
            search_entry.set_text("")
            state["query"] = ""
            refresh_filter()

    search_toggle_btn.connect("clicked", lambda *_: toggle_search())
    search_entry.connect("search-changed", lambda e: (state.__setitem__("query", e.get_text()), refresh_filter()))
    search_entry.connect("stop-search", lambda *_: toggle_search() if search_revealer.get_reveal_child() else win.close())
    search_entry.connect("activate", lambda *_: (sel := carousel.get_selected()) and apply_item(sel))

    def _search_focused() -> bool:
        fw = win.get_focus()
        return fw is not None and (fw is search_entry or fw.is_ancestor(search_entry))

    def on_key(_c: Any, keyval: int, _kc: int, _key_state: Gdk.ModifierType) -> bool:
        if keyval == Gdk.KEY_Escape:
            if search_revealer.get_reveal_child():
                toggle_search()
                return True
            win.close()
            return True
        if _search_focused():
            if keyval in (Gdk.KEY_Return, Gdk.KEY_KP_Enter, Gdk.KEY_ISO_Enter):
                sel = carousel.get_selected()
                if sel:
                    apply_item(sel)
                return True
            return False
        if keyval in (Gdk.KEY_Right, Gdk.KEY_l, Gdk.KEY_L):
            carousel.move_selection(1)
            return True
        if keyval in (Gdk.KEY_Left, Gdk.KEY_h, Gdk.KEY_H):
            carousel.move_selection(-1)
            return True
        if keyval in (Gdk.KEY_Return, Gdk.KEY_KP_Enter, Gdk.KEY_ISO_Enter, Gdk.KEY_space):
            sel = carousel.get_selected()
            if sel:
                apply_item(sel)
            return True
        if keyval == Gdk.KEY_slash:
            toggle_search()
            return True
        return False

    key_ctrl = Gtk.EventControllerKey()
    key_ctrl.set_propagation_phase(Gtk.PropagationPhase.CAPTURE)
    key_ctrl.connect("key-pressed", on_key)
    win.add_controller(key_ctrl)

    # Render cached wallpapers immediately on frame 0 so there is zero blank flash
    initial_sig = _items_signature(state["all_items"]) if state["all_items"] else None
    if state["all_items"]:
        refresh_filter()

    # Silently refresh from disk / Steam Workshop in the background
    def load_async() -> None:
        def worker() -> None:
            scanned = scan_wallpapers(settings)
            if shared_state is not None:
                shared_state["items"] = scanned
            new_sig = _items_signature(scanned)
            if initial_sig is not None and new_sig == initial_sig:
                return

            def done() -> bool:
                if closed[0]:
                    return False
                state["all_items"] = scanned
                refresh_filter()
                return False

            GLib.idle_add(done)

        threading.Thread(target=worker, daemon=True).start()

    load_async()
    win.set_child(outer)
    win.present()
    return win


def launch_wallpaper_selector() -> int:
    from .layer_shell import load_layer_shell

    Gtk4LayerShell = load_layer_shell()

    import gi  # type: ignore

    gi.require_version("Gtk", "4.0")
    from gi.repository import Gtk  # type: ignore

    class WallpaperSelectorApp(Gtk.Application):
        def __init__(self) -> None:
            super().__init__(application_id="dev.piss96.pee.WallpaperSelector")

        def do_activate(self) -> None:
            existing = self.get_active_window()
            if existing is not None:
                existing.close()
                return
            open_wallpaper_window(self, Gtk4LayerShell)

    return WallpaperSelectorApp().run(None)
