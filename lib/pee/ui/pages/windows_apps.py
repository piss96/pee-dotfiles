"""Windows Apps (.exe / .msi) page: Auto-dependency installer, presets, and managed prefix shortcuts."""

from __future__ import annotations

import os
import subprocess
import threading
from pathlib import Path
from typing import Any, Callable

import gi  # type: ignore

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gio, GLib, Gtk  # type: ignore

from ...exe_manager import (
    EXE_PRESETS,
    check_windows_stack,
    create_desktop_shortcut,
    extract_exe_icon,
    launch_exe_entry,
    load_registry,
    remove_exe_app,
    setup_and_register_exe,
)


def build_windows_apps_page(
    settings: dict[str, Any],
    mark_dirty: Callable[[], None],
    notify_toast: Callable[[str], None],
    window: Gtk.Window,
) -> Gtk.Widget:
    page = Adw.PreferencesPage(title="Windows Apps (.exe)", icon_name="application-x-executable-symbolic")
    win_cfg = settings["windows_apps"]

    # ── 1. Runtime Stack Status ───────────────────────────────────────────────
    stack_group = Adw.PreferencesGroup(
        title="Windows Compatibility Runtime",
        description="Double-clicking any .exe or .msi in your file manager automatically runs pee-exe-runner, installs dependencies, and adds an app shortcut.",
    )
    stack = check_windows_stack()
    status_box = Gtk.FlowBox()
    status_box.set_selection_mode(Gtk.SelectionMode.NONE)
    status_box.set_max_children_per_line(5)
    for tool_name, available in stack.items():
        badge = Gtk.Label(label=f"{'✓' if available else '✗'} {tool_name}")
        badge.add_css_class("pee-badge")
        badge.add_css_class("pee-badge-live" if available else "pee-badge-warn")
        status_box.append(badge)
    stack_group.add(status_box)

    auto_sc_sw = Adw.SwitchRow(
        title="Auto-Create App Shortcut After Installing / Running .exe",
        subtitle="Extracts the .exe icon and adds it to your Launcher (Super+D) and Dock",
        active=bool(win_cfg.get("auto_create_shortcut", True)),
    )
    auto_sc_sw.connect("notify::active", lambda r, *_: (win_cfg.__setitem__("auto_create_shortcut", r.get_active()), mark_dirty()))
    stack_group.add(auto_sc_sw)

    dpi_adj = Gtk.Adjustment(value=int(win_cfg.get("default_dpi", 96)), lower=72, upper=240, step_increment=12)
    dpi_row = Adw.SpinRow(title="Default Windows DPI Scaling", subtitle="96 = 100%, 120 = 125%, 144 = 150%", adjustment=dpi_adj)
    dpi_row.connect("notify::value", lambda r, *_: (win_cfg.__setitem__("default_dpi", int(r.get_value())), mark_dirty()))
    stack_group.add(dpi_row)
    page.add(stack_group)

    # ── 2. Run / Install a Windows .exe or .msi ───────────────────────────────
    run_group = Adw.PreferencesGroup(
        title="Install or Run Windows App (.exe / .msi)",
        description="Creates an isolated prefix, auto-installs VC++ / .NET / DXVK / Office DLLs via winetricks, and registers a Launcher shortcut.",
    )

    selected_exe = [""]
    file_row = Adw.ActionRow(title="Windows Executable (.exe / .msi)", subtitle="No file chosen")
    pick_btn = Gtk.Button(label="Browse .exe")
    pick_btn.set_valign(Gtk.Align.CENTER)

    def on_pick_exe(_b: Gtk.Button) -> None:
        dialog = Gtk.FileDialog(title="Select Windows .exe or .msi")
        f_filter = Gtk.FileFilter()
        f_filter.set_name("Windows Executables (*.exe, *.msi)")
        f_filter.add_pattern("*.exe")
        f_filter.add_pattern("*.EXE")
        f_filter.add_pattern("*.msi")
        f_filter.add_pattern("*.MSI")
        store = Gio.ListStore.new(Gtk.FileFilter)
        store.append(f_filter)
        dialog.set_filters(store)

        def done(dlg: Gtk.FileDialog, res: Gio.AsyncResult) -> None:
            try:
                f = dlg.open_finish(res)
                if f and f.get_path():
                    selected_exe[0] = f.get_path()
                    file_row.set_subtitle(f.get_path())
            except Exception:
                pass

        dialog.open(window, None, done)

    pick_btn.connect("clicked", on_pick_exe)
    file_row.add_suffix(pick_btn)
    run_group.add(file_row)

    preset_ids = ["auto", *EXE_PRESETS.keys()]
    preset_labels = ["Auto-Detect Best Preset"] + [EXE_PRESETS[k]["name"] for k in EXE_PRESETS]
    preset_row = Adw.ComboRow(title="Dependency Preset", model=Gtk.StringList.new(preset_labels))
    run_group.add(preset_row)

    name_entry = Adw.EntryRow(title="Custom App Name (optional)")
    run_group.add(name_entry)

    log_buf = Gtk.TextBuffer()
    log_view = Gtk.TextView(buffer=log_buf, editable=False, monospace=True, wrap_mode=Gtk.WrapMode.WORD_CHAR)
    log_scroll = Gtk.ScrolledWindow(min_content_height=110)
    log_scroll.set_child(log_view)
    log_scroll.add_css_class("pee-card")

    def append_log(line: str) -> None:
        def _do() -> bool:
            end = log_buf.get_end_iter()
            log_buf.insert(end, line + "\n")
            return False

        GLib.idle_add(_do)

    launch_row = Adw.ActionRow(
        title="Setup Dependencies & Launch",
        subtitle="Runs in background so Settings stays responsive",
    )
    run_btn = Gtk.Button(label="Install & Run")
    run_btn.add_css_class("suggested-action")
    run_btn.set_valign(Gtk.Align.CENTER)
    launch_row.add_suffix(run_btn)
    run_group.add(launch_row)
    run_group.add(log_scroll)
    page.add(run_group)

    # ── 3. Managed Windows Applications List ──────────────────────────────────
    apps_group = Adw.PreferencesGroup(
        title="Installed Windows Apps",
        description="Manage prefixes, launch apps, open winetricks/winecfg, or regenerate Launcher shortcuts.",
    )
    apps_list = Gtk.ListBox()
    apps_list.set_selection_mode(Gtk.SelectionMode.NONE)
    apps_list.add_css_class("boxed-list")

    def rebuild_apps() -> None:
        while (child := apps_list.get_first_child()) is not None:
            apps_list.remove(child)
        reg = load_registry()
        apps = reg.get("apps", {})
        if not apps:
            apps_list.append(Adw.ActionRow(title="No Windows apps registered yet", subtitle="Pick an .exe or .msi above to get started."))
            return
        for slug, info in apps.items():
            row = Adw.ActionRow(
                title=str(info.get("name", slug)),
                subtitle=f"Preset: {info.get('preset', 'general')} • Runner: {info.get('runner', 'wine')} • {info.get('exe', '')}",
            )
            play_b = Gtk.Button(icon_name="media-playback-start-symbolic", tooltip_text="Launch App")
            play_b.add_css_class("flat")
            play_b.set_valign(Gtk.Align.CENTER)
            play_b.connect("clicked", lambda _b, e=info: (launch_exe_entry(e, wait=False), notify_toast(f"Launching {e['name']}...")))

            cfg_b = Gtk.Button(icon_name="emblem-system-symbolic", tooltip_text="Open winecfg for this prefix")
            cfg_b.add_css_class("flat")
            cfg_b.set_valign(Gtk.Align.CENTER)

            def open_winecfg(_b: Gtk.Button, pref: str = str(info.get("prefix", ""))) -> None:
                env = os.environ.copy()
                env["WINEPREFIX"] = pref
                subprocess.Popen(["winecfg"], env=env)

            cfg_b.connect("clicked", open_winecfg)

            wt_b = Gtk.Button(icon_name="package-x-generic-symbolic", tooltip_text="Install extra Windows DLLs (winetricks)")
            wt_b.add_css_class("flat")
            wt_b.set_valign(Gtk.Align.CENTER)

            def open_winetricks(_b: Gtk.Button, pref: str = str(info.get("prefix", ""))) -> None:
                env = os.environ.copy()
                env["WINEPREFIX"] = pref
                subprocess.Popen(["winetricks", "--gui"], env=env)

            wt_b.connect("clicked", open_winetricks)

            sc_b = Gtk.Button(icon_name="emblem-symbolic-link-symbolic", tooltip_text="Regenerate App Shortcut")
            sc_b.add_css_class("flat")
            sc_b.set_valign(Gtk.Align.CENTER)

            def regen_sc(_b: Gtk.Button, s: str = slug, e: dict[str, Any] = info) -> None:
                ico = extract_exe_icon(Path(e["exe"]), s)
                create_desktop_shortcut(s, e["name"], Path(e["exe"]), ico)
                notify_toast(f"Shortcut refreshed for {e['name']}")

            sc_b.connect("clicked", regen_sc)

            rm_b = Gtk.Button(icon_name="user-trash-symbolic", tooltip_text="Uninstall App & Prefix")
            rm_b.add_css_class("flat")
            rm_b.set_valign(Gtk.Align.CENTER)

            def do_remove(_b: Gtk.Button, s: str = slug) -> None:
                remove_exe_app(s, delete_prefix=True)
                rebuild_apps()
                notify_toast("Removed Windows app")

            rm_b.connect("clicked", do_remove)

            row.add_suffix(play_b)
            row.add_suffix(wt_b)
            row.add_suffix(cfg_b)
            row.add_suffix(sc_b)
            row.add_suffix(rm_b)
            apps_list.append(row)

    rebuild_apps()
    apps_group.add(apps_list)
    page.add(apps_group)

    def on_run_exe(_b: Gtk.Button) -> None:
        if not selected_exe[0]:
            notify_toast("Please select an .exe or .msi file first")
            return
        run_btn.set_sensitive(False)
        log_buf.set_text("")
        preset_id = preset_ids[preset_row.get_selected()]
        custom_name = name_entry.get_text().strip()
        dpi = int(win_cfg.get("default_dpi", 96))
        make_sc = bool(win_cfg.get("auto_create_shortcut", True))

        def worker() -> None:
            try:
                entry = setup_and_register_exe(
                    selected_exe[0],
                    preset_id=preset_id,
                    app_name=custom_name,
                    dpi=dpi,
                    create_shortcut=make_sc,
                    log_cb=append_log,
                )
                GLib.idle_add(lambda: (rebuild_apps(), notify_toast(f"{entry['name']} is ready!"), False)[2])
            except Exception as exc:
                append_log(f"ERROR: {exc}")
                GLib.idle_add(lambda: (notify_toast(f"Failed: {exc}"), False)[1])
            finally:
                GLib.idle_add(lambda: (run_btn.set_sensitive(True), False)[1])

        threading.Thread(target=worker, daemon=True).start()

    run_btn.connect("clicked", on_run_exe)
    return page
