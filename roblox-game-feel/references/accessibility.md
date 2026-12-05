# Accessibility

Feel work adds motion, flashing, sound and timing pressure, which are exactly the things some players cannot tolerate or perceive. Build the controls in from the start; retrofitting is harder. `modules/FeedbackController.luau` is the reference for the settings below.

## Settings a feel-heavy game should expose

| Setting | Default | Effect |
|---|---|---|
| Camera shake | 100% | scales trauma, impulses and recoil visuals; 0 must leave the game fully playable |
| Reduced motion | follows Roblox | shake and FOV effects off, flashes reduced, hit-stop halved |
| Screen flash | 100% | scales full-screen and character flashes |
| Hit-stop | on | some players find the stutter uncomfortable |
| Damage numbers | on | visual clutter for some, essential for others |
| Volume by category | 100% each | Music, SFX, UI, Ambience, Voice |
| Camera sensitivity | medium | separate value while aiming |
| Hold or toggle | hold | for sprint, aim, crouch, block |
| Aim assistance | on for touch and gamepad | where competitive rules allow a choice |
| Effects quality | auto | low, medium, high; never removes gameplay-critical indicators |
| Control layout | default | movable, resizable touch buttons for action games |

## Platform settings to respect

Read these and adapt without asking the player to set them twice:

- `GuiService.ReducedMotionEnabled`: the player asked for less motion in Roblox settings. Honour it for camera shake, FOV kicks, large UI transitions and parallax. `camera_audit` flags shake while it is on (SHAKE_IGNORES_REDUCED_MOTION); `source_scan` flags projects that shake the camera and never read it (CAMERA_SHAKE_NO_SETTING).
- `GuiService.PreferredTransparency`: scale the opacity of translucent UI backgrounds.
- `GuiService.PreferredTextSize`: scale text.
- `UserGameSettings.SavedQualityLevel` (client): starting point for the effects quality tier.

## Rules for feedback

- **Never one channel alone.** Anything the player must know is carried by at least two of: shape, colour, motion, sound, text, haptics. Colour alone fails colour-blind players; sound alone fails anyone with audio off, which on mobile is most people.
- **Team and danger coding** uses shape or pattern as well as colour (enemy outlines of a different style, hazard areas with a distinct edge pattern).
- **Flashing:** no large-area flashes faster than about three per second; avoid saturated red flashes entirely. Keep impact flashes to one or two frames at partial opacity.
- **Timing windows:** where reaction time is the challenge, consider an assist option (wider parry or input-buffer windows). `InputBuffer` windows are data, so this is one number.
- **Simultaneous inputs:** avoid requiring three at once; offer toggles. This helps touch players and players with motor impairments equally.
- **Text:** minimum about 11 to 12 px effective size on phones; high contrast; never information in text that disappears before it can be read.
- **Motion not caused by the player** (forced camera moves, screen-space wobble) is the commonest nausea trigger; keep it short and skippable.

## Auditing

Record under `accessibility.existing_settings` in the game profile which of the settings above exist (`inspect_gameplay` reports code signals: `access_reduced_motion`, `access_shake_setting`, `access_sensitivity`, `access_volume_settings`). Missing shake or reduced-motion handling in a game with strong camera effects is a finding; the rest are recommendations scaled to the game's intensity.

Test with Reduced Motion enabled in Roblox settings and with shake at 0%: is every hit, hazard and state change still clear?

## Limits

There is no automated measure of comfort or of whether a colour-blind player can read an effect. Use a colour-vision simulation on screenshots for palettes, and ask affected players when possible. Report these as untested unless someone actually did them.
