"""Flagship Liquid Glass accent-reactive CSS styling shared across all pee-dotfiles GTK4 apps."""

from __future__ import annotations

from typing import Any

_DISPLAY_PROVIDERS: dict[int, Any] = {}


def _hex_to_rgb(hex_color: str) -> tuple[int, int, int]:
    h = str(hex_color or "#89b4fa").strip().lstrip("#")
    if len(h) != 6:
        h = "89b4fa"
    try:
        return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
    except ValueError:
        return 137, 180, 250


def build_css(accent_hex: str = "#89b4fa") -> str:
    """Build cohesive Liquid Glass frosted-obsidian CSS dynamically tinted with the user's accent."""
    r, g, b = _hex_to_rgb(accent_hex)
    accent = f"#{r:02x}{g:02x}{b:02x}"
    acc_10 = f"rgba({r}, {g}, {b}, 0.10)"
    acc_16 = f"rgba({r}, {g}, {b}, 0.16)"
    acc_22 = f"rgba({r}, {g}, {b}, 0.22)"
    acc_32 = f"rgba({r}, {g}, {b}, 0.32)"
    acc_52 = f"rgba({r}, {g}, {b}, 0.52)"
    acc_72 = f"rgba({r}, {g}, {b}, 0.72)"

    return f"""
/* ── Translucent Liquid Glass App Windows (Settings, Exe Runner, Updater) ─── */
window.pee-app-window,
window.pee-app-window.background {{
    background-color: rgba(13, 16, 25, 0.80);
    background-image:
        radial-gradient(ellipse at 55% 0%, {acc_16} 0%, transparent 56%),
        linear-gradient(155deg, rgba(255, 255, 255, 0.05) 0%, transparent 45%);
    color: #f0f4fc;
}}

/* ── Transparent Layer-Shell Overlay Windows (NEVER opaque!) ──────────────── */
window.dock-window,
window.dock-window.background,
window.wp-selector-window,
window.wp-selector-window.background,
window.launcher-overlay-window,
window.launcher-overlay-window.background,
window.power-overlay-window,
window.power-overlay-window.background {{
    background-color: transparent;
    background-image: none;
    box-shadow: none;
    border: none;
}}

/* ── Liquid Glass Sidebar & Headerbar ─────────────────────────────────────── */
window.pee-app-window headerbar {{
    background-color: rgba(14, 17, 27, 0.44);
    border-bottom: 1px solid rgba(255, 255, 255, 0.10);
    box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.14);
}}

/* Preferences pages: give the grouped lists breathing room so nothing clips */
window.pee-app-window preferencespage scrolledwindow > viewport,
window.pee-app-window adwpreferencespage {{
    background: transparent;
}}

window.pee-app-window preferencesgroup {{
    margin-bottom: 4px;
}}

window.pee-app-window .navigation-sidebar {{
    background-color: rgba(10, 12, 20, 0.54);
    border-right: 1px solid rgba(255, 255, 255, 0.10);
    padding: 10px 7px;
}}

window.pee-app-window .navigation-sidebar row {{
    border-radius: 12px;
    margin: 2px 4px;
    padding: 2px 5px;
    color: #b4bdd8;
    border: 1px solid transparent;
    border-left: 3px solid transparent;
    transition: all 150ms ease;
}}

window.pee-app-window .navigation-sidebar row:hover {{
    background-color: rgba(255, 255, 255, 0.08);
    border-color: rgba(255, 255, 255, 0.10);
    color: #ffffff;
    padding-left: 8px;
}}

window.pee-app-window .navigation-sidebar row.pee-sidebar-header,
window.pee-app-window .navigation-sidebar row.pee-sidebar-header:hover {{
    background-color: transparent;
    border-color: transparent;
    padding-left: 5px;
    margin-top: 10px;
    margin-bottom: 2px;
    color: rgba(180, 192, 224, 0.56);
    font-size: 10px;
    font-weight: 700;
    letter-spacing: 1.2px;
}}

window.pee-app-window switch:checked {{
    background-color: {accent};
    box-shadow: 0 0 12px {acc_32};
}}

/* ── Adwaita Row Anti-Overlap: subtitles ellipsize, controls stay compact ── */
window.pee-app-window row.activatable .subtitle {{
    font-size: 11px;
}}

.pee-quick-tile {{
    background-color: rgba(255, 255, 255, 0.055);
    background-image: linear-gradient(155deg, rgba(255, 255, 255, 0.12) 0%, rgba(255, 255, 255, 0.02) 58%);
    border: 1px solid rgba(255, 255, 255, 0.14);
    border-radius: 16px;
    padding: 12px 14px;
    color: #f0f4fc;
    box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.24), 0 8px 20px rgba(0, 0, 0, 0.22);
    transition: all 160ms cubic-bezier(0.22, 1, 0.36, 1);
}}

.pee-quick-tile:hover {{
    background-color: {acc_22};
    border-color: {acc_52};
    transform: translateY(-3px);
    box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.38), 0 12px 28px rgba(0, 0, 0, 0.32);
}}

window.pee-app-window .navigation-sidebar row:selected {{
    background-color: {acc_22};
    background-image: linear-gradient(155deg, rgba(255, 255, 255, 0.16) 0%, rgba(255, 255, 255, 0.02) 65%);
    color: #ffffff;
    border-color: {acc_32};
    border-left: 3px solid {accent};
    box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.26);
    font-weight: 600;
}}

window.pee-app-window list.boxed-list {{
    background-color: rgba(255, 255, 255, 0.048);
    background-image: linear-gradient(160deg, rgba(255, 255, 255, 0.08) 0%, rgba(255, 255, 255, 0.015) 55%);
    border: 1px solid rgba(255, 255, 255, 0.13);
    border-radius: 16px;
    box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.20), 0 8px 24px rgba(0, 0, 0, 0.20);
}}

window.pee-app-window list.boxed-list > row {{
    background-color: transparent;
}}

window.pee-app-window list.boxed-list > row:not(:last-child) {{
    border-bottom: 1px solid rgba(255, 255, 255, 0.07);
}}

window.pee-app-window button.suggested-action {{
    background-color: {accent};
    background-image: linear-gradient(155deg, rgba(255, 255, 255, 0.34) 0%, rgba(255, 255, 255, 0.0) 58%);
    color: #0d0f16;
    font-weight: 700;
    border-radius: 9999px;
    padding: 6px 18px;
    border: 1px solid rgba(255, 255, 255, 0.36);
    box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.50), 0 6px 18px {acc_32};
    transition: all 150ms ease;
}}

window.pee-app-window button.suggested-action:hover {{
    filter: brightness(1.08);
    box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.58), 0 8px 24px {acc_52};
}}

/* ── Refractive Liquid Glass Cards, Hero Panels & Metric Meters ───────────── */
.pee-card {{
    background-color: rgba(255, 255, 255, 0.052);
    background-image: linear-gradient(155deg, rgba(255, 255, 255, 0.11) 0%, rgba(255, 255, 255, 0.02) 52%, rgba(255, 255, 255, 0.05) 100%);
    border: 1px solid rgba(255, 255, 255, 0.15);
    border-radius: 18px;
    padding: 16px;
    box-shadow: inset 0 1.5px 0 rgba(255, 255, 255, 0.24), inset 0 -1px 0 rgba(255, 255, 255, 0.05), 0 12px 32px rgba(0, 0, 0, 0.26);
}}

.pee-hero-card {{
    background: linear-gradient(140deg, {acc_22} 0%, rgba(255, 255, 255, 0.08) 46%, rgba(16, 20, 32, 0.55) 100%);
    border: 1px solid rgba(255, 255, 255, 0.22);
    border-radius: 22px;
    padding: 20px 22px;
    box-shadow: inset 0 1.5px 0 rgba(255, 255, 255, 0.34), inset 0 -1px 0 rgba(255, 255, 255, 0.08), 0 16px 40px rgba(0, 0, 0, 0.32);
}}

.pee-stat-card {{
    background-color: rgba(255, 255, 255, 0.055);
    background-image: linear-gradient(155deg, rgba(255, 255, 255, 0.12) 0%, rgba(255, 255, 255, 0.02) 55%);
    border: 1px solid rgba(255, 255, 255, 0.15);
    border-radius: 16px;
    padding: 14px 16px;
    box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.24), 0 8px 22px rgba(0, 0, 0, 0.22);
}}

/* Circular avatar frame: always square+round, image COVER-crops inside */
.pee-avatar-frame {{
    min-width: 84px;
    min-height: 84px;
    border-radius: 9999px;
    border: 2.5px solid rgba(255, 255, 255, 0.38);
    background-color: rgba(255, 255, 255, 0.06);
    box-shadow: 0 0 0 4px {acc_22}, 0 10px 26px rgba(0, 0, 0, 0.42);
}}

.pee-avatar {{
    border-radius: 9999px;
}}

.pee-wp-thumb {{
    border-radius: 14px;
    border: 1px solid rgba(255, 255, 255, 0.20);
    background-color: rgba(12, 14, 22, 0.72);
}}

.pee-brand-pill {{
    background-color: {acc_22};
    color: {accent};
    border: 1px solid {acc_32};
    border-radius: 9999px;
    padding: 2px 9px;
    font-size: 10.5px;
    font-weight: 700;
    box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.22);
}}

.pee-badge {{
    background-color: {acc_22};
    color: {accent};
    border: 1px solid {acc_32};
    border-radius: 9999px;
    padding: 2px 10px;
    font-size: 11px;
    font-weight: 700;
}}

.pee-badge-live {{
    background-color: rgba(166, 227, 161, 0.20);
    border-color: rgba(166, 227, 161, 0.38);
    color: #a6e3a1;
}}

.pee-badge-warn {{
    background-color: rgba(249, 226, 175, 0.20);
    border-color: rgba(249, 226, 175, 0.38);
    color: #f9e2af;
}}

.pee-badge-err {{
    background-color: rgba(243, 139, 168, 0.20);
    border-color: rgba(243, 139, 168, 0.42);
    color: #f38ba8;
}}

.pee-badge-win {{
    background-color: rgba(203, 166, 247, 0.22);
    border-color: rgba(203, 166, 247, 0.40);
    color: #cba6f7;
}}

.pee-status-saved {{
    background-color: rgba(166, 227, 161, 0.16);
    border: 1px solid rgba(166, 227, 161, 0.32);
    color: #a6e3a1;
    border-radius: 9999px;
    padding: 3px 11px;
    font-size: 11px;
    font-weight: 600;
}}

.pee-status-dirty {{
    background-color: rgba(249, 226, 175, 0.20);
    border: 1px solid rgba(249, 226, 175, 0.42);
    color: #f9e2af;
    border-radius: 9999px;
    padding: 3px 11px;
    font-size: 11px;
    font-weight: 700;
}}

.pee-kbd {{
    background-color: rgba(255, 255, 255, 0.11);
    border: 1px solid rgba(255, 255, 255, 0.22);
    border-radius: 7px;
    padding: 1px 7px;
    font-family: "JetBrainsMono Nerd Font", monospace;
    font-size: 10.5px;
    font-weight: 600;
    color: #e6ecfa;
    box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.22);
}}

.pee-meter trough {{
    min-height: 7px;
    border-radius: 9999px;
    background-color: rgba(255, 255, 255, 0.10);
}}

.pee-meter progress {{
    min-height: 7px;
    border-radius: 9999px;
    background-color: {accent};
    box-shadow: 0 0 10px {acc_52};
}}

.pee-pill-toggle {{
    border-radius: 9999px;
    padding: 5px 13px;
    background-color: rgba(255, 255, 255, 0.06);
    border: 1px solid rgba(255, 255, 255, 0.14);
    color: #cdd6f4;
    font-weight: 600;
    transition: all 140ms ease;
}}

.pee-pill-toggle:checked {{
    background-color: {accent};
    color: #0e1017;
    border-color: rgba(255, 255, 255, 0.35);
    box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.42);
}}

/* ── Waybar Showcase Preview ──────────────────────────────────────────────── */
.waybar-showcase-stage {{
    background: linear-gradient(135deg, #131c36 0%, #24335e 48%, #2e1d47 100%);
    border: 1px solid rgba(255, 255, 255, 0.18);
    border-radius: 18px;
    padding: 14px;
    min-height: 96px;
    box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.20);
}}

.waybar-showcase-bar {{
    border: 1px solid rgba(255, 255, 255, 0.24);
    background-image: linear-gradient(160deg, rgba(255, 255, 255, 0.16) 0%, rgba(255, 255, 255, 0.03) 55%);
    padding: 5px 8px;
    min-height: 36px;
    box-shadow: inset 0 1.5px 0 rgba(255, 255, 255, 0.30), 0 10px 26px rgba(0, 0, 0, 0.36);
}}

.waybar-showcase-float {{
    border-radius: 16px;
    margin: 2px 8px;
}}

.waybar-showcase-fill {{
    border-radius: 0px;
    margin: 0px;
}}

.waybar-pill {{
    background-color: rgba(255, 255, 255, 0.10);
    color: #f4f7fe;
    border: 1px solid rgba(255, 255, 255, 0.14);
    border-radius: 10px;
    padding: 3px 9px;
    font-size: 11.5px;
    font-weight: 600;
}}

.waybar-pill-accent {{
    background-color: {accent};
    color: #0e1017;
    border-color: rgba(255, 255, 255, 0.34);
}}

/* ── Drag-and-drop Module Boxes ───────────────────────────────────────────── */
.dnd-box {{
    background-color: rgba(255, 255, 255, 0.032);
    border: 1.5px dashed rgba(255, 255, 255, 0.18);
    border-radius: 16px;
    padding: 10px;
    min-height: 80px;
    transition: all 140ms ease;
}}

.dnd-box-hover {{
    background-color: {acc_16};
    border-color: {accent};
}}

.dnd-chip {{
    background-color: rgba(255, 255, 255, 0.08);
    background-image: linear-gradient(155deg, rgba(255, 255, 255, 0.12) 0%, rgba(255, 255, 255, 0.02) 60%);
    border: 1px solid rgba(255, 255, 255, 0.15);
    border-radius: 12px;
    padding: 5px 10px;
    margin: 3px;
    box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.20);
    transition: all 140ms ease;
}}

.dnd-chip:hover {{
    background-color: {acc_22};
    border-color: {acc_52};
}}

/* ── Color Swatches ───────────────────────────────────────────────────────── */
.color-swatch {{
    border-radius: 9999px;
    min-width: 24px;
    min-height: 24px;
    padding: 0px;
    border: 2px solid rgba(255, 255, 255, 0.26);
    transition: transform 120ms ease, border-color 120ms ease;
}}

.color-swatch:hover {{
    transform: scale(1.14);
}}

.color-swatch-active {{
    border: 2.5px solid #ffffff;
    transform: scale(1.14);
}}

/* ── Liquid Glass Spotlight Launcher Overlay (Super + D) ──────────────────── */
.launcher-backdrop {{
    background-color: rgba(6, 8, 14, 0.30);
}}

.launcher-card {{
    background-color: rgba(16, 20, 32, 0.68);
    background-image: linear-gradient(155deg, rgba(255, 255, 255, 0.16) 0%, rgba(255, 255, 255, 0.03) 48%, rgba(255, 255, 255, 0.07) 100%);
    border: 1px solid rgba(255, 255, 255, 0.24);
    border-radius: 24px;
    box-shadow: inset 0 1.5px 0 rgba(255, 255, 255, 0.36), inset 0 -1px 0 rgba(255, 255, 255, 0.08), 0 30px 76px rgba(0, 0, 0, 0.56);
    color: #f4f7fe;
}}

.launcher-search {{
    font-size: 15px;
    padding: 10px 16px;
    border-radius: 14px;
    background-color: rgba(255, 255, 255, 0.09);
    border: 1px solid rgba(255, 255, 255, 0.18);
    color: #ffffff;
    box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.24);
}}

.launcher-search:focus-within {{
    border-color: {acc_72};
    background-color: rgba(255, 255, 255, 0.13);
    box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.34), 0 0 0 3px {acc_22};
}}

.launcher-tabs {{
    background-color: rgba(255, 255, 255, 0.06);
    border: 1px solid rgba(255, 255, 255, 0.12);
    border-radius: 9999px;
    padding: 3px;
}}

.launcher-tab {{
    background-color: transparent;
    color: #bcc6e2;
    border: none;
    border-radius: 9999px;
    padding: 5px 12px;
    font-size: 12px;
    font-weight: 600;
    transition: all 140ms ease;
}}

.launcher-tab:hover {{
    background-color: rgba(255, 255, 255, 0.10);
    color: #ffffff;
}}

.launcher-tab:checked {{
    background-color: {accent};
    background-image: linear-gradient(155deg, rgba(255, 255, 255, 0.34) 0%, transparent 60%);
    color: #0e1017;
    box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.45);
    font-weight: 700;
}}

.launcher-list {{
    background-color: transparent;
}}

.launcher-list > row {{
    border-radius: 12px;
    margin: 1px 2px;
    padding: 2px 5px;
    border: 1px solid transparent;
    border-left: 3px solid transparent;
    transition: all 120ms ease;
}}

.launcher-list > row:hover {{
    background-color: rgba(255, 255, 255, 0.09);
    border-color: rgba(255, 255, 255, 0.10);
}}

.launcher-list > row:selected {{
    background-color: {acc_22};
    border-color: {acc_32};
    border-left: 3px solid {accent};
    box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.22);
}}

.launcher-calc-row {{
    background-color: rgba(166, 227, 161, 0.16);
    border-left: 3px solid #a6e3a1;
}}

.launcher-filter-pill {{
    border-radius: 9999px;
    padding: 3px 12px;
    font-size: 11.5px;
    font-weight: 600;
}}

/* Row icon container: keeps app icons visually aligned even with 1px borders */
.launcher-row-icon {{
    border-radius: 10px;
    background-color: rgba(255, 255, 255, 0.07);
    padding: 4px;
}}

/* ── Liquid Glass Floating Dock ───────────────────────────────────────────── */
.dock-bar {{
    background-image: linear-gradient(160deg, rgba(255, 255, 255, 0.20) 0%, rgba(255, 255, 255, 0.04) 50%, rgba(255, 255, 255, 0.10) 100%);
    border: 1px solid rgba(255, 255, 255, 0.26);
    padding: 7px 13px;
    box-shadow: inset 0 1.5px 0 rgba(255, 255, 255, 0.40), inset 0 -1px 0 rgba(255, 255, 255, 0.08), 0 18px 46px rgba(0, 0, 0, 0.46);
    transition: all 180ms ease;
}}

.dock-float {{
    border-radius: 26px;
    margin: 10px 14px;
}}

.dock-edge {{
    border-radius: 18px 18px 0px 0px;
    margin: 0px;
}}

.dock-item {{
    border-radius: 16px;
    padding: 6px 7px;
    background-color: transparent;
    border: 1px solid transparent;
    transition: transform 150ms cubic-bezier(0.22, 1, 0.36, 1), background-color 150ms ease, border-color 150ms ease;
}}

.dock-item-hoverable:hover {{
    background-color: rgba(255, 255, 255, 0.16);
    border-color: rgba(255, 255, 255, 0.26);
    box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.36);
    transform: translateY(-8px) scale(1.18);
}}

.dock-item-neighbor {{
    background-color: rgba(255, 255, 255, 0.07);
    transform: translateY(-3px) scale(1.07);
}}

.dock-item-clicked {{
    transform: translateY(-11px) scale(0.92);
}}

.dock-dot {{
    min-width: 16px;
    min-height: 3.5px;
    border-radius: 9999px;
    background-color: {accent};
    box-shadow: 0 0 10px {acc_72};
}}

.dock-dot-idle {{
    min-width: 16px;
    min-height: 3.5px;
    border-radius: 9999px;
    background-color: transparent;
}}

/* ── Fullscreen Liquid Glass Power Overlay (Super + X) ────────────────────── */
.power-backdrop {{
    background-color: rgba(6, 8, 14, 0.42);
}}

.power-dock {{
    background-color: rgba(16, 20, 32, 0.46);
    background-image: linear-gradient(155deg, rgba(255, 255, 255, 0.20) 0%, rgba(255, 255, 255, 0.04) 50%, rgba(255, 255, 255, 0.10) 100%);
    border: 1px solid rgba(255, 255, 255, 0.28);
    border-radius: 30px;
    padding: 22px 26px;
    box-shadow: inset 0 1.5px 0 rgba(255, 255, 255, 0.42), inset 0 -1px 0 rgba(255, 255, 255, 0.08), 0 30px 76px rgba(0, 0, 0, 0.58);
}}

.power-tile {{
    min-width: 98px;
    min-height: 98px;
    border-radius: 22px;
    background-color: rgba(255, 255, 255, 0.075);
    background-image: linear-gradient(155deg, rgba(255, 255, 255, 0.14) 0%, rgba(255, 255, 255, 0.02) 60%);
    border: 1px solid rgba(255, 255, 255, 0.18);
    box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.30);
    color: #f4f7fe;
    padding: 12px 10px;
    transition: all 150ms cubic-bezier(0.22, 1, 0.36, 1);
}}

.power-tile:hover {{
    transform: translateY(-5px) scale(1.05);
    background-color: {acc_22};
    border-color: {acc_72};
    box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.44), 0 12px 28px rgba(0, 0, 0, 0.35);
}}

.power-tile-shutdown:hover {{
    background-color: rgba(243, 139, 168, 0.26);
    border-color: rgba(243, 139, 168, 0.78);
    color: #ffd5e0;
}}

.power-tile-reboot:hover {{
    background-color: rgba(148, 226, 213, 0.24);
    border-color: rgba(148, 226, 213, 0.72);
    color: #c2f5ec;
}}

.power-tile-logout:hover {{
    background-color: rgba(249, 226, 175, 0.24);
    border-color: rgba(249, 226, 175, 0.72);
    color: #fff0c7;
}}

.power-tile-suspend:hover {{
    background-color: rgba(203, 166, 247, 0.24);
    border-color: rgba(203, 166, 247, 0.72);
    color: #e4d0fc;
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

    if accent_hex is None:
        try:
            from ..settings import load_settings

            accent_hex = str(load_settings().get("home", {}).get("accent_color", "#89b4fa"))
        except Exception:
            accent_hex = "#89b4fa"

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

