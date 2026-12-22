-- Dedicated Hyprland 0.57+ Lua session for pee-dotfiles Liquid Glass Greeter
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
        -- True hardware 3-pass Kawase Liquid Glass blur behind every translucent pill in the greeter
        blur = {
            enabled = true,
            size = 10,
            passes = 3,
            vibrancy = 0.28,
            vibrancy_darkness = 0.12,
            noise = 0.015,
            contrast = 1.04,
            brightness = 0.94,
            new_optimizations = true,
            xray = false,
            popups = true,
            popups_ignorealpha = 0.15,
        },
        shadow = {
            enabled = false,
        },
    },
    animations = {
        enabled = true,
    },
    misc = {
        vfr = true,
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

-- Real compositor blur behind the transparent Liquid Glass Greeter & its corner popovers
hl.layer_rule({
    name = "liquid-glass-greeter",
    match = { namespace = "pee-greeter" },
    blur = true,
    blur_popups = true,
    ignore_alpha = 0.05,
})

-- Register a safe exit bind so emergency mode never triggers
hl.bind("CTRL + ALT + Escape", hl.dsp.exit(), { description = "Exit greeter compositor" })

hl.on("hyprland.start", function()
    -- Draw crisp greeter wallpaper underneath so Hyprland refracts real Liquid Glass blur over it
    hl.exec_cmd("bash -lc 'WP=/usr/share/backgrounds/pee-dotfiles/greeter.jpg; if [ -f \"$WP\" ]; then if command -v awww-daemon >/dev/null 2>&1; then awww-daemon >/dev/null 2>&1 & for i in $(seq 1 20); do awww query >/dev/null 2>&1 && break; sleep 0.1; done; awww img \"$WP\" --transition-type none >/dev/null 2>&1 || true; elif command -v swww-daemon >/dev/null 2>&1; then swww-daemon >/dev/null 2>&1 & sleep 0.4; swww img \"$WP\" --transition-type none >/dev/null 2>&1 || true; elif command -v swaybg >/dev/null 2>&1; then swaybg -i \"$WP\" -m fill >/dev/null 2>&1 & fi; fi'")
    -- Launch Liquid Glass Greeter (automatic ReGreet fallback so login is never blocked)
    hl.exec_cmd("bash -lc 'if [ -x /usr/local/bin/pee-liquid-greeter ]; then /usr/local/bin/pee-liquid-greeter || regreet --config /etc/greetd/regreet.toml --style /etc/greetd/regreet.css; else regreet --config /etc/greetd/regreet.toml --style /etc/greetd/regreet.css; fi; hyprctl dispatch \"hl.dsp.exit()\"'")
end)
