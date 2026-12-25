"""Dock settings page: On/Off, Floating/Edge, Autohide, Animations, and Drag/Reorder Items."""

from __future__ import annotations

import uuid
from typing import Any, Callable

import gi  # type: ignore

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gtk  # type: ignore


def build_dock_page(
    settings: dict[str, Any],
    mark_dirty: Callable[[], None],
    notify_toast: Callable[[str], None],
    window: Gtk.Window,
) -> Gtk.Widget:
    page = Adw.PreferencesPage(title="Dock", icon_name="view-grid-symbolic")
    dock = settings["dock"]

    # ── 1. Dock Behavior ──────────────────────────────────────────────────────
    beh_group = Adw.PreferencesGroup(
        title="Dock Behavior",
        description="Custom low-RAM GTK4 layer-shell dock. You can also drag apps, shortcuts, or clipboard items directly onto the live dock and hold-and-drag to rearrange.",
    )

    en_sw = Adw.SwitchRow(title="Enable Dock", active=bool(dock.get("enabled", False)))
    en_sw.connect("notify::active", lambda r, *_: (dock.__setitem__("enabled", r.get_active()), mark_dirty()))
    beh_group.add(en_sw)

    float_sw = Adw.SwitchRow(
        title="Floating Dock",
        subtitle="Rounded floating pill vs docked flush against the screen edge",
        active=bool(dock.get("floating", True)),
    )
    float_sw.connect("notify::active", lambda r, *_: (dock.__setitem__("floating", r.get_active()), mark_dirty()))
    beh_group.add(float_sw)

    auto_sw = Adw.SwitchRow(
        title="Autohide Dock",
        subtitle="Hides automatically until your cursor touches the dock edge",
        active=bool(dock.get("autohide", False)),
    )
    auto_sw.connect("notify::active", lambda r, *_: (dock.__setitem__("autohide", r.get_active()), mark_dirty()))
    beh_group.add(auto_sw)

    pos_vals = ["bottom", "left", "right"]
    pos_row = Adw.ComboRow(title="Screen Position", model=Gtk.StringList.new(["Bottom", "Left", "Right"]))
    cur_pos = str(dock.get("position", "bottom"))
    pos_row.set_selected(pos_vals.index(cur_pos) if cur_pos in pos_vals else 0)
    pos_row.connect("notify::selected", lambda r, *_: (dock.__setitem__("position", pos_vals[r.get_selected()]), mark_dirty()))
    beh_group.add(pos_row)

    size_adj = Gtk.Adjustment(value=int(dock.get("icon_size", 42)), lower=28, upper=72, step_increment=2)
    size_row = Adw.SpinRow(title="Icon Size (px)", adjustment=size_adj)
    size_row.connect("notify::value", lambda r, *_: (dock.__setitem__("icon_size", int(r.get_value())), mark_dirty()))
    beh_group.add(size_row)

    dock_alpha_row = Adw.ActionRow(title="Dock Background Opacity", subtitle="Lower = more transparent obsidian glass")
    dock_alpha_scale = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, 0.25, 1.0, 0.05)
    dock_alpha_scale.set_size_request(145, -1)
    dock_alpha_scale.set_digits(2)
    dock_alpha_scale.set_draw_value(True)
    dock_alpha_scale.set_valign(Gtk.Align.CENTER)
    dock_alpha_scale.set_value(float(dock.get("transparency", 0.58)))
    dock_alpha_scale.connect("value-changed", lambda s: (dock.__setitem__("transparency", round(s.get_value(), 2)), mark_dirty()))
    dock_alpha_row.add_suffix(dock_alpha_scale)
    beh_group.add(dock_alpha_row)

    hover_sw = Adw.SwitchRow(
        title="Hover Lift & Scale Animation",
        active=bool(dock.get("hover_animation", True)),
    )
    hover_sw.connect("notify::active", lambda r, *_: (dock.__setitem__("hover_animation", r.get_active()), mark_dirty()))
    beh_group.add(hover_sw)

    click_sw = Adw.SwitchRow(
        title="Click Bounce Animation",
        active=bool(dock.get("click_animation", True)),
    )
    click_sw.connect("notify::active", lambda r, *_: (dock.__setitem__("click_animation", r.get_active()), mark_dirty()))
    beh_group.add(click_sw)
    page.add(beh_group)

    # ── 2. Dock Items (Apps, Clipboard History, Custom Shortcuts) ─────────────
    items_group = Adw.PreferencesGroup(
        title="Pinned Dock Items",
        description="The dock automatically expands as items are added. Reorder here or hold-and-drag directly on the dock.",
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
                subtitle=f"[{item.get('type', 'app')}]  {item.get('exec', '')}",
            )
            row.add_prefix(Gtk.Image.new_from_icon_name(str(item.get("icon", "application-x-executable"))))

            up_btn = Gtk.Button(icon_name="go-up-symbolic", tooltip_text="Move Left/Up")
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
            dn_btn = Gtk.Button(icon_name="go-down-symbolic", tooltip_text="Move Right/Down")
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

    # Add custom shortcut / app / clipboard widget form
    add_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
    add_box.set_margin_top(10)
    name_e = Gtk.Entry(placeholder_text="Label (e.g. Firefox)")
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
    page.add(items_group)

    return page
