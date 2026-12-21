# pee-dotfiles

Clean, minimalist, modern, and ultra-low-RAM **Hyprland** dotfiles built for daily driving on **Arch-based Linux**.

Everything is customizable from a native **GTK4 / Libadwaita Settings app** (`Super + H`) without hand-editing dotfiles—and all user preferences live in `~/.config/pee-dotfiles/settings.json` so pulling GitHub updates never overwrites your setup.

---

## Highlights

- **Literal Settings App (`Super + H`)** — Native GTK4/Libadwaita (0 MB RAM when closed) with sidebar sections:
  - **Home:** Profile picture (syncs to Hyprlock/Greeter), **Custom Fastfetch logo**, **Anonymous IP Weather**, Timezone, System Language, Keyboard Layouts & IME (**English US default** + 17 toggleable world/IME layouts including Vietnamese Telex `fcitx5-bamboo`, UK, AU, Japanese, Korean, Chinese, French, German, Spanish & more), **Blur & Transparency** (window blur radius/passes, active/inactive opacity, corner rounding, 1px hairline border width, and **transparent frosted Kitty terminal by default** with live `SIGUSR1` reload), **Configurable Keybinds (with Record Keys)**, Power Profile, `matugen` auto-theming, and Low-RAM Hyprland mode.
  - **Wallpaper:** Desktop, Lockscreen (`hyprlock`), and Greeter wallpaper pickers + **Smart Live Wallpaper Control** (pause on fullscreen, focused window, lockscreen, or low battery, configurable stop delay, **application whitelist**, FPS limit, playback speed, and audio volume/mute). Powered by an event-driven Hyprland `socket2.sock` IPC daemon using `SIGSTOP`/`SIGCONT` for **0% idle GPU/CPU and zero flicker**. Includes a **5-wallpaper minimalist starter pack** in `assets/wallpapers/`.
  - **Screen:** Monitor layout, resolution, refresh rate, scale, rotation, VRR, **Blue Light Filter (`hyprsunset`)** with automatic start/end schedule, **Screen Recording** (`gpu-screen-recorder` with `wf-recorder` fallback + optional microphone toggle), and **Screenshot** (`grim` + `slurp` + `wl-copy` with Full/Active/Region modes and independent Copy-to-Clipboard & Save-to-File toggles).
  - **Dock:** Custom low-RAM GTK4 layer-shell dock with On/Off toggle, Floating/Edge style, Autohide, hover lift & click bounce animations, **drop apps/shortcuts/clipboard items directly onto the dock**, and **hold-and-drag reordering**.
  - **Waybar Visual Builder:** Live showcase preview at the top, **Top / Bottom / Left / Right** edge placement, **Fill / Float / Autohide (Float or Fill)** modes, Transparency slider, Workspaces count (default **8**, adjustable `1–10` and synced with Hyprland), and **two drag-and-drop boxes** (Active Bar ↔ Unused Modules). Ships cleanly with **Search, Settings, Workspaces** on the left, **Weather stacked above Time** in the middle, and **System Tray, Keyboard Layout, Volume, Bluetooth, Wi-Fi, Battery, Notifications** on the right—plus optional draggable **CPU, RAM, GPU, MPRIS Media Player, auto-hiding `cava`**, and **Blue Light toggle** modules.
  - **System Tray, Launcher, Notifications** (all 7 popup positions, duration, DND/Sleep mode, per-alert toggles, muted apps), and **Sound Effects** (master toggle + per-event click-to-preview & inline sound file selector).
  - **Windows Apps (`.exe` / `.msi`):** Double-click any `.exe` or `.msi` to auto-create an isolated prefix (`wine-staging` / `umu-launcher` Proton + `winetricks` + DXVK/VKD3D), install preset dependencies (General, Office Legacy 2010–2016, Game/DirectX, .NET, Minimal), extract its icon, and **auto-create a `.desktop` app shortcut** for your Launcher and Dock.
  - **Integrated Package Manager (`Software`):** Search, install, remove, and update across **Arch Repos (`pacman`)**, **AUR (`yay`/`paru`)**, and **Flatpak**.
  - **CachyOS-Style CPU & RAM Optimizations (`Performance`):** `zram-generator` (`zstd`), tuned `sysctl` (`99-pee-perf.conf`), `earlyoom`, `ananicy-cpp`, `gamemode`, `sched_ext` (`scx_lavd`/`scx_bpfland`), and Low-RAM Hyprland mode.
  - **About:** Full system specs (OS, distro, user, device model, CPU, GPU, storage, memory, and **battery life/health automatically shown only on laptops**), Doctor health check, Backup & 1-click Rollback, and Credits.
- **Unified Slanted Carousel Wallpaper Selector (`Super + W`)** — Transparent fullscreen layer-shell slanted parallelogram carousel with an enlarged center focus card and a floating top pill bar (`All`, `Live ▶`, 8 main-color swatches, and `Search 🔍`), auto-combining **Steam Wallpaper Engine**, **GIFs**, and **Pictures**.
- **Unified 3-Tab Launcher (`Super + D`)** — **Applications**, **File History** (opened / modified / new), and **Clipboard** (`cliphist` with image thumbnails & delete), plus a built-in **safe quick calculator** (`= 24 * 365`), **`>` Kitty shell runner**, 1-click Pin-to-Dock, and single-instance toggle.
- **Out-of-the-Box Wayland, Greeter & Fonts Polish** — Installs a frosted-glass **Minimalist Greeter (`greetd` + `regreet`)** synced to your wallpaper & accent color, native Hyprland frosted blur on Waybar/Dock/SwayNC, `xdg-desktop-portal-hyprland`, `xdg-desktop-portal-gtk`, `gnome-keyring`, `gvfs` + `ffmpegthumbnailer` + `sushi` (screen sharing, Nautilus thumbnails, Trash, MTP phone mounts), plus essential Nerd, Inter, Noto (CJK + Emoji + Vietnamese), DejaVu, and Liberation fonts.
- **GitHub Auto-Update Notifications** — Background `systemd --user` timer checks `piss96/pee-dotfiles` for updates and displays an interactive desktop popup (or GTK4 changelog dialog from Settings) with **Update Now** (auto-backup + pull + re-apply) and **Later** (snooze).

---

## Keybinds

All keybinds below can be customized directly in **Settings (`Super + H`) → Home → Keybinds**.

| Shortcut | Action |
| :--- | :--- |
| `Super + H` | Open **pee-dotfiles Settings** |
| `Super + W` | Toggle **Slanted Carousel Wallpaper Selector** (Steam WE / GIF / Pictures) |
| `Super + D` | Toggle **3-Tab Launcher** (Applications / History / Clipboard / Calc) |
| `Super + 1` – `0` | Switch workspace (`1` to max workspaces set in Waybar, default 8, up to 10) |
| `Super + Shift + 1` – `0` | Move active window to workspace |
| `Super + S` / `Super + Shift + S` | Toggle **Scratchpad** / Send window to Scratchpad |
| `Super + X` | Open **Power Menu** (Lock / Suspend / Logout / Reboot / Shutdown) |
| `Alt + F4` | Kill active window |
| `Ctrl + Alt + R` | Start / Stop screen recording |
| `Super + Print` | Capture screenshot |
| `Super + Return` | Open terminal (**Kitty** — frosted transparent by default) |
| `Super + E` | Open file manager (**Nautilus / GNOME Files**) |
| `Super + F` | Toggle fullscreen |
| `Super + V` | Toggle floating |
| `Super + L` | Lock screen (`hyprlock`) |
| `Super + Arrows` / `Super + Alt + HJKL` | Focus window |
| `Super + LMB / RMB Drag` | Move / Resize window |

---

## Installation (Arch-Based Distros)

```bash
git clone https://github.com/piss96/pee-dotfiles.git ~/.local/share/pee-dotfiles/repo
cd ~/.local/share/pee-dotfiles/repo
./install.sh
```

Running `./install.sh` launches an interactive pre-install terminal menu before changing anything:
1. **Install packages?** (`Y` / `N`)
2. **Wallpaper packs?** (`Y` / `N`)
3. **Keyboard layout** — opens a dedicated interactive layout picker (**Move** with `↑`/`↓`, **Enter** to toggle layouts, **S** then **Y** to confirm; defaults to **English (US)**)
4. **Greeter (`greetd` + `ReGreet`)?** (`Y` / `N`)
5. **Abort**
6. **Confirm & Install**

> **Non-interactive flags:** `./install.sh --yes` (optional: `--skip-packages`, `--no-wallpapers`, `--no-greeter`, `--keyboards us,bamboo`). Run `pee-doctor` anytime to inspect dependencies or roll back to a snapshot.

---

## Credits

Created by **Pee (`piss96`)** under the [MIT License](LICENSE). Built on top of the Arch Linux & Wayland open-source ecosystem (Hyprland, Waybar, GTK4/Libadwaita, swww, linux-wallpaperengine, SwayNC, Hyprlock, Hyprsunset, Cava, Matugen, grim/slurp, gpu-screen-recorder, cliphist, fcitx5-bamboo, Wine/UMU/DXVK, and CachyOS kernel tuning).
