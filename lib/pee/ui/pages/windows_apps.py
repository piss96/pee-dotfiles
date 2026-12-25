"""Windows Apps (.exe / .msi) page: Clean 2-tab view (My Apps | Install .exe) with on-demand output log."""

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
from ..widgets import add_row_icon, make_empty_state, make_page_tabs, make_segmented_control


def build_windows_apps_page(
    settings: dict[str, Any],
    mark_dirty: Callable[[], None],
    notify_toast: Callable[[str], None],
    window: Gtk.Window,
) -> Gtk.Widget:
    win_cfg = settings["windows_apps"]

    # ── Tab 1: Installed Windows Apps ─────────────────────────────────────────
    tab_apps = Adw.PreferencesPage(title="My Apps", icon_name="application-x-executable-symbolic")

    apps_group = Adw.PreferencesGroup(
        title="Installed Windows Apps",
        description="Double-click any .exe or .msi in Files, or switch to Install .exe to set up a new app.",
    )
    apps_list = Gtk.ListBox()
    apps_list.set_selection_mode(Gtk.SelectionMode.NONE)
    apps_list.add_css_class("boxed-list")

    empty_apps = make_empty_state(
        "application-x-executable-symbolic",
        "No Windows apps installed yet",
        "Switch to the Install .exe tab (or double-click any .exe/.msi file) to auto-configure dependencies and add a Launcher shortcut.",
    )

    def rebuild_apps() -> None:
        while (child := apps_list.get_first_child()) is not None:
            apps_list.remove(child)
        reg = load_registry()
        apps = reg.get("apps", {})
        has_apps = bool(apps)
        apps_list.set_visible(has_apps)
        empty_apps.set_visible(not has_apps)
        if not has_apps:
            return
        for slug, info in apps.items():
            row = Adw.ActionRow(
                title=str(info.get("name", slug)),
                subtitle=f"{info.get('preset', 'general')} • {info.get('runner', 'wine')}",
            )
            add_row_icon(row, "application-x-executable-symbolic", accent=True)

            play_b = Gtk.Button(icon_name="media-playback-start-symbolic", tooltip_text="Launch")
            play_b.add_css_class("flat")
            play_b.set_valign(Gtk.Align.CENTER)
            play_b.connect("clicked", lambda _b, e=info: (launch_exe_entry(e, wait=False), notify_toast(f"Launching {e['name']}...")))

            wt_b = Gtk.Button(icon_name="package-x-generic-symbolic", tooltip_text="Install DLLs (winetricks)")
            wt_b.add_css_class("flat")
            wt_b.set_valign(Gtk.Align.CENTER)

            def open_winetricks(_b: Gtk.Button, pref: str = str(info.get("prefix", ""))) -> None:
                env = os.environ.copy()
                env["WINEPREFIX"] = pref
                subprocess.Popen(["winetricks", "--gui"], env=env)

            wt_b.connect("clicked", open_winetricks)

            cfg_b = Gtk.Button(icon_name="emblem-system-symbolic", tooltip_text="Prefix Settings (winecfg)")
            cfg_b.add_css_class("flat")
            cfg_b.set_valign(Gtk.Align.CENTER)

            def open_winecfg(_b: Gtk.Button, pref: str = str(info.get("prefix", ""))) -> None:
                env = os.environ.copy()
                env["WINEPREFIX"] = pref
                subprocess.Popen(["winecfg"], env=env)

            cfg_b.connect("clicked", open_winecfg)

            sc_b = Gtk.Button(icon_name="insert-link-symbolic", tooltip_text="Refresh Shortcut")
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
    apps_group.add(empty_apps)
    apps_group.add(apps_list)
    tab_apps.add(apps_group)

    # Compact runtime readiness expander
    stack = check_windows_stack()
    ready_cnt = sum(1 for ok in stack.values() if ok)
    rt_group = Adw.PreferencesGroup()
    rt_exp = Adw.ExpanderRow(
        title="Compatibility Runtime Status",
        subtitle=f"{ready_cnt}/{len(stack)} Windows components available",
    )
    add_row_icon(rt_exp, "emblem-default-symbolic")
    for tool_name, available in stack.items():
        r = Adw.ActionRow(title=tool_name)
        b = Gtk.Label(label="Ready" if available else "Missing")
        b.add_css_class("pee-badge")
        b.add_css_class("pee-badge-live" if available else "pee-badge-warn")
        b.set_valign(Gtk.Align.CENTER)
        r.add_suffix(b)
        rt_exp.add_row(r)
    rt_group.add(rt_exp)
    tab_apps.add(rt_group)

    # ── Tab 2: Install / Run .exe ─────────────────────────────────────────────
    tab_install = Adw.PreferencesPage(title="Install .exe", icon_name="list-add-symbolic")

    run_group = Adw.PreferencesGroup(
        title="Run or Install a Windows App",
        description="Automatically builds an isolated prefix, installs needed VC++ / .NET / DXVK DLLs, and creates a shortcut.",
    )

    selected_exe = [""]
    file_row = Adw.ActionRow(title="Executable File", subtitle="No .exe or .msi chosen")
    add_row_icon(file_row, "document-open-symbolic", accent=True)
    pick_btn = Gtk.Button(label="Browse")
    pick_btn.set_valign(Gtk.Align.CENTER)

    def on_pick_exe(_b: Gtk.Button) -> None:
        dialog = Gtk.FileDialog(title="Select Windows .exe or .msi")
        f_filter = Gtk.FileFilter()
        f_filter.set_name("Windows Executables (*.exe, *.msi)")
        for pat in ("*.exe", "*.EXE", "*.msi", "*.MSI"):
            f_filter.add_pattern(pat)
        store = Gio.ListStore.new(Gtk.FileFilter)
        store.append(f_filter)
        dialog.set_filters(store)

        def done(dlg: Gtk.FileDialog, res: Gio.AsyncResult) -> None:
            try:
                f = dlg.open_finish(res)
                if f and f.get_path():
                    selected_exe[0] = f.get_path()
                    file_row.set_subtitle(Path(f.get_path()).name)
            except Exception:
                pass

        dialog.open(window, None, done)

    pick_btn.connect("clicked", on_pick_exe)
    file_row.add_suffix(pick_btn)
    run_group.add(file_row)

    preset_ids = ["auto", *EXE_PRESETS.keys()]
    preset_labels = ["Auto-Detect Best Preset"] + [EXE_PRESETS[k]["name"] for k in EXE_PRESETS]
    preset_row = Adw.ComboRow(title="Dependency Preset", model=Gtk.StringList.new(preset_labels))
    add_row_icon(preset_row, "package-x-generic-symbolic")
    run_group.add(preset_row)

    name_entry = Adw.EntryRow(title="App Name (optional)")
    run_group.add(name_entry)

    launch_row = Adw.ActionRow(title="Setup &amp; Launch", subtitle="Runs in the background while Settings stays responsive")
    run_btn = Gtk.Button(label="Install & Run")
    run_btn.add_css_class("suggested-action")
    run_btn.set_valign(Gtk.Align.CENTER)
    launch_row.add_suffix(run_btn)
    run_group.add(launch_row)

    # Output log only appears when an installation starts (no idle black box!)
    log_rev = Gtk.Revealer()
    log_rev.set_transition_type(Gtk.RevealerTransitionType.SLIDE_DOWN)
    log_rev.set_transition_duration(180)
    log_rev.set_reveal_child(False)

    log_buf = Gtk.TextBuffer()
    log_view = Gtk.TextView(buffer=log_buf, editable=False, monospace=True, wrap_mode=Gtk.WrapMode.WORD_CHAR)
    log_scroll = Gtk.ScrolledWindow(min_content_height=130)
    log_scroll.set_child(log_view)
    log_scroll.add_css_class("pee-card")
    log_scroll.set_margin_top(10)
    log_rev.set_child(log_scroll)
    run_group.add(log_rev)
    tab_install.add(run_group)

    # Defaults tucked neatly in an expander
    def_group = Adw.PreferencesGroup()
    def_exp = Adw.ExpanderRow(title="Default Runner Options", subtitle=f"DPI: {int(win_cfg.get('default_dpi', 96))} • Auto-shortcut ON")
    add_row_icon(def_exp, "emblem-system-symbolic")

    auto_sc_sw = Adw.SwitchRow(
        title="Auto-Create Launcher Shortcut",
        subtitle="Extracts the .exe icon into Super + D",
        active=bool(win_cfg.get("auto_create_shortcut", True)),
    )
    auto_sc_sw.connect("notify::active", lambda r, *_: (win_cfg.__setitem__("auto_create_shortcut", r.get_active()), mark_dirty()))
    def_exp.add_row(auto_sc_sw)

    dpi_row = Adw.ActionRow(title="Windows DPI Scaling")
    dpi_seg = make_segmented_control(
        [("96", "100%"), ("120", "125%"), ("144", "150%"), ("192", "200%")],
        str(int(win_cfg.get("default_dpi", 96))),
        lambda val: (win_cfg.__setitem__("default_dpi", int(val)), mark_dirty()),
        compact=True,
    )
    dpi_row.add_suffix(dpi_seg)
    def_exp.add_row(dpi_row)
    def_group.add(def_exp)
    tab_install.add(def_group)

    def append_log(line: str) -> None:
        GLib.idle_add(lambda: (log_buf.insert(log_buf.get_end_iter(), line + "\n"), False)[1])

    def on_run_exe(_b: Gtk.Button) -> None:
        if not selected_exe[0]:
            notify_toast("Please select an .exe or .msi file first")
            return
        run_btn.set_sensitive(False)
        log_buf.set_text("")
        log_rev.set_reveal_child(True)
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

    return make_page_tabs(
        [
            ("apps", "My Apps", "application-x-executable-symbolic", tab_apps),
            ("install", "Install .exe", "list-add-symbolic", tab_install),
        ],
        initial_tab="apps",
    )
