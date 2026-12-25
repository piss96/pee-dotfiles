"""Sound Effects settings page: Master On/Off, per-event rows with click-to-preview & sound picker right next to it."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Callable

import gi  # type: ignore

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gio, Gtk  # type: ignore

from ...paths import REPO_DIR
from ...settings import SOUND_EVENTS
from ...sound import play_file


def _list_preset_sounds() -> list[Path]:
    sounds_dir = REPO_DIR / "assets" / "sounds"
    if not sounds_dir.is_dir():
        return []
    return sorted(p for p in sounds_dir.iterdir() if p.suffix.lower() in (".wav", ".ogg", ".flac", ".mp3"))


def build_sounds_page(
    settings: dict[str, Any],
    mark_dirty: Callable[[], None],
    notify_toast: Callable[[str], None],
    window: Gtk.Window,
) -> Gtk.Widget:
    page = Adw.PreferencesPage(title="Sound Effects", icon_name="audio-volume-high-symbolic")
    sounds = settings["sounds"]
    events_cfg = sounds.setdefault("events", {})

    master_group = Adw.PreferencesGroup(
        title="Sound Effects",
        description="Lightweight PipeWire (pw-play) UI sound effects. Zero background daemon RAM.",
    )
    en_sw = Adw.SwitchRow(title="Enable Sound Effects", active=bool(sounds.get("enabled", True)))
    en_sw.connect("notify::active", lambda r, *_: (sounds.__setitem__("enabled", r.get_active()), mark_dirty()))
    master_group.add(en_sw)

    vol_row = Adw.ActionRow(title="Master Effect Volume")
    vol_scale = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, 0, 100, 5)
    vol_scale.set_size_request(145, -1)
    vol_scale.set_value(int(sounds.get("volume", 80)))
    vol_scale.set_draw_value(True)
    vol_scale.set_valign(Gtk.Align.CENTER)
    vol_scale.connect("value-changed", lambda s: (sounds.__setitem__("volume", int(s.get_value())), mark_dirty()))
    vol_row.add_suffix(vol_scale)
    master_group.add(vol_row)
    page.add(master_group)

    # Per-event rows: toggle + event name + play test + sound picker right next to it
    presets = _list_preset_sounds()
    preset_labels = [p.name for p in presets] + ["Custom file..."]

    ev_group = Adw.PreferencesGroup(
        title="Event Sound Assignments",
        description="Click an event's Play button to preview it, and pick its built-in or custom sound right next to it.",
    )

    for ev_id, ev_label, default_wav in SOUND_EVENTS:
        ev_data = events_cfg.setdefault(
            ev_id,
            {"enabled": True, "file": str(REPO_DIR / "assets" / "sounds" / default_wav)},
        )
        cur_file = str(ev_data.get("file", ""))
        row = Adw.ActionRow(title=ev_label, subtitle=Path(cur_file).name if cur_file else "None")

        # Enable checkbox / switch on left
        sw = Gtk.Switch(active=bool(ev_data.get("enabled", True)))
        sw.set_valign(Gtk.Align.CENTER)
        sw.connect("notify::active", lambda s, _p, ed=ev_data: (ed.__setitem__("enabled", s.get_active()), mark_dirty()))
        row.add_prefix(sw)

        # Right side controls: Sound dropdown + Browse + Test Play
        dd = Gtk.DropDown.new_from_strings(preset_labels)
        dd.set_valign(Gtk.Align.CENTER)
        cur_name = Path(cur_file).name
        if cur_name in preset_labels[:-1]:
            dd.set_selected(preset_labels.index(cur_name))
        else:
            dd.set_selected(len(preset_labels) - 1)

        def on_dd_change(
            d: Gtk.DropDown,
            _p: Any,
            ed: dict[str, Any] = ev_data,
            r: Adw.ActionRow = row,
        ) -> None:
            idx = d.get_selected()
            if idx < len(presets):
                chosen = str(presets[idx])
                ed["file"] = chosen
                r.set_subtitle(presets[idx].name)
                mark_dirty()

        dd.connect("notify::selected", on_dd_change)

        browse_btn = Gtk.Button(icon_name="document-open-symbolic", tooltip_text="Browse Custom Audio File (.wav/.ogg)")
        browse_btn.add_css_class("flat")
        browse_btn.set_valign(Gtk.Align.CENTER)

        def on_browse(_b: Gtk.Button, ed: dict[str, Any] = ev_data, r: Adw.ActionRow = row, d: Gtk.DropDown = dd) -> None:
            dialog = Gtk.FileDialog(title=f"Choose Sound for {ev_label}")

            def done(dlg: Gtk.FileDialog, res: Gio.AsyncResult) -> None:
                try:
                    f = dlg.open_finish(res)
                    if f and f.get_path():
                        ed["file"] = f.get_path()
                        r.set_subtitle(Path(f.get_path()).name)
                        d.set_selected(len(preset_labels) - 1)
                        mark_dirty()
                except Exception:
                    pass

            dialog.open(window, None, done)

        browse_btn.connect("clicked", on_browse)

        play_btn = Gtk.Button(icon_name="media-playback-start-symbolic", tooltip_text="Preview Sound")
        play_btn.add_css_class("flat")
        play_btn.set_valign(Gtk.Align.CENTER)
        play_btn.connect(
            "clicked",
            lambda _b, ed=ev_data: play_file(ed.get("file", ""), volume=int(sounds.get("volume", 80)), blocking=False),
        )

        row.add_suffix(play_btn)
        row.add_suffix(dd)
        row.add_suffix(browse_btn)
        ev_group.add(row)

    page.add(ev_group)
    return page
