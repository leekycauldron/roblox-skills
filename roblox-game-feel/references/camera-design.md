# Camera design

Measure with `scripts/camera_audit.luau`. Reference implementation of bounded effects: `modules/CameraFeedback.luau`.

The camera is the strongest feel tool and the easiest to abuse, because it moves everything the player is looking at. Two rules come first: the player must always be able to see what they need to act on, and the camera must never fight the player's aim.

## Reading the measurements

| Metric | Meaning | Guide |
|---|---|---|
| `shake_peak_deg` | largest rotational jitter | under 1 to 2.5 in aiming games; up to about 5 for melee impacts; above 6 is flagged in any genre |
| `shake_active_pct` | share of frames with visible shake | shake should be an event, not a state; high values mean it has become noise |
| `fov_range_deg` | how much FOV moves | 0 is fine for precision games; 5 to 15 sells speed in racing and sprinting |
| `fov_rate_max_deg_s` | fastest FOV change | very high with a real range means an un-eased snap (FOV_SNAPS) |
| `follow_lag_studs_p95` | how far focus trails the character | zero is rigid; a few studs of lag adds weight; too much loses the subject |
| `roll_peak_deg` | camera tilt | small banking suits vehicles and wall-runs; a common nausea trigger on foot |
| `occluded_pct`, `subject_offscreen_pct` | visibility of the character | off-screen above a few percent is a defect |

## Follow behaviour

- The default Roblox camera follows rigidly and handles occlusion by zooming in. Check `CameraMinZoomDistance`, `CameraMaxZoomDistance` and occlusion mode before writing a custom camera; many "camera problems" are these three settings.
- For custom follow, smooth with a spring or `1 - math.exp(-rate * dt)`. A constant Lerp alpha per frame makes the camera tighter at high frame rates and looser on phones (CONSTANT_LERP_SMOOTHING).
- Tighten follow as speed rises, or widen FOV, so fast movement does not outrun the frame.
- Lead the camera slightly in the direction of travel for vehicles and side-scrollers so the player sees where they are going.
- Update in `RunService:BindToRenderStep` at `Enum.RenderPriority.Camera.Value` (or just after it for additive effects). Updating in Heartbeat causes one frame of visible lag and jitter.

## Shake, done properly

- **Trauma model:** keep a 0 to 1 trauma value, add to it on events, decay it over time, and shake by trauma squared. Squaring makes light events subtle and heavy ones strong, and stacking can never exceed the maximum.
- **Smooth noise, not random:** sample `math.noise` over time. Raw `math.random` each frame is white noise: harsh, discontinuous and the usual cause of excessive shake (UNBOUNDED_RANDOM_SHAKE).
- **Clamp:** a maximum angle and offset that no combination of events can exceed.
- **Directional impulses beat shake** for single impacts: a quick shove away from the hit that springs back says where it came from. Use shake for sustained or omnidirectional events (explosions, rumbling).
- **Rotation versus translation:** rotational shake is far more visible and far more disruptive to aim. In first person or over-the-shoulder aiming, prefer translation and tiny rotation.
- **Decay fast:** 0.2 to 0.5 s for hits. Long shake reads as the camera being broken.
- **Additive and reversible:** apply the offset after the camera updates and remove it before the next update so it never accumulates or alters the real aim direction.

- **World impacts on foot fall off with distance.** A slam, explosion or landing that is not the player's own action shakes by how far the camera is from it: `strength * clamp(1 - distance / range, 0, 1)`, and nothing at all past the range (about 60 to 80 studs for a large machine). Keep it small (about half a stud of translation at the source, 0.3 to 0.4 s, decaying by the square of the time left) because the player is walking and did not cause it. Without the falloff every player on the server is shaken by something they cannot see, and with full strength nearby bystanders lose control of their aim; with it, the shake also tells them where the event was. Each client computes this itself from the one event the server sent.

## When progression multiplies speed

In rebirth and upgrade games the vehicle ends up many times faster than at the start. If one metre stays the same number of studs, late-game scenery, pickups and obstacles cross the screen too fast to read or react to, the camera pulls far back, and speed lines and FOV sit at their maximum for the whole run, so nothing can get more intense.

- **Compress the presentation scale, not the numbers.** Pick the pace up to which the game plays well at full scale (`fullPace`, about the fastest vehicle of the first loop) and draw the world at `studsPerMetre * math.min(1, fullPace / pace)`. Height, speed and payouts shown to the player keep growing; on-screen motion levels off at the speed that was tuned.
- **Use the one scale everywhere** things are placed or measured in studs: obstacle and pickup spacing, pickup reach, projectile range, the lift of the vehicle on screen. A second scale in one system makes hitboxes and visuals disagree.
- **Feed feel systems the on-screen speed** (`velocity * scale`), never the simulated speed: camera pull-back, speed FOV, speed lines, trail and exhaust level, wind volume. Otherwise they saturate early in the progression.
- Stretch layout spacing and pickup value with pace in the layout code as well, so a compressed run still holds the same number of decisions and rewards per second.
- Keep the scale in the feel config with the other tunables, and check a late-game vehicle in a playtest: start-of-game and end-of-game runs should look equally readable, with the difference carried by numbers, effects tier and scenery.

## Other effects

- **Speed FOV:** widen up to about 10 to 15 degrees at top speed, eased (`CameraFeedback:SetSpeedFov`). It is the main way speed is perceived.
- **FOV kick:** a 2 to 5 degree pulse on dash, boost or heavy fire, springing back within 0.2 s.
- **Recoil:** cosmetic camera kick that recovers, separate from the gameplay aim change. Keep the two distinct so recoil can be scaled for accessibility without changing weapon balance.
- **Landing impulse:** downward dip scaled by fall speed, 0.1 to 0.2 s.
- **Cinematic transitions and spectator cameras:** set `CameraType = Scriptable`, ease in and out, keep them short and skippable, and restore `CameraType` and `CameraSubject` afterwards. Never take the camera during active combat.

## Comfort and accessibility

- Read `GuiService.ReducedMotionEnabled` and scale shake, roll and FOV kicks to zero or near zero when it is true (`FeedbackController` does this). `camera_audit` flags shake while the setting is on.
- Offer a camera-shake slider (0 to 100 percent) in settings. Many players turn shake off; the game must remain fully readable without it, which means shake can never be the only signal of anything.
- Phones are held close and fill more of the visual field: use roughly half the desktop shake strength.
- Avoid sustained roll, rapid FOV oscillation, and camera motion the player did not cause.

## Checks no tool does

Watch captured video for: can you still track the target during the biggest effect; does the camera clip through walls in tight spaces; does the character stay readable against the background; do transitions disorient. Record conclusions as `assessments.camera` in the feel profile.
