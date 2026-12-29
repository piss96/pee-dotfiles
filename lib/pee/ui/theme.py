"""Flagship Liquid Glass accent-reactive CSS styling shared across all pee-dotfiles GTK4 apps."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from ..paths import HYPR_CONF_D, MATUGEN_COLORS_FILE, WAYBAR_DIR

_DISPLAY_PROVIDERS: dict[int, Any] = {}
_HEX_RE = re.compile(r"^#[0-9a-fA-F]{6}$")


def _valid_hex(val: object) -> str | None:
    s = str(val or "").strip()
    if _HEX_RE.match(s):
        return s.lower()
    return None


def load_matugen_palette() -> dict[str, str]:
    """Read live Matugen Material 3 colors from matugen-colors.json (with waybar/hypr fallbacks)."""
    palette: dict[str, str] = {}

    # 1. Primary source: ~/.config/pee-dotfiles/matugen-colors.json
    try:
        if MATUGEN_COLORS_FILE.is_file():
            raw = json.loads(MATUGEN_COLORS_FILE.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                for k, v in raw.items():
                    hx = _valid_hex(v)
                    if hx:
                        palette[str(k)] = hx
    except Exception:
        pass

    # 2. Fallback: parse @define-color pee_* tokens from ~/.config/waybar/colors-matugen.css
    if "primary" not in palette:
        wb_css = WAYBAR_DIR / "colors-matugen.css"
        try:
            if wb_css.is_file():
                txt = wb_css.read_text(encoding="utf-8", errors="ignore")
                mapping = {
                    "pee_accent": "primary",
                    "pee_accent_dark": "on_primary",
                    "pee_secondary": "secondary",
                    "pee_tertiary": "tertiary",
                    "pee_surface": "surface",
                    "pee_surface_container": "surface_container",
                    "pee_surface_high": "surface_container_high",
                    "pee_on_surface": "on_surface",
                }
                for css_key, pal_key in mapping.items():
                    m = re.search(rf"@define-color\s+{css_key}\s+(#[0-9a-fA-F]{{6}})\s*;", txt)
                    if m and pal_key not in palette:
                        palette[pal_key] = m.group(1).lower()
        except Exception:
            pass

    # 3. Secondary fallback: parse active border color from ~/.config/hypr/lua/colors-matugen.lua
    if "primary" not in palette:
        hl_lua = HYPR_CONF_D / "colors-matugen.lua"
        try:
            if hl_lua.is_file():
                txt = hl_lua.read_text(encoding="utf-8", errors="ignore")
                m = re.search(r"rgba\(([0-9a-fA-F]{6})[0-9a-fA-F]{2}\)", txt)
                if m:
                    palette["primary"] = f"#{m.group(1).lower()}"
        except Exception:
            pass

    return palette


def resolve_theme_accent(settings: dict[str, Any] | None = None) -> str:
    """Return the active UI accent hex: Matugen primary when auto-theme is ON, else manual accent_color."""
    if settings is None:
        try:
            from ..settings import load_settings

            settings = load_settings()
        except Exception:
            settings = {}

    home = settings.get("home", {}) if isinstance(settings, dict) else {}
    if bool(home.get("auto_theme_matugen", True)):
        pal = load_matugen_palette()
        if "primary" in pal:
            return pal["primary"]

    manual = _valid_hex(home.get("accent_color"))
    return manual or "#89b4fa"


def _hex_to_rgb(hex_color: str) -> tuple[int, int, int]:
    h = str(hex_color or "#89b4fa").strip().lstrip("#")
    if len(h) != 6:
        h = "89b4fa"
    try:
        return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
    except ValueError:
        return 137, 180, 250


def build_css(accent_hex: str = "#89b4fa") -> str:
    """Build crisp matte-obsidian GTK4 CSS inspired by ilyamiro/serpantinum with live accent/Matugen tinting."""
    r, g, b = _hex_to_rgb(accent_hex)
    accent = f"#{r:02x}{g:02x}{b:02x}"
    acc_10 = f"rgba({r}, {g}, {b}, 0.10)"
    acc_16 = f"rgba({r}, {g}, {b}, 0.16)"
    acc_22 = f"rgba({r}, {g}, {b}, 0.22)"
    acc_32 = f"rgba({r}, {g}, {b}, 0.32)"
    acc_52 = f"rgba({r}, {g}, {b}, 0.52)"
    acc_72 = f"rgba({r}, {g}, {b}, 0.72)"

    return f"""
/* ── Explicit Dark Palette Tokens (guards against light-mode & grey sidebar fallback) */
@define-color accent_bg_color {accent};
@define-color accent_color {accent};
@define-color accent_fg_color #111116;
@define-color window_bg_color #0f1015;
@define-color window_fg_color #eceef4;
@define-color view_bg_color #0f1015;
@define-color view_fg_color #eceef4;
@define-color headerbar_bg_color #0f1015;
@define-color headerbar_fg_color #eceef4;
@define-color sidebar_bg_color #0f1015;
@define-color sidebar_fg_color #eceef4;
@define-color sidebar_backdrop_color #0f1015;
@define-color sidebar_shade_color transparent;
@define-color sidebar_border_color rgba(255, 255, 255, 0.05);
@define-color secondary_sidebar_bg_color #0f1015;
@define-color secondary_sidebar_fg_color #eceef4;
@define-color secondary_sidebar_backdrop_color #0f1015;
@define-color card_bg_color #171821;
@define-color card_fg_color #eceef4;
@define-color popover_bg_color #1b1c26;
@define-color popover_fg_color #eceef4;
@define-color dialog_bg_color #14151c;
@define-color dialog_fg_color #eceef4;

/* ── Calm Matte Obsidian Settings Window (Serpantinum-Inspired) ───────────── */
window.pee-app-window,
window.pee-app-window.background,
window.pee-app-window:backdrop {{
    background-color: #0f1015;
    background-image: none;
    color: #eceef4;
    font-size: 12px;
}}

/* ── Sleek Thin Scrollbars (no thick bright scrollbar bars) ───────────────── */
window.pee-app-window scrollbar,
.bar-popup-card scrollbar {{
    background-color: transparent;
    border: none;
}}

window.pee-app-window scrollbar slider,
.bar-popup-card scrollbar slider {{
    min-width: 4px;
    min-height: 24px;
    border-radius: 999px;
    background-color: rgba(255, 255, 255, 0.14);
    margin: 2px;
}}

window.pee-app-window scrollbar slider:hover,
.bar-popup-card scrollbar slider:hover {{
    background-color: {acc_52};
}}

/* ── Transparent Layer-Shell Overlay Windows (NEVER opaque!) ──────────────── */
window.dock-window,
window.dock-window.background,
window.wp-selector-window,
window.wp-selector-window.background,
window.launcher-overlay-window,
window.launcher-overlay-window.background,
window.power-overlay-window,
window.power-overlay-window.background,
window.bar-popup-window,
window.bar-popup-window.background {{
    background-color: transparent;
    background-image: none;
    box-shadow: none;
    border: none;
}}

/* ── Seamless Borderless Headerbars & Clean Page Rhythm ───────────────────── */
window.pee-app-window headerbar,
window.pee-app-window headerbar:backdrop {{
    background-color: transparent;
    background-image: none;
    border-bottom: none;
    box-shadow: none;
    min-height: 40px;
    padding: 3px 8px;
}}

window.pee-app-window .pee-sidebar-pane headerbar,
window.pee-app-window .pee-sidebar-pane headerbar:backdrop {{
    background-color: transparent;
    background-image: none;
    border-bottom: none;
    border-right: none;
    box-shadow: none;
}}

window.pee-app-window preferencespage scrolledwindow > viewport,
window.pee-app-window adwpreferencespage {{
    background: transparent;
}}

window.pee-app-window preferencesgroup {{
    margin-bottom: 8px;
}}

window.pee-app-window preferencesgroup > box > box > label.heading {{
    color: #e9ecf5;
    font-size: 12.5px;
    font-weight: 700;
    letter-spacing: 0.1px;
}}

window.pee-app-window preferencesgroup > box > box > label.description {{
    color: #8b92a8;
    font-size: 11px;
}}

/* ── Seamless Minimalist Sidebar (zero grey background or button boxes) ───── */
window.pee-app-window navigation-split-view,
window.pee-app-window navigation-split-view > .sidebar-pane,
window.pee-app-window navigation-split-view > .sidebar-pane:backdrop,
window.pee-app-window navigation-split-view > .content-pane,
window.pee-app-window navigation-split-view > .content-pane:backdrop,
window.pee-app-window .sidebar-pane,
window.pee-app-window .sidebar-pane:backdrop,
window.pee-app-window .sidebar-pane > navigation-view-page,
window.pee-app-window .pee-sidebar-pane,
window.pee-app-window .pee-sidebar-pane > .top-bar,
window.pee-app-window .pee-sidebar-pane > .bottom-bar,
window.pee-app-window .pee-sidebar-pane scrolledwindow,
window.pee-app-window .pee-sidebar-pane scrolledwindow > viewport,
window.pee-app-window .pee-sidebar-pane undershoot.top,
window.pee-app-window .pee-sidebar-pane undershoot.bottom {{
    background-color: transparent;
    background-image: none;
    box-shadow: none;
}}

window.pee-app-window .pee-sidebar-pane {{
    border-right: 1px solid rgba(255, 255, 255, 0.05);
}}

window.pee-app-window .pee-sidebar-search {{
    background-color: #1b1c25;
    border: 1px solid rgba(255, 255, 255, 0.07);
    border-radius: 9px;
    color: #eceef4;
    padding: 3px 9px;
    margin: 2px 8px 5px 8px;
}}

window.pee-app-window .pee-sidebar-search:focus-within {{
    border-color: {acc_52};
    box-shadow: 0 0 0 2px {acc_16};
}}

window.pee-app-window button.pee-sidebar-search-btn,
window.pee-app-window togglebutton.pee-sidebar-search-btn,
window.pee-app-window .pee-sidebar-search-btn {{
    background-color: transparent;
    background-image: none;
    border: none;
    box-shadow: none;
    border-radius: 8px;
    min-width: 28px;
    min-height: 28px;
    padding: 0;
    color: #9ba2b8;
    transition: background-color 130ms ease, color 130ms ease;
}}

window.pee-app-window button.pee-sidebar-search-btn:hover,
window.pee-app-window button.pee-sidebar-search-btn:checked,
window.pee-app-window togglebutton.pee-sidebar-search-btn:hover,
window.pee-app-window togglebutton.pee-sidebar-search-btn:checked {{
    background-color: {acc_16};
    color: {accent};
}}

window.pee-app-window .navigation-sidebar {{
    background-color: transparent;
    background-image: none;
    border-right: none;
    padding: 4px 8px 8px 8px;
}}

window.pee-app-window .navigation-sidebar row {{
    background-color: transparent;
    border-radius: 9px;
    margin: 1px 0;
    padding: 1px 4px;
    color: #9da4b8;
    border: none;
    transition: background-color 130ms ease, color 130ms ease;
}}

window.pee-app-window .navigation-sidebar row:hover {{
    background-color: rgba(255, 255, 255, 0.05);
    color: #f2f4fa;
}}

window.pee-app-window .navigation-sidebar row:selected {{
    background-color: {acc_16};
    color: #ffffff;
    font-weight: 600;
}}

window.pee-app-window .navigation-sidebar row:selected image {{
    color: {accent};
}}

window.pee-app-window .navigation-sidebar row.pee-sidebar-cat,
window.pee-app-window .navigation-sidebar row.pee-sidebar-cat:hover {{
    background-color: transparent;
    margin-top: 2px;
    margin-bottom: 1px;
    padding: 0 2px;
    color: #7c839a;
}}

window.pee-app-window button.pee-sidebar-cat-btn,
window.pee-app-window button.pee-sidebar-cat-btn.flat,
window.pee-app-window .pee-sidebar-cat-btn {{
    background-color: transparent;
    background-image: none;
    border: none;
    border-radius: 7px;
    padding: 3px 8px;
    color: #8d94ab;
    font-size: 11px;
    font-weight: 700;
    box-shadow: none;
}}

window.pee-app-window button.pee-sidebar-cat-btn:hover,
window.pee-app-window button.pee-sidebar-cat-btn.flat:hover {{
    background-color: rgba(255, 255, 255, 0.04);
    color: #dce1ef;
}}

window.pee-app-window .navigation-sidebar row.pee-sidebar-sep-row,
window.pee-app-window .navigation-sidebar row.pee-sidebar-sep-row:hover {{
    background-color: transparent;
    min-height: 0;
    padding: 0;
    margin: 3px 6px;
}}

window.pee-app-window .pee-sidebar-sep {{
    background-color: rgba(255, 255, 255, 0.06);
    min-height: 1px;
    margin: 0;
}}

window.pee-app-window .pee-sidebar-footer {{
    border-top: 1px solid rgba(255, 255, 255, 0.05);
    padding: 5px 8px 6px 8px;
    background-color: transparent;
}}

window.pee-app-window button.pee-sidebar-footer-btn,
window.pee-app-window button.pee-sidebar-footer-btn.flat,
window.pee-app-window .pee-sidebar-footer-btn {{
    background-color: transparent;
    background-image: none;
    border: none;
    box-shadow: none;
    border-radius: 9px;
    padding: 6px 9px;
    color: #9da4b8;
    font-weight: 500;
    transition: background-color 130ms ease, color 130ms ease;
}}

window.pee-app-window button.pee-sidebar-footer-btn:hover,
window.pee-app-window button.pee-sidebar-footer-btn.flat:hover {{
    background-color: rgba(255, 255, 255, 0.05);
    color: #ffffff;
}}

window.pee-app-window button.pee-sidebar-footer-btn.pee-footer-active,
window.pee-app-window button.pee-sidebar-footer-btn.flat.pee-footer-active {{
    background-color: {acc_16};
    color: #ffffff;
    font-weight: 600;
}}

window.pee-app-window button.pee-sidebar-footer-btn.pee-footer-active image {{
    color: {accent};
}}

window.pee-app-window switch:checked {{
    background-color: {accent};
}}

/* ── Clean Tonal Cards, Boxed Lists & Calm Rows ───────────────────────────── */
window.pee-app-window row.activatable .subtitle {{
    font-size: 11px;
    color: #8c93a9;
}}

window.pee-app-window list.boxed-list {{
    background-color: #171821;
    background-image: none;
    border: 1px solid rgba(255, 255, 255, 0.055);
    border-radius: 12px;
    box-shadow: none;
}}

window.pee-app-window list.boxed-list > row {{
    background-color: transparent;
    min-height: 44px;
    padding-top: 1px;
    padding-bottom: 1px;
}}

window.pee-app-window list.boxed-list > row:not(:last-child) {{
    border-bottom: 1px solid rgba(255, 255, 255, 0.045);
}}

/* ── Subtle vs Highlighted Apply Action ───────────────────────────────────── */
window.pee-app-window button.suggested-action {{
    background-color: {accent};
    background-image: none;
    color: #111116;
    font-weight: 700;
    border-radius: 999px;
    padding: 4px 14px;
    border: none;
    box-shadow: 0 2px 10px {acc_22};
    transition: all 140ms ease;
}}

window.pee-app-window button.suggested-action:hover {{
    filter: brightness(1.08);
    box-shadow: 0 4px 14px {acc_32};
}}

window.pee-app-window button.pee-apply-idle {{
    background-color: rgba(255, 255, 255, 0.06);
    background-image: none;
    color: #9ba3b8;
    font-weight: 600;
    border-radius: 999px;
    padding: 4px 13px;
    border: 1px solid rgba(255, 255, 255, 0.07);
    box-shadow: none;
    transition: all 140ms ease;
}}

window.pee-app-window button.pee-apply-idle:hover {{
    background-color: rgba(255, 255, 255, 0.11);
    color: #eef1f8;
}}

/* ── Reusable Primitives: Icon Badges, Segmented Pills, Page Tabs, Pos Grid ─ */
.pee-icon-badge {{
    background-color: rgba(255, 255, 255, 0.055);
    color: #b5bdd3;
    border-radius: 8px;
    min-width: 28px;
    min-height: 28px;
}}

.pee-icon-badge-accent {{
    background-color: {acc_16};
    color: {accent};
    border-radius: 8px;
    min-width: 28px;
    min-height: 28px;
}}

.pee-seg-group {{
    background-color: #111218;
    border: 1px solid rgba(255, 255, 255, 0.06);
    border-radius: 9px;
    padding: 2px;
}}

.pee-seg-btn {{
    background-color: transparent;
    background-image: none;
    color: #9da4ba;
    border: none;
    border-radius: 7px;
    padding: 3px 10px;
    font-size: 11px;
    font-weight: 600;
    min-height: 24px;
    box-shadow: none;
    transition: background-color 130ms ease, color 130ms ease;
}}

.pee-seg-btn-compact {{
    background-color: transparent;
    background-image: none;
    color: #9da4ba;
    border: none;
    border-radius: 7px;
    padding: 2px 8px;
    font-size: 10.5px;
    font-weight: 600;
    min-height: 22px;
    box-shadow: none;
    transition: background-color 130ms ease, color 130ms ease;
}}

.pee-seg-btn:hover,
.pee-seg-btn-compact:hover {{
    color: #f0f3fa;
    background-color: rgba(255, 255, 255, 0.06);
}}

.pee-seg-btn:checked,
.pee-seg-btn-compact:checked {{
    background-color: {accent};
    color: #111116;
    font-weight: 700;
}}

.pee-tab-bar-wrap {{
    padding: 0px 14px 6px 14px;
}}

.pee-tab-bar {{
    background-color: #171821;
    border: 1px solid rgba(255, 255, 255, 0.06);
    border-radius: 999px;
    padding: 2px;
}}

.pee-tab-btn {{
    background-color: transparent;
    background-image: none;
    color: #99a0b6;
    border: none;
    border-radius: 999px;
    padding: 4px 12px;
    font-size: 11.5px;
    font-weight: 600;
    box-shadow: none;
    transition: background-color 140ms ease, color 140ms ease;
}}

.pee-tab-btn:hover {{
    color: #f0f3fa;
    background-color: rgba(255, 255, 255, 0.06);
}}

.pee-tab-btn:checked {{
    background-color: {accent};
    color: #111116;
    font-weight: 700;
}}

.pee-value-pill {{
    background-color: rgba(255, 255, 255, 0.06);
    color: #dde3f2;
    border-radius: 6px;
    padding: 2px 6px;
    min-width: 40px;
    font-family: "JetBrainsMono Nerd Font Propo", "JetBrainsMono Nerd Font", monospace;
    font-size: 10px;
    font-weight: 600;
}}

.pee-pos-canvas {{
    background-color: #13141c;
    border: 1px solid rgba(255, 255, 255, 0.06);
    border-radius: 12px;
    padding: 10px;
}}

.pee-pos-tile {{
    background-color: #1c1e28;
    background-image: none;
    color: #a3aac0;
    border: 1px solid rgba(255, 255, 255, 0.06);
    border-radius: 8px;
    padding: 6px 8px;
    font-size: 10.5px;
    font-weight: 600;
    box-shadow: none;
    transition: all 130ms ease;
}}

.pee-pos-tile:hover {{
    background-color: rgba(255, 255, 255, 0.09);
    color: #ffffff;
}}

.pee-pos-tile:checked {{
    background-color: {accent};
    border-color: transparent;
    color: #111116;
    font-weight: 700;
}}

.pee-empty-card {{
    background-color: #171821;
    border: 1px dashed rgba(255, 255, 255, 0.09);
    border-radius: 12px;
    padding: 22px 16px;
}}

.pee-spec-cell {{
    background-color: #171821;
    border: 1px solid rgba(255, 255, 255, 0.055);
    border-radius: 11px;
    padding: 9px 12px;
}}

.pee-quick-tile {{
    background-color: #171821;
    background-image: none;
    border: 1px solid rgba(255, 255, 255, 0.055);
    border-radius: 11px;
    padding: 9px 11px;
    color: #eceef4;
    transition: all 140ms cubic-bezier(0.22, 1, 0.36, 1);
}}

.pee-quick-tile:hover {{
    background-color: {acc_16};
    border-color: {acc_32};
}}

/* ── Matte Obsidian Cards, Hero Banners & Metric Meters ───────────────────── */
.pee-card {{
    background-color: #171821;
    background-image: none;
    border: 1px solid rgba(255, 255, 255, 0.055);
    border-radius: 12px;
    padding: 12px;
}}

.pee-hero-card {{
    background-color: #171821;
    background-image: linear-gradient(135deg, {acc_10} 0%, rgba(23, 24, 33, 0.0) 54%);
    border: 1px solid rgba(255, 255, 255, 0.065);
    border-radius: 14px;
    padding: 13px 15px;
}}

.pee-stat-card {{
    background-color: #171821;
    background-image: none;
    border: 1px solid rgba(255, 255, 255, 0.055);
    border-radius: 11px;
    padding: 10px 12px;
}}

.pee-wp-hero {{
    border-radius: 13px;
    border: 1px solid rgba(255, 255, 255, 0.07);
    background-color: #14151c;
}}

.pee-wp-hero-overlay {{
    background-image: linear-gradient(180deg, rgba(15, 16, 21, 0.0) 0%, rgba(15, 16, 21, 0.88) 100%);
    padding: 12px 14px;
}}

/* Circular avatar frame: always 1:1 square + round, image COVER-crops cleanly inside */
.pee-avatar-frame {{
    min-width: 62px;
    min-height: 62px;
    border-radius: 9999px;
    border: 2px solid rgba(255, 255, 255, 0.16);
    background-color: #20212b;
    box-shadow: 0 0 0 3px {acc_16};
}}

.pee-avatar {{
    border-radius: 9999px;
}}

.pee-wp-thumb {{
    border-radius: 10px;
    border: 1px solid rgba(255, 255, 255, 0.06);
    background-color: #121218;
}}

.pee-brand-pill {{
    background-color: {acc_16};
    color: {accent};
    border-radius: 9999px;
    padding: 2px 8px;
    font-size: 10px;
    font-weight: 700;
}}

.pee-badge {{
    background-color: {acc_16};
    color: {accent};
    border-radius: 9999px;
    padding: 2px 9px;
    font-size: 10.5px;
    font-weight: 700;
}}

.pee-badge-live {{
    background-color: rgba(166, 227, 161, 0.14);
    color: #a6e3a1;
}}

.pee-badge-warn {{
    background-color: rgba(249, 226, 175, 0.14);
    color: #f9e2af;
}}

.pee-badge-err {{
    background-color: rgba(243, 139, 168, 0.14);
    color: #f38ba8;
}}

.pee-badge-win {{
    background-color: rgba(203, 166, 247, 0.16);
    color: #cba6f7;
}}

.pee-status-saved {{
    background-color: transparent;
    color: #7c849b;
    border-radius: 999px;
    padding: 3px 8px;
    font-size: 11px;
    font-weight: 600;
}}

.pee-status-dirty {{
    background-color: rgba(249, 226, 175, 0.14);
    color: #f9e2af;
    border-radius: 999px;
    padding: 3px 10px;
    font-size: 11px;
    font-weight: 700;
}}

.pee-kbd {{
    background-color: rgba(255, 255, 255, 0.07);
    border: 1px solid rgba(255, 255, 255, 0.12);
    border-radius: 6px;
    padding: 1px 6px;
    font-family: "JetBrainsMono Nerd Font Propo", "JetBrainsMono Nerd Font", monospace;
    font-size: 10px;
    font-weight: 600;
    color: #d8deee;
}}

.pee-meter trough {{
    min-height: 6px;
    border-radius: 9999px;
    background-color: rgba(255, 255, 255, 0.07);
}}

.pee-meter progress {{
    min-height: 6px;
    border-radius: 9999px;
    background-color: {accent};
}}

.pee-pill-toggle {{
    border-radius: 999px;
    padding: 4px 12px;
    background-color: #1c1d27;
    border: 1px solid rgba(255, 255, 255, 0.07);
    color: #bcc3d8;
    font-weight: 600;
    transition: all 130ms ease;
}}

.pee-pill-toggle:checked {{
    background-color: {accent};
    color: #111116;
    border-color: transparent;
}}

/* ── Waybar Showcase Preview (Caelestia Material 3 Pill Style) ────────────── */
.waybar-showcase-stage {{
    background: linear-gradient(135deg, #161926 0%, #1d1e2e 52%, #24192d 100%);
    border: 1px solid rgba(255, 255, 255, 0.08);
    border-radius: 14px;
    padding: 10px 10px 12px 10px;
    min-height: 92px;
}}

.waybar-showcase-bar {{
    border: 1px solid rgba(255, 255, 255, 0.07);
    padding: 3px 6px;
    min-height: 28px;
    box-shadow: 0 4px 16px rgba(0, 0, 0, 0.32);
}}

.waybar-showcase-float {{
    border-radius: 999px;
    margin: 2px 3px 0px 3px;
}}

.waybar-showcase-fill {{
    border-radius: 0px;
    margin: 0px;
}}

.waybar-pill {{
    background-color: rgba(255, 255, 255, 0.07);
    color: #eef1f8;
    border: none;
    border-radius: 999px;
    padding: 2px 8px;
    font-family: "Inter", "JetBrainsMono Nerd Font Propo", "JetBrainsMono Nerd Font", sans-serif;
    font-size: 10.5px;
    font-weight: 600;
}}

.waybar-pill-accent {{
    background-color: {accent};
    color: #111116;
    font-weight: 800;
}}

/* ── Drag-and-drop Module Boxes ───────────────────────────────────────────── */
.dnd-box {{
    background-color: #15151b;
    border: 1px dashed rgba(255, 255, 255, 0.12);
    border-radius: 12px;
    padding: 8px;
    min-height: 76px;
    transition: all 140ms ease;
}}

.dnd-box-hover {{
    background-color: {acc_10};
    border-color: {accent};
}}

.dnd-chip {{
    background-color: #21212a;
    border: 1px solid rgba(255, 255, 255, 0.08);
    border-radius: 9px;
    padding: 3px 7px;
    margin: 2px 0;
    font-family: "Inter", "JetBrainsMono Nerd Font Propo", "JetBrainsMono Nerd Font", sans-serif;
    font-size: 11.5px;
    transition: all 130ms ease;
}}

.dnd-chip:hover {{
    background-color: {acc_16};
    border-color: {acc_32};
}}

.dnd-chip-btn {{
    min-width: 22px;
    min-height: 22px;
    padding: 2px;
    border-radius: 6px;
}}

/* ── Color Swatches ───────────────────────────────────────────────────────── */
.color-swatch {{
    border-radius: 9999px;
    min-width: 22px;
    min-height: 22px;
    padding: 0px;
    border: 2px solid rgba(255, 255, 255, 0.22);
    transition: transform 120ms ease, border-color 120ms ease;
}}

.color-swatch:hover {{
    transform: scale(1.14);
}}

.color-swatch-active {{
    border: 2.5px solid #ffffff;
    transform: scale(1.14);
}}

/* ── Compact Obsidian Spotlight Launcher Overlay (Super + D) ──────────────── */
.launcher-backdrop {{
    background-color: rgba(6, 7, 11, 0.34);
}}

.launcher-card {{
    background-color: rgba(17, 17, 23, 0.92);
    background-image: none;
    border: 1px solid rgba(255, 255, 255, 0.11);
    border-radius: 16px;
    box-shadow: 0 22px 54px rgba(0, 0, 0, 0.60);
    color: #eef1f8;
}}

.launcher-search {{
    font-size: 12.5px;
    padding: 6px 10px;
    border-radius: 9px;
    background-color: rgba(255, 255, 255, 0.06);
    border: 1px solid rgba(255, 255, 255, 0.10);
    color: #ffffff;
}}

.launcher-search:focus-within {{
    border-color: {acc_52};
    background-color: rgba(255, 255, 255, 0.09);
    box-shadow: 0 0 0 2px {acc_22};
}}

.launcher-tabs {{
    background-color: rgba(255, 255, 255, 0.045);
    border: 1px solid rgba(255, 255, 255, 0.07);
    border-radius: 10px;
    padding: 3px;
}}

.launcher-tab {{
    background-color: transparent;
    color: #a6aec4;
    border: none;
    border-radius: 8px;
    padding: 4px 10px;
    font-size: 11.5px;
    font-weight: 600;
    transition: all 130ms ease;
}}

.launcher-tab:hover {{
    background-color: rgba(255, 255, 255, 0.08);
    color: #ffffff;
}}

.launcher-tab:checked {{
    background-color: {accent};
    background-image: none;
    color: #111116;
    font-weight: 700;
}}

.launcher-list {{
    background-color: transparent;
}}

.launcher-list > row {{
    border-radius: 10px;
    margin: 1px 0;
    padding: 1px 4px;
    border: 1px solid transparent;
    transition: all 110ms ease;
}}

.launcher-list > row:hover {{
    background-color: rgba(255, 255, 255, 0.06);
}}

.launcher-list > row:selected {{
    background-color: {acc_16};
    border-color: {acc_32};
}}

.launcher-calc-row {{
    background-color: rgba(166, 227, 161, 0.14);
    border-left: 2.5px solid #a6e3a1;
}}

.launcher-filter-pill {{
    border-radius: 8px;
    padding: 2px 10px;
    font-size: 11px;
    font-weight: 600;
}}

/* Row icon container: keeps app icons visually centered & compact */
.launcher-row-icon {{
    border-radius: 8px;
    background-color: rgba(255, 255, 255, 0.06);
    padding: 4px;
}}

/* ── Obsidian Floating Dock (Serpantinum Style) ───────────────────────────── */
.dock-bar {{
    background-image: none;
    border: 1px solid rgba(255, 255, 255, 0.11);
    padding: 6px 10px;
    box-shadow: 0 14px 36px rgba(0, 0, 0, 0.52);
    transition: all 170ms ease;
}}

.dock-float {{
    border-radius: 18px;
    margin: 8px 12px;
}}

.dock-edge {{
    border-radius: 14px 14px 0px 0px;
    margin: 0px;
}}

.dock-item {{
    border-radius: 12px;
    padding: 5px 6px;
    background-color: transparent;
    border: 1px solid transparent;
    transition: transform 150ms cubic-bezier(0.22, 1, 0.36, 1), background-color 140ms ease, border-color 140ms ease;
}}

.dock-item-hoverable:hover {{
    background-color: rgba(255, 255, 255, 0.11);
    border-color: rgba(255, 255, 255, 0.16);
    transform: translateY(-6px) scale(1.14);
}}

.dock-item-neighbor {{
    background-color: rgba(255, 255, 255, 0.05);
    transform: translateY(-2px) scale(1.05);
}}

.dock-item-clicked {{
    transform: translateY(-9px) scale(0.92);
}}

.dock-dot {{
    min-width: 14px;
    min-height: 3px;
    border-radius: 9999px;
    background-color: {accent};
    box-shadow: 0 0 8px {acc_52};
}}

.dock-dot-idle {{
    min-width: 14px;
    min-height: 3px;
    border-radius: 9999px;
    background-color: transparent;
}}

/* ── Fullscreen Obsidian Power Overlay (Super + X) ────────────────────────── */
.power-backdrop {{
    background-color: rgba(6, 7, 11, 0.48);
}}

.power-dock {{
    background-color: rgba(17, 17, 23, 0.90);
    background-image: none;
    border: 1px solid rgba(255, 255, 255, 0.12);
    border-radius: 18px;
    padding: 14px 18px;
    box-shadow: 0 24px 64px rgba(0, 0, 0, 0.62);
}}

.power-tile {{
    min-width: 78px;
    min-height: 78px;
    border-radius: 13px;
    background-color: #1c1c24;
    background-image: none;
    border: 1px solid rgba(255, 255, 255, 0.09);
    color: #eef1f8;
    padding: 8px 6px;
    transition: all 140ms cubic-bezier(0.22, 1, 0.36, 1);
}}

.power-tile:hover {{
    transform: translateY(-4px) scale(1.04);
    background-color: {acc_16};
    border-color: {acc_52};
}}

.power-tile-shutdown:hover {{
    background-color: rgba(243, 139, 168, 0.22);
    border-color: rgba(243, 139, 168, 0.62);
    color: #ffd5e0;
}}

.power-tile-reboot:hover {{
    background-color: rgba(148, 226, 213, 0.20);
    border-color: rgba(148, 226, 213, 0.58);
    color: #c2f5ec;
}}

.power-tile-logout:hover {{
    background-color: rgba(249, 226, 175, 0.20);
    border-color: rgba(249, 226, 175, 0.58);
    color: #fff0c7;
}}

.power-tile-suspend:hover {{
    background-color: rgba(203, 166, 247, 0.20);
    border-color: rgba(203, 166, 247, 0.58);
    color: #e4d0fc;
}}

/* ── Compact Waybar Module Popup Panels (Wi-Fi / BT / Sound / Battery / Sysmon / Notif) */
.bar-popup-backdrop {{
    background-color: transparent;
}}

.bar-popup-card {{
    background-color: rgba(15, 16, 21, 0.94);
    background-image: none;
    border: 1px solid rgba(255, 255, 255, 0.10);
    border-radius: 16px;
    padding: 12px 14px;
    box-shadow: 0 18px 48px rgba(0, 0, 0, 0.56);
    color: #eceef4;
    font-size: 12px;
}}

.bar-popup-title {{
    font-size: 13.5px;
    font-weight: 700;
    color: #f4f6fc;
}}

.bar-popup-sub {{
    font-size: 10.5px;
    color: #8f96ad;
}}

.bar-popup-section {{
    background-color: #171821;
    border: 1px solid rgba(255, 255, 255, 0.06);
    border-radius: 12px;
    padding: 9px 11px;
}}

.bar-popup-list {{
    background-color: transparent;
}}

.bar-popup-list > row {{
    background-color: transparent;
    border-radius: 9px;
    padding: 5px 8px;
    margin: 1px 0;
    transition: background-color 120ms ease;
}}

.bar-popup-list > row:hover {{
    background-color: rgba(255, 255, 255, 0.06);
}}

.bar-popup-item-active {{
    background-color: {acc_16};
    border: 1px solid {acc_32};
}}

.bar-popup-icon-btn {{
    background-color: rgba(255, 255, 255, 0.06);
    background-image: none;
    border: 1px solid rgba(255, 255, 255, 0.07);
    border-radius: 8px;
    min-width: 28px;
    min-height: 28px;
    padding: 0 6px;
    color: #d6dceb;
    box-shadow: none;
    transition: all 130ms ease;
}}

.bar-popup-icon-btn:hover {{
    background-color: {acc_22};
    border-color: {acc_52};
    color: #ffffff;
}}

.bar-popup-action-tile {{
    background-color: #1b1c26;
    background-image: none;
    border: 1px solid rgba(255, 255, 255, 0.07);
    border-radius: 11px;
    padding: 8px 6px;
    color: #e6eaf5;
    font-size: 11px;
    font-weight: 600;
    box-shadow: none;
    transition: all 130ms ease;
}}

.bar-popup-action-tile:hover {{
    background-color: {acc_16};
    border-color: {acc_52};
    color: #ffffff;
}}

.bar-popup-action-danger:hover {{
    background-color: rgba(243, 139, 168, 0.22);
    border-color: rgba(243, 139, 168, 0.58);
    color: #ffd5e0;
}}

.bar-popup-entry {{
    background-color: #111218;
    border: 1px solid rgba(255, 255, 255, 0.10);
    border-radius: 8px;
    padding: 4px 9px;
    color: #ffffff;
}}

.bar-popup-entry:focus-within {{
    border-color: {acc_52};
}}

.bar-popup-pill {{
    background-color: {acc_16};
    color: {accent};
    border-radius: 999px;
    padding: 2px 8px;
    font-size: 10px;
    font-weight: 700;
}}

.bar-popup-scale trough {{
    min-height: 5px;
    border-radius: 999px;
    background-color: rgba(255, 255, 255, 0.10);
}}

.bar-popup-scale highlight {{
    min-height: 5px;
    border-radius: 999px;
    background-color: {accent};
}}

.bar-popup-scale slider {{
    min-width: 14px;
    min-height: 14px;
    border-radius: 999px;
    background-color: #f4f6fc;
    border: 2px solid {accent};
}}
"""


MINIMAL_CSS = build_css("#89b4fa")


def load_css(provider: object, css: str) -> None:
    """Load CSS text cleanly on GTK 4.12+ (load_from_string) with older GTK4 fallback."""
    if hasattr(provider, "load_from_string"):
        provider.load_from_string(css)  # type: ignore[attr-defined]
    else:
        provider.load_from_data(css.encode("utf-8"))  # type: ignore[attr-defined]


def apply_css(display: object, accent_hex: str | None = None) -> None:
    """Apply or live-update the shared Liquid Glass accent-reactive CSS provider for a GTK display."""
    import gi  # type: ignore

    gi.require_version("Gtk", "4.0")
    from gi.repository import Gtk  # type: ignore

    try:
        gi.require_version("Adw", "1")
        from gi.repository import Adw  # type: ignore

        Adw.StyleManager.get_default().set_color_scheme(Adw.ColorScheme.FORCE_DARK)
    except Exception:
        try:
            gtk_settings = Gtk.Settings.get_for_display(display)  # type: ignore[arg-type]
            if gtk_settings is not None:
                gtk_settings.set_property("gtk-application-prefer-dark-theme", True)
        except Exception:
            pass

    if accent_hex is None:
        accent_hex = resolve_theme_accent()

    key = id(display)
    provider = _DISPLAY_PROVIDERS.get(key)
    if provider is None:
        provider = Gtk.CssProvider()
        Gtk.StyleContext.add_provider_for_display(display, provider, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
        _DISPLAY_PROVIDERS[key] = provider

    load_css(provider, build_css(accent_hex))


_ICON_FALLBACKS: dict[str, tuple[str, ...]] = {
    "kitty": ("kitty", "utilities-terminal", "utilities-terminal-symbolic"),
    "utilities-terminal": ("utilities-terminal", "kitty", "utilities-terminal-symbolic"),
    "org.gnome.Nautilus": ("org.gnome.Nautilus", "system-file-manager", "folder", "system-file-manager-symbolic", "folder-symbolic"),
    "system-file-manager": ("system-file-manager", "org.gnome.Nautilus", "folder", "system-file-manager-symbolic", "folder-symbolic"),
    "web-browser": ("web-browser", "firefox", "chromium", "internet-web-browser", "web-browser-symbolic", "globe-symbolic"),
    "preferences-desktop-wallpaper": (
        "preferences-desktop-wallpaper",
        "preferences-desktop-wallpaper-symbolic",
        "image-x-generic",
        "image-x-generic-symbolic",
        "emblem-photos-symbolic",
    ),
    "edit-paste": ("edit-paste", "edit-paste-symbolic", "accessories-clipboard"),
    "preferences-system": ("preferences-system", "preferences-system-symbolic", "emblem-system-symbolic", "applications-system-symbolic"),
}


def resolve_icon_name(display: object | None, icon_name: str, fallback: str = "application-x-executable-symbolic") -> str:
    """Resolve an icon name against the active GTK4 IconTheme so broken missing-image triangles never appear."""
    name = (icon_name or "").strip()
    candidates: list[str] = []
    if name:
        candidates.append(name)
        for cand in _ICON_FALLBACKS.get(name, ()):
            if cand not in candidates:
                candidates.append(cand)
        if not name.endswith("-symbolic"):
            sym = f"{name}-symbolic"
            if sym not in candidates:
                candidates.append(sym)
    if fallback not in candidates:
        candidates.append(fallback)

    if display is None:
        return candidates[0]

    try:
        import gi  # type: ignore

        gi.require_version("Gtk", "4.0")
        from gi.repository import Gtk  # type: ignore

        theme = Gtk.IconTheme.get_for_display(display)
        for cand in candidates:
            if theme.has_icon(cand):
                return cand
    except Exception:
        pass

    return candidates[0]

