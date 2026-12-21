-- Base minimalist modern Hyprland 0.57+ appearance
-- Overridden by user-look.lua (generated from Settings / Low-RAM toggle / Matugen)

hl.config({
    general = {
        gaps_in = 5,
        gaps_out = 10,
        border_size = 1,
        col = {
            active_border = { colors = { "rgba(89b4faff)", "rgba(b4befeee)" }, angle = 45 },
            inactive_border = "rgba(ffffff22)",
        },
        resize_on_border = true,
        extend_border_grab_area = 10,
        layout = "dwindle",
        allow_tearing = false,
    },
    decoration = {
        rounding = 12,
        blur = {
            enabled = true,
            size = 5,
            passes = 2,
            new_optimizations = true,
        },
        shadow = {
            enabled = true,
            range = 14,
            render_power = 3,
            color = "rgba(00000044)",
        },
    },
    dwindle = {
        preserve_split = true,
        smart_split = false,
    },
    xwayland = {
        -- Keeps Windows (.exe / Wine) apps crisp instead of blurry fractional scaling
        force_zero_scaling = true,
    },
    misc = {
        vrr = 1,
        disable_hyprland_logo = true,
        disable_splash_rendering = true,
        focus_on_activate = true,
    },
})
