"""Flagship accent-reactive glassmorphic CSS styling shared across all pee-dotfiles GTK4 apps."""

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
    """Build cohesive frosted-obsidian CSS dynamically tinted with the user's accent color."""
    r, g, b = _hex_to_rgb(accent_hex)
    accent = f"#{r:02x}{g:02x}{b:02x}"
    acc_08 = f"rgba({r}, {g}, {b}, 0.08)"
    acc_14 = f"rgba({r}, {g}, {b}, 0.14)"
    acc_18 = f"rgba({r}, {g}, {b}, 0.18)"
    acc_24 = f"rgba({r}, {g}, {b}, 0.24)"
    acc_45 = f"rgba({r}, {g}, {b}, 0.45)"
    acc_65 = f"rgba({r}, {g}, {b}, 0.65)"

    return f"""
/* ── Standard App Windows (Settings, Exe Runner, Updater) ─────────────────── */
window.pee-app-window,
window.pee-app-window.background {{
    background-color: #0e1017;
    background-image: radial-gradient(ellipse at 55% 0%, {acc_08} 0%, transparent 56%);
    color: #eaeef7;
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

/* ── Libadwaita Navigation Sidebar & Headerbar Polish ─────────────────────── */
window.pee-app-window headerbar {{
    background-color: rgba(14, 16, 23, 0.78);
    border-bottom: 1px solid rgba(255, 255, 255, 0.06);
    box-shadow: none;
}}

window.pee-app-window .navigation-sidebar {{
    background-color: rgba(10, 12, 18, 0.85);
    border-right: 1px solid rgba(255, 255, 255, 0.06);
    padding: 8px 6px;
}}

window.pee-app-window .navigation-sidebar row {{
    border-radius: 10px;
    margin: 2px 4px;
    padding: 2px 4px;
    color: #a6adc8;
    border-left: 3px solid transparent;
    transition: all 140ms ease;
}}

window.pee-app-window .navigation-sidebar row:hover {{
    background-color: rgba(255, 255, 255, 0.055);
    color: #eaeef7;
}}

window.pee-app-window .navigation-sidebar row:selected {{
    background-color: {acc_18};
    color: #ffffff;
    border-left: 3px solid {accent};
    font-weight: 600;
}}

window.pee-app-window list.boxed-list {{
    background-color: rgba(255, 255, 255, 0.032);
    border: 1px solid rgba(255, 255, 255, 0.075);
    border-radius: 14px;
    box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.04);
}}

window.pee-app-window list.boxed-list > row {{
    background-color: transparent;
}}

window.pee-app-window list.boxed-list > row:not(:last-child) {{
    border-bottom: 1px solid rgba(255, 255, 255, 0.05);
}}

window.pee-app-window button.suggested-action {{
    background-color: {accent};
    color: #0d0f16;
    font-weight: 700;
    border-radius: 10px;
    padding: 6px 16px;
    border: none;
    box-shadow: 0 4px 14px {acc_24};
    transition: all 140ms ease;
}}

window.pee-app-window button.suggested-action:hover {{
    filter: brightness(1.08);
    box-shadow: 0 6px 18px {acc_45};
}}

/* ── Glass Cards, Hero Panels & Metric Meters ─────────────────────────────── */
.pee-card {{
    background-color: rgba(255, 255, 255, 0.038);
    border: 1px solid rgba(255, 255, 255, 0.085);
    border-radius: 16px;
    padding: 16px;
    box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.07), 0 8px 24px rgba(0, 0, 0, 0.22);
}}

.pee-hero-card {{
    background: linear-gradient(135deg, {acc_14} 0%, rgba(255, 255, 255, 0.04) 55%, rgba(16, 18, 27, 0.72) 100%);
    border: 1px solid {acc_24};
    border-radius: 18px;
    padding: 18px 20px;
    box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.11), 0 12px 32px rgba(0, 0, 0, 0.30);
}}

.pee-stat-card {{
    background-color: rgba(255, 255, 255, 0.036);
    border: 1px solid rgba(255, 255, 255, 0.08);
    border-radius: 14px;
    padding: 14px 16px;
    box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.06);
}}

.pee-avatar {{
    border-radius: 9999px;
    border: 2.5px solid {acc_65};
    box-shadow: 0 0 0 4px {acc_14}, 0 8px 20px rgba(0, 0, 0, 0.40);
}}

.pee-wp-thumb {{
    border-radius: 12px;
    border: 1px solid rgba(255, 255, 255, 0.12);
    background-color: rgba(12, 14, 20, 0.85);
}}

.pee-brand-pill {{
    background-color: {acc_18};
    color: {accent};
    border: 1px solid {acc_24};
    border-radius: 9999px;
    padding: 2px 9px;
    font-size: 10.5px;
    font-weight: 700;
}}

.pee-badge {{
    background-color: {acc_18};
    color: {accent};
    border-radius: 9999px;
    padding: 2px 10px;
    font-size: 11px;
    font-weight: 700;
}}

.pee-badge-live {{
    background-color: rgba(166, 227, 161, 0.18);
    color: #a6e3a1;
}}

.pee-badge-warn {{
    background-color: rgba(249, 226, 175, 0.18);
    color: #f9e2af;
}}

.pee-badge-err {{
    background-color: rgba(243, 139, 168, 0.18);
    color: #f38ba8;
}}

.pee-badge-win {{
    background-color: rgba(203, 166, 247, 0.20);
    color: #cba6f7;
}}

.pee-status-saved {{
    background-color: rgba(166, 227, 161, 0.14);
    color: #a6e3a1;
    border-radius: 9999px;
    padding: 3px 10px;
    font-size: 11px;
    font-weight: 600;
}}

.pee-status-dirty {{
    background-color: rgba(249, 226, 175, 0.18);
    color: #f9e2af;
    border-radius: 9999px;
    padding: 3px 10px;
    font-size: 11px;
    font-weight: 700;
}}

.pee-kbd {{
    background-color: rgba(255, 255, 255, 0.08);
    border: 1px solid rgba(255, 255, 255, 0.14);
    border-radius: 6px;
    padding: 1px 7px;
    font-family: "JetBrainsMono Nerd Font", monospace;
    font-size: 10.5px;
    font-weight: 600;
    color: #cdd6f4;
}}

.pee-meter trough {{
    min-height: 7px;
    border-radius: 9999px;
    background-color: rgba(255, 255, 255, 0.08);
}}

.pee-meter progress {{
    min-height: 7px;
    border-radius: 9999px;
    background-color: {accent};
}}

.pee-pill-toggle {{
    border-radius: 10px;
    padding: 5px 12px;
    background-color: rgba(255, 255, 255, 0.05);
    border: 1px solid rgba(255, 255, 255, 0.08);
    color: #bac2de;
    font-weight: 600;
    transition: all 140ms ease;
}}

.pee-pill-toggle:checked {{
    background-color: {accent};
    color: #0e1017;
    border-color: {accent};
}}

/* ── Waybar Showcase Preview ──────────────────────────────────────────────── */
.waybar-showcase-stage {{
    background: linear-gradient(135deg, #121728 0%, #1c2440 48%, #211a33 100%);
    border: 1px solid rgba(255, 255, 255, 0.11);
    border-radius: 16px;
    padding: 14px;
    min-height: 92px;
    box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.09);
}}

.waybar-showcase-bar {{
    border: 1px solid rgba(255, 255, 255, 0.12);
    padding: 5px 8px;
    min-height: 36px;
    box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.09), 0 8px 20px rgba(0, 0, 0, 0.32);
}}

.waybar-showcase-float {{
    border-radius: 14px;
    margin: 2px 8px;
}}

.waybar-showcase-fill {{
    border-radius: 0px;
    margin: 0px;
}}

.waybar-pill {{
    background-color: rgba(31, 34, 48, 0.92);
    color: #eaeef7;
    border: 1px solid rgba(255, 255, 255, 0.06);
    border-radius: 9px;
    padding: 3px 9px;
    font-size: 11.5px;
    font-weight: 600;
}}

.waybar-pill-accent {{
    background-color: {accent};
    color: #0e1017;
    border-color: transparent;
}}

/* ── Drag-and-drop Module Boxes ───────────────────────────────────────────── */
.dnd-box {{
    background-color: rgba(255, 255, 255, 0.028);
    border: 1.5px dashed rgba(255, 255, 255, 0.14);
    border-radius: 14px;
    padding: 10px;
    min-height: 80px;
    transition: all 140ms ease;
}}

.dnd-box-hover {{
    background-color: {acc_14};
    border-color: {accent};
}}

.dnd-chip {{
    background-color: rgba(255, 255, 255, 0.065);
    border: 1px solid rgba(255, 255, 255, 0.10);
    border-radius: 10px;
    padding: 5px 10px;
    margin: 3px;
    transition: all 140ms ease;
}}

.dnd-chip:hover {{
    background-color: {acc_18};
    border-color: {acc_45};
}}

/* ── Color Swatches ───────────────────────────────────────────────────────── */
.color-swatch {{
    border-radius: 9999px;
    min-width: 24px;
    min-height: 24px;
    padding: 0px;
    border: 2px solid rgba(255, 255, 255, 0.18);
    transition: transform 120ms ease, border-color 120ms ease;
}}

.color-swatch:hover {{
    transform: scale(1.12);
}}

.color-swatch-active {{
    border: 2.5px solid #ffffff;
    transform: scale(1.12);
}}

/* ── Spotlight Launcher Overlay (Super + D) ───────────────────────────────── */
.launcher-backdrop {{
    background-color: rgba(7, 8, 13, 0.42);
}}

.launcher-card {{
    background-color: rgba(16, 18, 26, 0.93);
    border: 1px solid rgba(255, 255, 255, 0.13);
    border-radius: 22px;
    box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.11), 0 28px 68px rgba(0, 0, 0, 0.62);
    color: #eaeef7;
}}

.launcher-search {{
    font-size: 16px;
    padding: 11px 16px;
    border-radius: 14px;
    background-color: rgba(255, 255, 255, 0.06);
    border: 1px solid rgba(255, 255, 255, 0.09);
    color: #ffffff;
}}

.launcher-search:focus-within {{
    border-color: {acc_65};
    background-color: rgba(255, 255, 255, 0.08);
}}

.launcher-tabs {{
    background-color: rgba(255, 255, 255, 0.04);
    border: 1px solid rgba(255, 255, 255, 0.07);
    border-radius: 13px;
    padding: 3px;
}}

.launcher-tab {{
    background-color: transparent;
    color: #a6adc8;
    border: none;
    border-radius: 10px;
    padding: 6px 12px;
    font-size: 12.5px;
    font-weight: 600;
    transition: all 140ms ease;
}}

.launcher-tab:hover {{
    background-color: rgba(255, 255, 255, 0.06);
    color: #eaeef7;
}}

.launcher-tab:checked {{
    background-color: {accent};
    color: #0e1017;
    font-weight: 700;
}}

.launcher-list {{
    background-color: transparent;
}}

.launcher-list > row {{
    border-radius: 12px;
    margin: 2px 2px;
    padding: 2px 4px;
    border-left: 3px solid transparent;
    transition: background-color 120ms ease;
}}

.launcher-list > row:hover {{
    background-color: rgba(255, 255, 255, 0.06);
}}

.launcher-list > row:selected {{
    background-color: {acc_18};
    border-left: 3px solid {accent};
}}

.launcher-calc-row {{
    background-color: rgba(166, 227, 161, 0.12);
    border-left: 3px solid #a6e3a1;
}}

/* ── Floating Glass Dock Styling & Animations ─────────────────────────────── */
.dock-bar {{
    border: 1px solid rgba(255, 255, 255, 0.13);
    padding: 7px 12px;
    box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.14), 0 14px 36px rgba(0, 0, 0, 0.48);
    transition: all 180ms ease;
}}

.dock-float {{
    border-radius: 22px;
    margin: 10px 14px;
}}

.dock-edge {{
    border-radius: 14px 14px 0px 0px;
    margin: 0px;
}}

.dock-item {{
    border-radius: 14px;
    padding: 6px 7px;
    background-color: transparent;
    border: 1px solid transparent;
    transition: transform 150ms cubic-bezier(0.22, 1, 0.36, 1), background-color 150ms ease, border-color 150ms ease;
}}

.dock-item-hoverable:hover {{
    background-color: rgba(255, 255, 255, 0.11);
    border-color: rgba(255, 255, 255, 0.12);
    transform: translateY(-7px) scale(1.16);
}}

.dock-item-clicked {{
    transform: translateY(-11px) scale(0.92);
}}

.dock-dot {{
    min-width: 14px;
    min-height: 3.5px;
    border-radius: 9999px;
    background-color: {accent};
    box-shadow: 0 0 8px {acc_65};
}}

.dock-dot-idle {{
    min-width: 14px;
    min-height: 3.5px;
    border-radius: 9999px;
    background-color: transparent;
}}

/* ── Fullscreen Glass Power Overlay (Super + X) ───────────────────────────── */
.power-backdrop {{
    background-color: rgba(7, 8, 13, 0.54);
}}

.power-dock {{
    background-color: rgba(16, 18, 26, 0.90);
    border: 1px solid rgba(255, 255, 255, 0.14);
    border-radius: 26px;
    padding: 20px 24px;
    box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.12), 0 28px 72px rgba(0, 0, 0, 0.65);
}}

.power-tile {{
    min-width: 96px;
    min-height: 96px;
    border-radius: 20px;
    background-color: rgba(255, 255, 255, 0.045);
    border: 1px solid rgba(255, 255, 255, 0.09);
    color: #eaeef7;
    padding: 12px 10px;
    transition: all 150ms cubic-bezier(0.22, 1, 0.36, 1);
}}

.power-tile:hover {{
    transform: translateY(-4px) scale(1.04);
    background-color: {acc_18};
    border-color: {acc_65};
}}

.power-tile-shutdown:hover {{
    background-color: rgba(243, 139, 168, 0.22);
    border-color: rgba(243, 139, 168, 0.72);
    color: #f38ba8;
}}

.power-tile-reboot:hover {{
    background-color: rgba(148, 226, 213, 0.20);
    border-color: rgba(148, 226, 213, 0.65);
    color: #94e2d5;
}}

.power-tile-logout:hover {{
    background-color: rgba(249, 226, 175, 0.20);
    border-color: rgba(249, 226, 175, 0.65);
    color: #f9e2af;
}}

.power-tile-suspend:hover {{
    background-color: rgba(203, 166, 247, 0.20);
    border-color: rgba(203, 166, 247, 0.65);
    color: #cba6f7;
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
    """Apply or live-update the shared accent-reactive CSS provider for a GTK display."""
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
