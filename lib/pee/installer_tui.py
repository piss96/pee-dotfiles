#!/usr/bin/env python3
"""Interactive pre-install TUI for pee-dotfiles (zero external dependencies, pure Python curses).

Main Menu:
  1. Install packages?          [Y/N] (Fast core desktop, ~45s, zero AUR compiles)
  2. Wallpaper packs?           [Y/N]
  3. Keyboard layout            -> dedicated selector (Move + Enter, S then Y)
  4. Liquid Glass Greeter?      [Y/N]
  5. Optional extras            -> toggle Windows (.exe), CachyOS scx-scheds, Flatpak, Wallpaper Engine
  6. Abort
  7. Confirm & Install
"""

from __future__ import annotations

import argparse
import curses
import json
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

# Support running directly via `python3 lib/pee/installer_tui.py`
if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
    from pee.settings import KEYBOARD_LAYOUT_PRESETS
else:
    from .settings import KEYBOARD_LAYOUT_PRESETS

EXIT_ABORT = 10


@dataclass
class InstallChoices:
    install_packages: bool = True
    install_wallpapers: bool = True
    install_greeter: bool = True
    keyboards: list[str] = field(default_factory=lambda: ["us"])
    install_windows: bool = False
    install_perf: bool = False
    install_flatpak: bool = False
    install_wallpaper_engine: bool = False

    def keyboard_summary(self) -> str:
        label_map = {p["id"]: p["label"] for p in KEYBOARD_LAYOUT_PRESETS}
        names = [label_map.get(k, k) for k in self.keyboards]
        if len(names) <= 2:
            return ", ".join(names)
        return f"{names[0]}, {names[1]} (+{len(names) - 2} more)"

    def extras_summary(self) -> str:
        enabled: list[str] = []
        if self.install_windows:
            enabled.append("Windows .exe")
        if self.install_perf:
            enabled.append("scx-scheds")
        if self.install_flatpak:
            enabled.append("Flatpak")
        if self.install_wallpaper_engine:
            enabled.append("Wallpaper Engine")
        return ", ".join(enabled) if enabled else "None (Fast ~45s)"

    def to_dict(self) -> dict[str, Any]:
        pkg_map = {p["id"]: p.get("pkg", "") for p in KEYBOARD_LAYOUT_PRESETS}
        ime_pkgs = sorted({pkg_map[k] for k in self.keyboards if pkg_map.get(k)})
        return {
            "install_packages": self.install_packages,
            "install_wallpapers": self.install_wallpapers,
            "install_greeter": self.install_greeter,
            "keyboards": list(self.keyboards),
            "default_keyboard": self.keyboards[0] if self.keyboards else "us",
            "ime_packages": ime_pkgs,
            "install_windows": self.install_windows,
            "install_perf": self.install_perf,
            "install_flatpak": self.install_flatpak,
            "install_wallpaper_engine": self.install_wallpaper_engine,
        }


def toggle_keyboard_selection(selected: list[str], layout_id: str) -> list[str]:
    """Toggle a keyboard layout ID while guaranteeing at least one layout stays selected."""
    out = list(selected)
    if layout_id in out:
        if len(out) > 1:
            out.remove(layout_id)
    else:
        out.append(layout_id)
    return out


def _safe_addstr(stdscr: Any, y: int, x: int, text: str, attr: int = 0) -> None:
    max_y, max_x = stdscr.getmaxyx()
    if y < 0 or y >= max_y or x >= max_x:
        return
    clipped = text[: max(0, max_x - x - 1)]
    if clipped:
        try:
            stdscr.addstr(y, x, clipped, attr)
        except curses.error:
            pass


def _run_keyboard_screen(stdscr: Any, current: list[str]) -> list[str]:
    """Dedicated terminal section for selecting keyboard layouts: arrows + Enter, S then Y to confirm."""
    draft = list(current) if current else ["us"]
    cursor = 0
    scroll_top = 0
    confirming_save = False
    status_msg = ""

    while True:
        stdscr.erase()
        max_y, max_x = stdscr.getmaxyx()
        rule_w = min(74, max(20, max_x - 6))

        _safe_addstr(stdscr, 1, 3, "╭" + "─" * (rule_w - 2) + "╮", curses.color_pair(1))
        _safe_addstr(stdscr, 2, 3, "│  pee-dotfiles  •  Keyboard Layout & IME Selector".ljust(rule_w - 1) + "│", curses.A_BOLD | curses.color_pair(1))
        _safe_addstr(stdscr, 3, 3, "╰" + "─" * (rule_w - 2) + "╯", curses.color_pair(1))
        _safe_addstr(
            stdscr,
            4,
            3,
            "Move: ↑/↓ (or j/k)   •   Select/Unselect: Enter   •   Save: S then Y   •   Back: Esc",
            curses.A_DIM,
        )

        list_start_y = 6
        footer_h = 5
        visible_rows = max(4, max_y - list_start_y - footer_h)
        if cursor < scroll_top:
            scroll_top = cursor
        elif cursor >= scroll_top + visible_rows:
            scroll_top = cursor - visible_rows + 1

        for row_idx in range(visible_rows):
            idx = scroll_top + row_idx
            if idx >= len(KEYBOARD_LAYOUT_PRESETS):
                break
            preset = KEYBOARD_LAYOUT_PRESETS[idx]
            pid = preset["id"]
            is_sel = pid in draft
            is_cur = idx == cursor
            mark = "[x]" if is_sel else "[ ]"
            ime_note = f"  ({preset['pkg']})" if preset.get("pkg") else ""
            default_note = "  [default]" if pid == "us" else ""
            line = f" {'▸' if is_cur else ' '} {mark}  {preset['label']}{default_note}{ime_note}"
            attr = curses.color_pair(2) | curses.A_BOLD if is_cur else (curses.color_pair(1) | curses.A_BOLD if is_sel else 0)
            _safe_addstr(stdscr, list_start_y + row_idx, 3, line, attr)

        bar_y = max_y - 4
        _safe_addstr(stdscr, bar_y, 3, "─" * rule_w, curses.color_pair(1) | curses.A_DIM)
        label_map = {p["id"]: p["label"] for p in KEYBOARD_LAYOUT_PRESETS}
        selected_labels = ", ".join(label_map.get(k, k) for k in draft)
        _safe_addstr(stdscr, bar_y + 1, 3, f"Selected ({len(draft)}): {selected_labels}", curses.color_pair(1) | curses.A_BOLD)

        if confirming_save:
            _safe_addstr(
                stdscr,
                bar_y + 2,
                3,
                "Confirm saving these keyboard layouts? Press [Y] to confirm, [N] to keep editing.",
                curses.A_BOLD | curses.color_pair(1),
            )
        elif status_msg:
            _safe_addstr(stdscr, bar_y + 2, 3, status_msg, curses.color_pair(4))
        else:
            _safe_addstr(stdscr, bar_y + 2, 3, "Press [S] when ready to save and confirm.", curses.A_DIM)

        stdscr.refresh()
        ch = stdscr.getch()

        if confirming_save:
            if ch in (ord("y"), ord("Y")):
                return draft
            if ch in (ord("n"), ord("N"), 27):
                confirming_save = False
                status_msg = "Cancelled save — continue selecting layouts."
            continue

        if ch in (curses.KEY_UP, ord("k")):
            cursor = (cursor - 1) % len(KEYBOARD_LAYOUT_PRESETS)
            status_msg = ""
        elif ch in (curses.KEY_DOWN, ord("j")):
            cursor = (cursor + 1) % len(KEYBOARD_LAYOUT_PRESETS)
            status_msg = ""
        elif ch in (curses.KEY_ENTER, 10, 13, ord(" ")):
            pid = KEYBOARD_LAYOUT_PRESETS[cursor]["id"]
            before = len(draft)
            draft = toggle_keyboard_selection(draft, pid)
            if len(draft) == before and pid in draft:
                status_msg = "At least one keyboard layout must stay selected."
            else:
                status_msg = ""
        elif ch in (ord("s"), ord("S")):
            confirming_save = True
            status_msg = ""
        elif ch in (27, ord("q"), ord("Q")):
            return current


def _run_extras_screen(stdscr: Any, choices: InstallChoices) -> None:
    """Optional heavy stacks screen (all installable later inside Settings -> Software / Windows Apps)."""
    items = [
        ("install_windows", "Windows (.exe) Support Stack", "wine-staging, winetricks, umu-launcher, icoutils (~1.2 GB)"),
        ("install_perf", "CachyOS Advanced Schedulers", "scx-scheds + cachyos-ananicy-rules (zram/earlyoom already in Core)"),
        ("install_flatpak", "Flatpak + Flathub Store", "flatpak + Flathub repo for integrated Software Manager"),
        ("install_wallpaper_engine", "Steam Wallpaper Engine Backend", "AUR linux-wallpaperengine-git (compiles C++ source, ~8 min)"),
    ]
    cursor = 0

    while True:
        stdscr.erase()
        max_y, max_x = stdscr.getmaxyx()
        rule_w = min(76, max(20, max_x - 6))

        _safe_addstr(stdscr, 1, 3, "╭" + "─" * (rule_w - 2) + "╮", curses.color_pair(1))
        _safe_addstr(stdscr, 2, 3, "│  pee-dotfiles  •  Optional Extras (Also Installable Later)".ljust(rule_w - 1) + "│", curses.A_BOLD | curses.color_pair(1))
        _safe_addstr(stdscr, 3, 3, "╰" + "─" * (rule_w - 2) + "╯", curses.color_pair(1))
        _safe_addstr(stdscr, 4, 3, "Leave all OFF for a lightning-fast ~45s core install. Enter/Space: Toggle • Esc/S: Back", curses.A_DIM)

        for idx, (attr_name, title, desc) in enumerate(items):
            y = 6 + idx * 3
            val = bool(getattr(choices, attr_name))
            is_cur = idx == cursor
            mark = "[x]" if val else "[ ]"
            line = f" {'▸' if is_cur else ' '} {mark}  {title}"
            attr = curses.color_pair(2) | curses.A_BOLD if is_cur else (curses.color_pair(1) | curses.A_BOLD if val else 0)
            _safe_addstr(stdscr, y, 3, line, attr)
            _safe_addstr(stdscr, y + 1, 10, desc, curses.A_DIM)

        _safe_addstr(stdscr, 19, 3, "Press [Enter]/[Space] to toggle • [S] or [Esc] to return to main menu.", curses.color_pair(1))
        stdscr.refresh()
        ch = stdscr.getch()

        if ch in (curses.KEY_UP, ord("k")):
            cursor = (cursor - 1) % len(items)
        elif ch in (curses.KEY_DOWN, ord("j")):
            cursor = (cursor + 1) % len(items)
        elif ch in (curses.KEY_ENTER, 10, 13, ord(" ")):
            attr_name = items[cursor][0]
            setattr(choices, attr_name, not bool(getattr(choices, attr_name)))
        elif ch in (ord("y"), ord("Y")):
            setattr(choices, items[cursor][0], True)
        elif ch in (ord("n"), ord("N")):
            setattr(choices, items[cursor][0], False)
        elif ch in (27, ord("s"), ord("S"), ord("q"), ord("Q")):
            return


def _run_curses_menu(stdscr: Any, choices: InstallChoices) -> bool:
    curses.curs_set(0)
    curses.start_color()
    curses.use_default_colors()
    # Sleek Yellow installer theme
    curses.init_pair(1, curses.COLOR_YELLOW, -1)
    curses.init_pair(2, curses.COLOR_BLACK, curses.COLOR_YELLOW)
    curses.init_pair(3, curses.COLOR_GREEN, -1)
    curses.init_pair(4, curses.COLOR_YELLOW, -1)
    curses.init_pair(5, curses.COLOR_RED, -1)

    cursor = 0

    while True:
        stdscr.erase()
        max_y, max_x = stdscr.getmaxyx()
        rule_w = min(76, max(20, max_x - 6))

        _safe_addstr(stdscr, 1, 3, "╭" + "─" * (rule_w - 2) + "╮", curses.color_pair(1))
        _safe_addstr(stdscr, 2, 3, "│  ✦ pee-dotfiles Installer  •  Arch Linux + Hyprland (Liquid Glass)".ljust(rule_w - 1) + "│", curses.A_BOLD | curses.color_pair(1))
        _safe_addstr(stdscr, 3, 3, "│  Ultra-fast single-pass official Arch binary setup (~45s core)".ljust(rule_w - 1) + "│", curses.color_pair(1) | curses.A_DIM)
        _safe_addstr(stdscr, 4, 3, "╰" + "─" * (rule_w - 2) + "╯", curses.color_pair(1))
        _safe_addstr(stdscr, 5, 3, "Use ↑/↓ (or 1-7) and press Enter. Zero surprise prompts after Confirm!", curses.A_DIM)

        rows = [
            ("1. Install core packages?", "Y" if choices.install_packages else "N", choices.install_packages),
            ("2. Wallpaper packs?", "Y" if choices.install_wallpapers else "N", choices.install_wallpapers),
            ("3. Keyboard layout", choices.keyboard_summary(), True),
            ("4. Liquid Glass Greeter?", "Y" if choices.install_greeter else "N", choices.install_greeter),
            ("5. Optional extras", choices.extras_summary(), choices.extras_summary() != "None (Fast ~45s)"),
            ("6. Abort", "Exit without installing", False),
            ("7. Confirm & Install", "Start single-pass installation now", True),
        ]

        for idx, (label, val, positive) in enumerate(rows):
            y = 7 + idx * 2
            is_cur = idx == cursor
            prefix = "▸ " if is_cur else "  "
            text = f"{prefix}{label:<27} [ {val} ]" if idx < 5 else f"{prefix}{label:<27}   {val}"
            if is_cur:
                attr = curses.color_pair(2) | curses.A_BOLD
            elif idx == 5:
                attr = curses.color_pair(5)
            elif idx == 6:
                attr = curses.color_pair(1) | curses.A_BOLD
            else:
                attr = curses.color_pair(1) if positive else curses.A_DIM
            _safe_addstr(stdscr, y, 3, text, attr)

        _safe_addstr(stdscr, 22, 3, "─" * rule_w, curses.color_pair(1) | curses.A_DIM)
        _safe_addstr(
            stdscr,
            23,
            3,
            "Core includes: Hyprland, Waybar, awww, SwayNC, Liquid Glass Greeter, Kitty, Nautilus, ZRAM & Fonts",
            curses.A_DIM,
        )

        stdscr.refresh()
        ch = stdscr.getch()

        if ch in (curses.KEY_UP, ord("k")):
            cursor = (cursor - 1) % 7
        elif ch in (curses.KEY_DOWN, ord("j")):
            cursor = (cursor + 1) % 7
        elif ch in (ord("1"), ord("2"), ord("3"), ord("4"), ord("5"), ord("6"), ord("7")):
            cursor = ch - ord("1")
            if cursor == 0:
                choices.install_packages = not choices.install_packages
            elif cursor == 1:
                choices.install_wallpapers = not choices.install_wallpapers
            elif cursor == 2:
                choices.keyboards = _run_keyboard_screen(stdscr, choices.keyboards)
            elif cursor == 3:
                choices.install_greeter = not choices.install_greeter
            elif cursor == 4:
                _run_extras_screen(stdscr, choices)
            elif cursor == 5:
                return False
            elif cursor == 6:
                return True
        elif ch in (ord("y"), ord("Y")):
            if cursor == 0:
                choices.install_packages = True
            elif cursor == 1:
                choices.install_wallpapers = True
            elif cursor == 3:
                choices.install_greeter = True
        elif ch in (ord("n"), ord("N")):
            if cursor == 0:
                choices.install_packages = False
            elif cursor == 1:
                choices.install_wallpapers = False
            elif cursor == 3:
                choices.install_greeter = False
        elif ch in (curses.KEY_ENTER, 10, 13, ord(" ")):
            if cursor == 0:
                choices.install_packages = not choices.install_packages
            elif cursor == 1:
                choices.install_wallpapers = not choices.install_wallpapers
            elif cursor == 2:
                choices.keyboards = _run_keyboard_screen(stdscr, choices.keyboards)
            elif cursor == 3:
                choices.install_greeter = not choices.install_greeter
            elif cursor == 4:
                _run_extras_screen(stdscr, choices)
            elif cursor == 5:
                return False
            elif cursor == 6:
                return True
        elif ch in (27, ord("q"), ord("Q")):
            return False


def main() -> int:
    parser = argparse.ArgumentParser(description="Interactive pre-install menu for pee-dotfiles")
    parser.add_argument("--out", required=True, help="JSON path to write selected install options")
    parser.add_argument("--install-packages", type=int, default=1)
    parser.add_argument("--install-wallpapers", type=int, default=1)
    parser.add_argument("--install-greeter", type=int, default=1)
    parser.add_argument("--install-windows", type=int, default=0)
    parser.add_argument("--install-perf", type=int, default=0)
    parser.add_argument("--install-flatpak", type=int, default=0)
    parser.add_argument("--install-wallpaper-engine", type=int, default=0)
    parser.add_argument("--keyboards", default="us")
    args = parser.parse_args()

    kbs = [k.strip() for k in args.keyboards.split(",") if k.strip()] or ["us"]
    choices = InstallChoices(
        install_packages=bool(args.install_packages),
        install_wallpapers=bool(args.install_wallpapers),
        install_greeter=bool(args.install_greeter),
        keyboards=kbs,
        install_windows=bool(args.install_windows),
        install_perf=bool(args.install_perf),
        install_flatpak=bool(args.install_flatpak),
        install_wallpaper_engine=bool(args.install_wallpaper_engine),
    )

    confirmed = curses.wrapper(_run_curses_menu, choices)
    if not confirmed:
        return EXIT_ABORT

    out_path = Path(args.out)
    out_path.write_text(json.dumps(choices.to_dict(), indent=2) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
