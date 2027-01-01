-- Window & Layer Rules (Hyprland 0.57+ Lua API) for pee-dotfiles UI apps, native frosted blur, and Windows (.exe / Wine / Proton)

-- ── pee-dotfiles GTK4 apps (match both Wayland app_id and fallback class) ─────
hl.window_rule({
    name = "pee-settings",
    match = { class = "^(dev\\.piss96\\.pee\\.Settings|pee-settings)$" },
    float = true,
    -- Compact percent-based sizing & max_size clamp so Settings never feels oversized
    size = { "monitor_w * 0.62", "monitor_h * 0.70" },
    max_size = { "monitor_w * 0.78", "monitor_h * 0.80" },
    center = true,
})

hl.window_rule({
    name = "pee-settings-title",
    match = { initial_title = "^(pee-dotfiles Settings)$" },
    float = true,
    size = { "monitor_w * 0.62", "monitor_h * 0.70" },
    max_size = { "monitor_w * 0.78", "monitor_h * 0.80" },
    center = true,
})

hl.window_rule({
    name = "pee-settings-daemon",
    match = { class = "^(dev\\.piss96\\.pee\\.UIDaemon|pee-ui-daemon)$" },
    float = true,
    size = { "monitor_w * 0.62", "monitor_h * 0.70" },
    max_size = { "monitor_w * 0.78", "monitor_h * 0.80" },
    center = true,
})

hl.window_rule({
    name = "pee-wallpaper-selector",
    match = { class = "^(dev\\.piss96\\.pee\\.WallpaperSelector|pee-wallpaper-selector)$" },
    float = true,
    border_size = 0,
    no_shadow = true,
    no_blur = true,
    size = { "monitor_w * 0.96", "monitor_h * 0.66" },
    center = true,
})

hl.window_rule({
    name = "pee-wallpaper-selector-daemon",
    match = { class = "^(dev\\.piss96\\.pee\\.UIDaemon|pee-ui-daemon)$", initial_title = "^(pee-wallpaper-selector)$" },
    float = true,
    border_size = 0,
    no_shadow = true,
    no_blur = true,
    size = { "monitor_w * 0.96", "monitor_h * 0.66" },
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
    name = "pee-launcher-daemon",
    match = { class = "^(dev\\.piss96\\.pee\\.UIDaemon|pee-ui-daemon)$", initial_title = "^(pee-launcher)$" },
    float = true,
    center = true,
    stay_focused = true,
    dim_around = true,
})

hl.window_rule({
    name = "pee-exe-runner",
    match = { class = "^(dev\\.piss96\\.pee\\.ExeRunner|pee-exe-runner)$" },
    float = true,
    size = { "monitor_w * 0.36", "monitor_h * 0.48" },
    max_size = { "monitor_w * 0.58", "monitor_h * 0.68" },
    center = true,
})

hl.window_rule({
    name = "pee-updater",
    match = { class = "^(dev\\.piss96\\.pee\\.Updater|pee-updater)$" },
    float = true,
    size = { "monitor_w * 0.34", "monitor_h * 0.40" },
    max_size = { "monitor_w * 0.56", "monitor_h * 0.62" },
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

hl.window_rule({
    name = "pee-bar-popup",
    match = { class = "^(dev\\.piss96\\.pee\\.BarPopup\\..*|pee-bar-popup)$" },
    float = true,
    border_size = 0,
    no_shadow = true,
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
    name = "blur-pee-bar-popup",
    match = { namespace = "pee-bar-popup" },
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

-- ── Browser Download / Save / Open File Choosers & Portal Popups ──────────────
-- Compact centered file pickers so folder sidebar & Save/Cancel buttons are always visible
hl.window_rule({
    name = "pee-portal-dialogs",
    match = { class = "^(xdg-desktop-portal-gtk|xdg-desktop-portal-gnome|xdg-desktop-portal-kde|xdg-desktop-portal-hyprland|org\\.freedesktop\\.impl\\.portal\\.desktop\\..*)$" },
    float = true,
    size = { "monitor_w * 0.52", "monitor_h * 0.58" },
    max_size = { "monitor_w * 0.68", "monitor_h * 0.72" },
    center = true,
})

hl.window_rule({
    name = "pee-file-dialogs",
    match = { title = "^(Open File|Open Files|Open Folder|Open Directory|Open Image|Open|Save File|Save As|Save Image|Save Page|Save Link|Save|Select File|Select Files|Select Folder|Select Directory|Select a File|Choose File|Choose Files|Choose Folder|File Upload|Upload File|Enter name of file to save to.*|All Files|Confirm Replace)$" },
    float = true,
    size = { "monitor_w * 0.52", "monitor_h * 0.58" },
    max_size = { "monitor_w * 0.68", "monitor_h * 0.72" },
    center = true,
})

-- Clamp any modal dialog (browser download/print/confirm popups) so it stays compact inside the screen
hl.window_rule({
    name = "pee-modal-dialogs",
    match = { modal = true },
    float = true,
    max_size = { "monitor_w * 0.64", "monitor_h * 0.68" },
    center = true,
})

-- ── Common Utility Popups & Media Viewers ─────────────────────────────────────
hl.window_rule({
    name = "pee-utility-panels",
    match = { class = "^(pwvucontrol|pavucontrol|blueman-manager|nm-connection-editor|file-roller|org\\.gnome\\.FileRoller)$" },
    float = true,
    size = { "monitor_w * 0.46", "monitor_h * 0.54" },
    max_size = { "monitor_w * 0.64", "monitor_h * 0.68" },
    center = true,
})

hl.window_rule({
    name = "pee-utility-popups",
    match = { class = "^(org\\.gnome\\.Calculator|imv|org\\.gnome\\.Loupe|loupe|zenity|yad|kdialog)$" },
    float = true,
    max_size = { "monitor_w * 0.64", "monitor_h * 0.68" },
    center = true,
})

hl.window_rule({
    name = "steam-popups",
    match = { class = "^(steam)$", title = "^(Friends List|Steam Settings|Sign in to Steam|Special Offers)$" },
    float = true,
    max_size = { "monitor_w * 0.62", "monitor_h * 0.68" },
    center = true,
})

hl.window_rule({
    name = "pee-pip-pin",
    match = { title = "^(Picture-in-Picture)$" },
    float = true,
    pin = true,
    keep_aspect_ratio = true,
    size = { "monitor_w * 0.24", "monitor_h * 0.24" },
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

