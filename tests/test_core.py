"""Automated unit and integration tests for pee-dotfiles."""

from __future__ import annotations

import datetime as dt
import importlib.util
import json
import os
import struct
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "lib"))


class TestPeeDotfilesCore(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.tmp_path = Path(self.tmp.name)

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_settings_roundtrip_and_merge(self) -> None:
        from pee.settings import get_default_settings, get_unused_waybar_modules, load_settings, save_settings

        settings_file = self.tmp_path / "settings.json"
        # Write partial user settings and verify defaults are merged cleanly
        settings_file.write_text(json.dumps({"waybar": {"max_workspaces": 6, "mode": "autohide-float"}}), encoding="utf-8")
        loaded = load_settings(settings_file)
        self.assertEqual(loaded["waybar"]["max_workspaces"], 6)
        self.assertEqual(loaded["waybar"]["mode"], "autohide-float")
        self.assertEqual(loaded["home"]["keyboard_layouts"], ["us"])
        self.assertEqual(loaded["home"]["default_keyboard"], "us")

        # Removing battery from waybar moves it into unused modules
        loaded["waybar"]["modules_right"] = [m for m in loaded["waybar"]["modules_right"] if m != "battery"]
        unused = get_unused_waybar_modules(loaded)
        self.assertIn("battery", unused)

        save_settings(loaded, settings_file)
        reloaded = load_settings(settings_file)
        self.assertEqual(reloaded["waybar"]["max_workspaces"], 6)
        self.assertNotIn("battery", reloaded["waybar"]["modules_right"])

    def test_generators_produce_valid_configs(self) -> None:
        import pee.generators as gen
        import pee.paths as paths
        from pee.settings import NOTIFICATION_POSITIONS, get_default_settings

        # Redirect generated outputs into isolated temp dir
        orig = (
            gen.HYPR_DIR,
            gen.HYPR_CONF_D,
            gen.WAYBAR_DIR,
            gen.SWAYNC_DIR,
            gen.FASTFETCH_DIR,
            gen.FCITX5_DIR,
            gen.KITTY_DIR,
        )
        try:
            gen.HYPR_DIR = self.tmp_path / "hypr"
            gen.HYPR_CONF_D = gen.HYPR_DIR / "conf.d"
            gen.WAYBAR_DIR = self.tmp_path / "waybar"
            gen.SWAYNC_DIR = self.tmp_path / "swaync"
            gen.FASTFETCH_DIR = self.tmp_path / "fastfetch"
            gen.FCITX5_DIR = self.tmp_path / "fcitx5"
            gen.KITTY_DIR = self.tmp_path / "kitty"

            settings = get_default_settings()
            from pee.settings import get_unused_waybar_modules

            # Verify Kitty is 80% transparent by default and blur/opacity defaults are generated
            self.assertAlmostEqual(settings["home"]["kitty_opacity"], 0.80)
            kitty_def = gen.generate_kitty_overrides(settings).read_text(encoding="utf-8")
            self.assertIn("background_opacity 0.80", kitty_def)
            self.assertIn("background_blur 1", kitty_def)

            # Verify custom blur, opacity, VFR, animations & accent sync in Hyprland look + Kitty overrides
            settings["home"]["blur_size"] = 9
            settings["home"]["blur_passes"] = 3
            settings["home"]["window_active_opacity"] = 0.92
            settings["home"]["window_inactive_opacity"] = 0.84
            settings["home"]["kitty_opacity"] = 0.74
            settings["home"]["accent_color"] = "#cba6f7"
            settings["home"]["auto_theme_matugen"] = False
            look_custom = gen.generate_hypr_look(settings).read_text(encoding="utf-8")
            self.assertIn("size = 9", look_custom)
            self.assertIn("passes = 3", look_custom)
            self.assertIn("active_opacity = 0.92", look_custom)
            self.assertIn("inactive_opacity = 0.84", look_custom)
            self.assertNotIn("vfr =", look_custom)
            self.assertIn("middle_click_paste = false", look_custom)
            self.assertIn('style = "slidefade 16%"', look_custom)
            kitty_custom = gen.generate_kitty_overrides(settings).read_text(encoding="utf-8")
            self.assertIn("background_opacity 0.74", kitty_custom)
            self.assertIn("cursor #cba6f7", kitty_custom)
            self.assertIn("active_tab_background #cba6f7", kitty_custom)

            # Verify exact requested default layout & 8 workspaces
            self.assertEqual(settings["waybar"]["max_workspaces"], 8)
            self.assertEqual(
                settings["waybar"]["modules_left"],
                ["custom/search", "custom/settings", "hyprland/workspaces"],
            )
            self.assertEqual(settings["waybar"]["modules_center"], ["custom/weather", "clock"])
            self.assertEqual(
                settings["waybar"]["modules_right"],
                ["tray", "custom/keyboard", "wireplumber", "bluetooth", "network", "battery", "custom/notification"],
            )
            unused = get_unused_waybar_modules(settings)
            for optional_stat in ("cpu", "memory", "custom/gpu"):
                self.assertIn(optional_stat, unused)

            # Verify default Waybar stacks Weather above Time in center
            wb_def_cfg, _wb_def_css = gen.generate_waybar(settings)
            wb_def = json.loads(wb_def_cfg.read_text(encoding="utf-8"))
            self.assertEqual(wb_def["modules-center"], ["group/weather-clock"])
            self.assertEqual(wb_def["group/weather-clock"]["orientation"], "vertical")
            self.assertEqual(wb_def["group/weather-clock"]["modules"], ["custom/weather", "clock"])

            # Verify Left / Right / Bottom Waybar positions
            for side in ("bottom", "left", "right"):
                settings["waybar"]["position"] = side
                side_cfg, _side_css = gen.generate_waybar(settings)
                side_data = json.loads(side_cfg.read_text(encoding="utf-8"))
                self.assertEqual(side_data["position"], side)
                if side in ("left", "right"):
                    self.assertIn("width", side_data)
                    self.assertNotIn("height", side_data)
                else:
                    self.assertIn("height", side_data)
            settings["waybar"]["position"] = "top"

            settings["waybar"]["max_workspaces"] = 7
            settings["waybar"]["mode"] = "autohide-fill"
            settings["waybar"]["transparency"] = 0.72
            settings["home"]["keyboard_layouts"] = ["bamboo", "us", "gb", "au"]
            settings["home"]["default_keyboard"] = "bamboo"
            settings["home"]["low_ram_mode"] = True

            # Workspaces (Hyprland 0.57+ Lua)
            ws_file = gen.generate_hypr_workspaces(settings)
            ws_txt = ws_file.read_text(encoding="utf-8")
            self.assertEqual(ws_file.name, "user-workspaces.lua")
            self.assertIn("for i = 1, 7 do", ws_txt)
            self.assertIn("hl.dsp.focus({ workspace = i })", ws_txt)
            self.assertIn("hl.dsp.window.move({ workspace = i })", ws_txt)

            # Low-RAM Hyprland look & crisp 1px hairline window border
            look_txt = gen.generate_hypr_look(settings).read_text(encoding="utf-8")
            self.assertIn("border_size = 1", look_txt)
            self.assertIn("resize_on_border = true", look_txt)
            self.assertIn("enabled = false", look_txt)

            # Input + Fcitx5 Vietnamese Telex + EN US/UK/AU
            _hi, fcitx_file = gen.generate_hypr_input_and_fcitx5(settings)
            fcitx_txt = fcitx_file.read_text(encoding="utf-8")
            self.assertIn("DefaultIM=bamboo", fcitx_txt)
            self.assertIn("Name=keyboard-gb", fcitx_txt)
            self.assertIn("Name=keyboard-au", fcitx_txt)

            # Waybar JSON & CSS
            wb_cfg, wb_css = gen.generate_waybar(settings)
            wb_data = json.loads(wb_cfg.read_text(encoding="utf-8"))
            self.assertTrue(wb_data["start_hidden"])
            self.assertEqual(wb_data["hyprland/workspaces"]["persistent-workspaces"]["*"], 7)
            self.assertEqual(wb_data["hyprland/workspaces"]["sort-by"], "number")
            self.assertNotIn("sort-by-number", wb_data["hyprland/workspaces"])
            self.assertEqual(wb_data["custom/notification"]["exec-if"], "command -v swaync-client")
            self.assertEqual(wb_data["margin-top"], 0)
            self.assertIn("rgba(18, 19, 28, 0.72)", wb_css.read_text(encoding="utf-8"))

            # SwayNC across all 7 requested positions
            for pos_id, _label in NOTIFICATION_POSITIONS:
                settings["notifications"]["position"] = pos_id
                s_cfg, s_css = gen.generate_swaync(settings)
                parsed = json.loads(s_cfg.read_text(encoding="utf-8"))
                self.assertIn(parsed["positionX"], ("left", "center", "right"))
                self.assertIn(parsed["positionY"], ("top", "bottom"))
                if pos_id == "center":
                    self.assertIn("margin-top: 340px", s_css.read_text(encoding="utf-8"))

            # Hyprlock & Fastfetch (with Nerd Font icons, circle color swatches & truecolor accent)
            hl = gen.generate_hyprlock(settings)
            self.assertIn("input-field", hl.read_text(encoding="utf-8"))

            custom_logo = self.tmp_path / "logo.txt"
            custom_logo.write_text("PEE\n", encoding="utf-8")
            settings["home"]["fastfetch_logo_mode"] = "ascii"
            settings["home"]["fastfetch_logo_path"] = str(custom_logo)
            ff = json.loads(gen.generate_fastfetch(settings).read_text(encoding="utf-8"))
            self.assertEqual(ff["logo"]["source"], str(custom_logo))
            self.assertEqual(ff["display"]["color"]["keys"], "38;2;203;166;247")
            self.assertIn({"type": "colors", "symbol": "circle"}, ff["modules"])
        finally:
            (
                gen.HYPR_DIR,
                gen.HYPR_CONF_D,
                gen.WAYBAR_DIR,
                gen.SWAYNC_DIR,
                gen.FASTFETCH_DIR,
                gen.FCITX5_DIR,
                gen.KITTY_DIR,
            ) = orig

    def test_wallpaper_scanner_and_filters(self) -> None:
        from pee.settings import get_default_settings
        from pee.wallpaper import classify_rgb, filter_wallpapers, scan_wallpapers

        self.assertEqual(classify_rgb(230, 30, 30), "red")
        self.assertEqual(classify_rgb(30, 100, 240), "blue")
        self.assertEqual(classify_rgb(12, 12, 16), "neutral")
        self.assertEqual(classify_rgb(240, 242, 245), "neutral")

        pics = self.tmp_path / "pics"
        pics.mkdir()
        steam = self.tmp_path / "431960"
        we_item = steam / "123456789"
        we_item.mkdir(parents=True)

        # Create dummy files (1x1 PNG/GIF if PIL present, else empty stub)
        (pics / "minimal_mountain.png").write_bytes(b"")
        (pics / "neon_rain.gif").write_bytes(b"GIF89a")
        (we_item / "project.json").write_text(json.dumps({"title": "Cyberpunk Rain", "preview": "preview.jpg"}), encoding="utf-8")
        (we_item / "preview.jpg").write_bytes(b"")

        settings = get_default_settings()
        settings["wallpaper"]["pictures_dir"] = str(pics)
        settings["wallpaper"]["steam_workshop_dir"] = str(steam)

        items = scan_wallpapers(settings)
        kinds = {i.kind for i in items}
        self.assertEqual(kinds, {"wallpaper_engine", "gif", "picture"})
        self.assertEqual(len(filter_wallpapers(items, live_filter="live")), 2)
        self.assertEqual(len(filter_wallpapers(items, live_filter="static")), 1)
        self.assertEqual(len(filter_wallpapers(items, query="cyberpunk")), 1)

    def test_nightlight_overnight_schedule(self) -> None:
        # Load pee-nightlight script as module to test schedule logic
        nl_path = REPO_ROOT / "bin" / "pee-nightlight"
        loader = importlib.machinery.SourceFileLoader("pee_nightlight_mod", str(nl_path))
        spec = importlib.util.spec_from_loader(loader.name, loader)
        assert spec is not None
        mod = importlib.util.module_from_spec(spec)
        loader.exec_module(mod)

        self.assertTrue(mod.is_within_schedule("20:00", "06:00", dt.datetime(2026, 12, 21, 22, 30)))
        self.assertTrue(mod.is_within_schedule("20:00", "06:00", dt.datetime(2026, 12, 21, 3, 15)))
        self.assertFalse(mod.is_within_schedule("20:00", "06:00", dt.datetime(2026, 12, 21, 14, 0)))

    def test_windows_exe_pe_detection_and_presets(self) -> None:
        from pee.exe_manager import detect_pe_arch, guess_preset_for_exe, scan_exe_dependencies

        # Build minimal synthetic 32-bit and 64-bit PE headers with embedded DLL import names
        def make_pe(path: Path, machine: int, extra: bytes = b"") -> None:
            buf = bytearray(128)
            buf[0:2] = b"MZ"
            struct.pack_into("<I", buf, 60, 64)
            buf[64:68] = b"PE\x00\x00"
            struct.pack_into("<H", buf, 68, machine)
            path.write_bytes(bytes(buf) + extra)

        exe32 = self.tmp_path / "office2016_setup.exe"
        exe64 = self.tmp_path / "my_unity_game.exe"
        exe_dotnet = self.tmp_path / "utility_tool.exe"
        exe_dx12 = self.tmp_path / "render_demo.exe"
        make_pe(exe32, 0x014C, b"MSVCR120.dll\x00riched20.dll\x00")
        make_pe(exe64, 0x8664, b"d3d11.dll\x00vcruntime140.dll\x00")
        make_pe(exe_dotnet, 0x8664, b"mscoree.dll\x00vcruntime140.dll\x00")
        make_pe(exe_dx12, 0x8664, b"d3d12.dll\x00mfplat.dll\x00")

        self.assertEqual(detect_pe_arch(exe32), "win32")
        self.assertEqual(detect_pe_arch(exe64), "win64")
        self.assertEqual(guess_preset_for_exe(exe32), "office_legacy")
        self.assertEqual(guess_preset_for_exe(exe64), "game")
        self.assertEqual(guess_preset_for_exe(exe_dotnet), "dotnet")
        self.assertEqual(guess_preset_for_exe(exe_dx12), "game")
        self.assertIn("vcrun2013", scan_exe_dependencies(exe32))
        self.assertIn("riched20", scan_exe_dependencies(exe32))
        self.assertIn("dxvk", scan_exe_dependencies(exe64))
        self.assertIn("vcrun2022", scan_exe_dependencies(exe64))
        self.assertIn("dotnet48", scan_exe_dependencies(exe_dotnet))
        self.assertIn("vkd3d", scan_exe_dependencies(exe_dx12))
        self.assertIn("mf", scan_exe_dependencies(exe_dx12))

    def test_perf_script_valid_bash(self) -> None:
        from pee.perf_manager import build_apply_script
        from pee.settings import get_default_settings

        script = build_apply_script(get_default_settings())
        res = subprocess.run(["bash", "-n"], input=script, text=True, capture_output=True)
        self.assertEqual(res.returncode, 0, res.stderr)

    def test_keybinds_match_user_spec(self) -> None:
        import pee.generators as gen
        from pee.settings import get_default_settings

        kb = (REPO_ROOT / "config" / "hypr" / "lua" / "keybinds.lua").read_text(encoding="utf-8")
        for expected in (
            '"SUPER + W", hl.dsp.exec_cmd("pee-wallpaper-selector")',
            '"SUPER + D", hl.dsp.exec_cmd("pee-launcher")',
            '"SUPER + H", hl.dsp.exec_cmd("pee-settings")',
            '"ALT + F4", hl.dsp.window.close()',
            '"CTRL + ALT + R", hl.dsp.exec_cmd("pee-record toggle")',
            '"SUPER + Print", hl.dsp.exec_cmd("pee-screenshot")',
            '"SUPER + Return", hl.dsp.exec_cmd("pee-terminal")',
            '"SUPER + E", hl.dsp.exec_cmd("nautilus")',
            '"SUPER + F", hl.dsp.window.fullscreen(',
            '"SUPER + V", hl.dsp.window.float(',
            '"SUPER + L", hl.dsp.exec_cmd("hyprlock")',
        ):
            self.assertIn(expected, kb)
        for forbidden in ("XF86Audio", "XF86MonBrightness"):
            self.assertNotIn(forbidden, kb)

        # Verify dynamic keybind customization from Home settings (accepts both legacy comma and Lua + format)
        orig_conf_d = gen.HYPR_CONF_D
        try:
            gen.HYPR_CONF_D = self.tmp_path / "hypr" / "lua"
            settings = get_default_settings()
            settings["home"]["keybinds"]["settings"] = "SUPER SHIFT, S"
            out = gen.generate_hypr_keybinds(settings).read_text(encoding="utf-8")
            self.assertIn('hl.bind("SUPER + SHIFT + S", hl.dsp.exec_cmd("pee-settings")', out)
            self.assertIn('hl.bind("SUPER + E", hl.dsp.exec_cmd("nautilus")', out)
            self.assertIn('hl.bind("SUPER + Return", hl.dsp.exec_cmd("pee-terminal")', out)
            self.assertNotIn("XF86Audio", out)
            self.assertNotIn("XF86MonBrightness", out)
        finally:
            gen.HYPR_CONF_D = orig_conf_d

    def test_installer_tui_and_starter_wallpapers(self) -> None:
        from pee.installer_tui import InstallChoices, toggle_keyboard_selection
        from pee.settings import KEYBOARD_LAYOUT_PRESETS

        # At least 15 selectable keyboard layouts, with English (US) first
        self.assertGreaterEqual(len(KEYBOARD_LAYOUT_PRESETS), 15)
        self.assertEqual(KEYBOARD_LAYOUT_PRESETS[0]["id"], "us")

        # Toggling keeps at least one layout selected
        sel = ["us"]
        self.assertEqual(toggle_keyboard_selection(sel, "us"), ["us"])
        sel = toggle_keyboard_selection(sel, "bamboo")
        self.assertEqual(sel, ["us", "bamboo"])
        sel = toggle_keyboard_selection(sel, "jp")
        choices = InstallChoices(install_packages=True, install_wallpapers=True, keyboards=sel)
        data = choices.to_dict()
        self.assertEqual(data["default_keyboard"], "us")
        self.assertIn("fcitx5-bamboo", data["ime_packages"])
        self.assertIn("fcitx5-mozc", data["ime_packages"])

        # Bundled starter wallpaper pack exists with 5 images
        wp_dir = REPO_ROOT / "assets" / "wallpapers"
        imgs = list(wp_dir.glob("*.jpg"))
        self.assertEqual(len(imgs), 5)

    def test_greeter_configs_and_script(self) -> None:
        import tomllib

        greetd_dir = REPO_ROOT / "config" / "greetd"
        cfg = tomllib.loads((greetd_dir / "config.toml").read_text(encoding="utf-8"))
        self.assertIn("Hyprland --config /etc/greetd/hyprland-greeter.lua", cfg["default_session"]["command"])
        self.assertTrue((greetd_dir / "hyprland-greeter.lua").is_file())
        rg = tomllib.loads((greetd_dir / "regreet.toml").read_text(encoding="utf-8"))
        self.assertEqual(rg["background"]["path"], "/usr/share/backgrounds/pee-dotfiles/greeter.jpg")

        loader = importlib.machinery.SourceFileLoader("pee_greeter_mod", str(REPO_ROOT / "bin" / "pee-greeter"))
        spec = importlib.util.spec_from_loader(loader.name, loader)
        assert spec is not None
        mod = importlib.util.module_from_spec(spec)
        loader.exec_module(mod)

        css = mod.render_regreet_css("#cba6f7")
        self.assertIn("#cba6f7", css)
        self.assertIn("203, 166, 247", css)

        script = mod.build_greeter_install_script(accent_hex="#cba6f7", enable_service=True)
        self.assertIn("hyprland-greeter.lua", script)
        res = subprocess.run(["bash", "-n"], input=script, text=True, capture_output=True)
        self.assertEqual(res.returncode, 0, res.stderr)

    def test_windowrules_matugen_tray_and_safe_math(self) -> None:
        import shutil
        import pee.generators as gen
        from pee.settings import get_default_settings

        # 1. Verify Hyprland 0.57+ Lua windowrules, layerrules, and gesture syntax
        wr = (REPO_ROOT / "config" / "hypr" / "lua" / "windowrules.lua").read_text(encoding="utf-8")
        for app_id in ("dev\\\\.piss96\\\\.pee\\\\.Settings", "dev\\\\.piss96\\\\.pee\\\\.Launcher", "dev\\\\.piss96\\\\.pee\\\\.WallpaperSelector"):
            self.assertIn(app_id, wr)
        self.assertIn("hl.window_rule({", wr)
        self.assertIn("hl.layer_rule({", wr)
        self.assertIn('namespace = "waybar"', wr)
        self.assertIn('namespace = "pee-dock"', wr)
        self.assertIn('namespace = "pee-wallpaper-selector"', wr)

        inp = (REPO_ROOT / "config" / "hypr" / "lua" / "input.lua").read_text(encoding="utf-8")
        self.assertIn('action = "workspace"', inp)
        self.assertIn("tap_to_click = true", inp)
        self.assertNotIn("tap-to-click", inp)

        # 2. Verify matugen stubs, user-autostart tray applets, Hyprland 0.57+ Lua look, Hyprlock 0.8+, and scratchpad/power binds
        orig = (gen.HYPR_DIR, gen.HYPR_CONF_D, gen.KITTY_DIR, gen.WAYBAR_DIR)
        try:
            gen.HYPR_DIR = self.tmp_path / "hypr"
            gen.HYPR_CONF_D = self.tmp_path / "hypr" / "lua"
            gen.KITTY_DIR = self.tmp_path / "kitty"
            gen.WAYBAR_DIR = self.tmp_path / "waybar"
            s = get_default_settings()
            s["tray"]["show_network_applet"] = True
            s["tray"]["show_udiskie"] = True
            gen.ensure_matugen_stubs(s)
            self.assertTrue((gen.HYPR_CONF_D / "colors-matugen.lua").is_file())
            self.assertTrue((gen.KITTY_DIR / "colors-matugen.conf").is_file())
            ua = gen.generate_user_autostart(s).read_text(encoding="utf-8")
            self.assertIn("nm-applet", ua)
            self.assertIn("udiskie", ua)
            look_out = gen.generate_hypr_look(s).read_text(encoding="utf-8")
            self.assertIn('match = { class = "^(kitty)$" }', look_out)
            self.assertIn("hl.config({", look_out)
            lock_out = gen.generate_hyprlock(s).read_text(encoding="utf-8")
            self.assertIn("hide_cursor = true", lock_out)
            self.assertNotIn("grace =", lock_out)
            self.assertNotIn("no_fade_in =", lock_out)
            kb_out = gen.generate_hypr_keybinds(s).read_text(encoding="utf-8")
            self.assertIn('hl.dsp.workspace.toggle_special("magic")', kb_out)
            self.assertIn('hl.dsp.exec_cmd("pee-power-menu")', kb_out)
            gen.generate_hypr_workspaces(s)
            gen.generate_hypr_monitors(s)
            gen.generate_hypr_input_and_fcitx5(s)

            # Execute ALL static + generated Hyprland Lua configs inside real Lua 5.4 against a mock Hyprland 0.57 `hl` API
            lua_bin = shutil.which("lua5.4") or shutil.which("lua")
            if lua_bin:
                for base_lua in ("env.lua", "autostart.lua", "look.lua", "input.lua", "keybinds.lua", "windowrules.lua"):
                    shutil.copy2(REPO_ROOT / "config" / "hypr" / "lua" / base_lua, gen.HYPR_CONF_D / base_lua)
                shutil.copy2(REPO_ROOT / "config" / "hypr" / "hyprland.lua", gen.HYPR_DIR / "hyprland.lua")
                harness = """
local binds = 0
local function stub_table(name)
    return setmetatable({}, {
        __index = function(_, k)
            return function(...) return { _fn = name .. "." .. k, ... } end
        end
    })
end
hl = {
    monitor = function(t) assert(type(t) == "table" and type(t.output) == "string") end,
    env = function(k, v) assert(type(k) == "string" and type(v) == "string") end,
    config = function(t) assert(type(t) == "table") end,
    curve = function(n, t) assert(type(n) == "string" and type(t) == "table") end,
    animation = function(t) assert(type(t) == "table" and type(t.leaf) == "string") end,
    gesture = function(t) assert(type(t) == "table" and type(t.fingers) == "number") end,
    window_rule = function(t) assert(type(t) == "table" and type(t.match) == "table") return { set_enabled = function() end } end,
    layer_rule = function(t) assert(type(t) == "table" and type(t.match) == "table") return { set_enabled = function() end } end,
    workspace_rule = function(t) assert(type(t) == "table" and type(t.workspace) == "string") end,
    bind = function(keys, action, flags)
        assert(type(keys) == "string" and #keys > 0)
        assert(type(action) == "table" or type(action) == "function")
        if flags ~= nil then assert(type(flags) == "table") end
        binds = binds + 1
    end,
    on = function(ev, cb) assert(type(ev) == "string" and type(cb) == "function") cb() end,
    exec_cmd = function(cmd) assert(type(cmd) == "string") end,
    dsp = {
        exec_cmd = function(cmd) assert(type(cmd) == "string") return { "exec_cmd", cmd } end,
        exit = function() return { "exit" } end,
        no_op = function() return { "no_op" } end,
        focus = function(t) assert(type(t) == "table") return { "focus", t } end,
        window = stub_table("window"),
        workspace = stub_table("workspace"),
    },
}
local hypr_dir = os.getenv("PEE_TEST_HYPR_DIR")
local greeter_lua = os.getenv("PEE_TEST_GREETER")
package.path = hypr_dir .. "/?.lua;" .. package.path
dofile(hypr_dir .. "/hyprland.lua")
assert(binds >= 35, "Expected >=35 binds, got " .. tostring(binds))
binds = 0
dofile(greeter_lua)
assert(binds >= 1, "Expected >=1 bind in greeter config")
"""
                lua_env = dict(os.environ)
                lua_env["PEE_TEST_HYPR_DIR"] = str(gen.HYPR_DIR)
                lua_env["PEE_TEST_GREETER"] = str(REPO_ROOT / "config" / "greetd" / "hyprland-greeter.lua")
                res = subprocess.run(
                    [lua_bin, "-e", harness],
                    capture_output=True,
                    text=True,
                    env=lua_env,
                )
                self.assertEqual(res.returncode, 0, f"Lua harness failed:\n{res.stderr}\n{res.stdout}")
        finally:
            gen.HYPR_DIR, gen.HYPR_CONF_D, gen.KITTY_DIR, gen.WAYBAR_DIR = orig

        # 3. Verify safe AST calculator logic (without importing GTK)
        import ast as _ast
        src = (REPO_ROOT / "lib" / "pee" / "ui" / "launcher_app.py").read_text(encoding="utf-8")
        tree = _ast.parse(src)
        ns: dict[str, object] = {"ast": _ast, "operator": __import__("operator"), "Any": object}
        for node in tree.body:
            if isinstance(node, _ast.AnnAssign) and getattr(node.target, "id", "") == "_SAFE_OPS":
                exec(compile(_ast.Module(body=[node], type_ignores=[]), "<calc>", "exec"), ns)
            elif isinstance(node, _ast.FunctionDef) and node.name == "safe_eval_math":
                exec(compile(_ast.Module(body=[node], type_ignores=[]), "<calc>", "exec"), ns)
        safe_eval_math = ns["safe_eval_math"]  # type: ignore[assignment]
        self.assertEqual(safe_eval_math("= 24 * 365"), "8760")  # type: ignore[operator]
        self.assertEqual(safe_eval_math("(10 + 5) / 2"), "7.5")  # type: ignore[operator]
        self.assertIsNone(safe_eval_math("__import__('os').system('id')"))  # type: ignore[operator]
        self.assertIsNone(safe_eval_math("firefox"))  # type: ignore[operator]

    def test_gtk_theme_layer_shell_awww_and_installer(self) -> None:
        from unittest import mock
        import pee.generators as gen
        from pee.settings import get_default_settings
        from pee.ui.layer_shell import is_layer_shell_available
        from pee.ui.theme import build_css, resolve_icon_name

        # 1. Theme CSS must scope opaque bg ONLY to pee-app-window and keep overlays 100% transparent
        css = build_css("#cba6f7")
        self.assertIn("#cba6f7", css)
        self.assertIn("window.pee-app-window", css)
        self.assertNotIn("\nwindow, .background {", css)
        for overlay_cls in (
            "window.dock-window",
            "window.wp-selector-window",
            "window.launcher-overlay-window",
            "window.power-overlay-window",
        ):
            self.assertIn(overlay_cls, css)
        self.assertEqual(resolve_icon_name(None, ""), "application-x-executable-symbolic")
        self.assertEqual(resolve_icon_name(None, "preferences-system"), "preferences-system")

        # 2. GTK3 & GTK4 settings.ini generation (compact Inter 9 default + customizable ui_font_size)
        orig_gtk = (gen.GTK3_DIR, gen.GTK4_DIR)
        try:
            gen.GTK3_DIR = self.tmp_path / "gtk-3.0"
            gen.GTK4_DIR = self.tmp_path / "gtk-4.0"
            s_gtk = get_default_settings()
            g3, g4 = gen.generate_gtk_settings(s_gtk)
            for p in (g3, g4):
                txt = p.read_text(encoding="utf-8")
                self.assertIn("gtk-application-prefer-dark-theme=1", txt)
                self.assertIn("gtk-font-name=Inter 9", txt)
                self.assertIn("gtk-cursor-theme-size=20", txt)

            s_gtk["home"]["ui_font_size"] = 8.5
            g3_s, g4_s = gen.generate_gtk_settings(s_gtk)
            for p in (g3_s, g4_s):
                self.assertIn("gtk-font-name=Inter 8.5", p.read_text(encoding="utf-8"))
        finally:
            gen.GTK3_DIR, gen.GTK4_DIR = orig_gtk

        # 3. layer_shell helper safely handles None, and NO static Lua config uses removed Hyprland 0.57 misc.vfr
        self.assertFalse(is_layer_shell_available(None))
        for lua_file in (REPO_ROOT / "config").rglob("*.lua"):
            self.assertNotIn("vfr =", lua_file.read_text(encoding="utf-8"), f"Invalid misc.vfr found in {lua_file}")

        # 4. Wallpaper daemon resolves Arch 2026 'awww' first and falls back to 'swww'
        loader = importlib.machinery.SourceFileLoader("pee_wp_daemon_mod", str(REPO_ROOT / "bin" / "pee-wallpaper-daemon"))
        spec = importlib.util.spec_from_loader(loader.name, loader)
        assert spec is not None
        wp_mod = importlib.util.module_from_spec(spec)
        loader.exec_module(wp_mod)

        with mock.patch("shutil.which", side_effect=lambda b: f"/usr/bin/{b}" if b in ("awww", "awww-daemon") else None):
            self.assertEqual(wp_mod.resolve_wallpaper_backend(), ("/usr/bin/awww", "/usr/bin/awww-daemon"))
        with mock.patch("shutil.which", side_effect=lambda b: f"/usr/bin/{b}" if b in ("swww", "swww-daemon") else None):
            self.assertEqual(wp_mod.resolve_wallpaper_backend(), ("/usr/bin/swww", "/usr/bin/swww-daemon"))

        # 5. install.sh uses single-pass pacman_install_safe with per-package fallback, ParallelDownloads, awww, papirus-icon-theme, cpupower
        inst = (REPO_ROOT / "install.sh").read_text(encoding="utf-8")
        self.assertIn("pacman_install_safe()", inst)
        self.assertIn("still_missing", inst)
        self.assertIn("ParallelDownloads = 8", inst)
        self.assertIn("pee-liquid-greeter", inst)
        self.assertIn("awww", inst)
        self.assertIn("papirus-icon-theme", inst)
        self.assertIn("hyprpolkitagent", inst)
        self.assertIn("cpupower", inst)
        self.assertIn("pee-cpupower-helper", inst)
        inst_no_comments = "\n".join(line for line in inst.splitlines() if not line.lstrip().startswith("#"))
        for bloat in ("pipewire-utils", "noto-fonts-extra", "ttf-firacode-nerd", "sushi"):
            self.assertNotIn(bloat, inst_no_comments)
        res = subprocess.run(["bash", "-n", str(REPO_ROOT / "install.sh")], capture_output=True, text=True)
        self.assertEqual(res.returncode, 0, res.stderr)

    def test_launch_isolation_cpupower_smart_gaps_and_compact_ui(self) -> None:
        import pee.generators as gen
        from pee.perf_manager import build_apply_script
        from pee.settings import LAUNCHER_POSITIONS, get_default_settings
        from pee.ui.launcher_app import clean_desktop_exec
        from pee.ui.layer_shell import clean_launch_env

        # 1. LD_PRELOAD isolation prevents libgtk4-layer-shell from crashing Discord/Electron/GTK3 apps
        cleaned = clean_launch_env(
            {
                "PATH": "/usr/bin",
                "LD_PRELOAD": "/usr/lib/libgtk4-layer-shell.so.0:/usr/lib/libgamemodeauto.so.0",
                "PEE_LS_PRELOADED": "1",
            }
        )
        self.assertNotIn("PEE_LS_PRELOADED", cleaned)
        self.assertEqual(cleaned.get("LD_PRELOAD"), "/usr/lib/libgamemodeauto.so.0")

        cleaned_empty = clean_launch_env(
            {
                "PATH": "/usr/bin",
                "LD_PRELOAD": "/usr/lib/libgtk4-layer-shell.so.0",
                "PEE_LS_PRELOADED": "1",
            }
        )
        self.assertNotIn("LD_PRELOAD", cleaned_empty)

        # 2. Desktop Exec parsing preserves quoted paths with spaces & cleans Flatpak @@u %U @@ markers
        self.assertEqual(
            clean_desktop_exec('"/opt/My App/discord" --flag="a b" %U'),
            "'/opt/My App/discord' '--flag=a b'",
        )
        self.assertEqual(
            clean_desktop_exec("/usr/bin/flatpak run --command=discord com.discordapp.Discord @@u %U @@"),
            "/usr/bin/flatpak run --command=discord com.discordapp.Discord",
        )

        # 3. cpupower helper syntax & apply script clock-limit unlock
        helper_path = REPO_ROOT / "system" / "pee-cpupower-helper"
        self.assertTrue(helper_path.is_file())
        res = subprocess.run(["bash", "-n", str(helper_path)], capture_output=True, text=True)
        self.assertEqual(res.returncode, 0, res.stderr)
        helper_txt = helper_path.read_text(encoding="utf-8")
        self.assertIn("cpupower frequency-set -g", helper_txt)
        self.assertIn("ignore_ppc", helper_txt)
        self.assertIn("cpuinfo_max_freq", helper_txt)

        s = get_default_settings()
        perf_script = build_apply_script(s)
        self.assertIn("pee-cpupower-helper", perf_script)
        self.assertIn("ignore_ppc=1", perf_script)
        self.assertIn("cpupower.service", perf_script)
        self.assertIn("systemctl mask power-profiles-daemon.service", perf_script)

        # 3b. Verify power-profiles-daemon & powerprofilesctl are fully replaced by cpupower
        from pee.settings import WAYBAR_MODULE_CATALOG, load_settings

        self.assertIn("custom/cpupower", WAYBAR_MODULE_CATALOG)
        self.assertNotIn("power-profiles-daemon", WAYBAR_MODULE_CATALOG)
        self.assertNotIn("powerprofilesctl", (REPO_ROOT / "lib" / "pee" / "perf_manager.py").read_text(encoding="utf-8"))
        self.assertNotIn("powerprofilesctl", (REPO_ROOT / "lib" / "pee" / "backup.py").read_text(encoding="utf-8"))
        inst_src = (REPO_ROOT / "install.sh").read_text(encoding="utf-8")
        # Not in ALL_PACMAN_PKGS, and explicitly disabled/masked if previously present
        pkg_section = inst_src.split("ALL_PACMAN_PKGS=(", 1)[1].split(")", 1)[0]
        self.assertNotIn("power-profiles-daemon", pkg_section)
        self.assertIn("systemctl mask power-profiles-daemon.service", inst_src)

        # Legacy settings migration replaces power-profiles-daemon -> custom/cpupower
        legacy_settings = self.tmp_path / "legacy-settings.json"
        legacy_settings.write_text(
            json.dumps({"waybar": {"modules_right": ["battery", "power-profiles-daemon", "custom/notification"]}}),
            encoding="utf-8",
        )
        migrated = load_settings(legacy_settings)
        self.assertIn("custom/cpupower", migrated["waybar"]["modules_right"])
        self.assertNotIn("power-profiles-daemon", migrated["waybar"]["modules_right"])

        # pee-perf waybar emits valid JSON for custom/cpupower
        wb_perf = subprocess.run(
            [sys.executable, str(REPO_ROOT / "bin" / "pee-perf"), "waybar"],
            capture_output=True,
            text=True,
            check=True,
        )
        wb_perf_data = json.loads(wb_perf.stdout)
        self.assertIn("text", wb_perf_data)
        self.assertIn("tooltip", wb_perf_data)
        self.assertIn(wb_perf_data["class"], ("performance", "balanced", "power-saver"))

        # 4. Compact Caelestia Waybar + 1:1 Global Scaling + Smaller Launcher/Dock/SwayNC/Dialogs
        self.assertEqual(s["screen"]["default_scale"], "1")
        self.assertEqual(s["home"]["ui_font_size"], 9)
        self.assertAlmostEqual(s["home"]["kitty_opacity"], 0.80)
        self.assertAlmostEqual(s["home"]["window_active_opacity"], 1.00)
        self.assertAlmostEqual(s["home"]["window_inactive_opacity"], 1.00)
        self.assertEqual(s["waybar"]["height"], 26)
        self.assertEqual(s["waybar"]["width"], 34)
        self.assertAlmostEqual(s["waybar"]["transparency"], 0.78)
        self.assertEqual(s["home"]["corner_rounding"], 6)
        self.assertFalse(s["home"]["smart_gaps"])
        self.assertEqual(s["launcher"]["width"], 460)
        self.assertEqual(s["launcher"]["height"], 340)
        self.assertEqual(s["dock"]["icon_size"], 36)
        self.assertEqual(s["launcher"]["position"], "top-center")
        self.assertEqual(s["notifications"]["position"], "top-center")
        self.assertEqual(
            [p[0] for p in LAUNCHER_POSITIONS],
            ["center", "top-center", "bottom-center", "left-center", "right-center"],
        )

        # Global 1:1 toolkit scaling env vars (no HiDPI auto-zoom blowup on laptops)
        env_lua = (REPO_ROOT / "config" / "hypr" / "lua" / "env.lua").read_text(encoding="utf-8")
        self.assertIn('hl.env("GDK_SCALE", "1")', env_lua)
        self.assertIn('hl.env("QT_AUTO_SCREEN_SCALE_FACTOR", "0")', env_lua)
        self.assertIn('hl.env("XCURSOR_SIZE", "20")', env_lua)

        matugen_wb = (REPO_ROOT / "config" / "matugen" / "templates" / "waybar.css").read_text(encoding="utf-8")
        self.assertIn("window#waybar #workspaces button.active", matugen_wb)
        self.assertIn("window#waybar #custom-cpupower.performance", matugen_wb)
        self.assertIn("@define-color pee_surface_high", matugen_wb)
        self.assertNotIn(":root {", matugen_wb)

        # Clamped & compact browser download / portal / modal / Settings dialogs
        wr = (REPO_ROOT / "config" / "hypr" / "lua" / "windowrules.lua").read_text(encoding="utf-8")
        self.assertNotIn("suppress-maximize-events", wr)
        self.assertIn('name = "pee-portal-dialogs"', wr)
        self.assertIn('name = "pee-file-dialogs"', wr)
        self.assertIn('name = "pee-modal-dialogs"', wr)
        self.assertIn("modal = true", wr)
        self.assertIn('size = { "monitor_w * 0.62", "monitor_h * 0.70" }', wr)
        self.assertIn('size = { "monitor_w * 0.52", "monitor_h * 0.58" }', wr)
        self.assertIn('max_size = { "monitor_w * 0.68", "monitor_h * 0.72" }', wr)

        orig = (gen.HYPR_CONF_D, gen.WAYBAR_DIR, gen.SWAYNC_DIR)
        try:
            gen.HYPR_CONF_D = self.tmp_path / "hypr" / "lua"
            gen.WAYBAR_DIR = self.tmp_path / "waybar"
            gen.SWAYNC_DIR = self.tmp_path / "swaync"

            # Monitors default to crisp scale = 1 (never scale = "auto") and honor 1.25 / "auto"
            mon_def = gen.generate_hypr_monitors(s).read_text(encoding="utf-8")
            self.assertIn('scale = 1', mon_def)
            self.assertNotIn('scale = "auto"', mon_def)
            s["screen"]["default_scale"] = "1.25"
            self.assertIn("scale = 1.25", gen.generate_hypr_monitors(s).read_text(encoding="utf-8"))
            s["screen"]["default_scale"] = "auto"
            self.assertIn('scale = "auto"', gen.generate_hypr_monitors(s).read_text(encoding="utf-8"))
            s["screen"]["default_scale"] = "1"

            # Compact SwayNC width (336 px)
            snc_cfg, _snc_css = gen.generate_swaync(s)
            snc_json = json.loads(snc_cfg.read_text(encoding="utf-8"))
            self.assertEqual(snc_json["notification-window-width"], 336)
            self.assertEqual(snc_json["control-center-width"], 336)
            # Default: ultra-small 2px inner, 0px under top Waybar, 3px left/right/bottom peek, 6px corners
            look_txt = gen.generate_hypr_look(s).read_text(encoding="utf-8")
            self.assertIn("gaps_in = 2", look_txt)
            self.assertIn("gaps_out = { top = 0, right = 3, bottom = 3, left = 3 }", look_txt)
            self.assertIn("rounding = 6", look_txt)
            self.assertIn('workspace = "f[1]s[false]", gaps_out = 0, gaps_in = 0', look_txt)
            self.assertNotIn('workspace = "w[tv1]s[false]"', look_txt)

            # Moving Waybar to bottom shifts zero-gap edge to bottom automatically
            s["waybar"]["position"] = "bottom"
            look_bottom = gen.generate_hypr_look(s).read_text(encoding="utf-8")
            self.assertIn("gaps_out = { top = 3, right = 3, bottom = 0, left = 3 }", look_bottom)
            s["waybar"]["position"] = "top"

            # Enabling optional smart_gaps adds single-window zero-gap rule cleanly
            s["home"]["smart_gaps"] = True
            look_sg = gen.generate_hypr_look(s).read_text(encoding="utf-8")
            self.assertIn('workspace = "w[tv1]s[false]", gaps_out = 0, gaps_in = 0', look_sg)
            self.assertIn("border_size = 0", look_sg)
            self.assertIn("rounding = 0", look_sg)

            kb_txt = gen.generate_hypr_keybinds(s).read_text(encoding="utf-8")
            self.assertIn('hl.bind("SUPER + M", hl.dsp.window.fullscreen({ mode = "maximized", action = "toggle" })', kb_txt)

            wb_cfg, wb_css = gen.generate_waybar(s)
            wb_json = json.loads(wb_cfg.read_text(encoding="utf-8"))
            self.assertEqual(wb_json["margin-top"], 2)
            self.assertEqual(wb_json["margin-bottom"], 0)
            self.assertEqual(wb_json["margin-left"], 3)
            self.assertEqual(wb_json["margin-right"], 3)
            self.assertIn("custom/cpupower", wb_json)
            self.assertNotIn("power-profiles-daemon", wb_json)
            css_txt = wb_css.read_text(encoding="utf-8")
            self.assertIn("JetBrainsMono Nerd Font Propo", css_txt)
            self.assertIn("border-radius: 999px;", css_txt)
            self.assertIn("#workspaces button:not(.empty)", css_txt)
            self.assertIn("#custom-cpupower.performance", css_txt)
            self.assertNotIn("#power-profiles-daemon", css_txt)
            self.assertIn(".modules-left", css_txt)
        finally:
            gen.HYPR_CONF_D, gen.WAYBAR_DIR, gen.SWAYNC_DIR = orig

    def test_liquid_greeter_ipc_and_fast_installer(self) -> None:
        import socket as _sock
        import threading as _threading
        from pee.installer_tui import InstallChoices

        # 1. Verify TUI defaults heavy optional extras OFF for fast install & uses yellow theme
        fast = InstallChoices()
        self.assertFalse(fast.install_windows)
        self.assertFalse(fast.install_wallpaper_engine)
        self.assertEqual(fast.extras_summary(), "None (Fast ~45s)")
        tui_src = (REPO_ROOT / "lib" / "pee" / "installer_tui.py").read_text(encoding="utf-8")
        self.assertIn("curses.COLOR_YELLOW", tui_src)
        self.assertNotIn("curses.COLOR_CYAN", tui_src)

        # 2. Load pee-liquid-greeter module and test CSS + key-to-unlock slide-up + UNIX socket greetd-ipc(7) flow
        greeter_path = REPO_ROOT / "bin" / "pee-liquid-greeter"
        greeter_src = greeter_path.read_text(encoding="utf-8")
        for sym in ("reveal_login", "animate_center_lift", "shake_password_pill", "Gtk.PropagationPhase.CAPTURE"):
            self.assertIn(sym, greeter_src)

        loader = importlib.machinery.SourceFileLoader("pee_liquid_greeter_mod", str(greeter_path))
        spec = importlib.util.spec_from_loader(loader.name, loader)
        assert spec is not None
        lg = importlib.util.module_from_spec(spec)
        loader.exec_module(lg)

        gcss = lg.build_greeter_css("#cba6f7", 0.30)
        self.assertIn("#cba6f7", gcss)
        self.assertIn(".lg-password-pill", gcss)
        self.assertIn(".lg-selector-pill", gcss)
        self.assertIn(".lg-idle-hint", gcss)
        self.assertIn(".lg-corner-pill", gcss)
        self.assertIn("opacity: 0.66;", gcss)

        # Spin up a mock greetd-ipc(7) UNIX socket server to verify exact wire framing & auth flow
        sock_path = self.tmp_path / "greetd.sock"
        received: list[dict[str, object]] = []
        ready = _threading.Event()

        def mock_greetd(accept_pw: str) -> None:
            srv = _sock.socket(_sock.AF_UNIX, _sock.SOCK_STREAM)
            srv.bind(str(sock_path))
            srv.listen(2)
            ready.set()
            for _ in range(2):
                conn, _ = srv.accept()
                with conn:
                    while True:
                        hdr = conn.recv(4)
                        if not hdr:
                            break
                        (n,) = struct.unpack("=I", hdr)
                        req = json.loads(conn.recv(n).decode("utf-8"))
                        received.append(req)
                        rtype = req["type"]
                        if rtype == "create_session":
                            rep = {"type": "auth_message", "auth_message_type": "secret", "auth_message": "Password:"}
                        elif rtype == "post_auth_message_response":
                            if req.get("response") == accept_pw:
                                rep = {"type": "success"}
                            else:
                                rep = {"type": "error", "error_type": "auth_error", "description": "Incorrect password"}
                        elif rtype in ("start_session", "cancel_session"):
                            rep = {"type": "success"}
                        else:
                            rep = {"type": "error", "error_type": "error", "description": "unknown"}
                        raw = json.dumps(rep).encode("utf-8")
                        conn.sendall(struct.pack("=I", len(raw)) + raw)
                        if rtype in ("start_session", "cancel_session"):
                            break
            srv.close()

        t = _threading.Thread(target=mock_greetd, args=("hunter2",), daemon=True)
        t.start()
        self.assertTrue(ready.wait(timeout=3.0))

        client = lg.GreetdClient(str(sock_path))
        sess = {"name": "Hyprland", "exec": ["Hyprland"], "type": "wayland", "desktop_names": "Hyprland"}

        # Wrong password -> returns False & cancels cleanly
        ok_bad, msg_bad = client.authenticate_and_start("alice", "wrong", sess)
        self.assertFalse(ok_bad)
        self.assertIn("Incorrect", msg_bad)

        # Correct password -> succeeds and starts Hyprland session
        ok_good, _msg_good = client.authenticate_and_start("alice", "hunter2", sess)
        self.assertTrue(ok_good)
        t.join(timeout=3)
        self.assertIn("start_session", [r["type"] for r in received])
        self.assertIn("cancel_session", [r["type"] for r in received])

    def test_settings_ui_clean_architecture(self) -> None:
        from pee.ui.theme import build_css

        # 1. Theme CSS defines all calm Serpantinum primitives cleanly
        css = build_css("#89b4fa")
        for cls in (
            ".pee-seg-group",
            ".pee-seg-btn:checked",
            ".pee-tab-bar",
            ".pee-tab-btn:checked",
            ".pee-icon-badge",
            ".pee-value-pill",
            ".pee-pos-canvas",
            ".pee-pos-tile:checked",
            ".pee-empty-card",
            ".pee-apply-idle",
            ".pee-sidebar-footer",
            "@define-color sidebar_bg_color #0f1015;",
            "@define-color sidebar_backdrop_color #0f1015;",
            "window.pee-app-window .sidebar-pane",
        ):
            self.assertIn(cls, css)
        self.assertEqual(css.count("{"), css.count("}"))

        # 2. All 14 sections wired cleanly in settings_app.py (Home top, About pinned footer, Appearance dedicated)
        app_src = (REPO_ROOT / "lib" / "pee" / "ui" / "settings_app.py").read_text(encoding="utf-8")
        for sec in (
            '"home"',
            '"appearance"',
            '"wallpaper"',
            '"screen"',
            '"waybar"',
            '"dock"',
            '"launcher"',
            '"tray"',
            '"notifications"',
            '"sounds"',
            '"windows_apps"',
            '"software"',
            '"performance"',
            '"about"',
        ):
            self.assertIn(sec, app_src)

        # 3. Progressive disclosure: Home keybinds collapsed by default; Apps/Software logs hidden in Revealer
        home_src = (REPO_ROOT / "lib" / "pee" / "ui" / "pages" / "home.py").read_text(encoding="utf-8")
        self.assertNotIn("kb_expander.set_expanded(True)", home_src)
        self.assertIn("make_segmented_control", home_src)

        for mod_name in ("wallpaper.py", "screen.py", "waybar.py", "windows_apps.py"):
            txt = (REPO_ROOT / "lib" / "pee" / "ui" / "pages" / mod_name).read_text(encoding="utf-8")
            self.assertIn("make_page_tabs", txt, f"Expected tabbed layout in {mod_name}")

        for grid_mod in ("launcher.py", "notifications.py"):
            txt = (REPO_ROOT / "lib" / "pee" / "ui" / "pages" / grid_mod).read_text(encoding="utf-8")
            self.assertIn("make_position_grid", txt, f"Expected visual position grid in {grid_mod}")

        for rev_mod in ("windows_apps.py", "software.py"):
            txt = (REPO_ROOT / "lib" / "pee" / "ui" / "pages" / rev_mod).read_text(encoding="utf-8")
            self.assertIn("log_rev.set_reveal_child(False)", txt, f"Expected hidden-by-default log drawer in {rev_mod}")

    def test_matugen_sync_waybar_startup_and_popups(self) -> None:
        import pee.generators as gen
        import pee.ui.theme as theme_mod
        from pee.settings import get_default_settings, load_settings
        from pee.ui.bar_popups import (
            VALID_PANELS,
            read_battery_info,
            read_cpu_stat_sample,
            read_gpu_info,
            read_memory_info,
            read_top_processes,
        )

        # 1. Matugen templates: pee-colors.json & full 16-color Kitty palette (normal text = primary)
        mat_cfg = (REPO_ROOT / "config" / "matugen" / "config.toml").read_text(encoding="utf-8")
        self.assertIn("[templates.pee_colors]", mat_cfg)
        self.assertTrue((REPO_ROOT / "config" / "matugen" / "templates" / "pee-colors.json").is_file())
        mat_kitty = (REPO_ROOT / "config" / "matugen" / "templates" / "kitty.conf").read_text(encoding="utf-8")
        self.assertIn("foreground              {{colors.primary.default.hex}}", mat_kitty)
        for c_idx in range(16):
            self.assertIn(f"color{c_idx} ", mat_kitty)

        # 2. Matugen live accent resolution (JSON primary + Waybar CSS fallback + manual override)
        orig_paths = (theme_mod.MATUGEN_COLORS_FILE, theme_mod.WAYBAR_DIR, theme_mod.HYPR_CONF_D)
        try:
            theme_mod.MATUGEN_COLORS_FILE = self.tmp_path / "matugen-colors.json"
            theme_mod.WAYBAR_DIR = self.tmp_path / "waybar"
            theme_mod.HYPR_CONF_D = self.tmp_path / "hypr"
            theme_mod.WAYBAR_DIR.mkdir(parents=True, exist_ok=True)
            theme_mod.HYPR_CONF_D.mkdir(parents=True, exist_ok=True)

            s = get_default_settings()
            s["home"]["auto_theme_matugen"] = True
            s["home"]["accent_color"] = "#89b4fa"

            # Fallback from Waybar colors-matugen.css when matugen-colors.json absent
            (theme_mod.WAYBAR_DIR / "colors-matugen.css").write_text("@define-color pee_accent #f2a2c6;\n", encoding="utf-8")
            self.assertEqual(theme_mod.resolve_theme_accent(s), "#f2a2c6")

            # Primary JSON wins when present
            theme_mod.MATUGEN_COLORS_FILE.write_text(json.dumps({"primary": "#e898b8"}), encoding="utf-8")
            self.assertEqual(theme_mod.resolve_theme_accent(s), "#e898b8")

            # Turning Auto-Theme OFF falls back cleanly to manual accent_color
            s["home"]["auto_theme_matugen"] = False
            self.assertEqual(theme_mod.resolve_theme_accent(s), "#89b4fa")
        finally:
            theme_mod.MATUGEN_COLORS_FILE, theme_mod.WAYBAR_DIR, theme_mod.HYPR_CONF_D = orig_paths

        # 3. Schema v1 -> v2 migration updates untouched legacy defaults while keeping custom user values
        v1_file = self.tmp_path / "v1-settings.json"
        v1_file.write_text(
            json.dumps(
                {
                    "schema_version": 1,
                    "home": {
                        "kitty_opacity": 0.82,
                        "window_active_opacity": 0.96,
                        "window_inactive_opacity": 0.90,
                        "accent_color": "#cba6f7",
                    },
                    "waybar": {"height": 28},
                    "launcher": {"position": "center"},
                    "notifications": {"position": "top-right"},
                }
            ),
            encoding="utf-8",
        )
        migrated = load_settings(v1_file)
        self.assertEqual(migrated["schema_version"], 3)
        self.assertAlmostEqual(migrated["home"]["kitty_opacity"], 0.80)
        self.assertAlmostEqual(migrated["home"]["window_active_opacity"], 1.00)
        self.assertAlmostEqual(migrated["home"]["window_inactive_opacity"], 1.00)
        self.assertEqual(migrated["home"]["accent_color"], "#cba6f7")
        self.assertEqual(migrated["waybar"]["height"], 26)
        self.assertEqual(migrated["launcher"]["position"], "top-center")
        self.assertEqual(migrated["notifications"]["position"], "top-center")
        self.assertEqual(migrated["wallpaper"]["live"]["stop_delay_ms"], 1)
        self.assertAlmostEqual(migrated["wallpaper"]["live"]["stop_delay_seconds"], 0.001)

        # 4. Flat sidebar buttons (zero grey button boxes) & Waybar startup helper
        app_src = (REPO_ROOT / "lib" / "pee" / "ui" / "settings_app.py").read_text(encoding="utf-8")
        self.assertIn('cat_btn.add_css_class("flat")', app_src)
        self.assertIn('search_toggle.add_css_class("flat")', app_src)
        self.assertIn('about_btn.add_css_class("flat")', app_src)
        self.assertIn("resolve_theme_accent", app_src)

        wb_start = REPO_ROOT / "bin" / "pee-waybar-start"
        self.assertTrue(wb_start.is_file())
        res = subprocess.run(["bash", "-n", str(wb_start)], capture_output=True, text=True)
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertIn("flock -w 4 9", wb_start.read_text(encoding="utf-8"))
        autostart_src = (REPO_ROOT / "config" / "hypr" / "lua" / "autostart.lua").read_text(encoding="utf-8")
        self.assertIn('hl.exec_cmd("pee-waybar-start")', autostart_src)
        self.assertNotIn("Inter 10", autostart_src)

        # Verify wallpaper change runs matugen, restarts Waybar, and reloads SwayNC CSS cleanly
        wp_loader = importlib.machinery.SourceFileLoader("pee_wp_daemon_mat", str(REPO_ROOT / "bin" / "pee-wallpaper-daemon"))
        wp_spec = importlib.util.spec_from_loader(wp_loader.name, wp_loader)
        assert wp_spec is not None
        wp_d = importlib.util.module_from_spec(wp_spec)
        wp_loader.exec_module(wp_d)
        mat_cmd = wp_d.build_matugen_reload_cmd("/tmp/my wallpaper.jpg")
        self.assertIn("pee-waybar-start --restart", mat_cmd)
        self.assertIn("swaync-client -rs", mat_cmd)
        self.assertNotIn("SIGUSR2", mat_cmd)
        mat_res = subprocess.run(["bash", "-n"], input=mat_cmd, text=True, capture_output=True)
        self.assertEqual(mat_res.returncode, 0, mat_res.stderr)
        mat_wb_tpl = (REPO_ROOT / "config" / "matugen" / "templates" / "waybar.css").read_text(encoding="utf-8")
        self.assertIn("window#waybar.background,", mat_wb_tpl)

        # Verify Matugen SwayNC template + notification-action-filter hiding heart & Mute 1H while keeping Mark As Read
        import re as _re

        self.assertIn("[templates.swaync]", mat_cfg)
        mat_snc_tpl = (REPO_ROOT / "config" / "matugen" / "templates" / "swaync.css").read_text(encoding="utf-8")
        self.assertIn("border-left-color: @pee_accent;", mat_snc_tpl)
        orig_snc = gen.SWAYNC_DIR
        try:
            gen.SWAYNC_DIR = self.tmp_path / "snc_test"
            s_snc = get_default_settings()
            snc_cfg_p, snc_css_p = gen.generate_swaync(s_snc)
            snc_cfg_data = json.loads(snc_cfg_p.read_text(encoding="utf-8"))
            self.assertTrue(snc_cfg_data.get("ignore-gtk-theme"))
            self.assertEqual(snc_cfg_data.get("notification-window-height"), 220)
            af = snc_cfg_data["notification-action-filter"]
            heart_re = _re.compile(af["hide-heart"]["text-matcher"])
            mute_re = _re.compile(af["hide-mute-1h"]["text-matcher"])
            self.assertIsNotNone(heart_re.search("❤️"))
            self.assertIsNotNone(heart_re.search("❤"))
            self.assertIsNone(heart_re.search("Mark As Read"))
            self.assertIsNotNone(mute_re.search("Mute 1H"))
            self.assertIsNotNone(mute_re.search("Mute 1 hour"))
            self.assertIsNone(mute_re.search("Mark As Read"))
            snc_css_txt = snc_css_p.read_text(encoding="utf-8")
            self.assertTrue(snc_css_txt.startswith('@import "colors-matugen.css";'))
            self.assertIn(".notification-action > button {", snc_css_txt)
            self.assertIn(".floating-notifications scrolledwindow scrollbar slider", snc_css_txt)
            self.assertIn("notificationwindow.floating-notifications scrolledwindow scrollbar slider", mat_snc_tpl)
        finally:
            gen.SWAYNC_DIR = orig_snc

        # 5. Waybar modules wired cleanly to pee-bar-popup (media, CPU/GPU/RAM share sysmon) & 26 px bar height
        from pee.ui.bar_popups import parse_lrc_lyrics

        self.assertEqual(VALID_PANELS, ("media", "wifi", "bluetooth", "sound", "battery", "sysmon", "notifications"))
        orig_wb = gen.WAYBAR_DIR
        try:
            gen.WAYBAR_DIR = self.tmp_path / "wb_pop"
            wb_cfg, _wb_css = gen.generate_waybar(get_default_settings())
            wb_data = json.loads(wb_cfg.read_text(encoding="utf-8"))
            self.assertEqual(wb_data["height"], 26)
            self.assertEqual(wb_data["mpris"]["on-click"], "pee-bar-popup media")
            self.assertEqual(wb_data["mpris"]["on-click-right"], "playerctl play-pause")
            self.assertEqual(wb_data["custom/cava"]["on-click"], "pee-bar-popup media")
            self.assertEqual(wb_data["network"]["on-click"], "pee-bar-popup wifi")
            self.assertEqual(wb_data["bluetooth"]["on-click"], "pee-bar-popup bluetooth")
            self.assertEqual(wb_data["wireplumber"]["on-click"], "pee-bar-popup sound")
            self.assertEqual(wb_data["battery"]["on-click"], "pee-bar-popup battery")
            self.assertEqual(wb_data["custom/cpupower"]["on-click"], "pee-bar-popup battery")
            self.assertEqual(wb_data["cpu"]["on-click"], "pee-bar-popup sysmon")
            self.assertEqual(wb_data["memory"]["on-click"], "pee-bar-popup sysmon")
            self.assertEqual(wb_data["custom/gpu"]["on-click"], "pee-bar-popup sysmon")
            self.assertEqual(wb_data["custom/notification"]["on-click"], "pee-bar-popup notifications")
        finally:
            gen.WAYBAR_DIR = orig_wb

        # 6. LRC lyrics parser & frosted popup / expander grey-box CSS overrides
        parsed_lrc = parse_lrc_lyrics(
            "[ti:Like a Tattoo]\n[01:40.25] I remember his hands\n[00:12.5] Quiet morning\n"
        )
        self.assertEqual(len(parsed_lrc), 2)
        self.assertAlmostEqual(parsed_lrc[0][0] or 0.0, 12.5, places=2)
        self.assertEqual(parsed_lrc[0][1], "Quiet morning")
        self.assertAlmostEqual(parsed_lrc[1][0] or 0.0, 100.25, places=2)
        self.assertEqual(parsed_lrc[1][1], "I remember his hands")

        parsed_plain = parse_lrc_lyrics("First plain line\nSecond plain line\n")
        self.assertEqual(parsed_plain, [(None, "First plain line"), (None, "Second plain line")])

        css_full = theme_mod.build_css("#c8d47e")
        for selector in (
            "row.expander > box > list > row.header",
            ".bar-popup-divider",
            "button.bar-popup-transport-main",
            ".bar-popup-lyric-active",
        ):
            self.assertIn(selector, css_full)
        self.assertEqual(css_full.count("{"), css_full.count("}"))

        widgets_src = (REPO_ROOT / "lib" / "pee" / "ui" / "widgets.py").read_text(encoding="utf-8")
        self.assertGreaterEqual(widgets_src.count('btn.add_css_class("flat")'), 3)

        # 7. Popup system readers work safely in headless environments
        self.assertIn("percent", read_battery_info())
        self.assertIn("ram_pct", read_memory_info())
        self.assertIn("available", read_gpu_info())
        self.assertEqual(len(read_cpu_stat_sample()), 2)
        self.assertIsInstance(read_top_processes(3), list)

    def test_wallpaper_watcher_1ms_pause(self) -> None:
        import socket as _sock
        import threading as _threading
        from unittest import mock
        from pee.settings import get_default_settings, load_settings

        # 1. Default stop delay is 1 ms (0.001 s) and v2 -> v3 preserves custom multi-second delays
        defaults = get_default_settings()
        self.assertEqual(defaults["schema_version"], 3)
        self.assertEqual(defaults["wallpaper"]["live"]["stop_delay_ms"], 1)
        self.assertAlmostEqual(defaults["wallpaper"]["live"]["stop_delay_seconds"], 0.001)

        v2_legacy = self.tmp_path / "v2-legacy.json"
        v2_legacy.write_text(json.dumps({"schema_version": 2, "wallpaper": {"live": {"stop_delay_seconds": 2}}}), encoding="utf-8")
        mig_legacy = load_settings(v2_legacy)
        self.assertEqual(mig_legacy["wallpaper"]["live"]["stop_delay_ms"], 1)
        self.assertAlmostEqual(mig_legacy["wallpaper"]["live"]["stop_delay_seconds"], 0.001)

        v2_custom = self.tmp_path / "v2-custom.json"
        v2_custom.write_text(json.dumps({"schema_version": 2, "wallpaper": {"live": {"stop_delay_seconds": 5}}}), encoding="utf-8")
        mig_custom = load_settings(v2_custom)
        self.assertEqual(mig_custom["wallpaper"]["live"]["stop_delay_ms"], 5000)
        self.assertAlmostEqual(mig_custom["wallpaper"]["live"]["stop_delay_seconds"], 5.0)

        # 2. Load pee-wallpaper-watcher and test delay resolver, zero-IPC fast path & direct .socket.sock IPC
        watcher_path = REPO_ROOT / "bin" / "pee-wallpaper-watcher"
        loader = importlib.machinery.SourceFileLoader("pee_wp_watcher_mod", str(watcher_path))
        spec = importlib.util.spec_from_loader(loader.name, loader)
        assert spec is not None
        wm = importlib.util.module_from_spec(spec)
        loader.exec_module(wm)

        self.assertAlmostEqual(wm.resolve_stop_delay_seconds(defaults), 0.001)
        self.assertAlmostEqual(wm.resolve_stop_delay_seconds({"wallpaper": {"live": {"stop_delay_ms": 50}}}), 0.05)
        self.assertAlmostEqual(wm.resolve_stop_delay_seconds({"wallpaper": {"live": {"stop_delay_seconds": 3}}}), 3.0)

        # Zero-IPC fast path pauses immediately on non-whitelisted activewindow hint without calling query_hypr_json
        with mock.patch.object(wm, "query_hypr_json", side_effect=AssertionError("should not query IPC")):
            want, reason = wm.should_pause_now(defaults, hint_active_class="firefox")
            self.assertTrue(want)
            self.assertEqual(reason, "focused_fast:firefox")

        # Direct UNIX .socket.sock JSON query works cleanly with zero hyprctl subprocesses
        sock_path = self.tmp_path / ".socket.sock"
        def _mock_hypr_sock() -> None:
            srv = _sock.socket(_sock.AF_UNIX, _sock.SOCK_STREAM)
            srv.bind(str(sock_path))
            srv.listen(1)
            conn, _ = srv.accept()
            with conn:
                req = conn.recv(128).decode("utf-8")
                if req == "j/activewindow":
                    conn.sendall(json.dumps({"address": "0xabc", "class": "discord", "fullscreen": 0}).encode("utf-8"))
            srv.close()

        t = _threading.Thread(target=_mock_hypr_sock, daemon=True)
        t.start()
        for _ in range(40):
            if sock_path.exists():
                break
            __import__("time").sleep(0.01)

        with mock.patch.object(wm, "get_hypr_socket1", return_value=sock_path):
            res = wm.query_hypr_json("activewindow")
        t.join(timeout=2)
        self.assertIsInstance(res, dict)
        self.assertEqual(res["class"], "discord")

    def test_fast_ui_daemon_caches_and_lazy_startup(self) -> None:
        import socket as _sock
        import threading as _threading
        from unittest import mock
        import pee.ui.launcher_app as la
        import pee.wallpaper as wp
        from pee.settings import get_default_settings
        from pee.ui.layer_shell import clean_process_preload_env, send_ui_daemon_cmd
        from pee.ui.wallpaper_selector import _build_carousel_css

        # 1. Fast .desktop parser + mtime-keyed APPS_CACHE_FILE hit and invalidation
        apps_dir = self.tmp_path / "apps"
        apps_dir.mkdir(parents=True, exist_ok=True)
        (apps_dir / "kitty.desktop").write_text(
            "[Desktop Entry]\nType=Application\nName=Kitty\nComment=Fast Terminal\nExec=kitty %u\nIcon=kitty\n",
            encoding="utf-8",
        )
        (apps_dir / "hidden.desktop").write_text(
            "[Desktop Entry]\nType=Application\nName=Hidden\nExec=true\nNoDisplay=true\n",
            encoding="utf-8",
        )
        cache_file = self.tmp_path / "apps-cache.json"
        orig_cache = la.APPS_CACHE_FILE
        try:
            la.APPS_CACHE_FILE = cache_file
            with mock.patch.object(la, "_desktop_app_dirs", return_value=[apps_dir]):
                first = la.scan_applications()
                self.assertEqual([e.title for e in first], ["Kitty"])
                self.assertEqual(first[0].payload, "kitty")
                self.assertTrue(cache_file.is_file())

                # Second call must serve from disk cache without re-parsing .desktop files
                with mock.patch.object(la, "_parse_desktop_entry_fast", side_effect=AssertionError("expected cache hit")):
                    second = la.scan_applications()
                self.assertEqual([e.title for e in second], ["Kitty"])
        finally:
            la.APPS_CACHE_FILE = orig_cache

        # 2. Wallpaper items cache roundtrip (instant frame-0 load)
        wp_dir = self.tmp_path / "wps"
        wp_dir.mkdir(parents=True, exist_ok=True)
        img_p = wp_dir / "01_test.jpg"
        starter_jpg = REPO_ROOT / "assets" / "wallpapers" / "01_midnight_peak.jpg"
        img_p.write_bytes(starter_jpg.read_bytes())
        s = get_default_settings()
        s["wallpaper"]["pictures_dir"] = str(wp_dir)
        s["wallpaper"]["steam_workshop_dir"] = str(self.tmp_path / "no-steam")
        orig_wp_caches = (wp.WALLPAPER_CACHE_FILE, wp.WALLPAPER_ITEMS_CACHE_FILE)
        try:
            wp.WALLPAPER_CACHE_FILE = self.tmp_path / "wp-idx.json"
            wp.WALLPAPER_ITEMS_CACHE_FILE = self.tmp_path / "wp-items.json"
            scanned = wp.scan_wallpapers(s)
            self.assertEqual(len(scanned), 1)
            self.assertTrue(wp.WALLPAPER_ITEMS_CACHE_FILE.is_file())
            cached_wps = wp.load_cached_wallpapers(s)
            self.assertEqual(len(cached_wps), 1)
            self.assertEqual(cached_wps[0].source, scanned[0].source)
            self.assertEqual(cached_wps[0].color_bucket, scanned[0].color_bucket)
        finally:
            wp.WALLPAPER_CACHE_FILE, wp.WALLPAPER_ITEMS_CACHE_FILE = orig_wp_caches

        # 3. clean_process_preload_env strips libgtk4-layer-shell while preserving unrelated LD_PRELOAD entries
        orig_preload = os.environ.get("LD_PRELOAD")
        try:
            os.environ["LD_PRELOAD"] = "/usr/lib/libgtk4-layer-shell.so.0:/usr/lib/libfoo.so"
            clean_process_preload_env()
            self.assertEqual(os.environ.get("LD_PRELOAD"), "/usr/lib/libfoo.so")

            os.environ["LD_PRELOAD"] = "/usr/lib/libgtk4-layer-shell.so.0"
            clean_process_preload_env()
            self.assertNotIn("LD_PRELOAD", os.environ)
        finally:
            if orig_preload is None:
                os.environ.pop("LD_PRELOAD", None)
            else:
                os.environ["LD_PRELOAD"] = orig_preload

        # 4. send_ui_daemon_cmd roundtrip over UNIX domain socket
        sock_path = self.tmp_path / "ui-daemon.sock"
        self.assertFalse(send_ui_daemon_cmd("ping", sock_path=sock_path))
        seen_cmds: list[str] = []
        ready = _threading.Event()

        def _mock_daemon() -> None:
            srv = _sock.socket(_sock.AF_UNIX, _sock.SOCK_STREAM)
            srv.bind(str(sock_path))
            srv.listen(2)
            ready.set()
            for _ in range(2):
                conn, _ = srv.accept()
                with conn:
                    cmd = conn.recv(128).decode("utf-8").strip()
                    seen_cmds.append(cmd)
                    conn.sendall(b"OK\n" if cmd != "bad" else b"ERR\n")
            srv.close()

        t = _threading.Thread(target=_mock_daemon, daemon=True)
        t.start()
        self.assertTrue(ready.wait(timeout=2.0))

        self.assertTrue(send_ui_daemon_cmd("launcher:clipboard", sock_path=sock_path))
        self.assertFalse(send_ui_daemon_cmd("bad", sock_path=sock_path))
        t.join(timeout=2)
        self.assertEqual(seen_cmds, ["launcher:clipboard", "bad"])

        # 5. Structural checks: lazy Settings page imports, combined swatch CSS, zero-import triggers, Hyprland wiring
        settings_src = (REPO_ROOT / "lib" / "pee" / "ui" / "settings_app.py").read_text(encoding="utf-8")
        self.assertNotIn("from .pages.", settings_src)
        self.assertIn("_load_page_builder", settings_src)
        self.assertIn("def open_settings_window(", settings_src)

        wp_css = _build_carousel_css("#89b4fa")
        self.assertEqual(wp_css.count("{"), wp_css.count("}"))
        for bucket, _hx in wp.COLOR_BUCKETS:
            self.assertIn(f".wp-swatch-{bucket} {{", wp_css)

        for bin_name in ("pee-launcher", "pee-wallpaper-selector"):
            src = (REPO_ROOT / "bin" / bin_name).read_text(encoding="utf-8")
            self.assertIn("_try_ui_daemon", src)
            # Ensure zero top-level pee.* imports before socket trigger runs
            top_block = src.split("def main(", 1)[0]
            self.assertNotIn("from pee.", top_block)
            self.assertNotIn("import gi", top_block)

        # Settings runs as a clean standalone Adw.Application (never sharing gtk4-layer-shell LD_PRELOAD)
        settings_bin_src = (REPO_ROOT / "bin" / "pee-settings").read_text(encoding="utf-8")
        self.assertIn("layer-shell", settings_bin_src)
        self.assertNotIn("_try_ui_daemon", settings_bin_src)
        settings_top = settings_bin_src.split("def main(", 1)[0]
        self.assertNotIn("from pee.", settings_top)
        self.assertNotIn("import gi", settings_top)

        self.assertTrue((REPO_ROOT / "bin" / "pee-ui-daemon").is_file())
        autostart_src = (REPO_ROOT / "config" / "hypr" / "lua" / "autostart.lua").read_text(encoding="utf-8")
        self.assertIn('hl.exec_cmd("pee-ui-daemon")', autostart_src)
        wr_src = (REPO_ROOT / "config" / "hypr" / "lua" / "windowrules.lua").read_text(encoding="utf-8")
        self.assertIn('name = "pee-settings-daemon"', wr_src)
        self.assertIn("dev\\\\.piss96\\\\.pee\\\\.UIDaemon", wr_src)

    def test_touchpad_options_and_waybar_live_refresh(self) -> None:
        import shutil
        from unittest import mock
        import pee.generators as gen
        import pee.touchpad as tp
        from pee.settings import get_default_settings

        # 1. Touchpad auto-detection identifies laptop touchpads and ignores regular mice
        mock_devices = {
            "mice": [
                {"name": "logitech-g-pro-wireless-mouse"},
                {"name": "elan06fa:00-04f3:31dd-touchpad"},
                {"name": "synps/2-synaptics-touchpad"},
            ]
        }
        detected = tp.parse_hyprctl_touchpads(mock_devices)
        self.assertEqual(detected, ["elan06fa:00-04f3:31dd-touchpad", "synps/2-synaptics-touchpad"])

        # Sysfs fallback detects BTN_TOOL_FINGER non-direct devices
        fake_sysfs = self.tmp_path / "sys_input"
        ev0 = fake_sysfs / "event0" / "device"
        (ev0 / "capabilities").mkdir(parents=True)
        (ev0 / "name").write_text("DELL0A20:00 04F3:317E Touchpad\n", encoding="utf-8")
        ev1 = fake_sysfs / "event1" / "device"
        (ev1 / "capabilities").mkdir(parents=True)
        (ev1 / "name").write_text("USB Optical Mouse\n", encoding="utf-8")
        self.assertEqual(tp.detect_sysfs_touchpad_names(fake_sysfs), ["dell0a20:00-04f3:317e-touchpad"])

        # 2. user-input.lua generates valid Lua with touchpad options & hl.device enabled=false
        s = get_default_settings()
        s["home"]["touchpad_enabled"] = False
        s["home"]["touchpad_disable_while_typing"] = True
        s["home"]["touchpad_natural_scroll"] = False
        s["home"]["touchpad_tap_to_click"] = False
        s["home"]["touchpad_devices"] = ["elan06fa:00-04f3:31dd-touchpad"]

        orig_dirs = (gen.HYPR_CONF_D, gen.FCITX5_DIR, gen.WAYBAR_DIR)
        try:
            gen.HYPR_CONF_D = self.tmp_path / "hypr" / "lua"
            gen.FCITX5_DIR = self.tmp_path / "fcitx5"
            gen.WAYBAR_DIR = self.tmp_path / "waybar"
            with mock.patch.object(tp, "detect_touchpad_devices", return_value=[]):
                hypr_in, _fcitx = gen.generate_hypr_input_and_fcitx5(s)
            in_txt = hypr_in.read_text(encoding="utf-8")
            self.assertIn("disable_while_typing = true", in_txt)
            self.assertIn("natural_scroll = false", in_txt)
            self.assertIn("tap_to_click = false", in_txt)
            self.assertIn('name = "elan06fa:00-04f3:31dd-touchpad"', in_txt)
            self.assertIn("enabled = false", in_txt)
            if shutil.which("luac5.4"):
                lua_chk = subprocess.run(["luac5.4", "-p", str(hypr_in)], capture_output=True, text=True)
                self.assertEqual(lua_chk.returncode, 0, lua_chk.stderr)

            # 3. Waybar Matugen opacity override respects transparency slider & explicit modules reorder
            gen.WAYBAR_DIR.mkdir(parents=True, exist_ok=True)
            (gen.WAYBAR_DIR / "colors-matugen.css").write_text("@define-color pee_surface #12131c;\n", encoding="utf-8")
            s["home"]["auto_theme_matugen"] = True
            s["waybar"]["transparency"] = 0.45
            s["waybar"]["mode"] = "fill"
            s["waybar"]["position"] = "bottom"
            s["waybar"]["modules_left"] = ["hyprland/workspaces", "custom/search"]
            wb_cfg_p, wb_css_p = gen.generate_waybar(s)
            wb_json = json.loads(wb_cfg_p.read_text(encoding="utf-8"))
            wb_css = wb_css_p.read_text(encoding="utf-8")
            self.assertEqual(wb_json["position"], "bottom")
            self.assertEqual(wb_json["modules-left"], ["hyprland/workspaces", "custom/search"])
            self.assertIn("background-color: alpha(@pee_surface, 0.45);", wb_css)
            self.assertEqual(wb_css.count("{"), wb_css.count("}"))
        finally:
            gen.HYPR_CONF_D, gen.FCITX5_DIR, gen.WAYBAR_DIR = orig_dirs

        # 4. Home page places Touchpad directly below Keyboard Layouts & Input Methods
        home_src = (REPO_ROOT / "lib" / "pee" / "ui" / "pages" / "home.py").read_text(encoding="utf-8")
        idx_kb = home_src.index("region_group.add(kb_exp)")
        idx_tp = home_src.index("region_group.add(tp_exp)")
        idx_tz = home_src.index("region_group.add(tz_exp)")
        self.assertLess(idx_kb, idx_tp)
        self.assertLess(idx_tp, idx_tz)
        self.assertIn('title="Disable Touchpad"', home_src)
        self.assertTrue((REPO_ROOT / "bin" / "pee-touchpad").is_file())
        autostart_src = (REPO_ROOT / "config" / "hypr" / "lua" / "autostart.lua").read_text(encoding="utf-8")
        self.assertIn('hl.exec_cmd("pee-touchpad sync")', autostart_src)

        # 5. Waybar restart script passes -c/-s, cleans LD_PRELOAD, closes FD 9, has SIGKILL fallback, and waybar.py auto-refreshes
        wb_start_src = (REPO_ROOT / "bin" / "pee-waybar-start").read_text(encoding="utf-8")
        self.assertIn('waybar -c "$WB_CFG" -s "$WB_CSS"', wb_start_src)
        self.assertIn("pkill -9 -x waybar", wb_start_src)
        self.assertIn("unset PEE_LS_PRELOADED", wb_start_src)
        self.assertIn("9>&-", wb_start_src)
        self.assertIn("flock -u 9", wb_start_src)
        wb_page_src = (REPO_ROOT / "lib" / "pee" / "ui" / "pages" / "waybar.py").read_text(encoding="utf-8")
        self.assertIn("schedule_live_refresh", wb_page_src)
        self.assertIn("insert_index", wb_page_src)

    def test_settings_floating_apply_watchdog_and_waybar_restart_lock(self) -> None:
        import signal
        import time

        # 1. Settings app sets explicit Wayland app_id, close button, HANDLES_COMMAND_LINE, and Apply watchdog
        settings_src = (REPO_ROOT / "lib" / "pee" / "ui" / "settings_app.py").read_text(encoding="utf-8")
        self.assertIn('GLib.set_prgname("dev.piss96.pee.Settings")', settings_src)
        self.assertIn('GLib.set_application_name("pee-dotfiles Settings")', settings_src)
        self.assertIn("content_hdr.set_show_end_title_buttons(True)", settings_src)
        self.assertIn("Gio.ApplicationFlags.HANDLES_COMMAND_LINE", settings_src)
        self.assertIn("def do_command_line(", settings_src)
        self.assertIn("apply_watchdog", settings_src)
        self.assertIn("GLib.timeout_add_seconds(10", settings_src)
        self.assertNotIn("win_closed", settings_src)

        # 2. Hyprland 0.57 window rules include both class and static initial_title fallback for Settings
        wr_src = (REPO_ROOT / "config" / "hypr" / "lua" / "windowrules.lua").read_text(encoding="utf-8")
        self.assertIn('name = "pee-settings"', wr_src)
        self.assertIn('name = "pee-settings-title"', wr_src)
        self.assertIn('initial_title = "^(pee-dotfiles Settings)$"', wr_src)
        self.assertIn('initial_title = "^(pee-launcher)$"', wr_src)
        self.assertIn('initial_title = "^(pee-wallpaper-selector)$"', wr_src)

        # 3. pee-ui-daemon clears tracked overlay refs on close-request & hide and delegates settings cleanly
        daemon_src = (REPO_ROOT / "bin" / "pee-ui-daemon").read_text(encoding="utf-8")
        self.assertIn('GLib.set_prgname("dev.piss96.pee.UIDaemon")', daemon_src)
        self.assertIn('"close-request"', daemon_src)
        self.assertIn('"hide"', daemon_src)
        self.assertIn("spawn_detached", daemon_src)

        # 4. generators.apply_all guards swaync/fcitx/systemd checks and parallelizes background syncs
        gen_src = (REPO_ROOT / "lib" / "pee" / "generators.py").read_text(encoding="utf-8")
        self.assertIn('["pgrep", "-x", "swaync"]', gen_src)
        self.assertIn('["pgrep", "-x", "fcitx5"]', gen_src)
        self.assertIn("ThreadPoolExecutor", gen_src)

        # 5. Live shell regression test: bin/pee-waybar-start MUST NOT leak FD 9 flock into waybar,
        #    so --restart kills the old PID and launches a fresh PID well under 2.5s (never stalling 4s!)
        already_running = subprocess.run(["pgrep", "-x", "waybar"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).returncode == 0
        if not already_running:
            fake_home = self.tmp_path / "wb_home"
            fake_bin = self.tmp_path / "wb_bin"
            fake_run = self.tmp_path / "wb_run"
            wb_dir = fake_home / ".config" / "waybar"
            wb_dir.mkdir(parents=True, exist_ok=True)
            fake_bin.mkdir(parents=True, exist_ok=True)
            fake_run.mkdir(parents=True, exist_ok=True)
            (wb_dir / "config.jsonc").write_text("{}\n", encoding="utf-8")
            (wb_dir / "style.css").write_text("window#waybar {}\n", encoding="utf-8")
            pid_log = self.tmp_path / "fake_waybar_pids.log"

            fake_wb = fake_bin / "waybar"
            fake_wb.write_text(
                f"#!/bin/bash\ntrap 'exit 0' TERM INT\necho $$ >> {pid_log}\nwhile true; do sleep 0.2; done\n",
                encoding="utf-8",
            )
            fake_wb.chmod(0o755)

            env = os.environ.copy()
            env["HOME"] = str(fake_home)
            env["XDG_RUNTIME_DIR"] = str(fake_run)
            env["WAYLAND_DISPLAY"] = "wayland-test"
            env["PATH"] = f"{fake_bin}:{env.get('PATH', '/usr/bin:/bin')}"

            try:
                r1 = subprocess.run(
                    [str(REPO_ROOT / "bin" / "pee-waybar-start")],
                    env=env,
                    capture_output=True,
                    text=True,
                    timeout=8,
                )
                self.assertEqual(r1.returncode, 0, r1.stderr)
                lines1 = [int(x) for x in pid_log.read_text(encoding="utf-8").splitlines() if x.strip()]
                self.assertEqual(len(lines1), 1, f"Expected 1 initial waybar PID, got {lines1}")
                pid1 = lines1[0]
                os.kill(pid1, 0)

                t0 = time.monotonic()
                r2 = subprocess.run(
                    [str(REPO_ROOT / "bin" / "pee-waybar-start"), "--restart"],
                    env=env,
                    capture_output=True,
                    text=True,
                    timeout=8,
                )
                elapsed = time.monotonic() - t0
                self.assertEqual(r2.returncode, 0, r2.stderr)
                self.assertLess(elapsed, 2.5, f"pee-waybar-start --restart stalled ({elapsed:.2f}s) — leaked flock FD 9!")

                lines2 = [int(x) for x in pid_log.read_text(encoding="utf-8").splitlines() if x.strip()]
                self.assertEqual(len(lines2), 2, f"Expected fresh restarted waybar PID, got {lines2}")
                pid2 = lines2[1]
                self.assertNotEqual(pid1, pid2)
                # Old PID must be gone and new PID alive
                with self.assertRaises(ProcessLookupError):
                    os.kill(pid1, 0)
                os.kill(pid2, 0)
            finally:
                if pid_log.exists():
                    for line in pid_log.read_text(encoding="utf-8").splitlines():
                        if line.strip().isdigit():
                            try:
                                os.kill(int(line.strip()), signal.SIGKILL)
                            except OSError:
                                pass


    def test_launcher_and_overlay_capture_key_handling(self) -> None:
        # GTK4 Gtk.SearchEntry swallows Escape (stop-search) and Return (activate) in bubble phase.
        # Ensure Launcher & overlays intercept keys in CAPTURE phase and filter synchronously on 'changed'.
        ln_src = (REPO_ROOT / "lib" / "pee" / "ui" / "launcher_app.py").read_text(encoding="utf-8")
        self.assertIn("Gtk.PropagationPhase.CAPTURE", ln_src)
        self.assertIn('search.connect("changed"', ln_src)
        self.assertIn('search.connect("stop-search"', ln_src)
        self.assertIn('search.connect("activate"', ln_src)
        self.assertIn("def _activate_selected(", ln_src)
        self.assertIn("def _close_launcher(", ln_src)
        self.assertIn("Gdk.KEY_ISO_Enter", ln_src)

        wp_src = (REPO_ROOT / "lib" / "pee" / "ui" / "wallpaper_selector.py").read_text(encoding="utf-8")
        self.assertIn("Gtk.PropagationPhase.CAPTURE", wp_src)
        self.assertIn('search_entry.connect("stop-search"', wp_src)
        self.assertIn('search_entry.connect("activate"', wp_src)
        self.assertIn("is_ancestor(search_entry)", wp_src)

        bp_src = (REPO_ROOT / "lib" / "pee" / "ui" / "bar_popups.py").read_text(encoding="utf-8")
        self.assertIn("Gtk.PropagationPhase.CAPTURE", bp_src)

        st_src = (REPO_ROOT / "lib" / "pee" / "ui" / "settings_app.py").read_text(encoding="utf-8")
        self.assertIn("Gtk.PropagationPhase.CAPTURE", st_src)
        self.assertIn('search_entry.connect("stop-search"', st_src)


if __name__ == "__main__":
    unittest.main()
