"""Custom minimalist GTK4 layer-shell Dock with Float/Autohide, Hover/Click animations, Drop-to-Add & Hold-and-Drag Reorder."""

from __future__ import annotations

import configparser
import ctypes
import json
import shlex
import shutil
import subprocess
import urllib.parse
import uuid
from pathlib import Path
from typing import Any

# Preload libgtk4-layer-shell BEFORE importing Gtk so Wayland layer-shell initializes cleanly
_LAYER_SHELL_LOADED = False
for _lib in ("libgtk4-layer-shell.so.0", "libgtk4-layer-shell.so"):
    try:
        ctypes.CDLL(_lib, mode=ctypes.RTLD_GLOBAL)
        _LAYER_SHELL_LOADED = True
        break
    except OSError:
        continue

import gi  # type: ignore

gi.require_version("Gtk", "4.0")
from gi.repository import Gdk, Gio, GLib, GObject, Gtk  # type: ignore

Gtk4LayerShell: Any = None
if _LAYER_SHELL_LOADED:
    try:
        gi.require_version("Gtk4LayerShell", "1.0")
        from gi.repository import Gtk4LayerShell as _LS  # type: ignore

        Gtk4LayerShell = _LS
    except Exception:
        Gtk4LayerShell = None

from ..settings import load_settings, save_settings
from .theme import apply_css, load_css


def _parse_dropped_uri(uri_or_text: str) -> dict[str, Any] | None:
    """Turn a dropped .desktop file, file path, URL, or clipboard snippet into a Dock item."""
    raw = uri_or_text.strip().splitlines()[0].strip()
    if not raw:
        return None

    if raw.startswith("file://"):
        fpath = Path(urllib.parse.unquote(raw[7:]))
        if fpath.suffix == ".desktop" and fpath.is_file():
            cp = configparser.ConfigParser(interpolation=None)
            try:
                cp.read(fpath, encoding="utf-8")
                sec = cp["Desktop Entry"]
                name = sec.get("Name", fpath.stem)
                icon = sec.get("Icon", "application-x-executable")
                exec_cmd = " ".join(t for t in shlex.split(sec.get("Exec", "")) if not t.startswith("%"))
                if exec_cmd:
                    return {"id": str(uuid.uuid4())[:8], "type": "app", "name": name, "icon": icon, "exec": exec_cmd}
            except Exception:
                pass
        return {
            "id": str(uuid.uuid4())[:8],
            "type": "shortcut",
            "name": fpath.name,
            "icon": "folder" if fpath.is_dir() else "text-x-generic",
            "exec": f"xdg-open {shlex.quote(str(fpath))}",
        }

    if raw.startswith(("http://", "https://")):
        return {
            "id": str(uuid.uuid4())[:8],
            "type": "shortcut",
            "name": raw.split("//", 1)[1][:18],
            "icon": "web-browser",
            "exec": f"xdg-open {shlex.quote(raw)}",
        }

    # Plain text / clipboard item dropped onto dock -> copies it back to clipboard on click!
    return {
        "id": str(uuid.uuid4())[:8],
        "type": "clipboard",
        "name": raw[:18],
        "icon": "edit-paste-symbolic",
        "exec": f"bash -c {shlex.quote(f'printf %s {shlex.quote(raw)} | wl-copy')}",
    }


def _running_classes() -> set[str]:
    if not shutil.which("hyprctl"):
        return set()
    try:
        out = subprocess.check_output(["hyprctl", "clients", "-j"], text=True, stderr=subprocess.DEVNULL, timeout=2)
        return {str(c.get("class") or "").lower() for c in json.loads(out) if isinstance(c, dict)}
    except Exception:
        return set()


class PeeDockApp(Gtk.Application):
    def __init__(self) -> None:
        super().__init__(application_id="dev.piss96.pee.Dock")
        self.settings = load_settings()
        self.hide_timer: int | None = None
        self.bar_box: Gtk.Box | None = None
        self.items_box: Gtk.Box | None = None
        self.revealer: Gtk.Revealer | None = None

    def do_activate(self) -> None:
        dock_cfg = self.settings.get("dock", {})
        pos = str(dock_cfg.get("position", "bottom"))
        floating = bool(dock_cfg.get("floating", True))
        autohide = bool(dock_cfg.get("autohide", False))
        alpha = float(dock_cfg.get("transparency", 0.82))
        vertical = pos in ("left", "right")

        win = Gtk.ApplicationWindow(application=self, title="pee-dock")
        win.add_css_class("dock-window")
        apply_css(win.get_display())

        if Gtk4LayerShell is not None:
            Gtk4LayerShell.init_for_window(win)
            Gtk4LayerShell.set_layer(win, Gtk4LayerShell.Layer.TOP)
            Gtk4LayerShell.set_namespace(win, "pee-dock")
            edge_map = {
                "bottom": Gtk4LayerShell.Edge.BOTTOM,
                "left": Gtk4LayerShell.Edge.LEFT,
                "right": Gtk4LayerShell.Edge.RIGHT,
            }
            edge = edge_map.get(pos, Gtk4LayerShell.Edge.BOTTOM)
            Gtk4LayerShell.set_anchor(win, edge, True)
            if autohide:
                Gtk4LayerShell.set_exclusive_zone(win, 0)
            else:
                Gtk4LayerShell.auto_exclusive_zone_enable(win)

        # Outer container provides thin hover strip when autohide is active
        outer = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL if vertical else Gtk.Orientation.VERTICAL, spacing=0)
        outer.set_halign(Gtk.Align.CENTER)
        outer.set_valign(Gtk.Align.CENTER)

        revealer = Gtk.Revealer()
        revealer.set_transition_duration(180)
        revealer.set_transition_type(
            Gtk.RevealerTransitionType.SLIDE_UP
            if pos == "bottom"
            else (Gtk.RevealerTransitionType.SLIDE_RIGHT if pos == "left" else Gtk.RevealerTransitionType.SLIDE_LEFT)
        )
        revealer.set_reveal_child(not autohide)
        self.revealer = revealer

        bar_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL if vertical else Gtk.Orientation.HORIZONTAL, spacing=6)
        bar_box.add_css_class("dock-bar")
        bar_box.add_css_class("dock-float" if floating else "dock-edge")
        bar_css = Gtk.CssProvider()
        load_css(bar_css, f".dock-bar {{ background-color: rgba(18, 19, 26, {alpha:.2f}); }}")
        bar_box.get_style_context().add_provider(bar_css, Gtk.STYLE_PROVIDER_PRIORITY_USER)
        self.bar_box = bar_box

        items_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL if vertical else Gtk.Orientation.HORIZONTAL, spacing=4)
        self.items_box = items_box
        bar_box.append(items_box)
        revealer.set_child(bar_box)

        # Tiny 4px trigger strip for autohide reveal
        sensor = Gtk.Box()
        sensor.set_size_request(6 if vertical else 240, 240 if vertical else 4)
        if pos == "right":
            outer.append(revealer)
            outer.append(sensor)
        elif pos == "left":
            outer.append(sensor)
            outer.append(revealer)
        else:
            outer.append(revealer)
            outer.append(sensor)

        if autohide:
            delay_ms = int(dock_cfg.get("autohide_delay_ms", 400))
            motion = Gtk.EventControllerMotion()

            def on_enter(*_a: Any) -> None:
                if self.hide_timer:
                    GLib.source_remove(self.hide_timer)
                    self.hide_timer = None
                revealer.set_reveal_child(True)

            def on_leave(*_a: Any) -> None:
                if self.hide_timer:
                    GLib.source_remove(self.hide_timer)
                self.hide_timer = GLib.timeout_add(delay_ms, lambda: (revealer.set_reveal_child(False), setattr(self, "hide_timer", None), False)[2])

            motion.connect("enter", on_enter)
            motion.connect("leave", on_leave)
            outer.add_controller(motion)

        # Drop-onto-dock target (accept external files, .desktop apps, URLs, or clipboard text!)
        bar_drop = Gtk.DropTarget.new(GObject.TYPE_STRING, Gdk.DragAction.COPY | Gdk.DragAction.MOVE)

        def on_bar_drop(_t: Gtk.DropTarget, val: str, _x: float, _y: float) -> bool:
            if not val or val.startswith("pee-dock-item:"):
                return False
            new_item = _parse_dropped_uri(val)
            if new_item:
                self.settings["dock"].setdefault("items", []).append(new_item)
                save_settings(self.settings)
                self._rebuild_items()
                return True
            return False

        bar_drop.connect("drop", on_bar_drop)
        bar_box.add_controller(bar_drop)

        self._rebuild_items()

        # Lightweight active-dot refresh every 4 seconds
        GLib.timeout_add_seconds(4, lambda: (self._rebuild_items(), True)[1])

        win.set_child(outer)
        win.present()

    def _reorder_items(self, src_id: str, dst_id: str) -> None:
        items = list(self.settings.get("dock", {}).get("items", []))
        src_idx = next((i for i, it in enumerate(items) if it.get("id") == src_id), None)
        dst_idx = next((i for i, it in enumerate(items) if it.get("id") == dst_id), None)
        if src_idx is None or dst_idx is None or src_idx == dst_idx:
            return
        moved = items.pop(src_idx)
        items.insert(dst_idx, moved)
        self.settings["dock"]["items"] = items
        save_settings(self.settings)
        self._rebuild_items()

    def _remove_item(self, item_id: str) -> None:
        items = [it for it in self.settings.get("dock", {}).get("items", []) if it.get("id") != item_id]
        self.settings["dock"]["items"] = items
        save_settings(self.settings)
        self._rebuild_items()

    def _launch_item(self, btn: Gtk.Button, item: dict[str, Any]) -> None:
        if self.settings.get("dock", {}).get("click_animation", True):
            btn.add_css_class("dock-item-clicked")
            GLib.timeout_add(160, lambda: (btn.remove_css_class("dock-item-clicked"), False)[1])
        cmd = str(item.get("exec", "")).strip()
        if not cmd:
            return
        if shutil.which("hyprctl") and not cmd.startswith("bash "):
            subprocess.Popen(["hyprctl", "dispatch", f"hl.dsp.exec_cmd({json.dumps(cmd)})"])
        else:
            subprocess.Popen(shlex.split(cmd), start_new_session=True)

    def _rebuild_items(self) -> None:
        if self.items_box is None:
            return
        while (child := self.items_box.get_first_child()) is not None:
            self.items_box.remove(child)

        dock_cfg = self.settings.get("dock", {})
        icon_size = int(dock_cfg.get("icon_size", 42))
        hover_anim = bool(dock_cfg.get("hover_animation", True))
        running = _running_classes()

        for item in dock_cfg.get("items", []):
            item_id = str(item.get("id", ""))
            name = str(item.get("name", "App"))
            icon_name = str(item.get("icon", "application-x-executable"))
            exec_str = str(item.get("exec", "")).lower()

            btn = Gtk.Button(tooltip_text=f"{name}\nHold & drag to rearrange • Right-click to unpin")
            btn.add_css_class("flat")
            btn.add_css_class("dock-item")
            if hover_anim:
                btn.add_css_class("dock-item-hoverable")

            inner = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=3)
            inner.set_halign(Gtk.Align.CENTER)

            if Path(icon_name).is_file():
                img = Gtk.Image.new_from_file(icon_name)
            else:
                img = Gtk.Image.new_from_icon_name(icon_name)
            img.set_pixel_size(icon_size)
            inner.append(img)

            # Subtle indicator dot if this app appears running in Hyprland
            is_running = any(cls and (cls in exec_str or cls in name.lower()) for cls in running)
            dot = Gtk.Box()
            dot.set_halign(Gtk.Align.CENTER)
            if is_running:
                dot.add_css_class("dock-dot")
            else:
                dot.set_size_request(5, 5)
            inner.append(dot)

            btn.set_child(inner)
            btn.connect("clicked", lambda b, it=item: self._launch_item(b, it))

            # Right-click to unpin item cleanly
            rclick = Gtk.GestureClick(button=3)
            rclick.connect("pressed", lambda _g, _n, _x, _y, iid=item_id: self._remove_item(iid))
            btn.add_controller(rclick)

            # Hold & drag source for reordering
            drag = Gtk.DragSource()
            drag.set_actions(Gdk.DragAction.MOVE)
            drag.connect(
                "prepare",
                lambda _s, _x, _y, iid=item_id: Gdk.ContentProvider.new_for_value(
                    GObject.Value(GObject.TYPE_STRING, f"pee-dock-item:{iid}")
                ),
            )
            btn.add_controller(drag)

            # Drop target on each item to reorder (or drop external item right here!)
            drop = Gtk.DropTarget.new(GObject.TYPE_STRING, Gdk.DragAction.MOVE | Gdk.DragAction.COPY)

            def on_item_drop(_t: Gtk.DropTarget, val: str, _x: float, _y: float, target_id: str = item_id) -> bool:
                if val and val.startswith("pee-dock-item:"):
                    self._reorder_items(val.split(":", 1)[1], target_id)
                    return True
                return False

            drop.connect("drop", on_item_drop)
            btn.add_controller(drop)

            self.items_box.append(btn)


def launch_dock(only_if_enabled: bool = False) -> int:
    if only_if_enabled and not load_settings().get("dock", {}).get("enabled", True):
        return 0
    return PeeDockApp().run(None)
