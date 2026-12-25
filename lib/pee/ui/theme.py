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
    """Build crisp matte-obsidian GTK4 CSS inspired by ilyamiro/serpantinum with live accent tinting."""
    r, g, b = _hex_to_rgb(accent_hex)
    accent = f"#{r:02x}{g:02x}{b:02x}"
    acc_10 = f"rgba({r}, {g}, {b}, 0.10)"
    acc_16 = f"rgba({r}, {g}, {b}, 0.16)"
    acc_22 = f"rgba({r}, {g}, {b}, 0.22)"
    acc_32 = f"rgba({r}, {g}, {b}, 0.32)"
    acc_52 = f"rgba({r}, {g}, {b}, 0.52)"
    acc_72 = f"rgba({r}, {g}, {b}, 0.72)"

    return f"""
/* ── Matte Obsidian App Windows (Settings, Exe Runner, Updater) ───────────── */
window.pee-app-window,
window.pee-app-window.background {{
    background-color: #111116;
    background-image: none;
    color: #eceef4;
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

/* ── Clean Obsidian Headerbars & Preferences Pages ────────────────────────── */
window.pee-app-window headerbar {{
    background-color: #111116;
    border-bottom: 1px solid rgba(255, 255, 255, 0.06);
    box-shadow: none;
    min-height: 44px;
}}

window.pee-app-window .pee-sidebar-pane headerbar {{
    background-color: #16161c;
    border-bottom: 1px solid rgba(255, 255, 255, 0.06);
    border-right: 1px solid rgba(255, 255, 255, 0.06);
}}

window.pee-app-window preferencespage scrolledwindow > viewport,
window.pee-app-window adwpreferencespage {{
    background: transparent;
}}

window.pee-app-window preferencesgroup {{
    margin-bottom: 6px;
}}

window.pee-app-window preferencesgroup > box > box > label.heading {{
    color: #f2f4f8;
    font-size: 13.5px;
    font-weight: 700;
}}

/* ── Serpantinum-Style Collapsible Obsidian Sidebar ───────────────────────── */
window.pee-app-window .pee-sidebar-pane {{
    background-color: #16161c;
    border-right: 1px solid rgba(255, 255, 255, 0.06);
}}

window.pee-app-window .pee-sidebar-search {{
    background-color: #1e1e26;
    border: 1px solid rgba(255, 255, 255, 0.08);
    border-radius: 10px;
    color: #eceef4;
    padding: 4px 10px;
    margin: 6px 10px 4px 10px;
}}

window.pee-app-window .pee-sidebar-search:focus-within {{
    border-color: {acc_52};
    box-shadow: 0 0 0 2px {acc_16};
}}

window.pee-app-window .pee-sidebar-search-btn {{
    background-color: rgba(255, 255, 255, 0.05);
    border: 1px solid rgba(255, 255, 255, 0.08);
    border-radius: 9px;
    min-width: 30px;
    min-height: 30px;
    padding: 0;
    color: #b4b9c8;
}}

window.pee-app-window .pee-sidebar-search-btn:hover,
window.pee-app-window .pee-sidebar-search-btn:checked {{
    background-color: {acc_16};
    border-color: {acc_32};
    color: {accent};
}}

window.pee-app-window .navigation-sidebar {{
    background-color: #16161c;
    border-right: none;
    padding: 6px 8px 12px 8px;
}}

window.pee-app-window .navigation-sidebar row {{
    border-radius: 10px;
    margin: 1px 2px;
    padding: 2px 4px;
    color: #9fa6ba;
    border: 1px solid transparent;
    transition: background-color 130ms ease, color 130ms ease, border-color 130ms ease;
}}

window.pee-app-window .navigation-sidebar row:hover {{
    background-color: rgba(255, 255, 255, 0.055);
    color: #f4f6fb;
}}

window.pee-app-window .navigation-sidebar row:selected {{
    background-color: {acc_16};
    color: #ffffff;
    border-color: {acc_32};
    font-weight: 600;
}}

window.pee-app-window .navigation-sidebar row:selected image {{
    color: {accent};
}}

window.pee-app-window .navigation-sidebar row.pee-sidebar-cat,
window.pee-app-window .navigation-sidebar row.pee-sidebar-cat:hover {{
    background-color: transparent;
    border-color: transparent;
    margin-top: 6px;
    margin-bottom: 1px;
    padding: 0 2px;
    color: #888fa6;
}}

window.pee-app-window .pee-sidebar-cat-btn {{
    background-color: transparent;
    border: none;
    border-radius: 8px;
    padding: 5px 8px;
    color: #9ba2b8;
    font-size: 12px;
    font-weight: 600;
    box-shadow: none;
}}

window.pee-app-window .pee-sidebar-cat-btn:hover {{
    background-color: rgba(255, 255, 255, 0.04);
    color: #e2e6f0;
}}

window.pee-app-window .pee-sidebar-sep {{
    background-color: rgba(255, 255, 255, 0.06);
    min-height: 1px;
    margin: 6px 6px;
}}

window.pee-app-window switch:checked {{
    background-color: {accent};
}}

/* ── Anti-Clipping Controls & Clean Obsidian Cards ────────────────────────── */
window.pee-app-window row.activatable .subtitle {{
    font-size: 11px;
    color: #959cb2;
}}

window.pee-app-window list.boxed-list {{
    background-color: #1b1b22;
    background-image: none;
    border: 1px solid rgba(255, 255, 255, 0.07);
    border-radius: 13px;
    box-shadow: 0 4px 16px rgba(0, 0, 0, 0.24);
}}

window.pee-app-window list.boxed-list > row {{
    background-color: transparent;
    min-height: 46px;
}}

window.pee-app-window list.boxed-list > row:not(:last-child) {{
    border-bottom: 1px solid rgba(255, 255, 255, 0.055);
}}

window.pee-app-window button.suggested-action {{
    background-color: {accent};
    background-image: none;
    color: #111116;
    font-weight: 700;
    border-radius: 10px;
    padding: 6px 16px;
    border: 1px solid rgba(255, 255, 255, 0.14);
    box-shadow: 0 2px 10px {acc_22};
    transition: all 140ms ease;
}}

window.pee-app-window button.suggested-action:hover {{
    filter: brightness(1.08);
    box-shadow: 0 4px 16px {acc_32};
}}

.pee-quick-tile {{
    background-color: #1b1b22;
    background-image: none;
    border: 1px solid rgba(255, 255, 255, 0.07);
    border-radius: 12px;
    padding: 10px 12px;
    color: #eceef4;
    transition: all 150ms cubic-bezier(0.22, 1, 0.36, 1);
}}

.pee-quick-tile:hover {{
    background-color: {acc_16};
    border-color: {acc_32};
    transform: translateY(-2px);
}}

/* ── Matte Obsidian Cards, Hero Banners & Metric Meters ───────────────────── */
.pee-card {{
    background-color: #1b1b22;
    background-image: none;
    border: 1px solid rgba(255, 255, 255, 0.07);
    border-radius: 14px;
    padding: 14px;
    box-shadow: 0 4px 16px rgba(0, 0, 0, 0.22);
}}

.pee-hero-card {{
    background-color: #191920;
    background-image: linear-gradient(135deg, {acc_10} 0%, rgba(25, 25, 32, 0.0) 58%);
    border: 1px solid rgba(255, 255, 255, 0.08);
    border-radius: 16px;
    padding: 16px 18px;
    box-shadow: 0 6px 22px rgba(0, 0, 0, 0.28);
}}

.pee-stat-card {{
    background-color: #1b1b22;
    background-image: none;
    border: 1px solid rgba(255, 255, 255, 0.07);
    border-radius: 13px;
    padding: 12px 14px;
}}

.pee-wp-hero {{
    border-radius: 14px;
    border: 1px solid rgba(255, 255, 255, 0.09);
    background-color: #16161c;
}}

.pee-wp-hero-overlay {{
    background-image: linear-gradient(180deg, rgba(17, 17, 22, 0.0) 0%, rgba(17, 17, 22, 0.86) 100%);
    padding: 12px 14px;
}}

/* Circular avatar frame: always 1:1 square + round, image COVER-crops cleanly inside */
.pee-avatar-frame {{
    min-width: 80px;
    min-height: 80px;
    border-radius: 9999px;
    border: 2px solid rgba(255, 255, 255, 0.18);
    background-color: #23232d;
    box-shadow: 0 0 0 3px {acc_16}, 0 6px 18px rgba(0, 0, 0, 0.40);
}}

.pee-avatar {{
    border-radius: 9999px;
}}

.pee-wp-thumb {{
    border-radius: 10px;
    border: 1px solid rgba(255, 255, 255, 0.08);
    background-color: #121218;
}}

.pee-brand-pill {{
    background-color: {acc_16};
    color: {accent};
    border: 1px solid {acc_32};
    border-radius: 9999px;
    padding: 2px 8px;
    font-size: 10px;
    font-weight: 700;
}}

.pee-badge {{
    background-color: {acc_16};
    color: {accent};
    border: 1px solid {acc_32};
    border-radius: 8px;
    padding: 2px 8px;
    font-size: 10.5px;
    font-weight: 700;
}}

.pee-badge-live {{
    background-color: rgba(166, 227, 161, 0.14);
    border-color: rgba(166, 227, 161, 0.30);
    color: #a6e3a1;
}}

.pee-badge-warn {{
    background-color: rgba(249, 226, 175, 0.14);
    border-color: rgba(249, 226, 175, 0.30);
    color: #f9e2af;
}}

.pee-badge-err {{
    background-color: rgba(243, 139, 168, 0.14);
    border-color: rgba(243, 139, 168, 0.32);
    color: #f38ba8;
}}

.pee-badge-win {{
    background-color: rgba(203, 166, 247, 0.16);
    border-color: rgba(203, 166, 247, 0.32);
    color: #cba6f7;
}}

.pee-status-saved {{
    background-color: rgba(166, 227, 161, 0.12);
    border: 1px solid rgba(166, 227, 161, 0.24);
    color: #a6e3a1;
    border-radius: 8px;
    padding: 3px 10px;
    font-size: 11px;
    font-weight: 600;
}}

.pee-status-dirty {{
    background-color: rgba(249, 226, 175, 0.16);
    border: 1px solid rgba(249, 226, 175, 0.34);
    color: #f9e2af;
    border-radius: 8px;
    padding: 3px 10px;
    font-size: 11px;
    font-weight: 700;
}}

.pee-kbd {{
    background-color: rgba(255, 255, 255, 0.08);
    border: 1px solid rgba(255, 255, 255, 0.14);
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
    background-color: rgba(255, 255, 255, 0.08);
}}

.pee-meter progress {{
    min-height: 6px;
    border-radius: 9999px;
    background-color: {accent};
}}

.pee-pill-toggle {{
    border-radius: 9px;
    padding: 4px 11px;
    background-color: #202028;
    border: 1px solid rgba(255, 255, 255, 0.08);
    color: #bcc3d8;
    font-weight: 600;
    transition: all 130ms ease;
}}

.pee-pill-toggle:checked {{
    background-color: {accent};
    color: #111116;
    border-color: transparent;
}}

/* ── Waybar Showcase Preview ──────────────────────────────────────────────── */
.waybar-showcase-stage {{
    background: linear-gradient(135deg, #161926 0%, #1d1e2e 52%, #24192d 100%);
    border: 1px solid rgba(255, 255, 255, 0.08);
    border-radius: 14px;
    padding: 12px;
    min-height: 92px;
}}

.waybar-showcase-bar {{
    border: 1px solid rgba(255, 255, 255, 0.12);
    padding: 3px 6px;
    min-height: 28px;
    box-shadow: 0 6px 18px rgba(0, 0, 0, 0.36);
}}

.waybar-showcase-float {{
    border-radius: 11px;
    margin: 2px 6px;
}}

.waybar-showcase-fill {{
    border-radius: 0px;
    margin: 0px;
}}

.waybar-pill {{
    background-color: rgba(255, 255, 255, 0.08);
    color: #eef1f8;
    border: 1px solid rgba(255, 255, 255, 0.10);
    border-radius: 7px;
    padding: 2px 7px;
    font-family: "Inter", "JetBrainsMono Nerd Font Propo", "JetBrainsMono Nerd Font", sans-serif;
    font-size: 10.5px;
    font-weight: 600;
}}

.waybar-pill-accent {{
    background-color: {accent};
    color: #111116;
    border-color: transparent;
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
    font-size: 13.5px;
    padding: 7px 12px;
    border-radius: 10px;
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
    border-radius: 22px;
    padding: 20px 24px;
    box-shadow: 0 24px 64px rgba(0, 0, 0, 0.62);
}}

.power-tile {{
    min-width: 92px;
    min-height: 92px;
    border-radius: 16px;
    background-color: #1c1c24;
    background-image: none;
    border: 1px solid rgba(255, 255, 255, 0.09);
    color: #eef1f8;
    padding: 10px 8px;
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

