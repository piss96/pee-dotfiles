"""Sound Effects settings page: Clean master card with conditional reveal & tidy per-event pickers."""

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
from ..widgets import add_row_icon, make_empty_state, make_slider_row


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
    _ = notify_toast
    page = Adw.PreferencesPage(title="Sound Effects", icon_name="audio-volume-high-symbolic")
    sounds = settings["sounds"]
    events_cfg = sounds.setdefault("events", {})
    is_on = bool(sounds.get("enabled", True))

    master_group = Adw.PreferencesGroup()
    en_sw = Adw.SwitchRow(
        title="Enable UI Sound Effects",
        subtitle="Lightweight PipeWire cues — zero background daemon RAM",
        active=is_on,
    )
    add_row_icon(en_sw, "audio-volume-high-symbolic", accent=True)
    master_group.add(en_sw)

    vol_row = make_slider_row(
        "Effect Volume",
        "",
        0,
        100,
        5,
        int(sounds.get("volume", 80)),
        lambda v: (sounds.__setitem__("volume", int(round(v))), mark_dirty()),
        fmt=lambda v: f"{int(round(v))}%",
        icon_name="audio-speakers-symbolic",
    )
    vol_row.set_visible(is_on)
    master_group.add(vol_row)
    page.add(master_group)

    empty_group = Adw.PreferencesGroup()
    empty_group.add(
        make_empty_state(
            "audio-volume-muted-symbolic",
            "Sound effects are muted",
            "Turn on UI Sound Effects above to customize and preview event cues.",
        )
    )
    empty_group.set_visible(not is_on)
    page.add(empty_group)

    presets = _list_preset_sounds()
    preset_labels = [p.stem.replace("_", " ").title() for p in presets] + ["Custom..."]
    preset_names = [p.name for p in presets]

    ev_group = Adw.PreferencesGroup(
        title="Event Cues",
        description="Click ▶ to preview any sound, or pick a different preset right next to it.",
    )

    for ev_id, ev_label, default_wav in SOUND_EVENTS:
        ev_data = events_cfg.setdefault(
            ev_id,
            {"enabled": True, "file": str(REPO_DIR / "assets" / "sounds" / default_wav)},
        )
        cur_file = str(ev_data.get("file", ""))
        row = Adw.ActionRow(title=ev_label)

        sw = Gtk.Switch(active=bool(ev_data.get("enabled", True)))
        sw.set_valign(Gtk.Align.CENTER)
        sw.connect("notify::active", lambda s, _p, ed=ev_data: (ed.__setitem__("enabled", s.get_active()), mark_dirty()))
        row.add_prefix(sw)

        play_btn = Gtk.Button(icon_name="media-playback-start-symbolic", tooltip_text="Preview")
        play_btn.add_css_class("flat")
        play_btn.set_valign(Gtk.Align.CENTER)
        play_btn.connect(
            "clicked",
            lambda _b, ed=ev_data: play_file(ed.get("file", ""), volume=int(sounds.get("volume", 80)), blocking=False),
        )

        dd = Gtk.DropDown.new_from_strings(preset_labels)
        dd.set_valign(Gtk.Align.CENTER)
        cur_name = Path(cur_file).name
        dd.set_selected(preset_names.index(cur_name) if cur_name in preset_names else len(preset_labels) - 1)

        def on_dd_change(d: Gtk.DropDown, _p: Any, ed: dict[str, Any] = ev_data, lbl: str = ev_label) -> None:
            idx = d.get_selected()
            if idx < len(presets):
                ed["file"] = str(presets[idx])
                mark_dirty()
            else:
                dialog = Gtk.FileDialog(title=f"Choose Sound for {lbl}")

                def done(dlg: Gtk.FileDialog, res: Gio.AsyncResult) -> None:
                    try:
                        f = dlg.open_finish(res)
                        if f and f.get_path():
                            ed["file"] = f.get_path()
                            mark_dirty()
                    except Exception:
                        pass

                dialog.open(window, None, done)

        dd.connect("notify::selected", on_dd_change)

        row.add_suffix(play_btn)
        row.add_suffix(dd)
        ev_group.add(row)

    ev_group.set_visible(is_on)
    page.add(ev_group)

    def on_toggle_master(r: Adw.SwitchRow, _p: Any) -> None:
        active = r.get_active()
        sounds["enabled"] = active
        vol_row.set_visible(active)
        ev_group.set_visible(active)
        empty_group.set_visible(not active)
        mark_dirty()

    en_sw.connect("notify::active", on_toggle_master)
    return page
