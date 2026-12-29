"""Appearance settings page: Theme, Matugen Auto-Color, Accent Swatches, Window Blur, Opacity & Rounding."""

from __future__ import annotations

from typing import Any, Callable

import gi  # type: ignore

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gtk  # type: ignore

from ...settings import ACCENT_COLOR_PRESETS
from ..theme import load_css, resolve_theme_accent
from ..widgets import add_row_icon, make_segmented_control, make_slider_row


def build_appearance_page(
    settings: dict[str, Any],
    mark_dirty: Callable[[], None],
    notify_toast: Callable[[str], None],
    window: Gtk.Window,
    on_accent_change: Callable[[str], None] | None = None,
) -> Gtk.Widget:
    _ = (notify_toast, window)
    page = Adw.PreferencesPage(title="Appearance", icon_name="applications-graphics-symbolic")
    home = settings["home"]

    # ── 1. Color & Theme ──────────────────────────────────────────────────────
    theme_group = Adw.PreferencesGroup(
        title="Color &amp; Theme",
        description="Automatically match accents to your wallpaper, or pick a fixed color.",
    )

    matugen_sw = Adw.SwitchRow(
        title="Auto-Theme from Wallpaper",
        subtitle="Adapts Settings, Waybar, Hyprland borders, and Kitty text/colors with Matugen",
        active=bool(home.get("auto_theme_matugen", True)),
    )
    add_row_icon(matugen_sw, "preferences-color-symbolic", accent=True)
    theme_group.add(matugen_sw)

    accent_row = Adw.ActionRow(
        title="Accent Color",
        subtitle="Active when Auto-Theme is off (also tints Settings live)",
    )
    add_row_icon(accent_row, "applications-graphics-symbolic")

    sw_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
    sw_box.set_valign(Gtk.Align.CENTER)
    accent_btns: dict[str, Gtk.Button] = {}
    cur_acc = str(home.get("accent_color", "#89b4fa")).lower()

    def pick_accent(hex_val: str, name: str) -> None:
        home["accent_color"] = hex_val
        accent_row.set_subtitle(f"Selected: {name} ({hex_val})")
        for hx, b in accent_btns.items():
            if hx == hex_val.lower():
                b.add_css_class("color-swatch-active")
            else:
                b.remove_css_class("color-swatch-active")
        if on_accent_change is not None and not home.get("auto_theme_matugen", True):
            on_accent_change(hex_val)
        mark_dirty()

    for cname, chex in ACCENT_COLOR_PRESETS:
        btn = Gtk.Button(tooltip_text=f"{cname} ({chex})")
        btn.add_css_class("color-swatch")
        if chex.lower() == cur_acc:
            btn.add_css_class("color-swatch-active")
        prov = Gtk.CssProvider()
        load_css(prov, f"button {{ background-color: {chex}; }}")
        btn.get_style_context().add_provider(prov, Gtk.STYLE_PROVIDER_PRIORITY_USER)
        btn.connect("clicked", lambda _b, hx=chex, nm=cname: pick_accent(hx, nm))
        accent_btns[chex.lower()] = btn
        sw_box.append(btn)

    accent_row.add_suffix(sw_box)
    theme_group.add(accent_row)

    def _sync_accent_dim() -> None:
        auto_on = matugen_sw.get_active()
        accent_row.set_opacity(0.65 if auto_on else 1.0)

    def _on_matugen_toggled(r: Adw.SwitchRow, *_a: Any) -> None:
        home["auto_theme_matugen"] = r.get_active()
        _sync_accent_dim()
        if on_accent_change is not None:
            on_accent_change(resolve_theme_accent(settings))
        mark_dirty()

    _sync_accent_dim()
    matugen_sw.connect("notify::active", _on_matugen_toggled)

    font_row = Adw.ActionRow(
        title="UI Text Size",
        subtitle="Applies globally to GTK3, GTK4, file dialogs, and Settings",
    )
    add_row_icon(font_row, "font-select-symbolic")
    try:
        cur_font_sz = f"{float(home.get('ui_font_size', 9)):g}"
    except (TypeError, ValueError):
        cur_font_sz = "9"
    if cur_font_sz not in ("8.5", "9", "10", "11"):
        cur_font_sz = "9"

    def _on_font_size(val: str) -> None:
        home["ui_font_size"] = float(val) if "." in val else int(val)
        mark_dirty()

    font_seg = make_segmented_control(
        [("8.5", "8.5 pt"), ("9", "9 pt"), ("10", "10 pt"), ("11", "11 pt")],
        cur_font_sz,
        _on_font_size,
        compact=True,
    )
    font_row.add_suffix(font_seg)
    theme_group.add(font_row)
    page.add(theme_group)

    # ── 2. Window Shape & Gaps ────────────────────────────────────────────────
    win_group = Adw.PreferencesGroup(title="Windows &amp; Corners")

    win_group.add(
        make_slider_row(
            "Corner Rounding",
            "Crisp 6 px default — set to 0 px for sharp corners",
            0,
            24,
            1,
            int(home.get("corner_rounding", 6)),
            lambda v: (home.__setitem__("corner_rounding", int(round(v))), mark_dirty()),
            fmt=lambda v: f"{int(round(v))} px",
            icon_name="view-fullscreen-symbolic",
        )
    )

    border_row = Adw.ActionRow(title="Border Width", subtitle="Subtle hairline around focused windows")
    add_row_icon(border_row, "focus-windows-symbolic")
    cur_border = str(int(home.get("border_size", 1)))
    border_seg = make_segmented_control(
        [("0", "None"), ("1", "1 px"), ("2", "2 px"), ("3", "3 px")],
        cur_border,
        lambda val: (home.__setitem__("border_size", int(val)), mark_dirty()),
        compact=True,
    )
    border_row.add_suffix(border_seg)
    win_group.add(border_row)

    smart_gaps_sw = Adw.SwitchRow(
        title="Zero-Gap Single Window",
        subtitle="Removes the 3 px edge peek when only 1 window is open (maximized windows are always 0 px)",
        active=bool(home.get("smart_gaps", False)),
    )
    add_row_icon(smart_gaps_sw, "view-restore-symbolic")
    smart_gaps_sw.connect("notify::active", lambda r, *_: (home.__setitem__("smart_gaps", r.get_active()), mark_dirty()))
    win_group.add(smart_gaps_sw)
    page.add(win_group)

    # ── 3. Glass Blur & Transparency ──────────────────────────────────────────
    glass_group = Adw.PreferencesGroup(title="Blur &amp; Transparency")

    blur_sw = Adw.SwitchRow(
        title="Background Blur",
        subtitle="Frosted glass blur behind Kitty, Waybar, and floating surfaces",
        active=bool(home.get("blur_enabled", True)),
    )
    add_row_icon(blur_sw, "weather-fog-symbolic")
    glass_group.add(blur_sw)

    blur_details_rev = Gtk.Revealer()
    blur_details_rev.set_transition_type(Gtk.RevealerTransitionType.SLIDE_DOWN)
    blur_details_rev.set_transition_duration(180)
    blur_details_rev.set_reveal_child(bool(home.get("blur_enabled", True)))

    blur_list = Gtk.ListBox()
    blur_list.set_selection_mode(Gtk.SelectionMode.NONE)
    blur_list.add_css_class("boxed-list")
    blur_list.set_margin_top(8)

    blur_list.append(
        make_slider_row(
            "Blur Radius",
            "Higher values create softer frosted glass",
            1,
            16,
            1,
            int(home.get("blur_size", 8)),
            lambda v: (home.__setitem__("blur_size", int(round(v))), mark_dirty()),
            fmt=lambda v: f"{int(round(v))} px",
        )
    )

    passes_row = Adw.ActionRow(title="Blur Smoothness", subtitle="2–3 passes balances smoothness &amp; GPU cost")
    passes_seg = make_segmented_control(
        [("1", "1"), ("2", "2"), ("3", "3"), ("4", "4")],
        str(int(home.get("blur_passes", 3))),
        lambda val: (home.__setitem__("blur_passes", int(val)), mark_dirty()),
        compact=True,
    )
    passes_row.add_suffix(passes_seg)
    blur_list.append(passes_row)
    blur_details_rev.set_child(blur_list)

    blur_sw.connect(
        "notify::active",
        lambda r, *_: (
            home.__setitem__("blur_enabled", r.get_active()),
            blur_details_rev.set_reveal_child(r.get_active()),
            mark_dirty(),
        ),
    )

    glass_group.add(
        make_slider_row(
            "Kitty Terminal Opacity",
            "80% frosted default — text stays 100% sharp while the background blurs",
            0.40,
            1.00,
            0.02,
            float(home.get("kitty_opacity", 0.80)),
            lambda v: (home.__setitem__("kitty_opacity", round(v, 2)), mark_dirty()),
            fmt=lambda v: f"{int(round(v * 100))}%",
            icon_name="utilities-terminal-symbolic",
        )
    )
    glass_group.add(blur_details_rev)

    # Advanced opacity & low-RAM tucked cleanly out of sight
    adv_exp = Adw.ExpanderRow(
        title="Advanced Window Opacity &amp; Low-RAM",
        subtitle="Fine-tune focused/unfocused window opacity or disable effects to save VRAM",
    )
    add_row_icon(adv_exp, "emblem-system-symbolic")
    adv_exp.add_row(
        make_slider_row(
            "Active Window Opacity",
            "100% solid default for crisp focused windows",
            0.60,
            1.00,
            0.02,
            float(home.get("window_active_opacity", 1.00)),
            lambda v: (home.__setitem__("window_active_opacity", round(v, 2)), mark_dirty()),
            fmt=lambda v: f"{int(round(v * 100))}%",
        )
    )
    adv_exp.add_row(
        make_slider_row(
            "Inactive Window Opacity",
            "100% solid default (lower slightly to dim background windows)",
            0.50,
            1.00,
            0.02,
            float(home.get("window_inactive_opacity", 1.00)),
            lambda v: (home.__setitem__("window_inactive_opacity", round(v, 2)), mark_dirty()),
            fmt=lambda v: f"{int(round(v * 100))}%",
        )
    )
    low_ram_sw = Adw.SwitchRow(
        title="Low-RAM Visual Mode",
        subtitle="Disables blur &amp; drop shadows to minimize VRAM/RAM usage",
        active=bool(home.get("low_ram_mode", False)),
    )
    low_ram_sw.connect("notify::active", lambda r, *_: (home.__setitem__("low_ram_mode", r.get_active()), mark_dirty()))
    adv_exp.add_row(low_ram_sw)

    adv_group = Adw.PreferencesGroup()
    adv_group.add(adv_exp)
    page.add(glass_group)
    page.add(adv_group)

    return page
