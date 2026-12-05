# Track audit: track_unsafe_ramp

Vehicle model: {'top_speed': 90, 'accel': 45, 'brake': 90, 'lateral_accel': 70, 'width': 6, 'length': 9, 'drift': True, 'offroad_factor': 0.6, 'reaction_seconds': 1.0}. All numbers are point-mass estimates (`track-model`): calibrate against the real vehicle and validate with timed laps.

## Findings
| ID | Severity | Type | Position (x, y, z) | Finding | Method |
|---|---|---|---|---|---|
| F01 | major | unsafe_jump | 23, 12, -45 | Jump 'jump1': slow speed: lands 9 studs short of the landing zone | track-model |

- **unsafe_jump**: Jump 'jump1': slow speed: lands 9 studs short of the landing zone Fix: Lower the ramp angle, lengthen/widen the landing zone so both the slowest and fastest arcs land on it, and keep at least 1.0 s of clear road after touchdown. False-positive check: Air control, boost pads and suspension are not modelled: confirm with a Play-mode jump test at min and max speed.

## Corners

| # | Kind | Direction | Angle | Min radius | Apex |
|---|---|---|---|---|---|
| 1 | hairpin | left | 177.2 | 37.0 | [194.1, 0.0, -38.0] |
| 2 | hairpin | left | 180.2 | 39.6 | [-201.6, 0.0, 32.1] |

## Braking zones

| Position | Entry speed | Exit speed | Straight before | Width | Overtaking |
|---|---|---|---|---|---|
| [154.0, 0.0, 45.1] | 90 | 55.3 | 316.0 | 30.0 | yes |
| [-156.4, 0.0, -45.1] | 90 | 55.4 | 336.1 | 30.0 | yes |

## Jumps

| Jump | Ramp angle | Case | Speed | Distance | Air time | Clear run after | Problems |
|---|---|---|---|---|---|---|---|
| jump1 | 40.6 | slow | 49.5 | 20.9 | 0.55 | 53.6 | slow speed: lands 9 studs short of the landing zone |
| jump1 | 40.6 | fast | 90.0 | 52.2 | 0.76 | 22.3 | fast speed: only 22 studs clear after landing; 68 needed for a 1.0 s reaction; fast speed: overshoots the landing zone by 2 studs |

## Metrics

| Metric | Value |
|---|---|
| track.blind_sections | 0 |
| track.checkpoint_issues | 0 |
| track.checkpoints | 8 |
| track.corners | 2 |
| track.drift_corners | 2 |
| track.full_throttle_share | 0.628 |
| track.hairpins | 2 |
| track.jumps | 1 |
| track.jumps_unsafe | 1 |
| track.lap_seconds_centerline | 12.76 |
| track.lap_seconds_racing_line | 12.64 |
| track.length | 974.9 |
| track.longest_straight | 336.1 |
| track.max_checkpoint_gap_seconds | 2.4 |
| track.min_width_ratio | 5.0 |
| track.overtaking_zones | 2 |
| track.shortcuts | 0 |
| track.shortcuts_unprotected | 0 |

## Figures

- [track.svg](track.svg) - Racing line, speed, corners, braking zones, jumps and findings.
- [jump_jump1.svg](jump_jump1.svg) - Side profile of jump 'jump1' at slow and fast speeds.

> Geometric visibility is not weapon effectiveness or player behaviour. Travel times are kinematic estimates. Automated checks do not predict enjoyment: human multiplayer playtests remain required.
