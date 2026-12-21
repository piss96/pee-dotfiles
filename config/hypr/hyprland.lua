-- pee-dotfiles — Clean, Minimalist, Low-RAM Hyprland 0.57+ Lua Configuration
-- Base modules live in ~/.config/hypr/lua/; user overrides (user-*.lua) are
-- automatically managed by `pee-settings` and preserved across GitHub updates.

local function load_optional(mod)
    local ok, err = pcall(require, mod)
    if not ok then
        print("[pee-dotfiles] optional module skipped (" .. mod .. "): " .. tostring(err))
    end
end

require("lua.env")
load_optional("lua.monitors")
require("lua.autostart")
load_optional("lua.user-autostart")
require("lua.look")
load_optional("lua.user-look")
load_optional("lua.colors-matugen")
require("lua.input")
load_optional("lua.user-input")
if not pcall(require, "lua.user-keybinds") then
    require("lua.keybinds")
end
load_optional("lua.user-workspaces")
require("lua.windowrules")
