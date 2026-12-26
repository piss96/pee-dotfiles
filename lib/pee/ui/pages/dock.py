"""Dock settings page: Clean master switch with conditional reveal for Dock Behavior & Pinned Apps."""

from __future__ import annotations

import uuid
from typing import Any, Callable

import gi  # type: ignore

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gtk  # type: ignore

from ..widgets import add_row_icon, make_empty_state, make_segmented_control, make_slider_row


def build_dock_page(
    settings: dict[str, Any],
    mark_dirty: Callable[[], None],
    notify_toast: Callable[[str], None],
    window: Gtk.Window,
) -> Gtk.Widget:
    _ = (notify_toast, window)
    page = Adw.PreferencesPage(title="Dock", icon_name="view-app-grid-symbolic")
    dock = settings["dock"]
    is_on = bool(dock.get("enabled", False))

    # ── Master Toggle ─────────────────────────────────────────────────────────
    master_group = Adw.PreferencesGroup()
    en_sw = Adw.SwitchRow(
        title="Enable Dock",
        subtitle="Optional floating app dock — off by default for a clean workspace",
        active=is_on,
    )
    add_row_icon(en_sw, "view-app-grid-symbolic", accent=True)
    master_group.add(en_sw)
    page.add(master_group)

    # ── Calm Empty State (shown only when Dock is OFF) ────────────────────────
    empty_group = Adw.PreferencesGroup()
    empty_group.add(
        make_empty_state(
            "view-app-grid-symbolic",
            "Dock is turned off",
            "Turn on Enable Dock above to customize position, glass opacity, hover animations, and pinned items.",
        )
    )
    empty_group.set_visible(not is_on)
    page.add(empty_group)

    # ── Behavior Group (shown only when Dock is ON) ───────────────────────────
    beh_group = Adw.PreferencesGroup(title="Layout &amp; Behavior")

    pos_row = Adw.ActionRow(title="Position")
    add_row_icon(pos_row, "view-continuous-symbolic")
    pos_seg = make_segmented_control(
        [("bottom", "Bottom"), ("left", "Left"), ("right", "Right")],
        str(dock.get("position", "bottom")),
        lambda val: (dock.__setitem__("position", val), mark_dirty()),
        compact=True,
    )
    pos_row.add_suffix(pos_seg)
    beh_group.add(pos_row)

    float_sw = Adw.SwitchRow(
        title="Floating Pill",
        subtitle="Rounded capsule slightly lifted from the screen edge",
        active=bool(dock.get("floating", True)),
    )
    add_row_icon(float_sw, "view-restore-symbolic")
    float_sw.connect("notify::active", lambda r, *_: (dock.__setitem__("floating", r.get_active()), mark_dirty()))
    beh_group.add(float_sw)

    auto_sw = Adw.SwitchRow(
        title="Auto-Hide",
        subtitle="Slides away until your cursor reaches the dock edge",
        active=bool(dock.get("autohide", False)),
    )
    add_row_icon(auto_sw, "view-conceal-symbolic")
    auto_sw.connect("notify::active", lambda r, *_: (dock.__setitem__("autohide", r.get_active()), mark_dirty()))
    beh_group.add(auto_sw)

    beh_group.add(
        make_slider_row(
            "Icon Size",
            "Compact default: 36 px",
            24,
            64,
            2,
            int(dock.get("icon_size", 36)),
            lambda v: (dock.__setitem__("icon_size", int(round(v))), mark_dirty()),
            fmt=lambda v: f"{int(round(v))} px",
            icon_name="zoom-in-symbolic",
        )
    )

    beh_group.add(
        make_slider_row(
            "Background Opacity",
            "",
            0.25,
            1.0,
            0.05,
            float(dock.get("transparency", 0.58)),
            lambda v: (dock.__setitem__("transparency", round(v, 2)), mark_dirty()),
            fmt=lambda v: f"{int(round(v * 100))}%",
            icon_name="preferences-color-symbolic",
        )
    )

    anim_exp = Adw.ExpanderRow(title="Animations", subtitle="Hover zoom and click bounce feedback")
    add_row_icon(anim_exp, "media-playback-start-symbolic")
    hover_sw = Adw.SwitchRow(title="Hover Lift &amp; Scale", active=bool(dock.get("hover_animation", True)))
    hover_sw.connect("notify::active", lambda r, *_: (dock.__setitem__("hover_animation", r.get_active()), mark_dirty()))
    anim_exp.add_row(hover_sw)

    click_sw = Adw.SwitchRow(title="Click Bounce", active=bool(dock.get("click_animation", True)))
    click_sw.connect("notify::active", lambda r, *_: (dock.__setitem__("click_animation", r.get_active()), mark_dirty()))
    anim_exp.add_row(click_sw)
    beh_group.add(anim_exp)

    beh_group.set_visible(is_on)
    page.add(beh_group)

    # ── Pinned Dock Items (shown only when Dock is ON) ────────────────────────
    items_group = Adw.PreferencesGroup(
        title="Pinned Items",
        description="You can also hold and drag icons directly on the live dock to reorder.",
    )
    items_list = Gtk.ListBox()
    items_list.set_selection_mode(Gtk.SelectionMode.NONE)
    items_list.add_css_class("boxed-list")

    def rebuild_items() -> None:
        while (child := items_list.get_first_child()) is not None:
            items_list.remove(child)
        items = list(dock.get("items", []))
        for idx, item in enumerate(items):
            row = Adw.ActionRow(
                title=str(item.get("name", "Item")),
                subtitle=str(item.get("exec", "")),
            )
            row.add_prefix(Gtk.Image.new_from_icon_name(str(item.get("icon", "application-x-executable"))))

            up_btn = Gtk.Button(icon_name="go-up-symbolic", tooltip_text="Move Up")
            up_btn.add_css_class("flat")
            up_btn.set_valign(Gtk.Align.CENTER)
            up_btn.set_sensitive(idx > 0)

            def move(i: int, delta: int) -> None:
                arr = list(dock.get("items", []))
                j = i + delta
                if 0 <= j < len(arr):
                    arr[i], arr[j] = arr[j], arr[i]
                    dock["items"] = arr
                    mark_dirty()
                    rebuild_items()

            up_btn.connect("clicked", lambda _b, i=idx: move(i, -1))
            dn_btn = Gtk.Button(icon_name="go-down-symbolic", tooltip_text="Move Down")
            dn_btn.add_css_class("flat")
            dn_btn.set_valign(Gtk.Align.CENTER)
            dn_btn.set_sensitive(idx < len(items) - 1)
            dn_btn.connect("clicked", lambda _b, i=idx: move(i, 1))

            rm_btn = Gtk.Button(icon_name="user-trash-symbolic", tooltip_text="Remove")
            rm_btn.add_css_class("flat")
            rm_btn.set_valign(Gtk.Align.CENTER)

            def remove_at(i: int) -> None:
                arr = list(dock.get("items", []))
                if 0 <= i < len(arr):
                    arr.pop(i)
                    dock["items"] = arr
                    mark_dirty()
                    rebuild_items()

            rm_btn.connect("clicked", lambda _b, i=idx: remove_at(i))
            row.add_suffix(up_btn)
            row.add_suffix(dn_btn)
            row.add_suffix(rm_btn)
            items_list.append(row)

    rebuild_items()
    items_group.add(items_list)

    add_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
    add_box.set_margin_top(10)
    name_e = Gtk.Entry(placeholder_text="Name (e.g. Firefox)")
    exec_e = Gtk.Entry(placeholder_text="Command (e.g. firefox)")
    exec_e.set_hexpand(True)
    kind_dd = Gtk.DropDown.new_from_strings(["app", "shortcut", "clipboard"])
    add_btn = Gtk.Button(label="Add")
    add_btn.add_css_class("suggested-action")

    def on_add(_b: Gtk.Button) -> None:
        kind = ["app", "shortcut", "clipboard"][kind_dd.get_selected()]
        name = name_e.get_text().strip() or ("Clipboard" if kind == "clipboard" else "")
        cmd = exec_e.get_text().strip() or ("pee-launcher --tab clipboard" if kind == "clipboard" else "")
        if not name or not cmd:
            return
        icon = "edit-paste" if kind == "clipboard" else ("emblem-symbolic-link" if kind == "shortcut" else "application-x-executable")
        dock.setdefault("items", []).append(
            {"id": str(uuid.uuid4())[:8], "type": kind, "name": name, "icon": icon, "exec": cmd}
        )
        name_e.set_text("")
        exec_e.set_text("")
        mark_dirty()
        rebuild_items()

    add_btn.connect("clicked", on_add)
    add_box.append(name_e)
    add_box.append(exec_e)
    add_box.append(kind_dd)
    add_box.append(add_btn)
    items_group.add(add_box)
    items_group.set_visible(is_on)
    page.add(items_group)

    def on_toggle_dock(row: Adw.SwitchRow, _p: Any) -> None:
        active = row.get_active()
        dock["enabled"] = active
        empty_group.set_visible(not active)
        beh_group.set_visible(active)
        items_group.set_visible(active)
        mark_dirty()

    en_sw.connect("notify::active", on_toggle_dock)
    return page
