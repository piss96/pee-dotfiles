"""Unified 3-Tab Spotlight Launcher (`Super + D`): Applications, File History, Clipboard + Safe Calc & Shell Runner."""

from __future__ import annotations

import ast
import json
import operator
import os
import shlex
import shutil
import signal
import subprocess
import threading
import time
import urllib.parse
import uuid
import xml.etree.ElementTree as ET
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from ..paths import APPS_CACHE_FILE, DOCK_PID_FILE
from ..settings import load_settings, save_settings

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
    terminal: bool = False
    workdir: str = ""
    desktop_id: str = ""


_DESKTOP_FIELD_CODES = frozenset({"%f", "%F", "%u", "%U", "%d", "%D", "%n", "%N", "%i", "%c", "%k", "%v", "%m"})


def clean_desktop_exec(exec_cmd: str) -> str:
    """Strip XDG Desktop Entry % field codes while preserving quotes around paths/args."""
    raw = exec_cmd.strip()
    if not raw:
        return ""
    try:
        tokens = shlex.split(raw)
    except ValueError:
        tokens = raw.split()

    cleaned: list[str] = []
    for tok in tokens:
        if tok in _DESKTOP_FIELD_CODES:
            continue
        if tok.startswith("%") and len(tok) == 2 and tok != "%%":
            continue
        tok = tok.replace("%%", "%")
        # Strip inline field codes like --uri=%U if empty
        for code in ("%u", "%U", "%f", "%F"):
            if tok.endswith(f"={code}"):
                tok = ""
                break
        if tok:
            cleaned.append(tok)

    # Remove empty Flatpak file-forwarding markers (e.g. `@@u @@` or `@@ @@`) left after stripping %U/%F
    i = 0
    final_tokens: list[str] = []
    while i < len(cleaned):
        if cleaned[i] in ("@@", "@@u") and i + 1 < len(cleaned) and cleaned[i + 1] == "@@":
            i += 2
            continue
        final_tokens.append(cleaned[i])
        i += 1
    return shlex.join(final_tokens)


def _parse_desktop_entry_fast(path: Path) -> dict[str, str] | None:
    """Fast single-pass [Desktop Entry] parser (~15x faster than configparser.ConfigParser)."""
    in_sec = False
    vals: dict[str, str] = {}
    wanted = ("Type", "NoDisplay", "Hidden", "Name", "Exec", "Icon", "Comment", "GenericName", "Terminal", "Path")
    try:
        with path.open("r", encoding="utf-8", errors="ignore") as fh:
            for raw_line in fh:
                line = raw_line.strip()
                if not line or line[0] == "#":
                    continue
                if line[0] == "[":
                    if in_sec:
                        break
                    in_sec = line == "[Desktop Entry]"
                    continue
                if not in_sec or "=" not in line:
                    continue
                k, v = line.split("=", 1)
                k = k.strip()
                if k in wanted and k not in vals:
                    vals[k] = v.strip()
    except OSError:
        return None
    return vals if vals else None


def _desktop_app_dirs() -> list[Path]:
    return [
        Path.home() / ".local/share/applications",
        Path("/usr/local/share/applications"),
        Path("/usr/share/applications"),
        Path.home() / ".local/share/flatpak/exports/share/applications",
        Path("/var/lib/flatpak/exports/share/applications"),
    ]


def scan_applications(use_cache: bool = True) -> list[LauncherEntry]:
    """Parse XDG .desktop entries with directory-mtime disk cache (<1ms warm load)."""
    dirs = _desktop_app_dirs()
    dir_sig: list[list[Any]] = []
    existing_dirs: list[Path] = []
    for d in dirs:
        try:
            st = d.stat()
            if d.is_dir():
                existing_dirs.append(d)
                dir_sig.append([str(d), st.st_mtime_ns])
        except OSError:
            continue

    if use_cache and APPS_CACHE_FILE.is_file():
        try:
            cached = json.loads(APPS_CACHE_FILE.read_text(encoding="utf-8"))
            if isinstance(cached, dict) and cached.get("sig") == dir_sig and isinstance(cached.get("entries"), list):
                return [LauncherEntry(**item) for item in cached["entries"] if isinstance(item, dict)]
        except Exception:
            pass

    seen_names: set[str] = set()
    entries: list[LauncherEntry] = []

    for d in existing_dirs:
        try:
            names = sorted(e.name for e in os.scandir(d) if e.name.endswith(".desktop"))
        except OSError:
            continue
        for fname in names:
            f = d / fname
            sec = _parse_desktop_entry_fast(f)
            if not sec:
                continue
            if sec.get("Type") != "Application":
                continue
            if sec.get("NoDisplay", "false").lower() == "true" or sec.get("Hidden", "false").lower() == "true":
                continue
            name = sec.get("Name", "")
            exec_cmd = sec.get("Exec", "")
            if not name or not exec_cmd or name.lower() in seen_names:
                continue
            cleaned_exec = clean_desktop_exec(exec_cmd)
            if not cleaned_exec:
                continue
            seen_names.add(name.lower())
            icon = sec.get("Icon", "application-x-executable") or "application-x-executable"
            comment = sec.get("Comment", "") or sec.get("GenericName", "")
            is_win = fname.startswith("pee-win-")
            is_term = sec.get("Terminal", "false").lower() == "true"
            workdir = sec.get("Path", "")
            entries.append(
                LauncherEntry(
                    kind="app",
                    title=name,
                    subtitle=comment or cleaned_exec,
                    icon=icon,
                    payload=cleaned_exec,
                    tag="Windows" if is_win else ("CLI" if is_term else "App"),
                    terminal=is_term,
                    workdir=workdir,
                    desktop_id=fname,
                )
            )
    entries.sort(key=lambda e: e.title.lower())
    if use_cache:
        try:
            APPS_CACHE_FILE.parent.mkdir(parents=True, exist_ok=True)
            APPS_CACHE_FILE.write_text(
                json.dumps({"sig": dir_sig, "entries": [asdict(e) for e in entries]}),
                encoding="utf-8",
            )
        except OSError:
            pass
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
    from .layer_shell import spawn_detached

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
                "terminal": entry.terminal,
                "workdir": entry.workdir,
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
    if settings.get("dock", {}).get("enabled", False):
        if DOCK_PID_FILE.exists():
            try:
                os.kill(int(DOCK_PID_FILE.read_text(encoding="utf-8").strip()), signal.SIGTERM)
            except (ValueError, ProcessLookupError, OSError):
                pass
            DOCK_PID_FILE.unlink(missing_ok=True)
        spawn_detached(["pee-dock"])


def _load_clip_thumbnail_async(raw_line: str, img_widget: Any) -> None:
    """Decode clipboard image thumbnails off-thread; only the final bytes reach GTK.

    GdkPixbuf/Gdk.Texture objects must never be constructed on a worker thread —
    GTK is not thread-safe and mixing threads segfaults the launcher mid-click.
    """
    if not shutil.which("cliphist"):
        return

    import gi  # type: ignore

    gi.require_version("Gtk", "4.0")
    from gi.repository import Gio, GLib  # type: ignore

    def worker() -> None:
        try:
            proc = subprocess.run(["cliphist", "decode"], input=raw_line.encode("utf-8"), capture_output=True, timeout=3)
            if proc.returncode != 0 or not proc.stdout:
                return
            raw_bytes = bytes(proc.stdout)

            def apply() -> bool:
                try:
                    stream = Gio.MemoryInputStream.new_from_bytes(GLib.Bytes.new(raw_bytes))
                    img_widget.set_from_stream(stream)
                except Exception:
                    pass
                return False

            GLib.idle_add(apply)
        except Exception:
            pass

    threading.Thread(target=worker, daemon=True).start()


def open_launcher_window(
    app: Any,
    Gtk4LayerShell: Any | None,
    *,
    initial_tab: str | None = None,
    preloaded_apps: list[LauncherEntry] | None = None,
    on_apps_refreshed: Any | None = None,
) -> Any:
    """Build and present the 3-tab Spotlight Launcher inside any Gtk/Adw Application."""
    from .layer_shell import clean_launch_env, is_layer_shell_available, spawn_detached
    from .theme import apply_css, load_css, resolve_icon_name, resolve_theme_accent

    import gi  # type: ignore

    gi.require_version("Gtk", "4.0")
    from gi.repository import Gdk, GLib, Gtk  # type: ignore

    settings = load_settings()
    ln = settings.get("launcher", {})
    accent = resolve_theme_accent(settings)
    card_w = max(340, int(ln.get("width", 460)))
    card_h = max(260, int(ln.get("height", 340)))
    ln_pos = str(ln.get("position", "top-center"))
    ln_alpha = max(0.55, min(0.98, float(ln.get("transparency", 0.92))))

    apps_initial = list(preloaded_apps) if preloaded_apps is not None else scan_applications()
    state: dict[str, Any] = {
        "active_tab": initial_tab or str(ln.get("default_tab", "applications")),
        "history_subfilter": "All",
        "closed": False,
        "clip_loaded": False,
        "hist_loaded": False,
    }
    data: dict[str, list[LauncherEntry]] = {
        "applications": apps_initial,
        "history": [],
        "clipboard": [],
    }

    pos_layout: dict[str, tuple[Any, Any, tuple[int, int, int, int], Any]] = {
        "center": (Gtk.Align.CENTER, Gtk.Align.CENTER, (14, 14, 14, 14), Gtk.RevealerTransitionType.SLIDE_DOWN),
        "top-center": (Gtk.Align.CENTER, Gtk.Align.START, (42, 14, 14, 14), Gtk.RevealerTransitionType.SLIDE_DOWN),
        "bottom-center": (Gtk.Align.CENTER, Gtk.Align.END, (14, 24, 14, 14), Gtk.RevealerTransitionType.SLIDE_UP),
        "left-center": (Gtk.Align.START, Gtk.Align.CENTER, (14, 14, 18, 14), Gtk.RevealerTransitionType.SLIDE_RIGHT),
        "right-center": (Gtk.Align.END, Gtk.Align.CENTER, (14, 14, 14, 18), Gtk.RevealerTransitionType.SLIDE_LEFT),
    }
    card_halign, card_valign, (m_top, m_bot, m_start, m_end), rev_trans = pos_layout.get(
        ln_pos, pos_layout["center"]
    )

    win = Gtk.ApplicationWindow(application=app, title="pee-launcher")
    use_ls = is_layer_shell_available(Gtk4LayerShell)
    if use_ls and Gtk4LayerShell is not None:
        Gtk4LayerShell.init_for_window(win)
        Gtk4LayerShell.set_layer(win, Gtk4LayerShell.Layer.OVERLAY)
        Gtk4LayerShell.set_namespace(win, "pee-launcher")
        Gtk4LayerShell.set_keyboard_mode(win, Gtk4LayerShell.KeyboardMode.EXCLUSIVE)
        for edge in (
            Gtk4LayerShell.Edge.TOP,
            Gtk4LayerShell.Edge.BOTTOM,
            Gtk4LayerShell.Edge.LEFT,
            Gtk4LayerShell.Edge.RIGHT,
        ):
            Gtk4LayerShell.set_anchor(win, edge, True)
        Gtk4LayerShell.set_exclusive_zone(win, -1)
    else:
        win.set_default_size(card_w, card_h)

    win.add_css_class("launcher-overlay-window")
    win.set_decorated(False)
    apply_css(win.get_display(), accent)

    def _mark_closed(*_args: Any) -> bool:
        state["closed"] = True
        return False

    win.connect("close-request", _mark_closed)

    # Compact obsidian spotlight card
    card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
    card.add_css_class("launcher-card")
    card.set_size_request(card_w, card_h)
    card.set_halign(card_halign)
    card.set_valign(card_valign)
    card.set_margin_top(m_top)
    card.set_margin_bottom(m_bot)
    card.set_margin_start(m_start)
    card.set_margin_end(m_end)

    card_css = Gtk.CssProvider()
    load_css(card_css, f".launcher-card {{ background-color: rgba(16, 16, 22, {ln_alpha:.2f}); }}")
    card.get_style_context().add_provider(card_css, Gtk.STYLE_PROVIDER_PRIORITY_USER)

    inner = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
    inner.set_margin_top(12)
    inner.set_margin_bottom(10)
    inner.set_margin_start(12)
    inner.set_margin_end(12)
    inner.set_vexpand(True)

    # Search bar
    search = Gtk.SearchEntry(placeholder_text="Search apps, files, clipboard • math • > run...")
    search.add_css_class("launcher-search")
    inner.append(search)

    # Segmented pill mode switcher
    tabs_bar = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=4)
    tabs_bar.set_homogeneous(True)
    tabs_bar.add_css_class("launcher-tabs")

    enabled_tabs: list[tuple[str, str, str]] = []
    if ln.get("show_applications", True):
        enabled_tabs.append(("applications", "Apps", "view-grid-symbolic"))
    if ln.get("show_history", True):
        enabled_tabs.append(("history", "History", "document-open-recent-symbolic"))
    if ln.get("show_clipboard", True):
        enabled_tabs.append(("clipboard", "Clipboard", "edit-paste-symbolic"))
    if not enabled_tabs:
        enabled_tabs = [("applications", "Apps", "view-grid-symbolic")]
    if state["active_tab"] not in [t[0] for t in enabled_tabs]:
        state["active_tab"] = enabled_tabs[0][0]

    tab_btns: dict[str, Gtk.ToggleButton] = {}
    tab_labels: dict[str, Gtk.Label] = {}
    tab_titles: dict[str, str] = {}
    for tid, tlabel, ticon in enabled_tabs:
        tb = Gtk.ToggleButton()
        tb.add_css_class("launcher-tab")
        tb.set_active(tid == state["active_tab"])
        tb_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=5)
        tb_box.set_halign(Gtk.Align.CENTER)
        tb_box.append(Gtk.Image.new_from_icon_name(ticon))
        lbl = Gtk.Label(label=f"{tlabel} ({len(data['applications'])})" if tid == "applications" else tlabel)
        tb_box.append(lbl)
        tb.set_child(tb_box)
        tab_btns[tid] = tb
        tab_labels[tid] = lbl
        tab_titles[tid] = tlabel
        tabs_bar.append(tb)
    inner.append(tabs_bar)

    # History subfilter pills (only meaningful inside the History tab)
    hist_filter_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=5)
    hist_filter_box.set_halign(Gtk.Align.CENTER)
    hist_btns: dict[str, Gtk.ToggleButton] = {}
    for tag in ("All", "Opened", "Modified", "New"):
        hb = Gtk.ToggleButton(label=tag)
        hb.add_css_class("pee-pill-toggle")
        hb.add_css_class("launcher-filter-pill")
        hb.set_active(tag == "All")
        hist_btns[tag] = hb
        hist_filter_box.append(hb)
    hist_filter_box.set_visible(state["active_tab"] == "history")
    inner.append(hist_filter_box)

    # Results list
    listbox = Gtk.ListBox()
    listbox.set_selection_mode(Gtk.SelectionMode.SINGLE)
    listbox.add_css_class("launcher-list")

    scroll = Gtk.ScrolledWindow()
    scroll.set_vexpand(True)
    scroll.set_child(listbox)
    inner.append(scroll)

    # Compact single-row footer with keycap hints & live count
    footer = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
    footer.set_margin_top(2)
    hints_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
    hints_box.set_hexpand(True)
    for key_txt, desc_txt in (
        ("↵", "Open"),
        ("Tab", "Mode"),
        ("Esc", "Close"),
    ):
        pair = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=4)
        kbd = Gtk.Label(label=key_txt)
        kbd.add_css_class("pee-kbd")
        desc = Gtk.Label(label=desc_txt)
        desc.add_css_class("dim-label")
        pair.append(kbd)
        pair.append(desc)
        hints_box.append(pair)
    footer.append(hints_box)

    count_lbl = Gtk.Label(label="")
    count_lbl.add_css_class("dim-label")
    count_lbl.set_halign(Gtk.Align.END)
    footer.append(count_lbl)
    inner.append(footer)

    card.append(inner)

    card_revealer = Gtk.Revealer()
    card_revealer.set_transition_duration(140)
    card_revealer.set_transition_type(rev_trans)
    card_revealer.set_halign(card_halign)
    card_revealer.set_valign(card_valign)
    card_revealer.set_child(card)
    card_revealer.set_reveal_child(False)

    if use_ls:
        backdrop = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        backdrop.add_css_class("launcher-backdrop")
        backdrop.set_hexpand(True)
        backdrop.set_vexpand(True)
        card_revealer.set_hexpand(True)
        card_revealer.set_vexpand(True)
        backdrop.append(card_revealer)

        # Click outside the card to dismiss cleanly (works for all 5 positions & HiDPI scales)
        bg_click = Gtk.GestureClick(button=1)

        def on_bg_click(_g: Any, _n: int, x: float, y: float) -> None:
            picked = backdrop.pick(x, y, Gtk.PickFlags.DEFAULT)
            if picked is None or (picked is not card and not picked.is_ancestor(card)):
                win.close()

        bg_click.connect("pressed", on_bg_click)
        backdrop.add_controller(bg_click)
        win.set_child(backdrop)
    else:
        win.set_child(card_revealer)

    def _focus_search() -> bool:
        if state["closed"] or win.in_destruction():
            return False
        card_revealer.set_reveal_child(True)
        search.grab_focus()
        return False

    GLib.idle_add(_focus_search)
    card_revealer.connect(
        "notify::child-revealed",
        lambda r, *_: search.grab_focus() if (r.get_child_revealed() and not state["closed"]) else None,
    )

    visible_entries: list[LauncherEntry] = []

    def update_tab_counts() -> None:
        if state["closed"]:
            return
        for tid, lbl in tab_labels.items():
            if tid == "history" and not state["hist_loaded"]:
                lbl.set_label(tab_titles[tid])
            elif tid == "clipboard" and not state["clip_loaded"]:
                lbl.set_label(tab_titles[tid])
            else:
                lbl.set_label(f"{tab_titles[tid]} ({len(data.get(tid, []))})")

    def _close_launcher() -> None:
        if state["closed"]:
            return
        state["closed"] = True
        win.close()

    def activate_entry(entry: LauncherEntry) -> None:
        if state["closed"] or not entry.payload:
            return
        state["closed"] = True
        if entry.kind == "calc":
            if shutil.which("wl-copy"):
                subprocess.run(
                    ["wl-copy"],
                    input=entry.payload.encode("utf-8"),
                    env=clean_launch_env(),
                    check=False,
                )
        elif entry.kind == "shell":
            spawn_detached(
                ["pee-terminal", "-e", "bash", "-lc", f"{entry.payload}; echo; read -n 1 -p 'Press any key...'"]
            )
        elif entry.kind == "app":
            # Spawn directly with LD_PRELOAD stripped (libgtk4-layer-shell would crash
            # GTK3 / Electron / Chromium apps like Discord, VS Code, Spotify, Flatpaks).
            spawn_detached(
                entry.payload,
                cwd=entry.workdir or None,
                terminal=entry.terminal,
            )
        elif entry.kind == "history":
            spawn_detached(["xdg-open", entry.payload])
        elif entry.kind == "clipboard":
            if shutil.which("cliphist") and shutil.which("wl-copy"):
                env = clean_launch_env()
                dec = subprocess.run(
                    ["cliphist", "decode"],
                    input=entry.payload.encode("utf-8"),
                    capture_output=True,
                    env=env,
                )
                if dec.returncode == 0:
                    subprocess.run(["wl-copy"], input=dec.stdout, env=env, check=False)
        win.close()

    def _activate_selected() -> bool:
        if search.get_text().strip() != state.get("last_query", ""):
            render_list()
        sel = listbox.get_selected_row()
        if sel is not None and hasattr(sel, "_entry"):
            activate_entry(getattr(sel, "_entry"))
            return True
        first = listbox.get_row_at_index(0)
        if first is not None and hasattr(first, "_entry"):
            activate_entry(getattr(first, "_entry"))
            return True
        return False

    def _scroll_row_into_view(row: Gtk.ListBoxRow) -> None:
        try:
            ok, bounds = row.compute_bounds(listbox)
            if not ok:
                return
            vadj = scroll.get_vadjustment()
            if vadj is None:
                return
            top = bounds.origin.y
            bottom = top + bounds.size.height
            cur = vadj.get_value()
            page = vadj.get_page_size()
            if top < cur:
                vadj.set_value(top)
            elif bottom > cur + page:
                vadj.set_value(bottom - page)
        except Exception:
            pass

    def delete_clip_entry(entry: LauncherEntry) -> None:
        if shutil.which("cliphist") and entry.payload:
            subprocess.run(["cliphist", "delete"], input=entry.payload.encode("utf-8"), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            data["clipboard"] = [e for e in data["clipboard"] if e.payload != entry.payload]
            update_tab_counts()
            render_list()

    def render_list() -> None:
        if state["closed"]:
            return
        active_tab = state["active_tab"]
        hist_filter_box.set_visible(active_tab == "history")
        while (child := listbox.get_first_child()) is not None:
            listbox.remove(child)
        visible_entries.clear()

        raw_q = search.get_text().strip()
        state["last_query"] = raw_q
        q = raw_q.lower()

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

        items = data.get(active_tab, [])
        hf = state["history_subfilter"]
        for entry in items:
            if active_tab == "history" and hf != "All" and entry.tag != hf:
                continue
            if q and not raw_q.startswith(">") and q not in entry.title.lower() and q not in entry.subtitle.lower():
                continue
            visible_entries.append(entry)

        n = len(visible_entries)
        count_lbl.set_label(f"{n} result{'s' if n != 1 else ''}")

        if not visible_entries:
            empty_row = Gtk.ListBoxRow()
            empty_row.set_selectable(False)
            still_loading = (active_tab == "clipboard" and not state["clip_loaded"]) or (
                active_tab == "history" and not state["hist_loaded"]
            )
            empty_text = "Loading..." if still_loading else ("No matching items found" if q else "Nothing here yet")
            empty_lbl = Gtk.Label(label=empty_text, xalign=0.5)
            empty_lbl.set_margin_top(22)
            empty_lbl.set_margin_bottom(22)
            empty_lbl.add_css_class("dim-label")
            empty_row.set_child(empty_lbl)
            listbox.append(empty_row)
            return

        display = win.get_display()
        for entry in visible_entries[:35]:
            row = Gtk.ListBoxRow()
            row._entry = entry  # type: ignore[attr-defined]
            if entry.kind == "calc":
                row.add_css_class("launcher-calc-row")
            hb = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
            hb.set_margin_top(5)
            hb.set_margin_bottom(5)
            hb.set_margin_start(8)
            hb.set_margin_end(8)

            if entry.icon and entry.icon.startswith("/") and os.path.isfile(entry.icon):
                img = Gtk.Image.new_from_file(entry.icon)
            else:
                img = Gtk.Image.new_from_icon_name(resolve_icon_name(display, entry.icon or "application-x-executable"))
            img.set_pixel_size(22)
            icon_chip = Gtk.Box()
            icon_chip.add_css_class("launcher-row-icon")
            icon_chip.set_valign(Gtk.Align.CENTER)
            icon_chip.append(img)
            if entry.kind == "clipboard" and entry.tag == "Image" and entry.payload:
                _load_clip_thumbnail_async(entry.payload, img)
            hb.append(icon_chip)

            text_col = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=1)
            text_col.set_hexpand(True)
            t_lbl = Gtk.Label(label=entry.title, xalign=0)
            t_lbl.set_ellipsize(3)
            t_lbl.add_css_class("heading")
            s_lbl = Gtk.Label(label=entry.subtitle, xalign=0)
            s_lbl.add_css_class("dim-label")
            s_lbl.set_ellipsize(3)
            text_col.append(t_lbl)
            text_col.append(s_lbl)
            hb.append(text_col)

            if entry.tag:
                badge = Gtk.Label(label=entry.tag)
                badge.add_css_class("pee-badge")
                if entry.tag == "Windows":
                    badge.add_css_class("pee-badge-win")
                elif entry.tag in ("Calc", "New"):
                    badge.add_css_class("pee-badge-live")
                elif entry.tag in ("Run", "Modified"):
                    badge.add_css_class("pee-badge-warn")
                badge.set_valign(Gtk.Align.CENTER)
                hb.append(badge)

            if entry.kind == "clipboard" and entry.payload:
                del_btn = Gtk.Button(icon_name="user-trash-symbolic", tooltip_text="Delete Clipboard Entry")
                del_btn.add_css_class("flat")
                del_btn.set_valign(Gtk.Align.CENTER)
                del_btn.set_focusable(False)
                del_btn.connect("clicked", lambda _b, e=entry: delete_clip_entry(e))
                hb.append(del_btn)

            if entry.kind in ("app", "history", "clipboard") and entry.payload:
                pin_btn = Gtk.Button(icon_name="view-pin-symbolic", tooltip_text="Pin to Dock")
                pin_btn.add_css_class("flat")
                pin_btn.set_focusable(False)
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
        state["active_tab"] = tid
        for k, btn in tab_btns.items():
            btn.set_active(k == tid)
        in_tab_toggle[0] = False
        render_list()
        search.grab_focus()

    for tid, tb in tab_btns.items():
        tb.set_focusable(False)
        tb.connect("toggled", lambda b, k=tid: switch_tab(k) if (b.get_active() and not in_tab_toggle[0]) else None)

    in_hf_toggle = [False]

    def switch_hf(tag: str) -> None:
        in_hf_toggle[0] = True
        state["history_subfilter"] = tag
        for k, b in hist_btns.items():
            b.set_active(k == tag)
        in_hf_toggle[0] = False
        render_list()
        search.grab_focus()

    for tag, hb in hist_btns.items():
        hb.set_focusable(False)
        hb.connect("toggled", lambda b, k=tag: switch_hf(k) if (b.get_active() and not in_hf_toggle[0]) else None)

    search.connect("changed", lambda *_: render_list())
    search.connect("stop-search", lambda *_: _close_launcher())
    search.connect("activate", lambda *_: _activate_selected())
    listbox.connect("row-activated", lambda _lb, row: activate_entry(getattr(row, "_entry")) if hasattr(row, "_entry") else None)

    def on_key(_c: Any, keyval: int, _kc: int, key_state: Gdk.ModifierType) -> bool:
        if keyval == Gdk.KEY_Escape:
            _close_launcher()
            return True
        if key_state & Gdk.ModifierType.CONTROL_MASK:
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
        if keyval in (Gdk.KEY_Tab, Gdk.KEY_ISO_Left_Tab):
            ids = [t[0] for t in enabled_tabs]
            step = -1 if (keyval == Gdk.KEY_ISO_Left_Tab or (key_state & Gdk.ModifierType.SHIFT_MASK)) else 1
            nxt = ids[(ids.index(state["active_tab"]) + step) % len(ids)]
            switch_tab(nxt)
            return True
        if keyval in (Gdk.KEY_Return, Gdk.KEY_KP_Enter, Gdk.KEY_ISO_Enter):
            return _activate_selected()
        if keyval == Gdk.KEY_Down:
            sel = listbox.get_selected_row()
            idx = (sel.get_index() + 1) if sel else 0
            nxt_row = listbox.get_row_at_index(idx)
            if nxt_row and hasattr(nxt_row, "_entry"):
                listbox.select_row(nxt_row)
                _scroll_row_into_view(nxt_row)
            return True
        if keyval == Gdk.KEY_Up:
            sel = listbox.get_selected_row()
            if sel and sel.get_index() > 0:
                prev_row = listbox.get_row_at_index(sel.get_index() - 1)
                if prev_row and hasattr(prev_row, "_entry"):
                    listbox.select_row(prev_row)
                    _scroll_row_into_view(prev_row)
            return True
        return False

    # CAPTURE phase ensures Esc/Enter/Tab/Up/Down run BEFORE Gtk.SearchEntry swallows them!
    key_ctrl = Gtk.EventControllerKey()
    key_ctrl.set_propagation_phase(Gtk.PropagationPhase.CAPTURE)
    key_ctrl.connect("key-pressed", on_key)
    win.add_controller(key_ctrl)

    # Load clipboard history & file history asynchronously so Super+D paints immediately
    def load_clipboard_async() -> None:
        clip = scan_clipboard_history(settings)

        def done() -> bool:
            if state["closed"]:
                return False
            data["clipboard"] = clip
            state["clip_loaded"] = True
            update_tab_counts()
            if state["active_tab"] == "clipboard":
                render_list()
            return False

        GLib.idle_add(done)

    def load_history_async() -> None:
        hist = scan_file_history(settings)

        def done() -> bool:
            if state["closed"]:
                return False
            data["history"] = hist
            state["hist_loaded"] = True
            update_tab_counts()
            if state["active_tab"] == "history":
                render_list()
            return False

        GLib.idle_add(done)

    def refresh_apps_async() -> None:
        fresh = scan_applications()
        if on_apps_refreshed is not None:
            try:
                on_apps_refreshed(fresh)
            except Exception:
                pass
        if len(fresh) == len(apps_initial) and [e.desktop_id for e in fresh] == [e.desktop_id for e in apps_initial]:
            return

        def done() -> bool:
            if state["closed"]:
                return False
            data["applications"] = fresh
            update_tab_counts()
            if state["active_tab"] == "applications":
                render_list()
            return False

        GLib.idle_add(done)

    threading.Thread(target=load_clipboard_async, daemon=True).start()
    threading.Thread(target=load_history_async, daemon=True).start()
    if preloaded_apps is not None:
        threading.Thread(target=refresh_apps_async, daemon=True).start()

    render_list()
    win.present()
    search.grab_focus()
    return win


def launch_launcher(initial_tab: str | None = None) -> int:
    from .layer_shell import load_layer_shell

    Gtk4LayerShell = load_layer_shell()

    import gi  # type: ignore

    gi.require_version("Gtk", "4.0")
    from gi.repository import Gtk  # type: ignore

    class LauncherApp(Gtk.Application):
        def __init__(self, start_tab: str | None = None) -> None:
            super().__init__(application_id="dev.piss96.pee.Launcher")
            self.start_tab = start_tab

        def do_activate(self) -> None:
            existing = self.get_active_window()
            if existing is not None:
                existing.close()
                return
            open_launcher_window(self, Gtk4LayerShell, initial_tab=self.start_tab)

    return LauncherApp(start_tab=initial_tab).run(None)
