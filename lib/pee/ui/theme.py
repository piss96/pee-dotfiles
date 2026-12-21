"""Clean, minimalist, modern CSS styling shared across all pee-dotfiles GTK4 apps."""

from __future__ import annotations

MINIMAL_CSS = """
window, .background {
    background-color: #12131a;
    color: #e6e9ef;
}

.pee-card {
    background-color: rgba(255, 255, 255, 0.04);
    border: 1px solid rgba(255, 255, 255, 0.08);
    border-radius: 14px;
    padding: 14px;
}

.pee-avatar {
    border-radius: 9999px;
    border: 2px solid rgba(137, 180, 250, 0.55);
}

.pee-badge {
    background-color: rgba(137, 180, 250, 0.16);
    color: #89b4fa;
    border-radius: 9999px;
    padding: 2px 10px;
    font-size: 11px;
    font-weight: 700;
}

.pee-badge-live {
    background-color: rgba(166, 227, 161, 0.18);
    color: #a6e3a1;
}

.pee-badge-warn {
    background-color: rgba(249, 226, 175, 0.18);
    color: #f9e2af;
}

.pee-badge-err {
    background-color: rgba(243, 139, 168, 0.18);
    color: #f38ba8;
}

/* Waybar Showcase Preview */
.waybar-showcase-stage {
    background: linear-gradient(135deg, #1a1d2b 0%, #24293d 100%);
    border: 1px solid rgba(255, 255, 255, 0.09);
    border-radius: 14px;
    padding: 14px;
    min-height: 76px;
}

.waybar-showcase-bar {
    border: 1px solid rgba(255, 255, 255, 0.10);
    padding: 4px 8px;
    min-height: 32px;
}

.waybar-showcase-float {
    border-radius: 12px;
    margin: 2px 8px;
}

.waybar-showcase-fill {
    border-radius: 0px;
    margin: 0px;
}

.waybar-pill {
    background-color: rgba(31, 33, 44, 0.9);
    color: #e6e9ef;
    border-radius: 8px;
    padding: 3px 9px;
    font-size: 11.5px;
    font-weight: 600;
}

.waybar-pill-accent {
    background-color: #89b4fa;
    color: #11111b;
}

/* Drag-and-drop Module Boxes */
.dnd-box {
    background-color: rgba(255, 255, 255, 0.03);
    border: 1px dashed rgba(255, 255, 255, 0.16);
    border-radius: 12px;
    padding: 10px;
    min-height: 74px;
}

.dnd-box-hover {
    background-color: rgba(137, 180, 250, 0.12);
    border-color: #89b4fa;
}

.dnd-chip {
    background-color: rgba(255, 255, 255, 0.07);
    border: 1px solid rgba(255, 255, 255, 0.10);
    border-radius: 10px;
    padding: 5px 10px;
    margin: 3px;
}

.dnd-chip:hover {
    background-color: rgba(137, 180, 250, 0.18);
    border-color: rgba(137, 180, 250, 0.45);
}

/* Wallpaper Selector Cards */
.wp-card {
    background-color: rgba(255, 255, 255, 0.04);
    border: 1px solid rgba(255, 255, 255, 0.08);
    border-radius: 14px;
    padding: 8px;
    transition: all 160ms ease;
}

.wp-card:hover {
    background-color: rgba(137, 180, 250, 0.12);
    border-color: rgba(137, 180, 250, 0.55);
}

.color-swatch {
    border-radius: 9999px;
    min-width: 24px;
    min-height: 24px;
    padding: 0px;
    border: 2px solid rgba(255, 255, 255, 0.18);
}

.color-swatch-active {
    border: 2px solid #ffffff;
}

/* Launcher Surface */
.launcher-window {
    background-color: rgba(18, 19, 26, 0.94);
    border: 1px solid rgba(255, 255, 255, 0.12);
    border-radius: 18px;
}

.launcher-search {
    font-size: 16px;
    padding: 10px 14px;
    border-radius: 12px;
    background-color: rgba(255, 255, 255, 0.06);
}

/* Dock Styling & Animations */
window.dock-window {
    background-color: transparent;
}

.dock-bar {
    border: 1px solid rgba(255, 255, 255, 0.11);
    padding: 6px 10px;
    transition: all 200ms ease;
}

.dock-float {
    border-radius: 18px;
    margin: 8px;
    box-shadow: 0 10px 28px rgba(0, 0, 0, 0.42);
}

.dock-edge {
    border-radius: 0px;
    margin: 0px;
}

.dock-item {
    border-radius: 12px;
    padding: 6px;
    background-color: transparent;
    transition: transform 150ms cubic-bezier(0.22, 1, 0.36, 1), background-color 150ms ease;
}

.dock-item-hoverable:hover {
    background-color: rgba(255, 255, 255, 0.10);
    transform: translateY(-6px) scale(1.14);
}

.dock-item-clicked {
    transform: translateY(-10px) scale(0.92);
}

.dock-dot {
    min-width: 5px;
    min-height: 5px;
    border-radius: 9999px;
    background-color: #89b4fa;
}
"""


def load_css(provider: object, css: str) -> None:
    """Load CSS text cleanly on GTK 4.12+ (load_from_string) with older GTK4 fallback."""
    if hasattr(provider, "load_from_string"):
        provider.load_from_string(css)  # type: ignore[attr-defined]
    else:
        provider.load_from_data(css.encode("utf-8"))  # type: ignore[attr-defined]


def apply_css(display: object) -> None:
    import gi  # type: ignore

    gi.require_version("Gtk", "4.0")
    from gi.repository import Gtk  # type: ignore

    provider = Gtk.CssProvider()
    load_css(provider, MINIMAL_CSS)
    Gtk.StyleContext.add_provider_for_display(display, provider, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
