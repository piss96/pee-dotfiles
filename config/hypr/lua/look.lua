-- Base minimalist modern Hyprland 0.57+ appearance
-- Overridden by user-look.lua (generated from Settings / Low-RAM toggle / Matugen)

hl.config({
    general = {
        gaps_in = 4,
        gaps_out = 6,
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
        rounding = 14,
        blur = {
            enabled = true,
            size = 8,
            passes = 3,
            vibrancy = 0.24,
            vibrancy_darkness = 0.14,
            noise = 0.014,
            contrast = 1.04,
            brightness = 0.94,
            new_optimizations = true,
            popups = true,
            popups_ignorealpha = 0.2,
        },
        shadow = {
            enabled = true,
            range = 18,
            render_power = 3,
            color = "rgba(00000050)",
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
        middle_click_paste = false,
        disable_hyprland_logo = true,
        disable_splash_rendering = true,
        animate_manual_resizes = false,
        focus_on_activate = true,
    },
})

-- Smart Gaps: single tiled windows and maximized windows scale edge-to-edge with ZERO gap
hl.workspace_rule({ workspace = "w[tv1]s[false]", gaps_out = 0, gaps_in = 0 })
hl.workspace_rule({ workspace = "f[1]s[false]", gaps_out = 0, gaps_in = 0 })
hl.window_rule({ name = "smart-gaps-single", match = { float = false, workspace = "w[tv1]s[false]" }, border_size = 0, rounding = 0 })
hl.window_rule({ name = "smart-gaps-maximized", match = { float = false, workspace = "f[1]s[false]" }, border_size = 0, rounding = 0 })

