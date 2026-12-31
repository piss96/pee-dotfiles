-- Lightweight autostart services for pee-dotfiles

hl.on("hyprland.start", function()
    -- Polkit authentication agent (prefer native hyprpolkitagent) & GNOME Keyring
    hl.exec_cmd("systemctl --user start hyprpolkitagent || /usr/lib/hyprpolkitagent || /usr/lib/polkit-gnome/polkit-gnome-authentication-agent-1 || /usr/lib/polkit-kde-authentication-agent-1")
    hl.exec_cmd("gnome-keyring-daemon --start --components=secrets")

    -- Update D-Bus / systemd user environment for Wayland portals & screen sharing
    hl.exec_cmd("dbus-update-activation-environment --systemd WAYLAND_DISPLAY XDG_CURRENT_DESKTOP HYPRLAND_INSTANCE_SIGNATURE")
    hl.exec_cmd("systemctl --user import-environment WAYLAND_DISPLAY XDG_CURRENT_DESKTOP HYPRLAND_INSTANCE_SIGNATURE")

    -- Ensure crisp dark GTK theme, Papirus-Dark icons, and compact typography across all portals & GTK apps
    hl.exec_cmd("gsettings set org.gnome.desktop.interface color-scheme 'prefer-dark' 2>/dev/null || true")
    hl.exec_cmd("gsettings set org.gnome.desktop.interface icon-theme 'Papirus-Dark' 2>/dev/null || true")
    hl.exec_cmd("gsettings set org.gnome.desktop.interface cursor-size 20 2>/dev/null || true")
    hl.exec_cmd("gsettings set org.gnome.desktop.interface text-scaling-factor 1.0 2>/dev/null || true")

    -- Input Method (Vietnamese Telex + English) & Touchpad state sync
    hl.exec_cmd("fcitx5 -d --replace")
    hl.exec_cmd("pee-touchpad sync")

    -- Clipboard history watcher (used exclusively inside Super+D Launcher -> Clipboard tab)
    hl.exec_cmd("wl-paste --type text --watch cliphist store")
    hl.exec_cmd("wl-paste --type image --watch cliphist store")

    -- Notifications (SwayNC)
    hl.exec_cmd("swaync")

    -- Status Bar (Waybar) via monitor-aware launcher + optional autohide edge sensor
    hl.exec_cmd("pee-waybar-start")
    hl.exec_cmd("pee-waybar-autohide --if-enabled")

    -- Wallpaper daemon (awww/swww + Steam Wallpaper Engine) & IPC auto-pause watcher
    hl.exec_cmd("pee-wallpaper-daemon restore")
    hl.exec_cmd("pee-wallpaper-watcher")

    -- Pre-warmed shared GTK4/Adw UI daemon for instant Super+D / Super+W / Super+H (auto-skips in low_ram_mode)
    hl.exec_cmd("pee-ui-daemon")

    -- Lightweight battery / charger / auto-power-saver event watcher & cpupower governor sync
    hl.exec_cmd("pee-perf set-profile")
    hl.exec_cmd("pee-syswatcher")

    -- Custom GTK4 layer-shell Dock (honors dock.enabled in settings.json)
    hl.exec_cmd("pee-dock --if-enabled")

    -- Night Light + Sleep Mode DND schedule sync & idle manager
    hl.exec_cmd("pee-nightlight sync")
    hl.exec_cmd("hypridle")

    -- Play subtle login sound (honors sounds.enabled in settings.json)
    hl.exec_cmd("pee-sound startup")
end)
