"""Custom flagship GTK4 layer-shell Dock with Float/Autohide, Hover/Click animations, Context Menu, Drop-to-Add & Hold-and-Drag Reorder."""

from __future__ import annotations

import configparser
import json
import os
import shlex
import shutil
import subprocess
import urllib.parse
import uuid
from pathlib import Path
from typing import Any

from ..paths import DOCK_PID_FILE, ensure_dirs
from ..settings import load_settings, save_settings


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
                exec_tokens = [t for t in shlex.split(sec.get("Exec", "")) if not (t.startswith("%") and len(t) == 2)]
                exec_cmd = shlex.join(t.replace("%%", "%") for t in exec_tokens)
                if exec_cmd:
                    return {
                        "id": str(uuid.uuid4())[:8],
                        "type": "app",
                        "name": name,
                        "icon": icon,
                        "exec": exec_cmd,
                        "terminal": sec.get("Terminal", "false").lower() == "true",
                        "workdir": sec.get("Path", "").strip(),
                    }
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


def _item_is_running(item: dict[str, Any], running: set[str]) -> bool:
    exec_str = str(item.get("exec", "")).lower()
    name = str(item.get("name", "")).lower()
    return any(cls and (cls in exec_str or cls in name) for cls in running)


def launch_dock(only_if_enabled: bool = False) -> int:
    settings = load_settings()
    if only_if_enabled and not settings.get("dock", {}).get("enabled", False):
        return 0

    from .layer_shell import is_layer_shell_available, load_layer_shell
    from .theme import apply_css, load_css, resolve_icon_name

    Gtk4LayerShell = load_layer_shell()

    import gi  # type: ignore

    gi.require_version("Gtk", "4.0")
    from gi.repository import Gdk, GLib, GObject, Gtk  # type: ignore

    ensure_dirs()
    try:
        DOCK_PID_FILE.write_text(str(os.getpid()), encoding="utf-8")
    except OSError:
        pass

    class PeeDockApp(Gtk.Application):
        def __init__(self) -> None:
            super().__init__(application_id="dev.piss96.pee.Dock")
            self.settings = settings
            self.hide_timer: int | None = None
            self.bar_box: Gtk.Box | None = None
            self.items_box: Gtk.Box | None = None
            self.revealer: Gtk.Revealer | None = None
            self._display: Any = None
            self._dot_entries: list[tuple[dict[str, Any], Gtk.Box]] = []

        def do_activate(self) -> None:
            dock_cfg = self.settings.get("dock", {})
            accent = str(self.settings.get("home", {}).get("accent_color", "#89b4fa"))
            pos = str(dock_cfg.get("position", "bottom"))
            if pos not in ("bottom", "left", "right"):
                pos = "bottom"
            floating = bool(dock_cfg.get("floating", True))
            autohide = bool(dock_cfg.get("autohide", False))
            alpha = max(0.35, min(0.98, float(dock_cfg.get("transparency", 0.82))))
            vertical = pos in ("left", "right")

            win = Gtk.ApplicationWindow(application=self, title="pee-dock")
            use_ls = is_layer_shell_available(Gtk4LayerShell)
            if use_ls and Gtk4LayerShell is not None:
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
                Gtk4LayerShell.set_margin(win, edge, 6 if floating else 0)
                if autohide:
                    Gtk4LayerShell.set_exclusive_zone(win, 0)
                else:
                    Gtk4LayerShell.auto_exclusive_zone_enable(win)

            win.add_css_class("dock-window")
            win.set_decorated(False)
            win.set_resizable(False)
            self._display = win.get_display()
            apply_css(self._display, accent)

            outer = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL if vertical else Gtk.Orientation.VERTICAL, spacing=0)
            if pos == "left":
                outer.set_halign(Gtk.Align.START)
                outer.set_valign(Gtk.Align.CENTER)
            elif pos == "right":
                outer.set_halign(Gtk.Align.END)
                outer.set_valign(Gtk.Align.CENTER)
            else:
                outer.set_halign(Gtk.Align.CENTER)
                outer.set_valign(Gtk.Align.END)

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
            load_css(bar_css, f".dock-bar {{ background-color: rgba(16, 18, 26, {alpha:.2f}); }}")
            bar_box.get_style_context().add_provider(bar_css, Gtk.STYLE_PROVIDER_PRIORITY_USER)
            self.bar_box = bar_box

            items_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL if vertical else Gtk.Orientation.HORIZONTAL, spacing=4)
            self.items_box = items_box
            bar_box.append(items_box)
            revealer.set_child(bar_box)

            # Tiny edge trigger strip only when autohide is enabled
            if autohide:
                sensor = Gtk.Box()
                sensor.set_size_request(6 if vertical else 260, 260 if vertical else 4)
                if pos == "left":
                    outer.append(sensor)
                    outer.append(revealer)
                else:
                    outer.append(revealer)
                    outer.append(sensor)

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
                    self.hide_timer = GLib.timeout_add(
                        delay_ms,
                        lambda: (revealer.set_reveal_child(False), setattr(self, "hide_timer", None), False)[2],
                    )

                motion.connect("enter", on_enter)
                motion.connect("leave", on_leave)
                outer.add_controller(motion)
            else:
                outer.append(revealer)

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

            # Non-destructive running-indicator refresh (never breaks hover or drag gestures!)
            GLib.timeout_add_seconds(4, self._refresh_running_dots)

            win.set_child(outer)
            win.present()

        def _refresh_running_dots(self) -> bool:
            running = _running_classes()
            for item, dot in self._dot_entries:
                if _item_is_running(item, running):
                    dot.remove_css_class("dock-dot-idle")
                    dot.add_css_class("dock-dot")
                else:
                    dot.remove_css_class("dock-dot")
                    dot.add_css_class("dock-dot-idle")
            return True

        def _move_item(self, item_id: str, delta: int) -> None:
            items = list(self.settings.get("dock", {}).get("items", []))
            idx = next((i for i, it in enumerate(items) if it.get("id") == item_id), None)
            if idx is None:
                return
            dst = max(0, min(len(items) - 1, idx + delta))
            if dst == idx:
                return
            moved = items.pop(idx)
            items.insert(dst, moved)
            self.settings["dock"]["items"] = items
            save_settings(self.settings)
            self._rebuild_items()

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

        def _launch_item(self, btn: Gtk.Button | None, item: dict[str, Any]) -> None:
            if btn is not None and self.settings.get("dock", {}).get("click_animation", True):
                btn.add_css_class("dock-item-clicked")
                GLib.timeout_add(160, lambda: (btn.remove_css_class("dock-item-clicked"), False)[1])
            cmd = str(item.get("exec", "")).strip()
            if not cmd:
                return
            from .layer_shell import spawn_detached

            spawn_detached(
                cmd,
                cwd=str(item.get("workdir", "")).strip() or None,
                terminal=bool(item.get("terminal", False)),
            )

        def _show_context_menu(self, anchor: Gtk.Widget, item: dict[str, Any], vertical: bool) -> None:
            item_id = str(item.get("id", ""))
            pop = Gtk.Popover()
            pop.set_parent(anchor)
            pop.set_has_arrow(True)

            menu = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
            menu.set_margin_top(6)
            menu.set_margin_bottom(6)
            menu.set_margin_start(6)
            menu.set_margin_end(6)

            def add_action(label: str, icon: str, cb: Any, destructive: bool = False) -> None:
                b = Gtk.Button()
                b.add_css_class("flat")
                if destructive:
                    b.add_css_class("destructive-action")
                row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
                row.append(Gtk.Image.new_from_icon_name(icon))
                row.append(Gtk.Label(label=label, xalign=0))
                b.set_child(row)
                b.connect("clicked", lambda *_: (pop.popdown(), cb()))
                menu.append(b)

            add_action(f"Open {item.get('name', 'App')}", "media-playback-start-symbolic", lambda: self._launch_item(None, item))
            add_action(
                "Move Up" if vertical else "Move Left",
                "go-up-symbolic" if vertical else "go-previous-symbolic",
                lambda: self._move_item(item_id, -1),
            )
            add_action(
                "Move Down" if vertical else "Move Right",
                "go-down-symbolic" if vertical else "go-next-symbolic",
                lambda: self._move_item(item_id, 1),
            )
            add_action("Unpin from Dock", "user-trash-symbolic", lambda: self._remove_item(item_id), destructive=True)

            pop.set_child(menu)
            pop.connect("closed", lambda p: p.unparent())
            pop.popup()

        def _rebuild_items(self) -> None:
            if self.items_box is None:
                return
            while (child := self.items_box.get_first_child()) is not None:
                self.items_box.remove(child)
            self._dot_entries.clear()

            dock_cfg = self.settings.get("dock", {})
            pos = str(dock_cfg.get("position", "bottom"))
            vertical = pos in ("left", "right")
            icon_size = int(dock_cfg.get("icon_size", 42))
            hover_anim = bool(dock_cfg.get("hover_animation", True))
            running = _running_classes()

            dock_btns: list[Gtk.Button] = []

            for item in dock_cfg.get("items", []):
                item_id = str(item.get("id", ""))
                name = str(item.get("name", "App"))
                icon_name = str(item.get("icon", "application-x-executable"))

                btn = Gtk.Button(tooltip_text=f"{name}  •  Drag to reorder  •  Right-click for options")
                btn.add_css_class("flat")
                btn.add_css_class("dock-item")
                if hover_anim:
                    btn.add_css_class("dock-item-hoverable")

                inner = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
                inner.set_halign(Gtk.Align.CENTER)

                if Path(icon_name).is_file():
                    img = Gtk.Image.new_from_file(icon_name)
                else:
                    resolved_icon = resolve_icon_name(self._display, icon_name)
                    img = Gtk.Image.new_from_icon_name(resolved_icon)
                img.set_pixel_size(icon_size)
                inner.append(img)

                dot = Gtk.Box()
                dot.set_halign(Gtk.Align.CENTER)
                dot.add_css_class("dock-dot" if _item_is_running(item, running) else "dock-dot-idle")
                inner.append(dot)
                self._dot_entries.append((item, dot))

                btn.set_child(inner)
                btn.connect("clicked", lambda b, it=item: self._launch_item(b, it))

                # Right-click context popover (Launch / Reorder / Unpin)
                rclick = Gtk.GestureClick(button=3)
                rclick.connect("pressed", lambda _g, _n, _x, _y, b=btn, it=item: self._show_context_menu(b, it, vertical))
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

                # Drop target on each item to reorder
                drop = Gtk.DropTarget.new(GObject.TYPE_STRING, Gdk.DragAction.MOVE | Gdk.DragAction.COPY)

                def on_item_drop(_t: Gtk.DropTarget, val: str, _x: float, _y: float, target_id: str = item_id) -> bool:
                    if val and val.startswith("pee-dock-item:"):
                        self._reorder_items(val.split(":", 1)[1], target_id)
                        return True
                    return False

                drop.connect("drop", on_item_drop)
                btn.add_controller(drop)

                dock_btns.append(btn)
                self.items_box.append(btn)

            # Smooth liquid wave magnification on immediate neighbor icons (0% idle CPU!)
            if hover_anim:
                for idx, btn in enumerate(dock_btns):
                    mot = Gtk.EventControllerMotion()

                    def set_neighbors(active: bool, center: int = idx) -> None:
                        for n_idx in (center - 1, center + 1):
                            if 0 <= n_idx < len(dock_btns):
                                if active:
                                    dock_btns[n_idx].add_css_class("dock-item-neighbor")
                                else:
                                    dock_btns[n_idx].remove_css_class("dock-item-neighbor")

                    mot.connect("enter", lambda *_a, fn=set_neighbors: fn(True))
                    mot.connect("leave", lambda *_a, fn=set_neighbors: fn(False))
                    btn.add_controller(mot)

    try:
        return PeeDockApp().run(None)
    finally:
        DOCK_PID_FILE.unlink(missing_ok=True)
