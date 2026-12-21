"""Slanted Parallelogram Carousel Wallpaper Selector (`Super + W`).

Matches the clean, modern slanted-card carousel overlay design:
  - Transparent fullscreen Wayland layer-shell overlay over your desktop wallpaper
  - Compact dark floating pill bar centered right above the active wallpaper:
      [All Grid] [Live Play ▶] [8 Rounded-Square Color Swatches] [Search 🔍]
  - Edge-to-edge slanted parallelogram strip with enlarged crisp center focus card
  - Smooth mouse wheel, arrow/HJKL, click-to-focus, and click-center/Enter-to-apply
  - Auto-combines Steam Wallpaper Engine (431960), animated GIFs, and static Pictures
"""

from __future__ import annotations

import ctypes
import math
import subprocess
import threading
from pathlib import Path
from typing import Any

# Preload gtk4-layer-shell before importing GTK so the selector renders as a
# true transparent overlay directly over the desktop wallpaper on Hyprland.
_LAYER_SHELL_LOADED = False
for _lib in ("libgtk4-layer-shell.so.0", "libgtk4-layer-shell.so"):
    try:
        ctypes.CDLL(_lib, mode=ctypes.RTLD_GLOBAL)
        _LAYER_SHELL_LOADED = True
        break
    except OSError:
        continue

import cairo  # type: ignore
import gi  # type: ignore

gi.require_version("Gtk", "4.0")
gi.require_version("Gdk", "4.0")
gi.require_version("GdkPixbuf", "2.0")
from gi.repository import Gdk, GdkPixbuf, GLib, Gtk  # type: ignore

Gtk4LayerShell: Any = None
if _LAYER_SHELL_LOADED:
    try:
        gi.require_version("Gtk4LayerShell", "1.0")
        from gi.repository import Gtk4LayerShell as _LS  # type: ignore

        Gtk4LayerShell = _LS
    except Exception:
        Gtk4LayerShell = None

from ..settings import load_settings
from ..wallpaper import COLOR_BUCKETS, WallpaperItem, filter_wallpapers, scan_wallpapers

CAROUSEL_CSS = """
window.wp-selector-window {
    background-color: rgba(0, 0, 0, 0.01);
}

.wp-pill-bar {
    background-color: rgba(24, 25, 31, 0.88);
    border: 1px solid rgba(255, 255, 255, 0.14);
    border-radius: 14px;
    padding: 6px 10px;
    box-shadow: 0 10px 28px rgba(0, 0, 0, 0.45);
}

.wp-pill-icon {
    background-color: transparent;
    color: rgba(235, 238, 245, 0.85);
    border-radius: 8px;
    border: 1.5px solid transparent;
    min-width: 30px;
    min-height: 30px;
    padding: 0 4px;
    transition: all 140ms ease;
}

.wp-pill-icon:hover {
    background-color: rgba(255, 255, 255, 0.10);
    color: #ffffff;
}

.wp-pill-icon-active {
    border: 1.5px solid rgba(255, 255, 255, 0.85);
    background-color: rgba(255, 255, 255, 0.12);
    color: #ffffff;
}

.wp-swatch {
    min-width: 24px;
    min-height: 24px;
    border-radius: 7px;
    padding: 0;
    border: 2px solid transparent;
    transition: transform 120ms ease, border-color 120ms ease;
}

.wp-swatch:hover {
    transform: scale(1.12);
}

.wp-swatch-active {
    border: 2px solid #ffffff;
    transform: scale(1.10);
}

.wp-search-pill {
    background-color: rgba(24, 25, 31, 0.90);
    border: 1px solid rgba(255, 255, 255, 0.16);
    border-radius: 12px;
    color: #f0f2f7;
    padding: 6px 12px;
    min-width: 280px;
}

.wp-caption-pill {
    background-color: rgba(20, 21, 27, 0.82);
    border: 1px solid rgba(255, 255, 255, 0.12);
    border-radius: 12px;
    color: #e6e9ef;
    padding: 5px 14px;
    font-size: 12.5px;
    font-weight: 500;
}

.wp-target-btn {
    background-color: rgba(255, 255, 255, 0.08);
    color: rgba(230, 233, 239, 0.9);
    border-radius: 8px;
    padding: 2px 10px;
    font-size: 11.5px;
    border: none;
}

.wp-target-btn:hover {
    background-color: rgba(255, 255, 255, 0.16);
}
"""


def _pixbuf_to_cairo_surface(path: str, target_w: int, target_h: int) -> cairo.ImageSurface | None:
    """Load an image file scaled to cover (target_w, target_h) into a Cairo ARGB32 surface."""
    p = Path(path)
    if not p.is_file():
        return None
    try:
        pb = GdkPixbuf.Pixbuf.new_from_file(str(p))
        if pb is None:
            return None
        w, h = pb.get_width(), pb.get_height()
        if w <= 0 or h <= 0:
            return None
        scale = max(target_w / w, target_h / h)
        sw = max(1, int(round(w * scale)))
        sh = max(1, int(round(h * scale)))
        scaled = pb.scale_simple(sw, sh, GdkPixbuf.InterpType.BILINEAR)
        if scaled is None:
            return None
        if not scaled.get_has_alpha():
            scaled = scaled.add_alpha(False, 0, 0, 0)

        # Convert RGBA bytes to Cairo ARGB32 (little-endian BGRA)
        stride = cairo.ImageSurface.format_stride_for_width(cairo.FORMAT_ARGB32, sw)
        raw = scaled.get_pixels()
        rowstride = scaled.get_rowstride()
        buf = bytearray(stride * sh)
        for y in range(sh):
            src_row = raw[y * rowstride : y * rowstride + sw * 4]
            dst_off = y * stride
            # Swap R and B channels (RGBA -> BGRA for Cairo FORMAT_ARGB32 on x86_64)
            buf[dst_off : dst_off + sw * 4 : 4] = src_row[2::4]
            buf[dst_off + 1 : dst_off + sw * 4 : 4] = src_row[1::4]
            buf[dst_off + 2 : dst_off + sw * 4 : 4] = src_row[0::4]
            buf[dst_off + 3 : dst_off + sw * 4 : 4] = src_row[3::4]
        return cairo.ImageSurface.create_for_data(buf, cairo.FORMAT_ARGB32, sw, sh, stride)
    except Exception:
        return None


def _draw_parallelogram(cr: cairo.Context, x: float, y: float, w: float, h: float, slant: float) -> None:
    """Define a right-leaning slanted parallelogram path matching the preview."""
    cr.new_path()
    cr.move_to(x + slant, y)
    cr.line_to(x + w + slant, y)
    cr.line_to(x + w, y + h)
    cr.line_to(x, y + h)
    cr.close_path()


class SlantedCarousel(Gtk.DrawingArea):
    """High-FPS hardware-light Cairo slanted parallelogram carousel."""

    def __init__(self, on_focus_changed: Any, on_apply: Any, on_close: Any) -> None:
        super().__init__()
        self.on_focus_changed = on_focus_changed
        self.on_apply = on_apply
        self.on_close = on_close

        self.items: list[WallpaperItem] = []
        self.selected_idx: int = 0
        self.visual_pos: float = 0.0  # Smoothly animated float index
        self.hover_idx: int | None = None
        self._anim_id: int | None = None

        # Hitboxes for click / hover: list of (item_index, x, y, w, h, slant)
        self._hitboxes: list[tuple[int, float, float, float, float, float]] = []

        # Bounded surface cache (keeps RAM tiny even with hundreds of wallpapers)
        self._surface_cache: dict[str, cairo.ImageSurface | None] = {}
        self._loading: set[str] = set()

        self.set_hexpand(True)
        self.set_vexpand(True)
        self.set_draw_func(self._draw)

        # Mouse wheel scroll
        scroll_ctrl = Gtk.EventControllerScroll(flags=Gtk.EventControllerScrollFlags.BOTH_AXES)
        scroll_ctrl.connect("scroll", self._on_scroll)
        self.add_controller(scroll_ctrl)

        # Mouse hover
        motion = Gtk.EventControllerMotion()
        motion.connect("motion", self._on_motion)
        motion.connect("leave", lambda *_: (setattr(self, "hover_idx", None), self.queue_draw()))
        self.add_controller(motion)

        # Mouse click
        click = Gtk.GestureClick(button=1)
        click.connect("pressed", self._on_click)
        self.add_controller(click)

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
        # Check center card first (drawn on top)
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
            # Clicking empty space outside the carousel dismisses cleanly
            self.on_close()

    def _ensure_surface_async(self, item: WallpaperItem, w: int, h: int) -> cairo.ImageSurface | None:
        key = item.preview or item.source
        if not key:
            return None
        if key in self._surface_cache:
            return self._surface_cache[key]
        if key not in self._loading:
            self._loading.add(key)

            def worker() -> None:
                surf = _pixbuf_to_cairo_surface(key, max(480, w), max(340, h))

                def done() -> bool:
                    # Cap cache at 48 surfaces to keep memory minimal
                    if len(self._surface_cache) > 48:
                        oldest = next(iter(self._surface_cache))
                        self._surface_cache.pop(oldest, None)
                    self._surface_cache[key] = surf
                    self._loading.discard(key)
                    self.queue_draw()
                    return False

                GLib.idle_add(done)

            threading.Thread(target=worker, daemon=True).start()
        return None

    def _draw(self, _area: Gtk.DrawingArea, cr: cairo.Context, width: int, height: int) -> None:
        self._hitboxes.clear()
        if not self.items:
            cr.set_source_rgba(0.92, 0.94, 0.98, 0.85)
            cr.select_font_face("Inter", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_NORMAL)
            cr.set_font_size(16)
            msg = "No wallpapers matched — add images/GIFs to ~/Pictures/Wallpapers or Steam Wallpaper Engine"
            ext = cr.text_extents(msg)
            cr.move_to((width - ext.width) / 2, height / 2)
            cr.show_text(msg)
            return

        # Proportions calibrated directly to preview.png:
        # Center card is wide & prominent (~30% screen width, ~68% strip height);
        # Neighbor slices are narrow tall parallelograms with ~16deg slant and tight 11px gap.
        center_h = min(height * 0.78, 520.0)
        side_h = center_h * 0.92
        center_w = min(width * 0.31, center_h * 1.18)
        side_w = center_w * 0.36
        gap = 11.0
        slant_ratio = 0.27  # Diagonal slant matching preview.png

        cx = width / 2.0
        cy = height / 2.0

        # Determine visible index range around visual_pos
        center_floor = int(round(self.visual_pos))
        max_neighbors = int(math.ceil((width / 2.0) / max(1.0, side_w + gap))) + 2
        indices = [
            i for i in range(center_floor - max_neighbors, center_floor + max_neighbors + 1)
            if 0 <= i < len(self.items)
        ]

        # Compute geometry for each visible card smoothly based on distance from visual_pos
        cards: list[tuple[float, int, float, float, float, float, float]] = []
        for i in indices:
            dist = i - self.visual_pos
            adist = abs(dist)
            # Smooth focus weight (1.0 at center, 0.0 for neighbors >= 1 away)
            focus = max(0.0, 1.0 - adist)
            focus_eased = focus * focus * (3.0 - 2.0 * focus)

            w = side_w + (center_w - side_w) * focus_eased
            h = side_h + (center_h - side_h) * focus_eased
            slant = h * slant_ratio

            # Horizontal offset from screen center
            if adist <= 1.0:
                offset = dist * ((center_w + side_w) / 2.0 + gap)
            else:
                sign = 1.0 if dist > 0 else -1.0
                base = (center_w + side_w) / 2.0 + gap
                offset = sign * (base + (adist - 1.0) * (side_w + gap))

            # Slight vertical lift for the active card (top sits slightly higher, bottom slightly lower)
            x = cx + offset - (w + slant) / 2.0
            y = cy - h / 2.0
            cards.append((adist, i, x, y, w, h, slant))

        # Draw farthest cards first so the centered active card always renders cleanly on top
        cards.sort(key=lambda t: t[0], reverse=True)

        for adist, idx, x, y, w, h, slant in cards:
            item = self.items[idx]
            is_center = idx == self.selected_idx
            is_hover = idx == self.hover_idx
            self._hitboxes.append((idx, x, y, w, h, slant))

            cr.save()
            _draw_parallelogram(cr, x, y, w, h, slant)
            cr.clip()

            # Dark fallback fill
            cr.set_source_rgba(0.09, 0.10, 0.14, 0.92)
            cr.paint()

            surf = self._ensure_surface_async(item, int(center_w + slant), int(center_h))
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

            # Subtle dim overlay on non-center cards (matches preview.png contrast!)
            if not is_center:
                dim_alpha = 0.12 if is_hover else min(0.38, 0.22 + adist * 0.04)
                cr.set_source_rgba(0.04, 0.05, 0.08, dim_alpha)
                cr.paint()

            # Live wallpaper badge (Steam WE / GIF) tucked cleanly in bottom-left inside parallelogram
            if item.is_live:
                tag = "▶ WE" if item.kind == "wallpaper_engine" else "▶ GIF"
                cr.select_font_face("Inter", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
                cr.set_font_size(11)
                ext = cr.text_extents(tag)
                bx, by = x + 12, y + h - 28
                bw, bh = ext.width + 14, 20
                cr.set_source_rgba(0.08, 0.09, 0.13, 0.78)
                cr.rectangle(bx, by, bw, bh)
                cr.fill()
                cr.set_source_rgba(0.65, 0.89, 0.63, 0.98)
                cr.move_to(bx + 7, by + 14)
                cr.show_text(tag)

            cr.restore()

            # Crisp thin parallelogram border
            cr.save()
            _draw_parallelogram(cr, x, y, w, h, slant)
            if is_center:
                cr.set_source_rgba(1.0, 1.0, 1.0, 0.34)
                cr.set_line_width(1.8)
            elif is_hover:
                cr.set_source_rgba(1.0, 1.0, 1.0, 0.42)
                cr.set_line_width(1.4)
            else:
                cr.set_source_rgba(1.0, 1.0, 1.0, 0.18)
                cr.set_line_width(1.1)
            cr.stroke()
            cr.restore()


class WallpaperSelectorApp(Gtk.Application):
    def __init__(self) -> None:
        super().__init__(application_id="dev.piss96.pee.WallpaperSelector")
        self.settings = load_settings()
        self.all_items: list[WallpaperItem] = []
        self.live_only = False
        self.color_filter = "all"
        self.query = ""
        self.apply_target = "desktop"  # desktop | lockscreen | greeter

    def do_activate(self) -> None:
        win = Gtk.ApplicationWindow(application=self, title="pee-wallpaper-selector")
        win.add_css_class("wp-selector-window")

        # Load exact carousel CSS
        prov = Gtk.CssProvider()
        prov.load_from_data(CAROUSEL_CSS.encode("utf-8"))
        Gtk.StyleContext.add_provider_for_display(win.get_display(), prov, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)

        if Gtk4LayerShell is not None:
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
            win.set_default_size(1440, 720)
            win.set_decorated(False)

        # Layout: centered vertically so the pill bar sits right above the slanted strip
        outer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14)
        outer.set_valign(Gtk.Align.CENTER)
        outer.set_hexpand(True)
        outer.set_vexpand(True)

        # ── Top Floating Pill Bar (matches preview.png exactly!) ──────────────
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

        # 8 Vibrant Rounded-Square Color Swatches
        swatch_btns: dict[str, Gtk.Button] = {}
        for bucket, hex_color in COLOR_BUCKETS:
            sw = Gtk.Button(tooltip_text=f"Filter by {bucket.title()} (click again to clear)")
            sw.add_css_class("wp-swatch")
            sp = Gtk.CssProvider()
            sp.load_from_data(f"button {{ background-color: {hex_color}; }}".encode("utf-8"))
            sw.get_style_context().add_provider(sp, Gtk.STYLE_PROVIDER_PRIORITY_USER)
            swatch_btns[bucket] = sw
            pill.append(sw)

        search_toggle_btn = Gtk.Button(icon_name="system-search-symbolic", tooltip_text="Search Wallpapers (/)")
        search_toggle_btn.add_css_class("wp-pill-icon")
        pill.append(search_toggle_btn)

        pill_holder.append(pill)

        # Expandable inline search box (hidden until 🔍 or `/` pressed, keeping pill clean!)
        search_revealer = Gtk.Revealer()
        search_revealer.set_transition_duration(150)
        search_revealer.set_transition_type(Gtk.RevealerTransitionType.SLIDE_DOWN)
        search_entry = Gtk.SearchEntry(placeholder_text="Search wallpapers by title...")
        search_entry.add_css_class("wp-search-pill")
        search_revealer.set_child(search_entry)
        pill_holder.append(search_revealer)

        outer.append(pill_holder)

        # ── Slanted Parallelogram Carousel Strip ──────────────────────────────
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
            if self.apply_target == "lockscreen":
                subprocess.Popen(["pee-wallpaper-daemon", "set-lockscreen", item.preview or item.source])
            elif self.apply_target == "greeter":
                subprocess.Popen(["pee-wallpaper-daemon", "set-greeter", item.preview or item.source])
            else:
                subprocess.Popen(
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

        carousel = SlantedCarousel(on_focus_changed=on_focus_changed, on_apply=apply_item, on_close=win.close)
        carousel.set_size_request(-1, 460)
        outer.append(carousel)

        # Subtle bottom caption + Desktop/Lockscreen/Greeter target cycler
        bottom_pill = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
        bottom_pill.set_halign(Gtk.Align.CENTER)
        bottom_pill.add_css_class("wp-caption-pill")
        bottom_pill.append(caption_lbl)
        bottom_pill.append(target_btn)
        outer.append(bottom_pill)

        targets = [("desktop", "Target: Desktop"), ("lockscreen", "Target: Lockscreen"), ("greeter", "Target: Greeter")]
        t_idx = [0]

        def cycle_target(_b: Gtk.Button) -> None:
            t_idx[0] = (t_idx[0] + 1) % len(targets)
            self.apply_target = targets[t_idx[0]][0]
            target_btn.set_label(targets[t_idx[0]][1])

        target_btn.connect("clicked", cycle_target)

        # ── Wire Filter Controls ──────────────────────────────────────────────
        def refresh_filter() -> None:
            filtered = filter_wallpapers(
                self.all_items,
                query=self.query,
                live_filter="live" if self.live_only else "all",
                color_bucket=self.color_filter,
            )
            carousel.set_items(filtered)

        def set_mode(live_only: bool) -> None:
            self.live_only = live_only
            if live_only:
                all_btn.remove_css_class("wp-pill-icon-active")
                live_btn.add_css_class("wp-pill-icon-active")
            else:
                live_btn.remove_css_class("wp-pill-icon-active")
                all_btn.add_css_class("wp-pill-icon-active")
            refresh_filter()

        all_btn.connect("clicked", lambda *_: set_mode(False))
        live_btn.connect("clicked", lambda *_: set_mode(not self.live_only))

        def toggle_color(bucket: str) -> None:
            self.color_filter = "all" if self.color_filter == bucket else bucket
            for k, b in swatch_btns.items():
                if k == self.color_filter:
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
                self.query = ""
                refresh_filter()

        search_toggle_btn.connect("clicked", lambda *_: toggle_search())
        search_entry.connect("search-changed", lambda e: (setattr(self, "query", e.get_text()), refresh_filter()))

        # ── Keyboard Controls (Arrows / HJKL / Enter / Slash / Esc) ───────────
        def on_key(_c: Any, keyval: int, _kc: int, _state: Gdk.ModifierType) -> bool:
            if keyval == Gdk.KEY_Escape:
                if search_revealer.get_reveal_child():
                    toggle_search()
                    return True
                win.close()
                return True
            if search_entry.has_focus():
                if keyval in (Gdk.KEY_Return, Gdk.KEY_KP_Enter):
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
            if keyval in (Gdk.KEY_Return, Gdk.KEY_KP_Enter, Gdk.KEY_space):
                sel = carousel.get_selected()
                if sel:
                    apply_item(sel)
                return True
            if keyval == Gdk.KEY_slash:
                toggle_search()
                return True
            return False

        key_ctrl = Gtk.EventControllerKey()
        key_ctrl.connect("key-pressed", on_key)
        win.add_controller(key_ctrl)

        # Async scan so the overlay pops open instantaneously
        def load_async() -> None:
            def worker() -> None:
                scanned = scan_wallpapers(self.settings)

                def done() -> bool:
                    self.all_items = scanned
                    refresh_filter()
                    return False

                GLib.idle_add(done)

            threading.Thread(target=worker, daemon=True).start()

        load_async()
        win.set_child(outer)
        win.present()


def launch_wallpaper_selector() -> int:
    return WallpaperSelectorApp().run(None)
