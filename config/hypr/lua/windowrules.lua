-- Window & Layer Rules (Hyprland 0.57+ Lua API) for pee-dotfiles UI apps, native frosted blur, and Windows (.exe / Wine / Proton)

-- ── pee-dotfiles GTK4 apps (match both Wayland app_id and fallback class) ─────
hl.window_rule({
    name = "pee-settings",
    match = { class = "^(dev\\.piss96\\.pee\\.Settings|pee-settings)$" },
    float = true,
    -- Percent-based sizing so the window never overflows smaller/scaled displays
    -- (fixed px sizes clip rows & controls when the monitor uses fractional scale)
    size = { "monitor_w * 0.72", "monitor_h * 0.82" },
    center = true,
})

hl.window_rule({
    name = "pee-wallpaper-selector",
    match = { class = "^(dev\\.piss96\\.pee\\.WallpaperSelector|pee-wallpaper-selector)$" },
    float = true,
    border_size = 0,
    no_shadow = true,
    no_blur = true,
    size = { "monitor_w * 1.0", "monitor_h * 0.78" },
    center = true,
})

hl.window_rule({
    name = "pee-launcher",
    match = { class = "^(dev\\.piss96\\.pee\\.Launcher|pee-launcher)$" },
    float = true,
    center = true,
    stay_focused = true,
    dim_around = true,
})

hl.window_rule({
    name = "pee-exe-runner",
    match = { class = "^(dev\\.piss96\\.pee\\.ExeRunner|pee-exe-runner)$" },
    float = true,
    size = { "monitor_w * 0.42", "monitor_h * 0.56" },
    center = true,
})

hl.window_rule({
    name = "pee-updater",
    match = { class = "^(dev\\.piss96\\.pee\\.Updater|pee-updater)$" },
    float = true,
    size = { "monitor_w * 0.40", "monitor_h * 0.46" },
    center = true,
})

hl.window_rule({
    name = "pee-dock-fallback",
    match = { class = "^(dev\\.piss96\\.pee\\.Dock|pee-dock)$" },
    float = true,
    pin = true,
    border_size = 0,
    no_shadow = true,
    no_blur = true,
    no_initial_focus = true,
    move = { "(monitor_w - window_w) * 0.5", "monitor_h - window_h - 10" },
})

hl.window_rule({
    name = "pee-power-menu",
    match = { class = "^(dev\\.piss96\\.pee\\.PowerMenu|pee-power-menu)$" },
    float = true,
    border_size = 0,
    no_shadow = true,
    center = true,
    stay_focused = true,
})

-- ── Native Hyprland Liquid Glass Blur for Layer Surfaces & Popovers ───────────
hl.layer_rule({
    name = "blur-waybar",
    match = { namespace = "waybar" },
    blur = true,
    blur_popups = true,
    ignore_alpha = 0.05,
})

hl.layer_rule({
    name = "blur-pee-dock",
    match = { namespace = "pee-dock" },
    blur = true,
    blur_popups = true,
    ignore_alpha = 0.08,
})

hl.layer_rule({
    name = "blur-pee-launcher",
    match = { namespace = "pee-launcher" },
    blur = true,
    ignore_alpha = 0.05,
})

hl.layer_rule({
    name = "blur-pee-power-menu",
    match = { namespace = "pee-power-menu" },
    blur = true,
    ignore_alpha = 0.05,
})

hl.layer_rule({
    name = "blur-pee-greeter",
    match = { namespace = "pee-greeter" },
    blur = true,
    blur_popups = true,
    ignore_alpha = 0.05,
})

hl.layer_rule({
    name = "blur-swaync-cc",
    match = { namespace = "swaync-control-center" },
    blur = true,
    ignore_alpha = 0.05,
})

hl.layer_rule({
    name = "blur-swaync-notif",
    match = { namespace = "swaync-notification-window" },
    blur = true,
    ignore_alpha = 0.05,
})

hl.layer_rule({
    name = "no-anim-wallpaper-selector",
    match = { namespace = "pee-wallpaper-selector" },
    no_anim = true,
})

-- ── Common Utility Popups & File Dialogs ──────────────────────────────────────
hl.window_rule({
    name = "pee-utility-popups",
    match = { class = "^(pwvucontrol|pavucontrol|blueman-manager|nm-connection-editor|file-roller|xdg-desktop-portal-gtk|org\\.gnome\\.Calculator|imv|org\\.gnome\\.Loupe|loupe)$" },
    float = true,
    center = true,
})

hl.window_rule({
    name = "steam-popups",
    match = { class = "^(steam)$", title = "^(Friends List|Steam Settings|Sign in to Steam|Special Offers)$" },
    float = true,
    center = true,
})

hl.window_rule({
    name = "pee-file-dialogs",
    match = { title = "^(Picture-in-Picture|Open File|Save File|Choose Files)$" },
    float = true,
})

hl.window_rule({
    name = "pee-pip-pin",
    match = { title = "^(Picture-in-Picture)$" },
    pin = true,
})

-- ── Windows (.exe / Wine / Proton) & Gaming XWayland Ergonomics ───────────────
hl.window_rule({
    name = "wine-empty-title-no-initial-focus",
    match = { class = "^(.*\\.exe)$", title = "^()$" },
    no_initial_focus = true,
})

hl.window_rule({
    name = "wine-exe-ergonomics",
    match = { class = "^(.*\\.exe)$" },
    no_blur = true,
    no_max_size = true,
})

hl.window_rule({
    name = "gaming-immediate",
    match = { class = "^(steam_app_.*|gamescope)$" },
    immediate = true,
})

hl.window_rule({
    name = "fullscreen-idle-inhibit",
    match = { class = "^(.*\\.exe|steam_app_.*|mpv|firefox|chromium)$" },
    idle_inhibit = "fullscreen",
})

-- Prevent maximize spam from misbehaving apps
hl.window_rule({
    name = "suppress-maximize-events",
    match = { class = ".*" },
    suppress_event = "maximize",
})
