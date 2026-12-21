"""Unified 3-Tab Minimalist Launcher (`Super + D`): Applications, File History, Clipboard + Safe Calc & Shell Runner."""

from __future__ import annotations

import ast
import configparser
import operator
import os
import shlex
import shutil
import subprocess
import tempfile
import threading
import time
import urllib.parse
import uuid
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import gi  # type: ignore

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gdk, GdkPixbuf, GLib, Gtk  # type: ignore

from ..settings import load_settings, save_settings
from .theme import apply_css, load_css


_SAFE_OPS: dict[type[ast.AST], Any] = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.FloorDiv: operator.floordiv,
    ast.Mod: operator.mod,
    ast.Pow: operator.pow,
    ast.USub: operator.neg,
    ast.UAdd: operator.pos,
}


def safe_eval_math(expr: str) -> str | None:
    """Safely evaluate basic arithmetic expressions (e.g. '= 24 * 365' or '1920/16') without eval()."""
    raw = expr.strip()
    if raw.startswith("="):
        raw = raw[1:].strip()
    if not raw or not any(ch in raw for ch in "+-*/%"):
        return None
    if not all(ch in "0123456789.+-*/%() " for ch in raw):
        return None
    try:
        tree = ast.parse(raw, mode="eval")

        def _eval(node: ast.AST) -> float:
            if isinstance(node, ast.Expression):
                return _eval(node.body)
            if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
                return float(node.value)
            if isinstance(node, ast.BinOp) and type(node.op) in _SAFE_OPS:
                left = _eval(node.left)
                right = _eval(node.right)
                if isinstance(node.op, ast.Pow) and abs(right) > 100:
                    raise ValueError("Exponent too large")
                return float(_SAFE_OPS[type(node.op)](left, right))
            if isinstance(node, ast.UnaryOp) and type(node.op) in _SAFE_OPS:
                return float(_SAFE_OPS[type(node.op)](_eval(node.operand)))
            raise ValueError("Unsupported syntax")

        val = _eval(tree)
        if val.is_integer():
            return str(int(val))
        return f"{val:.6f}".rstrip("0").rstrip(".")
    except Exception:
        return None


@dataclass
class LauncherEntry:
    kind: str  # app | history | clipboard | calc | shell
    title: str
    subtitle: str
    icon: str
    payload: str  # exec cmd | file path | cliphist raw line | result
    tag: str = ""  # Opened | Modified | New | App | Windows | Text | Image | Calc | Run


def scan_applications() -> list[LauncherEntry]:
    """Parse XDG .desktop entries (including auto-generated Windows .exe shortcuts)."""
    dirs = [
        Path.home() / ".local/share/applications",
        Path("/usr/local/share/applications"),
        Path("/usr/share/applications"),
        Path.home() / ".local/share/flatpak/exports/share/applications",
        Path("/var/lib/flatpak/exports/share/applications"),
    ]
    seen_names: set[str] = set()
    entries: list[LauncherEntry] = []

    for d in dirs:
        if not d.is_dir():
            continue
        for f in sorted(d.glob("*.desktop")):
            cp = configparser.ConfigParser(interpolation=None)
            try:
                cp.read(f, encoding="utf-8")
            except Exception:
                continue
            if "Desktop Entry" not in cp:
                continue
            sec = cp["Desktop Entry"]
            if sec.get("Type") != "Application":
                continue
            if sec.get("NoDisplay", "false").lower() == "true" or sec.get("Hidden", "false").lower() == "true":
                continue
            name = sec.get("Name", "").strip()
            exec_cmd = sec.get("Exec", "").strip()
            if not name or not exec_cmd or name.lower() in seen_names:
                continue
            seen_names.add(name.lower())
            cleaned_exec = " ".join(tok for tok in shlex.split(exec_cmd) if not tok.startswith("%"))
            icon = sec.get("Icon", "application-x-executable").strip()
            comment = sec.get("Comment", "").strip() or sec.get("GenericName", "").strip()
            is_win = f.name.startswith("pee-win-")
            entries.append(
                LauncherEntry(
                    kind="app",
                    title=name,
                    subtitle=comment or cleaned_exec,
                    icon=icon,
                    payload=cleaned_exec,
                    tag="Windows" if is_win else "App",
                )
            )
    entries.sort(key=lambda e: e.title.lower())
    return entries


def scan_file_history(settings: dict[str, Any]) -> list[LauncherEntry]:
    """Gather recently opened (GTK recently-used.xbel), modified, and newly created user files."""
    ln = settings.get("launcher", {})
    max_items = int(ln.get("max_history_items", 40))
    dirs = [Path(d).expanduser() for d in ln.get("history_dirs", [])]

    items_by_path: dict[str, tuple[float, LauncherEntry]] = {}

    xbel = Path.home() / ".local/share/recently-used.xbel"
    if xbel.is_file():
        try:
            tree = ET.parse(xbel)
            for bm in tree.findall(".//bookmark"):
                href = bm.attrib.get("href", "")
                if not href.startswith("file://"):
                    continue
                fpath = Path(urllib.parse.unquote(href[7:]))
                if not fpath.exists():
                    continue
                try:
                    st = fpath.stat()
                    ts = st.st_atime or st.st_mtime
                except OSError:
                    ts = time.time()
                items_by_path[str(fpath)] = (
                    ts,
                    LauncherEntry(
                        kind="history",
                        title=fpath.name,
                        subtitle=str(fpath.parent),
                        icon="text-x-generic" if fpath.is_file() else "folder",
                        payload=str(fpath),
                        tag="Opened",
                    ),
                )
        except Exception:
            pass

    now = time.time()
    for base in dirs:
        if not base.is_dir():
            continue
        for root, subdirs, files in os.walk(base):
            rel_depth = len(Path(root).relative_to(base).parts)
            subdirs[:] = [d for d in subdirs if not d.startswith(".")] if rel_depth < 2 else []
            for fname in files:
                if fname.startswith("."):
                    continue
                fpath = Path(root) / fname
                try:
                    st = fpath.stat()
                except OSError:
                    continue
                age_sec = max(0.0, now - st.st_mtime)
                ctime_age = max(0.0, now - st.st_ctime)
                tag = "New" if ctime_age < 3600 * 12 else "Modified"
                prev = items_by_path.get(str(fpath))
                if not prev or st.st_mtime > prev[0]:
                    items_by_path[str(fpath)] = (
                        st.st_mtime,
                        LauncherEntry(
                            kind="history",
                            title=fpath.name,
                            subtitle=f"{fpath.parent} • {int(age_sec // 60)}m ago" if age_sec < 3600 else str(fpath.parent),
                            icon="document-new-symbolic" if tag == "New" else "document-edit-symbolic",
                            payload=str(fpath),
                            tag=tag,
                        ),
                    )

    sorted_items = sorted(items_by_path.values(), key=lambda t: t[0], reverse=True)
    return [entry for _ts, entry in sorted_items[:max_items]]


def scan_clipboard_history(settings: dict[str, Any]) -> list[LauncherEntry]:
    """Read recent clipboard entries from cliphist (text & images)."""
    max_items = int(settings.get("launcher", {}).get("max_clipboard_items", 60))
    if not shutil.which("cliphist"):
        return [
            LauncherEntry(
                kind="clipboard",
                title="cliphist not installed",
                subtitle="Install `cliphist` and `wl-clipboard` to populate clipboard history.",
                icon="edit-paste-symbolic",
                payload="",
                tag="Info",
            )
        ]
    try:
        out = subprocess.check_output(["cliphist", "list"], text=True, stderr=subprocess.DEVNULL, timeout=3)
    except Exception:
        return []

    entries: list[LauncherEntry] = []
    for line in out.splitlines()[:max_items]:
        if not line.strip():
            continue
        parts = line.split("\t", 1)
        preview = parts[1].strip() if len(parts) > 1 else line.strip()
        is_img = preview.startswith("[[ binary data")
        entries.append(
            LauncherEntry(
                kind="clipboard",
                title=preview[:110],
                subtitle="Image entry • Enter to copy back to clipboard" if is_img else "Text • Enter to copy to clipboard",
                icon="image-x-generic-symbolic" if is_img else "edit-paste-symbolic",
                payload=line,
                tag="Image" if is_img else "Text",
            )
        )
    return entries


def pin_entry_to_dock(entry: LauncherEntry) -> None:
    """Pin an application, file shortcut, or clipboard item directly to the custom Dock."""
    settings = load_settings()
    dock_items = settings.setdefault("dock", {}).setdefault("items", [])
    if entry.kind == "app":
        dock_items.append(
            {
                "id": str(uuid.uuid4())[:8],
                "type": "app",
                "name": entry.title,
                "icon": entry.icon,
                "exec": entry.payload,
            }
        )
    elif entry.kind == "history":
        dock_items.append(
            {
                "id": str(uuid.uuid4())[:8],
                "type": "shortcut",
                "name": entry.title,
                "icon": "document-open-symbolic",
                "exec": f"xdg-open {shlex.quote(entry.payload)}",
            }
        )
    elif entry.kind == "clipboard" and entry.payload:
        dock_items.append(
            {
                "id": str(uuid.uuid4())[:8],
                "type": "clipboard",
                "name": entry.title[:22],
                "icon": "edit-paste-symbolic",
                "exec": f"bash -c {shlex.quote(f'printf %s {shlex.quote(entry.payload)} | cliphist decode | wl-copy')}",
            }
        )
    save_settings(settings)
    if settings.get("dock", {}).get("enabled", True):
        subprocess.run(["pkill", "-f", "pee-dock"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        subprocess.Popen(["pee-dock"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)


def _load_clip_thumbnail_async(raw_line: str, img_widget: Gtk.Image) -> None:
    """Decode a cliphist binary image entry into a tiny 48x32 thumbnail asynchronously."""
    if not shutil.which("cliphist"):
        return

    def worker() -> None:
        try:
            proc = subprocess.run(["cliphist", "decode"], input=raw_line.encode("utf-8"), capture_output=True, timeout=3)
            if proc.returncode != 0 or not proc.stdout:
                return
            loader = GdkPixbuf.PixbufLoader()
            loader.write(proc.stdout)
            loader.close()
            pb = loader.get_pixbuf()
            if pb is None:
                return
            scaled = pb.scale_simple(44, 30, GdkPixbuf.InterpType.BILINEAR)
            if scaled is not None:
                tex = Gdk.Texture.new_for_pixbuf(scaled)
                GLib.idle_add(lambda: (img_widget.set_from_paintable(tex), False)[1])
        except Exception:
            pass

    threading.Thread(target=worker, daemon=True).start()


class LauncherApp(Adw.Application):
    def __init__(self, initial_tab: str | None = None) -> None:
        super().__init__(application_id="dev.piss96.pee.Launcher")
        self.settings = load_settings()
        ln = self.settings.get("launcher", {})
        self.active_tab = initial_tab or str(ln.get("default_tab", "applications"))
        self.history_subfilter = "All"  # All | Opened | Modified | New
        self.data: dict[str, list[LauncherEntry]] = {
            "applications": scan_applications(),
            "history": scan_file_history(self.settings),
            "clipboard": scan_clipboard_history(self.settings),
        }

    def do_activate(self) -> None:
        # Pressing Super + D while Launcher is already open toggles it cleanly closed!
        existing = self.get_active_window()
        if existing is not None:
            existing.close()
            return

        ln = self.settings.get("launcher", {})
        win = Adw.ApplicationWindow(application=self, title="pee-launcher")
        win.set_default_size(int(ln.get("width", 640)), int(ln.get("height", 480)))
        win.add_css_class("launcher-window")
        apply_css(win.get_display())
        ln_alpha = max(0.45, min(1.0, float(ln.get("transparency", 0.90))))
        ln_css = Gtk.CssProvider()
        load_css(ln_css, f".launcher-window {{ background-color: rgba(18, 19, 26, {ln_alpha:.2f}); }}")
        win.get_style_context().add_provider(ln_css, Gtk.STYLE_PROVIDER_PRIORITY_USER)

        root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        root.set_margin_top(14)
        root.set_margin_bottom(14)
        root.set_margin_start(14)
        root.set_margin_end(14)

        search = Gtk.SearchEntry(placeholder_text="Search apps, history, clipboard • math (24*365) • > cmd...")
        search.add_css_class("launcher-search")
        root.append(search)

        tabs_bar = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        tabs_bar.set_homogeneous(True)
        tabs_bar.add_css_class("linked")

        enabled_tabs: list[tuple[str, str]] = []
        if ln.get("show_applications", True):
            enabled_tabs.append(("applications", "Applications"))
        if ln.get("show_history", True):
            enabled_tabs.append(("history", "History"))
        if ln.get("show_clipboard", True):
            enabled_tabs.append(("clipboard", "Clipboard"))
        if not enabled_tabs:
            enabled_tabs = [("applications", "Applications")]
        if self.active_tab not in [t[0] for t in enabled_tabs]:
            self.active_tab = enabled_tabs[0][0]

        tab_btns: dict[str, Gtk.ToggleButton] = {}
        for tid, tlabel in enabled_tabs:
            tb = Gtk.ToggleButton(label=tlabel)
            tb.set_active(tid == self.active_tab)
            tab_btns[tid] = tb
            tabs_bar.append(tb)
        root.append(tabs_bar)

        hist_filter_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        hist_btns: dict[str, Gtk.ToggleButton] = {}
        for tag in ("All", "Opened", "Modified", "New"):
            hb = Gtk.ToggleButton(label=tag)
            hb.set_active(tag == "All")
            hist_btns[tag] = hb
            hist_filter_box.append(hb)
        root.append(hist_filter_box)

        listbox = Gtk.ListBox()
        listbox.set_selection_mode(Gtk.SelectionMode.SINGLE)
        listbox.add_css_class("boxed-list")

        scroll = Gtk.ScrolledWindow()
        scroll.set_vexpand(True)
        scroll.set_child(listbox)
        root.append(scroll)

        footer = Gtk.Label(
            label="Enter: Open/Copy  •  Tab / Ctrl+1-3: Switch Mode  •  Pin: Dock  •  Esc: Close",
            xalign=0.5,
        )
        footer.add_css_class("dim-label")
        root.append(footer)

        visible_entries: list[LauncherEntry] = []

        def activate_entry(entry: LauncherEntry) -> None:
            if not entry.payload:
                return
            if entry.kind == "calc":
                if shutil.which("wl-copy"):
                    subprocess.run(["wl-copy"], input=entry.payload.encode("utf-8"), check=False)
            elif entry.kind == "shell":
                subprocess.Popen(["pee-terminal", "-e", "bash", "-lc", f"{entry.payload}; echo; read -n 1 -p 'Press any key...'"])
            elif entry.kind == "app":
                if shutil.which("hyprctl"):
                    import json as _json
                    subprocess.Popen(["hyprctl", "dispatch", f"hl.dsp.exec_cmd({_json.dumps(entry.payload)})"])
                else:
                    subprocess.Popen(shlex.split(entry.payload), start_new_session=True)
            elif entry.kind == "history":
                subprocess.Popen(["xdg-open", entry.payload], start_new_session=True)
            elif entry.kind == "clipboard":
                if shutil.which("cliphist") and shutil.which("wl-copy"):
                    dec = subprocess.run(["cliphist", "decode"], input=entry.payload.encode("utf-8"), capture_output=True)
                    if dec.returncode == 0:
                        subprocess.run(["wl-copy"], input=dec.stdout, check=False)
            win.close()

        def delete_clip_entry(entry: LauncherEntry) -> None:
            if shutil.which("cliphist") and entry.payload:
                subprocess.run(["cliphist", "delete"], input=entry.payload.encode("utf-8"), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                self.data["clipboard"] = [e for e in self.data["clipboard"] if e.payload != entry.payload]
                render_list()

        def render_list() -> None:
            hist_filter_box.set_visible(self.active_tab == "history")
            while (child := listbox.get_first_child()) is not None:
                listbox.remove(child)
            visible_entries.clear()

            raw_q = search.get_text().strip()
            q = raw_q.lower()

            # Built-in instant safe calculator & `>` shell command runner
            if raw_q.startswith(">") and len(raw_q) > 1:
                cmd_str = raw_q[1:].strip()
                visible_entries.append(
                    LauncherEntry(
                        kind="shell",
                        title=cmd_str,
                        subtitle="Run command in Kitty terminal",
                        icon="utilities-terminal-symbolic",
                        payload=cmd_str,
                        tag="Run",
                    )
                )
            else:
                calc_res = safe_eval_math(raw_q)
                if calc_res is not None:
                    visible_entries.append(
                        LauncherEntry(
                            kind="calc",
                            title=f"= {calc_res}",
                            subtitle=f"{raw_q.lstrip('=').strip()}  •  Press Enter to copy result",
                            icon="accessories-calculator-symbolic",
                            payload=calc_res,
                            tag="Calc",
                        )
                    )

            items = self.data.get(self.active_tab, [])
            for entry in items:
                if self.active_tab == "history" and self.history_subfilter != "All" and entry.tag != self.history_subfilter:
                    continue
                if q and not raw_q.startswith(">") and q not in entry.title.lower() and q not in entry.subtitle.lower():
                    continue
                visible_entries.append(entry)

            for entry in visible_entries[:60]:
                row = Gtk.ListBoxRow()
                row._entry = entry  # type: ignore[attr-defined]
                hb = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
                hb.set_margin_top(6)
                hb.set_margin_bottom(6)
                hb.set_margin_start(8)
                hb.set_margin_end(8)

                if entry.icon and Path(entry.icon).is_file():
                    img = Gtk.Image.new_from_file(entry.icon)
                else:
                    img = Gtk.Image.new_from_icon_name(entry.icon or "application-x-executable")
                img.set_pixel_size(28)
                if entry.kind == "clipboard" and entry.tag == "Image" and entry.payload:
                    _load_clip_thumbnail_async(entry.payload, img)
                hb.append(img)

                text_col = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
                text_col.set_hexpand(True)
                t_lbl = Gtk.Label(label=entry.title, xalign=0)
                t_lbl.set_ellipsize(3)
                s_lbl = Gtk.Label(label=entry.subtitle, xalign=0)
                s_lbl.add_css_class("dim-label")
                s_lbl.set_ellipsize(3)
                text_col.append(t_lbl)
                text_col.append(s_lbl)
                hb.append(text_col)

                if entry.tag:
                    badge = Gtk.Label(label=entry.tag)
                    badge.add_css_class("pee-badge")
                    badge.set_valign(Gtk.Align.CENTER)
                    hb.append(badge)

                if entry.kind == "clipboard" and entry.payload:
                    del_btn = Gtk.Button(icon_name="user-trash-symbolic", tooltip_text="Delete Clipboard Entry")
                    del_btn.add_css_class("flat")
                    del_btn.set_valign(Gtk.Align.CENTER)
                    del_btn.connect("clicked", lambda _b, e=entry: delete_clip_entry(e))
                    hb.append(del_btn)

                if entry.kind in ("app", "history", "clipboard") and entry.payload:
                    pin_btn = Gtk.Button(icon_name="view-pin-symbolic", tooltip_text="Pin to Dock")
                    pin_btn.add_css_class("flat")
                    pin_btn.set_valign(Gtk.Align.CENTER)
                    pin_btn.connect("clicked", lambda _b, e=entry: pin_entry_to_dock(e))
                    hb.append(pin_btn)

                row.set_child(hb)
                listbox.append(row)

            first = listbox.get_row_at_index(0)
            if first:
                listbox.select_row(first)

        in_tab_toggle = [False]

        def switch_tab(tid: str) -> None:
            in_tab_toggle[0] = True
            self.active_tab = tid
            for k, btn in tab_btns.items():
                btn.set_active(k == tid)
            in_tab_toggle[0] = False
            render_list()
            search.grab_focus()

        for tid, tb in tab_btns.items():
            tb.connect("toggled", lambda b, k=tid: switch_tab(k) if (b.get_active() and not in_tab_toggle[0]) else None)

        in_hf_toggle = [False]

        def switch_hf(tag: str) -> None:
            in_hf_toggle[0] = True
            self.history_subfilter = tag
            for k, b in hist_btns.items():
                b.set_active(k == tag)
            in_hf_toggle[0] = False
            render_list()

        for tag, hb in hist_btns.items():
            hb.connect("toggled", lambda b, k=tag: switch_hf(k) if (b.get_active() and not in_hf_toggle[0]) else None)

        search.connect("search-changed", lambda *_: render_list())
        listbox.connect("row-activated", lambda _lb, row: activate_entry(getattr(row, "_entry")))

        def on_key(_c: Any, keyval: int, _kc: int, state: Gdk.ModifierType) -> bool:
            if keyval == Gdk.KEY_Escape:
                win.close()
                return True
            if state & Gdk.ModifierType.CONTROL_MASK:
                ids = [t[0] for t in enabled_tabs]
                if keyval == Gdk.KEY_1 and len(ids) >= 1:
                    switch_tab(ids[0])
                    return True
                if keyval == Gdk.KEY_2 and len(ids) >= 2:
                    switch_tab(ids[1])
                    return True
                if keyval == Gdk.KEY_3 and len(ids) >= 3:
                    switch_tab(ids[2])
                    return True
            if keyval == Gdk.KEY_Tab:
                ids = [t[0] for t in enabled_tabs]
                nxt = ids[(ids.index(self.active_tab) + 1) % len(ids)]
                switch_tab(nxt)
                return True
            if keyval in (Gdk.KEY_Return, Gdk.KEY_KP_Enter):
                sel = listbox.get_selected_row()
                if sel is not None:
                    activate_entry(getattr(sel, "_entry"))
                    return True
            if keyval == Gdk.KEY_Down:
                sel = listbox.get_selected_row()
                idx = (sel.get_index() + 1) if sel else 0
                nxt_row = listbox.get_row_at_index(idx)
                if nxt_row:
                    listbox.select_row(nxt_row)
                return True
            if keyval == Gdk.KEY_Up:
                sel = listbox.get_selected_row()
                if sel and sel.get_index() > 0:
                    prev_row = listbox.get_row_at_index(sel.get_index() - 1)
                    if prev_row:
                        listbox.select_row(prev_row)
                return True
            return False

        key_ctrl = Gtk.EventControllerKey()
        key_ctrl.connect("key-pressed", on_key)
        win.add_controller(key_ctrl)

        render_list()
        win.set_content(root)
        win.present()
        search.grab_focus()


def launch_launcher(initial_tab: str | None = None) -> int:
    return LauncherApp(initial_tab=initial_tab).run(None)
