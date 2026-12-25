"""Waybar Visual Builder page: Live Showcase Preview, Top/Bottom/Left/Right position, Fill/Float/Autohide, Transparency & 2-Box Drag-and-Drop."""

from __future__ import annotations

from typing import Any, Callable

import gi  # type: ignore

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gdk, GObject, Gtk  # type: ignore

from ...settings import WAYBAR_MODULE_CATALOG, get_unused_waybar_modules
from ..theme import load_css

WAYBAR_POSITIONS: list[tuple[str, str]] = [
    ("top", "Top"),
    ("bottom", "Bottom"),
    ("left", "Left Side"),
    ("right", "Right Side"),
]

WAYBAR_MODES: list[tuple[str, str]] = [
    ("float", "Float"),
    ("fill", "Fill (Full Width)"),
    ("autohide-float", "Autohide (Float)"),
    ("autohide-fill", "Autohide (Fill)"),
]


def build_waybar_page(
    settings: dict[str, Any],
    mark_dirty: Callable[[], None],
    notify_toast: Callable[[str], None],
    apply_now: Callable[[], None],
    window: Gtk.Window,
) -> Gtk.Widget:
    page = Adw.PreferencesPage(title="Waybar", icon_name="view-continuous-symbolic")
    wb = settings["waybar"]

    # ── 1. Live Waybar Showcase Preview ───────────────────────────────────────
    showcase_group = Adw.PreferencesGroup(
        title="Live Waybar Preview",
        description="Updates live as you change position (Top/Bottom/Left/Right), style, transparency, or drag modules between the two boxes below.",
    )
    stage = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
    stage.add_css_class("waybar-showcase-stage")

    # Miniature desktop canvas showing exact Top / Bottom / Left / Right bar attachment
    desktop_canvas = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
    desktop_canvas.set_size_request(-1, 108)

    bar_preview = Gtk.CenterBox()
    bar_preview.add_css_class("waybar-showcase-bar")
    preview_css_provider = Gtk.CssProvider()
    bar_preview.get_style_context().add_provider(preview_css_provider, Gtk.STYLE_PROVIDER_PRIORITY_USER)

    preview_left = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=4)
    preview_center = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=4)
    preview_right = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=4)
    bar_preview.set_start_widget(preview_left)
    bar_preview.set_center_widget(preview_center)
    bar_preview.set_end_widget(preview_right)
    desktop_canvas.append(bar_preview)

    mode_caption = Gtk.Label(xalign=0.5)
    mode_caption.add_css_class("dim-label")
    stage.append(desktop_canvas)
    stage.append(mode_caption)
    showcase_group.add(stage)
    page.add(showcase_group)

    def clear_box(box: Gtk.Widget) -> None:
        while (child := box.get_first_child()) is not None:
            box.remove(child)

    def refresh_preview() -> None:
        pos = str(wb.get("position", "top"))
        is_vert = pos in ("left", "right")
        mode = str(wb.get("mode", "float"))
        is_float = mode in ("float", "autohide-float")
        is_auto = mode in ("autohide-float", "autohide-fill")
        alpha = float(wb.get("transparency", 0.85))
        max_ws = int(wb.get("max_workspaces", 8))

        # Orient miniature bar & anchor to matching edge of preview desktop canvas
        bar_preview.set_orientation(Gtk.Orientation.VERTICAL if is_vert else Gtk.Orientation.HORIZONTAL)
        for zbox in (preview_left, preview_center, preview_right):
            zbox.set_orientation(Gtk.Orientation.VERTICAL if is_vert else Gtk.Orientation.HORIZONTAL)

        if pos == "bottom":
            bar_preview.set_halign(Gtk.Align.FILL)
            bar_preview.set_valign(Gtk.Align.END)
            bar_preview.set_vexpand(True)
            bar_preview.set_hexpand(True)
        elif pos == "left":
            bar_preview.set_halign(Gtk.Align.START)
            bar_preview.set_valign(Gtk.Align.FILL)
            bar_preview.set_vexpand(True)
            bar_preview.set_hexpand(True)
        elif pos == "right":
            bar_preview.set_halign(Gtk.Align.END)
            bar_preview.set_valign(Gtk.Align.FILL)
            bar_preview.set_vexpand(True)
            bar_preview.set_hexpand(True)
        else:
            bar_preview.set_halign(Gtk.Align.FILL)
            bar_preview.set_valign(Gtk.Align.START)
            bar_preview.set_vexpand(True)
            bar_preview.set_hexpand(True)

        bar_preview.remove_css_class("waybar-showcase-float")
        bar_preview.remove_css_class("waybar-showcase-fill")
        bar_preview.add_css_class("waybar-showcase-float" if is_float else "waybar-showcase-fill")
        load_css(
            preview_css_provider,
            f".waybar-showcase-bar {{ background-color: rgba(20, 21, 28, {alpha:.2f}); }}",
        )
        pos_label = dict(WAYBAR_POSITIONS).get(pos, pos.title())
        mode_caption.set_label(
            f"Position: {pos_label} • Style: {'Floating' if is_float else 'Fill'} • "
            f"{'Autohide ON' if is_auto else 'Always Visible'} • "
            f"Opacity: {int(alpha * 100)}% • Workspaces: 1–{max_ws}"
        )

        for container, zone_key in (
            (preview_left, "modules_left"),
            (preview_center, "modules_center"),
            (preview_right, "modules_right"),
        ):
            clear_box(container)
            mods = list(wb.get(zone_key, []))

            # Render Weather stacked vertically above Time in Center preview!
            if zone_key == "modules_center" and "custom/weather" in mods and "clock" in mods:
                stacked_done = False
                for mod_id in mods:
                    if mod_id in ("custom/weather", "clock"):
                        if stacked_done:
                            continue
                        stacked_done = True
                        stack_pill = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
                        stack_pill.add_css_class("waybar-pill")
                        w_lbl = Gtk.Label(label=" 27°C")
                        w_lbl.add_css_class("dim-label")
                        t_lbl = Gtk.Label(label="14:30")
                        stack_pill.append(w_lbl)
                        stack_pill.append(t_lbl)
                        container.append(stack_pill)
                    else:
                        meta = WAYBAR_MODULE_CATALOG.get(mod_id, {"preview": mod_id})
                        pill = Gtk.Label(label=meta["preview"])
                        pill.add_css_class("waybar-pill")
                        container.append(pill)
                continue

            for mod_id in mods:
                meta = WAYBAR_MODULE_CATALOG.get(mod_id, {"preview": mod_id})
                txt = meta["preview"]
                if mod_id == "hyprland/workspaces":
                    shown = min(max_ws, 5)
                    txt = "  ".join(str(i) for i in range(1, shown + 1)) + (" …" if max_ws > 5 else "")
                pill = Gtk.Label(label=txt)
                pill.add_css_class("waybar-pill")
                if mod_id == "hyprland/workspaces":
                    pill.add_css_class("waybar-pill-accent")
                container.append(pill)

    # ── 2. Position, Style, Transparency & Workspace Count Controls ───────────
    style_group = Adw.PreferencesGroup(title="Bar Layout & Appearance")

    pos_ids = [p[0] for p in WAYBAR_POSITIONS]
    pos_labels = [p[1] for p in WAYBAR_POSITIONS]
    pos_row = Adw.ComboRow(
        title="Screen Position",
        subtitle="Place Waybar along the Top, Bottom, Left, or Right edge of your screen",
        model=Gtk.StringList.new(pos_labels),
    )
    cur_pos = str(wb.get("position", "top"))
    pos_row.set_selected(pos_ids.index(cur_pos) if cur_pos in pos_ids else 0)

    def on_pos_change(r: Adw.ComboRow, _p: Any) -> None:
        wb["position"] = pos_ids[r.get_selected()]
        mark_dirty()
        refresh_preview()

    pos_row.connect("notify::selected", on_pos_change)
    style_group.add(pos_row)

    mode_ids = [m[0] for m in WAYBAR_MODES]
    mode_labels = [m[1] for m in WAYBAR_MODES]
    mode_row = Adw.ComboRow(title="Bar Behavior", model=Gtk.StringList.new(mode_labels))
    cur_mode = str(wb.get("mode", "float"))
    mode_row.set_selected(mode_ids.index(cur_mode) if cur_mode in mode_ids else 0)

    def on_mode_change(r: Adw.ComboRow, _p: Any) -> None:
        wb["mode"] = mode_ids[r.get_selected()]
        mark_dirty()
        refresh_preview()

    mode_row.connect("notify::selected", on_mode_change)
    style_group.add(mode_row)

    # Transparency slider row
    alpha_row = Adw.ActionRow(title="Background Opacity / Transparency", subtitle="Lower = more transparent")
    alpha_scale = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, 0.25, 1.0, 0.05)
    alpha_scale.set_size_request(150, -1)
    alpha_scale.set_value(float(wb.get("transparency", 0.62)))
    alpha_scale.set_draw_value(True)
    alpha_scale.set_valign(Gtk.Align.CENTER)

    def on_alpha_change(s: Gtk.Scale) -> None:
        wb["transparency"] = round(s.get_value(), 2)
        mark_dirty()
        refresh_preview()

    alpha_scale.connect("value-changed", on_alpha_change)
    alpha_row.add_suffix(alpha_scale)
    style_group.add(alpha_row)

    # Compact Bar Height / Thickness (px)
    h_adj = Gtk.Adjustment(value=int(wb.get("height", 28)), lower=24, upper=44, step_increment=1)
    h_row = Adw.SpinRow(
        title="Bar Height (px)",
        subtitle="Slim default is 28 px (30 px when Weather is stacked above Time)",
        adjustment=h_adj,
    )

    def on_h_change(r: Adw.SpinRow, _p: Any) -> None:
        wb["height"] = int(r.get_value())
        mark_dirty()
        refresh_preview()

    h_row.connect("notify::value", on_h_change)
    style_group.add(h_row)

    # Max workspaces (default 8, lowerable down to 1 or up to 10 — synced with Hyprland Super+1..N)
    ws_adj = Gtk.Adjustment(value=int(wb.get("max_workspaces", 8)), lower=1, upper=10, step_increment=1)
    ws_row = Adw.SpinRow(
        title="Workspaces Count (1–10)",
        subtitle="Defaults to 8; lower or raise anytime (syncs Super + 1..0 binds in Hyprland)",
        adjustment=ws_adj,
    )

    def on_ws_change(r: Adw.SpinRow, _p: Any) -> None:
        wb["max_workspaces"] = int(r.get_value())
        mark_dirty()
        refresh_preview()

    ws_row.connect("notify::value", on_ws_change)
    style_group.add(ws_row)
    page.add(style_group)

    # ── 3. Interactive 2-Box Drag-and-Drop Module Builder ─────────────────────
    dnd_group = Adw.PreferencesGroup(
        title="Bar Modules (Drag & Drop)",
        description="Drag modules (including CPU, RAM, GPU, Search, Settings, Weather, Cava) between Active Bar and Unused Modules.",
    )

    # Box 1: Active Bar (Left/Top | Center | Right/Bottom)
    active_frame = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
    active_frame.add_css_class("pee-card")
    active_hdr = Gtk.Label(label="Active Bar Modules (Left / Top  |  Center  |  Right / Bottom)", xalign=0)
    active_hdr.add_css_class("heading")
    active_frame.append(active_hdr)

    zones_grid = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
    zones_grid.set_homogeneous(True)

    # Box 2: Unused Modules Pool
    unused_frame = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
    unused_frame.add_css_class("pee-card")
    unused_hdr = Gtk.Label(label="Unused Modules (Drag in to add CPU, RAM, GPU, Media, Cava, etc.)", xalign=0)
    unused_hdr.add_css_class("heading")
    unused_frame.append(unused_hdr)

    unused_flow = Gtk.FlowBox()
    unused_flow.set_selection_mode(Gtk.SelectionMode.NONE)
    unused_flow.set_max_children_per_line(3)
    unused_flow.set_column_spacing(6)
    unused_flow.set_row_spacing(6)
    unused_flow.add_css_class("dnd-box")
    unused_frame.append(unused_flow)

    zone_boxes: dict[str, Gtk.Box] = {}

    def move_module(mod_id: str, target_zone: str) -> None:
        if mod_id not in WAYBAR_MODULE_CATALOG:
            return
        for zk in ("modules_left", "modules_center", "modules_right"):
            wb[zk] = [m for m in wb.get(zk, []) if m != mod_id]
        if target_zone in ("modules_left", "modules_center", "modules_right"):
            wb[target_zone].append(mod_id)
        mark_dirty()
        rebuild_dnd()
        refresh_preview()

    def attach_drop_target(widget: Gtk.Widget, target_zone: str) -> None:
        dt = Gtk.DropTarget.new(GObject.TYPE_STRING, Gdk.DragAction.MOVE)
        dt.connect("enter", lambda *_a: (widget.add_css_class("dnd-box-hover"), Gdk.DragAction.MOVE)[1])
        dt.connect("leave", lambda *_a: widget.remove_css_class("dnd-box-hover"))

        def on_drop(_t: Gtk.DropTarget, value: str, _x: float, _y: float) -> bool:
            widget.remove_css_class("dnd-box-hover")
            if value:
                move_module(str(value), target_zone)
                return True
            return False

        dt.connect("drop", on_drop)
        widget.add_controller(dt)

    short_labels: dict[str, str] = {
        "hyprland/workspaces": "Workspaces",
        "clock": "Clock",
        "tray": "Tray",
        "custom/keyboard": "Keyboard",
        "network": "Wi-Fi",
        "battery": "Battery",
        "custom/notification": "Alerts",
        "custom/cava": "Cava",
        "custom/nightlight": "Blue Light",
        "power-profiles-daemon": "Power",
    }

    def make_chip(mod_id: str, current_zone: str) -> Gtk.Widget:
        meta = WAYBAR_MODULE_CATALOG.get(mod_id, {"label": mod_id, "icon": "•"})
        chip = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=5)
        chip.add_css_class("dnd-chip")
        chip.set_tooltip_text(meta["label"])

        display_name = short_labels.get(mod_id, meta["label"]) if current_zone != "unused" else meta["label"]
        lbl = Gtk.Label(label=f"{meta['icon']} {display_name}", xalign=0)
        lbl.set_hexpand(True)
        lbl.set_ellipsize(3)
        chip.append(lbl)

        if current_zone != "unused":
            rm_btn = Gtk.Button(icon_name="window-close-symbolic", tooltip_text="Move to Unused Modules")
            rm_btn.add_css_class("flat")
            rm_btn.add_css_class("dnd-chip-btn")
            rm_btn.set_valign(Gtk.Align.CENTER)
            rm_btn.connect("clicked", lambda *_: move_module(mod_id, "unused"))
            chip.append(rm_btn)
        else:
            add_btn = Gtk.Button(icon_name="list-add-symbolic", tooltip_text="Add to Waybar")
            add_btn.add_css_class("flat")
            add_btn.add_css_class("dnd-chip-btn")
            add_btn.set_valign(Gtk.Align.CENTER)
            add_btn.connect("clicked", lambda *_: move_module(mod_id, "modules_right"))
            chip.append(add_btn)

        drag = Gtk.DragSource()
        drag.set_actions(Gdk.DragAction.MOVE)
        drag.connect(
            "prepare",
            lambda _s, _x, _y, mid=mod_id: Gdk.ContentProvider.new_for_value(GObject.Value(GObject.TYPE_STRING, mid)),
        )
        chip.add_controller(drag)
        return chip

    for zone_key, zone_title in (
        ("modules_left", "Left / Top"),
        ("modules_center", "Center"),
        ("modules_right", "Right / Bottom"),
    ):
        col = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        col_lbl = Gtk.Label(label=zone_title, xalign=0.5)
        col_lbl.add_css_class("dim-label")
        col.append(col_lbl)

        drop_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        drop_box.add_css_class("dnd-box")
        drop_box.set_vexpand(True)
        attach_drop_target(drop_box, zone_key)
        col.append(drop_box)

        zones_grid.append(col)
        zone_boxes[zone_key] = drop_box

    attach_drop_target(unused_flow, "unused")
    active_frame.append(zones_grid)

    def rebuild_dnd() -> None:
        for zk, box in zone_boxes.items():
            clear_box(box)
            for mod_id in wb.get(zk, []):
                box.append(make_chip(mod_id, zk))

        clear_box(unused_flow)
        for mod_id in get_unused_waybar_modules(settings):
            unused_flow.append(make_chip(mod_id, "unused"))

    wrapper = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
    wrapper.append(active_frame)
    wrapper.append(unused_frame)

    apply_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
    apply_row.set_halign(Gtk.Align.END)
    apply_btn = Gtk.Button(label="Apply Waybar Changes")
    apply_btn.add_css_class("suggested-action")
    apply_btn.connect("clicked", lambda *_: apply_now())
    apply_row.append(apply_btn)
    wrapper.append(apply_row)

    dnd_group.add(wrapper)
    page.add(dnd_group)

    rebuild_dnd()
    refresh_preview()
    return page
