# Track audit: circuit_s3

Vehicle model: {'top_speed': 90, 'accel': 45, 'brake': 90, 'lateral_accel': 70, 'width': 6, 'length': 9, 'drift': True, 'offroad_factor': 0.6, 'reaction_seconds': 1.0}. All numbers are point-mass estimates (`track-model`): calibrate against the real vehicle and validate with timed laps.

## Findings
| ID | Severity | Type | Position (x, y, z) | Finding | Method |
|---|---|---|---|---|---|
| F01 | minor | blind_section | -287.6, 0, -220.5 | Only 48 studs of track visible at 76 studs/s (76 needed for a 1.0 s reaction) | track-model |

- **blind_section**: Only 48 studs of track visible at 76 studs/s (76 needed for a 1.0 s reaction) Fix: Open the inside of the corner, lower the crest, or signpost the turn early with chevrons / a landmark on the outside. False-positive check: Third-person cameras see over low walls; set camera_height to the real camera.

## Corners

| # | Kind | Direction | Angle | Min radius | Apex |
|---|---|---|---|---|---|
| 1 | tight | right | 125.7 | 22.7 | [405.4, 0.0, 188.2] |
| 2 | sweeper | left | 52.2 | 93.7 | [116.6, 0.0, 217.5] |
| 3 | medium | right | 115.7 | 30.5 | [-27.6, 0.0, 377.2] |
| 4 | sweeper | left | 37.5 | 130.0 | [-179.4, 0.0, 178.6] |
| 5 | tight | right | 132.7 | 20.0 | [-454.7, 0.0, 71.8] |
| 6 | medium | left | 76.3 | 53.2 | [-257.7, 0.0, -74.2] |
| 7 | tight | right | 130.2 | 20.6 | [-284.9, 0.0, -258.6] |
| 8 | sweeper | left | 56.7 | 91.3 | [-28.4, 0.0, -188.3] |
| 9 | medium | right | 117.2 | 29.3 | [206.5, 0.0, -336.9] |
| 10 | sweeper | right | 16.1 | 122.1 | [264.1, 0.0, -97.8] |
| 11 | sweeper | left | 45.8 | 79.4 | [259.8, 0.0, -42.1] |

## Braking zones

| Position | Entry speed | Exit speed | Straight before | Width | Overtaking |
|---|---|---|---|---|---|
| [390.1, 0.0, 140.5] | 90 | 42.5 | 188.0 | 30.0 | yes |
| [12.7, 0.0, 347.1] | 90 | 48.9 | 144.0 | 30.0 | yes |
| [-413.5, 0.0, 100.4] | 90 | 39.4 | 460.0 | 30.0 | yes |
| [-283.5, 0.0, -44.2] | 90 | 64.9 | 172.0 | 30.0 | yes |
| [-283.0, 0.0, -205.2] | 90 | 40.1 | 100.0 | 30.0 | no |
| [158.7, 0.0, -322.1] | 90 | 48.4 | 212.0 | 30.0 | yes |

## Jumps

| Jump | Ramp angle | Case | Speed | Distance | Air time | Clear run after | Problems |
|---|---|---|---|---|---|---|---|

## Metrics

| Metric | Value |
|---|---|
| track.blind_sections | 19 |
| track.checkpoint_issues | 0 |
| track.checkpoints | 8 |
| track.corners | 11 |
| track.drift_corners | 6 |
| track.full_throttle_share | 0.704 |
| track.hairpins | 0 |
| track.jumps | 0 |
| track.jumps_unsafe | 0 |
| track.lap_seconds_centerline | 33.27 |
| track.lap_seconds_racing_line | 32.97 |
| track.length | 2658.7 |
| track.longest_straight | 172.0 |
| track.max_checkpoint_gap_seconds | 4.5 |
| track.min_width_ratio | 5.0 |
| track.overtaking_zones | 5 |
| track.shortcuts | 0 |
| track.shortcuts_unprotected | 0 |

## Figures

- [track.svg](track.svg) - Racing line, speed, corners, braking zones, jumps and findings.

> Geometric visibility is not weapon effectiveness or player behaviour. Travel times are kinematic estimates. Automated checks do not predict enjoyment: human multiplayer playtests remain required.
