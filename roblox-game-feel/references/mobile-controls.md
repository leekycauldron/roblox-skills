# Mobile controls

Layout checks: `scripts/mobile_audit.luau`, run under phone emulation. Most Roblox players are on phones, so for most games this is the primary experience, not a port.

## What the tool checks and what it cannot

`mobile_audit` measures the layout at the viewport Studio is currently showing: touch-target sizes, overlap with the default jump button and thumbstick area, the top bar, safe areas, overlapping buttons, small text. Set the device emulator first (the Studio MCP's device simulator skill, or Test > Device) and repeat for a small phone, a large phone and a tablet, in the orientation the game supports.

It is an automated layout check. It says nothing about thumb reach on a real hand, grip fatigue, fingers covering the action, glare, heat or touch latency. Say "emulated" in the report, and ask for a session on a physical phone before signing off any mobile-first game.

## Layout

- **Sizes:** at least 44 px for anything pressed during play, 56 to 72 px for primary actions, 8 px or more between targets. The touchable area can be larger than the visible icon.
- **Zones:** the left thumb owns movement (lower-left); the right thumb owns camera drag and actions (lower-right). The top of the screen is a stretch on a phone: use it for information, not for anything pressed in a hurry.
- **Action cluster:** put the most-used action nearest the right thumb's rest position and arrange others in an arc around it, largest first. Keep the default jump button or replace the whole cluster; do not overlap it (BUTTON_OVER_JUMP_AREA).
- **Safe areas:** interactive ScreenGuis should use `ScreenInsets = DeviceSafeInsets` or `CoreUISafeInsets`; notches and rounded corners eat the edges (BUTTON_OUTSIDE_SAFE_AREA). Keep clear of the top bar (`GuiService.TopbarInset`).
- **Do not shrink the desktop HUD.** Build a touch layout: fewer, larger controls, with secondary actions behind a menu or made contextual.
- **Aspect ratios:** check 16:9, tall phones (about 19.5:9) and 4:3 tablets. Anchor action clusters to corners with offset sizes so they stay thumb-sized on every screen.

## Input design

- **Bind once, for every device.** Use the Input Action System (`InputAction` with keyboard, gamepad and `UIButton` bindings under an `InputContext`), or one function called from all device handlers. A key-only binding with no touch path is the commonest mobile bug (KEYBOARD_ONLY_ACTION).
- **Detect the device with `UserInputService.PreferredInput`**, not `TouchEnabled` alone; touchscreen laptops and phones with controllers exist. React when it changes.
- **Reduce simultaneous demands.** A touch player has two thumbs: move plus one other thing. Anything that needs move, aim and a button at once needs help:
  - auto-fire or fire-on-release from an aim stick;
  - context-sensitive single action button (interact, vault, pick up);
  - auto-sprint or sprint toggle;
  - hold-versus-toggle options for aim and crouch.
- **Camera and movement conflicts:** touches that begin on a button must not also rotate the camera; touches that begin in the movement zone must not trigger actions. With the dynamic thumbstick, keep the lower-left free of buttons (BUTTON_IN_THUMBSTICK_AREA).
- **Input buffering and generous timing** matter more on touch, where presses are less precise: use the upper end of the windows in `movement-design.md`.
- **Feedback on press:** every touch button shows a pressed state on touch-down within a frame, and plays a click. There is no hover and no tactile key, so this is the only confirmation.
- **Sensitivity:** expose camera sensitivity, separately for aiming if the game has aim-down-sights.
- **Custom layout:** for action games, let players move and resize buttons, and store it per device type.

## Aim assistance and targeting

Appropriate on touch and gamepad where precise aim is physically harder. Keep it fair and legible:

- Forms, mildest first: larger hit detection for touch, slowdown of camera rotation when crossing a target, bullet magnetism within a small cone, soft lock-on, full auto-target.
- **It must obey the game's rules:** only targets with line of sight, in range, and not concealed by a mechanic (stealth, smoke). Do the validity check on the server for anything that affects hits.
- Make it consistent and predictable, and tell players it exists (a setting they can see and, where competitive balance allows, turn off).
- In cross-platform competitive modes, decide deliberately how touch and mouse players meet (matchmaking by input, or assistance tuned so neither side dominates) and write the decision down. Measure outcomes by input type rather than guessing.
- For melee and ability games, tap-to-target or nearest-enemy targeting with a visible target indicator removes most aiming burden.

## Performance on phones

A layout that works at 20 FPS does not feel responsive. Pair with `performance_audit` on a real low-end target; in Studio, treat frame time as a best case. See `performance` targets in the genre profile.

## Gamepad

Where supported: every action reachable without the touchscreen, visible focus on UI (`GuiService.SelectedObject`), triggers for primary actions, a small dead zone, and button glyphs that follow `PreferredInput`.
