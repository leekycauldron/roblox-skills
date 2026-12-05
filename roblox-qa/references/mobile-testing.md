# Mobile, input and UI testing

Functional defects only: a button that cannot be pressed is a QA finding; a button that looks dated belongs to `roblox-ui-design`.

## Static sweep (Edit mode)

`shared.RobloxQA.ui()` switches `StudioDeviceSimulatorService` through four device views (smallest phone, largest phone, largest tablet, a console; plus portrait when the game allows it), measures every visible `GuiObject` under `StarterGui`, restores the default viewport, and saves `qa/out/ui_audit.json`. Pass `{ devices = { "iPhone 17 Pro", "Galaxy A06" }, portrait = true }` to choose views.

| Kind | Class | Meaning |
|---|---|---|
| `unreachable-button` | defect | 25% or more of a button is outside the viewport |
| `overlapping-buttons` | defect | Two buttons that are not parent and child overlap by 20% or more of the smaller |
| `text-clipped` | defect | Text does not fit, with no scaling or truncation |
| `duplicate-screengui` | defect | Two enabled ScreenGuis with the same name at once |
| `small-touch-target` | risk | A button under 44 px on a touch device |
| `under-roblox-controls` | risk | A button in the approximate area of the jump button, thumbstick or top bar. Zones are estimates: confirm with a screenshot. |

Limits: only GUIs that exist in `StarterGui` at edit time are measured. Many games build UI at runtime; then the sweep reports `blocked` and you need the playtest checks below. Intentional overlays (a modal over a HUD) are reported as overlaps: check `Visible` logic before filing.

## Playtest checks

- **Client GUI audit**: in a run, `ctx.client(player):uiAudit()` runs the same geometry on the live `PlayerGui`. Use it in a project test after opening each menu.
- **Device playtest**: set the device in Edit mode first (setters fail once the server is running), start Play, then `screen_capture`. Follow Roblox's `rbx-device-simulator-lua` skill (`get_roblox_skill`) for the exact calls.
- **Respawn**: `respawn.respawn_cycle` compares ScreenGui counts before and after three deaths and reports duplicated GUIs.
- **Input**: `user_mouse_input` and `user_keyboard_input` (Client datamodel) click and type in a Play session. Add a 100–200 ms wait between move and click.

## Checklist for what automation does not cover

Work through these on a phone-sized device view and record each as tested, failed or not tested:

- Every menu can be opened **and closed** by touch; no menu traps the player.
- Navigation: each screen has a way back; no dead ends after purchase prompts are dismissed.
- Buttons give feedback when pressed and cannot be double-activated into a duplicate action.
- Safe areas: nothing important under the notch or home indicator (`ScreenInsets`), on both landscape orientations.
- Touch controls exist for every action bound to a key (`ContextActionService` buttons or custom).
- Input switching: plug in or emulate a gamepad mid-session (`UserInputService.LastInputTypeChanged`); prompts and focus update; touch controls hide and return.
- Controller: every menu is navigable with `GuiService.SelectedObject`; B closes menus; no focus loss after a menu closes.
- Conflicting bindings: two actions on one key or button; a game binding that swallows jump or camera.
- Text input: the on-screen keyboard does not cover the field being typed in.
- Portrait, if `ScreenOrientation` allows it.
- Low-end phone: UI stays responsive during heavy scenes (hand off to `roblox-performance`).

## Platform facts worth remembering

- Device availability (phone, tablet, console, VR) is configured on the Creator Hub and cannot be read from Studio. Ask the developer which platforms are enabled before deciding what to test.
- `UserInputService.TouchEnabled` is true on touch laptops; decide layouts from the last input type, not from `TouchEnabled` alone.
- Console and TV: assume 5–10% overscan at each edge and couch viewing distance.
- The simulator changes viewport size and input emulation only. It does not reproduce device performance, memory limits or thermal throttling. Real-device testing is still required before release and should be reported as a limitation when it has not happened.
