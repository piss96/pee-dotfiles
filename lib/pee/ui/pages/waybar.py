"""Bar (Waybar) settings page: Pinned Live Caelestia Preview + 2 clean tabs (Style & Position | Modules)."""

from __future__ import annotations

import copy
import threading
from typing import Any, Callable

import gi  # type: ignore

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gdk, GLib, GObject, Gtk  # type: ignore

from ...settings import WAYBAR_MODULE_CATALOG, get_unused_waybar_modules, save_settings
from ..theme import load_css
from ..widgets import add_row_icon, make_page_tabs, make_segmented_control, make_slider_row


def build_waybar_page(
    settings: dict[str, Any],
    mark_dirty: Callable[[], None],
    notify_toast: Callable[[str], None],
    apply_now: Callable[[], None],
    window: Gtk.Window,
) -> Gtk.Widget:
    _ = (notify_toast, apply_now)
    wb = settings["waybar"]

    # Debounced background live refresh so every Bar setting change (style, position,
    # opacity, height, workspaces, or module rearranging) updates the real Waybar live.
    live_lock = threading.Lock()
    live_timer: list[int | None] = [None]
    pending_hypr = [False]

    def _run_live_apply(snap: dict[str, Any], sync_hypr: bool) -> None:
        from ...generators import apply_waybar_live

        with live_lock:
            try:
                save_settings(snap)
                apply_waybar_live(snap, sync_hypr=sync_hypr)
            except Exception:
                pass

    def _flush_live_refresh() -> bool:
        live_timer[0] = None
        sync_hypr = pending_hypr[0]
        pending_hypr[0] = False
        snap = copy.deepcopy(settings)
        threading.Thread(target=_run_live_apply, args=(snap, sync_hypr), daemon=False).start()
        return False

    def schedule_live_refresh(*, sync_hypr: bool = False) -> None:
        if sync_hypr:
            pending_hypr[0] = True
        if live_timer[0] is not None:
            try:
                GLib.source_remove(live_timer[0])
            except Exception:
                pass
            live_timer[0] = None
        live_timer[0] = GLib.timeout_add(250, _flush_live_refresh)

    def _on_window_close(*_a: Any) -> bool:
        if live_timer[0] is not None:
            try:
                GLib.source_remove(live_timer[0])
            except Exception:
                pass
            _flush_live_refresh()
        return False

    window.connect("close-request", _on_window_close)

    root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
    root.set_vexpand(True)
    root.set_hexpand(True)

    # ── Pinned Live Caelestia Waybar Showcase Preview ─────────────────────────
    preview_clamp = Adw.Clamp(maximum_size=740, tightening_threshold=560)
    preview_clamp.set_margin_start(18)
    preview_clamp.set_margin_end(18)
    preview_clamp.set_margin_top(6)
    preview_clamp.set_margin_bottom(8)

    stage = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
    stage.add_css_class("waybar-showcase-stage")

    desktop_canvas = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
    desktop_canvas.set_size_request(-1, 86)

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
    preview_clamp.set_child(stage)
    root.append(preview_clamp)

    def clear_box(box: Gtk.Widget) -> None:
        while (child := box.get_first_child()) is not None:
            box.remove(child)

    def refresh_preview() -> None:
        pos = str(wb.get("position", "top"))
        is_vert = pos in ("left", "right")
        mode = str(wb.get("mode", "float"))
        is_float = mode in ("float", "autohide-float")
        is_auto = mode in ("autohide-float", "autohide-fill")
        alpha = float(wb.get("transparency", 0.78))
        max_ws = int(wb.get("max_workspaces", 8))

        bar_preview.set_orientation(Gtk.Orientation.VERTICAL if is_vert else Gtk.Orientation.HORIZONTAL)
        for zbox in (preview_left, preview_center, preview_right):
            zbox.set_orientation(Gtk.Orientation.VERTICAL if is_vert else Gtk.Orientation.HORIZONTAL)

        if pos == "bottom":
            bar_preview.set_halign(Gtk.Align.FILL)
            bar_preview.set_valign(Gtk.Align.END)
        elif pos == "left":
            bar_preview.set_halign(Gtk.Align.START)
            bar_preview.set_valign(Gtk.Align.FILL)
        elif pos == "right":
            bar_preview.set_halign(Gtk.Align.END)
            bar_preview.set_valign(Gtk.Align.FILL)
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
            f".waybar-showcase-bar {{ background-color: rgba(18, 19, 28, {alpha:.2f}); }}",
        )
        mode_caption.set_label(
            f"{pos.title()}  •  {'Floating' if is_float else 'Full Width'}"
            f"{'  •  Autohide' if is_auto else ''}  •  {int(alpha * 100)}% opacity  •  {max_ws} workspaces"
        )

        for container, zone_key in (
            (preview_left, "modules_left"),
            (preview_center, "modules_center"),
            (preview_right, "modules_right"),
        ):
            clear_box(container)
            mods = list(wb.get(zone_key, []))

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

    # ── Tab 1: Style & Layout ─────────────────────────────────────────────────
    tab_style = Adw.PreferencesPage(title="Style & Layout", icon_name="preferences-desktop-display-symbolic")
    style_group = Adw.PreferencesGroup()

    pos_row = Adw.ActionRow(title="Position", subtitle="Attach bar to any edge of your display")
    add_row_icon(pos_row, "view-continuous-symbolic", accent=True)
    pos_seg = make_segmented_control(
        [("top", "Top"), ("bottom", "Bottom"), ("left", "Left"), ("right", "Right")],
        str(wb.get("position", "top")),
        lambda val: (wb.__setitem__("position", val), mark_dirty(), refresh_preview(), schedule_live_refresh(sync_hypr=True)),
        compact=True,
    )
    pos_row.add_suffix(pos_seg)
    style_group.add(pos_row)

    cur_mode = str(wb.get("mode", "float"))
    mode_state = {
        "style": "float" if cur_mode in ("float", "autohide-float") else "fill",
        "autohide": cur_mode in ("autohide-float", "autohide-fill"),
    }

    def _sync_mode() -> None:
        wb["mode"] = f"autohide-{mode_state['style']}" if mode_state["autohide"] else mode_state["style"]
        mark_dirty()
        refresh_preview()
        schedule_live_refresh()

    beh_row = Adw.ActionRow(title="Bar Style", subtitle="Floating capsule or full-width edge bar")
    add_row_icon(beh_row, "view-restore-symbolic")
    beh_seg = make_segmented_control(
        [("float", "Floating"), ("fill", "Full Width")],
        mode_state["style"],
        lambda val: (mode_state.__setitem__("style", val), _sync_mode()),
        compact=True,
    )
    beh_row.add_suffix(beh_seg)
    style_group.add(beh_row)

    auto_sw = Adw.SwitchRow(
        title="Auto-Hide Bar",
        subtitle="Hides until your cursor touches the bar edge",
        active=mode_state["autohide"],
    )
    add_row_icon(auto_sw, "view-conceal-symbolic")
    auto_sw.connect("notify::active", lambda r, *_: (mode_state.__setitem__("autohide", r.get_active()), _sync_mode()))
    style_group.add(auto_sw)

    style_group.add(
        make_slider_row(
            "Background Opacity",
            "Lower values reveal more blur behind the bar",
            0.25,
            1.0,
            0.05,
            float(wb.get("transparency", 0.78)),
            lambda v: (wb.__setitem__("transparency", round(v, 2)), mark_dirty(), refresh_preview(), schedule_live_refresh()),
            fmt=lambda v: f"{int(round(v * 100))}%",
            icon_name="preferences-color-symbolic",
        )
    )

    style_group.add(
        make_slider_row(
            "Bar Height",
            "Slim default is 26 px",
            22,
            44,
            1,
            int(wb.get("height", 26)),
            lambda v: (wb.__setitem__("height", int(round(v))), mark_dirty(), refresh_preview(), schedule_live_refresh()),
            fmt=lambda v: f"{int(round(v))} px",
            icon_name="zoom-fit-best-symbolic",
        )
    )

    style_group.add(
        make_slider_row(
            "Workspaces",
            "Syncs Super + 1..0 binds in Hyprland",
            1,
            10,
            1,
            int(wb.get("max_workspaces", 8)),
            lambda v: (wb.__setitem__("max_workspaces", int(round(v))), mark_dirty(), refresh_preview(), schedule_live_refresh(sync_hypr=True)),
            fmt=lambda v: f"{int(round(v))}",
            icon_name="view-grid-symbolic",
        )
    )
    tab_style.add(style_group)

    # ── Tab 2: Drag & Drop Module Builder ─────────────────────────────────────
    tab_mods = Adw.PreferencesPage(title="Modules", icon_name="view-app-grid-symbolic")
    dnd_group = Adw.PreferencesGroup(
        description="Drag modules onto any zone or directly onto another module to reorder live.",
    )

    active_frame = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
    active_frame.add_css_class("pee-card")
    active_hdr = Gtk.Label(label="Active Bar Zones", xalign=0)
    active_hdr.add_css_class("heading")
    active_frame.append(active_hdr)

    zones_grid = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
    zones_grid.set_homogeneous(True)

    unused_frame = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
    unused_frame.add_css_class("pee-card")
    unused_hdr = Gtk.Label(label="Available Modules", xalign=0)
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

    def move_module(mod_id: str, target_zone: str, insert_index: int | None = None) -> None:
        if mod_id not in WAYBAR_MODULE_CATALOG:
            return
        old_idx: int | None = None
        if target_zone in ("modules_left", "modules_center", "modules_right"):
            cur_list = list(wb.get(target_zone, []))
            if mod_id in cur_list:
                old_idx = cur_list.index(mod_id)

        for zk in ("modules_left", "modules_center", "modules_right"):
            wb[zk] = [m for m in wb.get(zk, []) if m != mod_id]

        if target_zone in ("modules_left", "modules_center", "modules_right"):
            dest = wb[target_zone]
            if insert_index is None:
                dest.append(mod_id)
            else:
                adj = insert_index - 1 if (old_idx is not None and old_idx < insert_index) else insert_index
                adj = max(0, min(len(dest), adj))
                dest.insert(adj, mod_id)

        mark_dirty()
        rebuild_dnd()
        refresh_preview()
        schedule_live_refresh()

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
        "custom/cpupower": "CPU Power",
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
            rm_btn = Gtk.Button(icon_name="window-close-symbolic", tooltip_text="Remove from Bar")
            rm_btn.add_css_class("flat")
            rm_btn.add_css_class("dnd-chip-btn")
            rm_btn.set_valign(Gtk.Align.CENTER)
            rm_btn.connect("clicked", lambda *_: move_module(mod_id, "unused"))
            chip.append(rm_btn)

            # Allow dropping another module directly onto this chip for exact slot reordering
            chip_dt = Gtk.DropTarget.new(GObject.TYPE_STRING, Gdk.DragAction.MOVE)
            chip_dt.connect("enter", lambda *_a: (chip.add_css_class("dnd-box-hover"), Gdk.DragAction.MOVE)[1])
            chip_dt.connect("leave", lambda *_a: chip.remove_css_class("dnd-box-hover"))

            def on_chip_drop(_t: Gtk.DropTarget, value: str, _x: float, y: float, target_id: str = mod_id, tz: str = current_zone) -> bool:
                chip.remove_css_class("dnd-box-hover")
                dragged = str(value or "")
                if not dragged or dragged == target_id:
                    return False
                cur_items = list(wb.get(tz, []))
                if target_id not in cur_items:
                    move_module(dragged, tz)
                    return True
                idx = cur_items.index(target_id)
                h = max(1, chip.get_height())
                if y > h * 0.5:
                    idx += 1
                move_module(dragged, tz, insert_index=idx)
                return True

            chip_dt.connect("drop", on_chip_drop)
            chip.add_controller(chip_dt)
        else:
            add_btn = Gtk.Button(icon_name="list-add-symbolic", tooltip_text="Add to Bar")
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
    dnd_group.add(wrapper)
    tab_mods.add(dnd_group)

    rebuild_dnd()
    refresh_preview()

    tabs = make_page_tabs(
        [
            ("style", "Style & Position", "preferences-desktop-display-symbolic", tab_style),
            ("modules", "Modules", "view-app-grid-symbolic", tab_mods),
        ],
        initial_tab="style",
    )
    root.append(tabs)
    return root
