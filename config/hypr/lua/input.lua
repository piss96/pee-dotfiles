-- Base input & touchpad gesture configuration (overridden by user-input.lua from Home settings)

hl.config({
    input = {
        kb_layout = "us",
        follow_mouse = 1,
        sensitivity = 0,
        touchpad = {
            disable_while_typing = true,
            natural_scroll = true,
            tap_to_click = true,
            drag_lock = 0,
        },
    },
})

-- 3-finger horizontal swipe switches workspaces
hl.gesture({
    fingers = 3,
    direction = "horizontal",
    action = "workspace",
})
