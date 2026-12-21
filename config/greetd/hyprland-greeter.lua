-- Dedicated ultra-lightweight Hyprland 0.57+ Lua session exclusively for the ReGreet login screen
-- Installed to /etc/greetd/hyprland-greeter.lua

hl.monitor({
    output = "",
    mode = "preferred",
    position = "auto",
    scale = 1,
})

hl.env("GTK_THEME", "Adwaita:dark")
hl.env("XCURSOR_SIZE", "24")
hl.env("HYPRCURSOR_SIZE", "24")

hl.config({
    general = {
        border_size = 0,
        gaps_in = 0,
        gaps_out = 0,
    },
    decoration = {
        rounding = 0,
        blur = {
            enabled = false,
        },
        shadow = {
            enabled = false,
        },
    },
    animations = {
        enabled = true,
    },
    misc = {
        disable_hyprland_logo = true,
        disable_splash_rendering = true,
        disable_watchdog_warning = true,
    },
    input = {
        follow_mouse = 1,
        touchpad = {
            natural_scroll = true,
            tap_to_click = true,
        },
    },
})

hl.curve("smooth", { type = "bezier", points = { { 0.22, 1 }, { 0.36, 1 } } })
hl.animation({ leaf = "fade", enabled = true, speed = 4, bezier = "smooth" })
hl.animation({ leaf = "windows", enabled = true, speed = 3, bezier = "smooth" })

-- Register a safe exit bind so emergency mode never triggers
hl.bind("CTRL + ALT + Escape", hl.dsp.exit(), { description = "Exit greeter compositor" })

hl.on("hyprland.start", function()
    hl.exec_cmd("regreet --config /etc/greetd/regreet.toml --style /etc/greetd/regreet.css; hyprctl dispatch 'hl.dsp.exit()'")
end)
