-- Lightweight autostart services for pee-dotfiles

hl.on("hyprland.start", function()
    -- Polkit authentication agent & GNOME Keyring (for Nautilus mounts, browsers, and pkexec)
    hl.exec_cmd("/usr/lib/polkit-gnome/polkit-gnome-authentication-agent-1 || /usr/lib/polkit-kde-authentication-agent-1 || lxqt-policykit-agent")
    hl.exec_cmd("gnome-keyring-daemon --start --components=secrets")

    -- Update D-Bus / systemd user environment for Wayland portals & screen sharing
    hl.exec_cmd("dbus-update-activation-environment --systemd WAYLAND_DISPLAY XDG_CURRENT_DESKTOP HYPRLAND_INSTANCE_SIGNATURE")
    hl.exec_cmd("systemctl --user import-environment WAYLAND_DISPLAY XDG_CURRENT_DESKTOP HYPRLAND_INSTANCE_SIGNATURE")

    -- Input Method (Vietnamese Telex + English)
    hl.exec_cmd("fcitx5 -d --replace")

    -- Clipboard history watcher (used exclusively inside Super+D Launcher -> Clipboard tab)
    hl.exec_cmd("wl-paste --type text --watch cliphist store")
    hl.exec_cmd("wl-paste --type image --watch cliphist store")

    -- Notifications (SwayNC)
    hl.exec_cmd("swaync")

    -- Status Bar (Waybar)
    hl.exec_cmd("waybar")

    -- Wallpaper daemon (restores last Picture/GIF or Steam Wallpaper Engine) & IPC auto-pause watcher
    hl.exec_cmd("pee-wallpaper-daemon restore")
    hl.exec_cmd("pee-wallpaper-watcher")

    -- Lightweight battery / charger / auto-power-saver event watcher
    hl.exec_cmd("pee-syswatcher")

    -- Custom GTK4 layer-shell Dock (honors dock.enabled in settings.json)
    hl.exec_cmd("pee-dock --if-enabled")

    -- Night Light + Sleep Mode DND schedule sync & idle manager
    hl.exec_cmd("pee-nightlight sync")
    hl.exec_cmd("hypridle")

    -- Play subtle login sound (honors sounds.enabled in settings.json)
    hl.exec_cmd("pee-sound startup")
end)
