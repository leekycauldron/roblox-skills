# Obstacle course audit

Envelope: {'archetype': 'default', 'walk_speed': 16.0, 'jump_height': 6.37, 'flat_reach': 8.15, 'max_rise': 6.37, 'note': 'Kinematic envelope; measure real reach in Play mode (air control and custom controllers change it).'}

## Findings
| ID | Severity | Type | Position (x, y, z) | Finding | Method |
|---|---|---|---|---|---|
|  | info | obby_checkpoint_close | 93.7, 4.5, 1.8 | Checkpoint s1_j7 only 6 s after the previous one | nav-estimate |
|  | info | obby_checkpoint_close | 185, 11.5, -14 | Checkpoint s2_j7 only 6 s after the previous one | nav-estimate |
|  | info | obby_checkpoint_close | 276.6, 15.5, -6.8 | Checkpoint s3_j7 only 6 s after the previous one | nav-estimate |
|  | info | obby_checkpoint_close | 367.6, 22.5, 13.8 | Checkpoint s4_j7 only 6 s after the previous one | nav-estimate |

- **obby_checkpoint_close**: Checkpoint s1_j7 only 6 s after the previous one Fix: Fine for onboarding; later stages can space checkpoints further apart.
- **obby_checkpoint_close**: Checkpoint s2_j7 only 6 s after the previous one Fix: Fine for onboarding; later stages can space checkpoints further apart.
- **obby_checkpoint_close**: Checkpoint s3_j7 only 6 s after the previous one Fix: Fine for onboarding; later stages can space checkpoints further apart.
- **obby_checkpoint_close**: Checkpoint s4_j7 only 6 s after the previous one Fix: Fine for onboarding; later stages can space checkpoints further apart.

## Jumps

| From | To | Gap | Rise | Reach | % of reach | Band | Landing (player widths) |
|---|---|---|---|---|---|---|---|
| start | s1_j1 | 2.56 | 0.0 | 8.15 | 31.4 | intro | 5.0 |
| s1_j1 | s1_j2 | 3.22 | 0.0 | 8.15 | 39.5 | intro | 5.0 |
| s1_j2 | s1_j3 | 3.18 | 0.0 | 8.15 | 39.0 | intro | 5.0 |
| s1_j3 | s1_j4 | 3.45 | 0.0 | 8.15 | 42.3 | routine | 4.5 |
| s1_j4 | s1_j5 | 3.17 | 0.0 | 8.15 | 38.9 | intro | 4.5 |
| s1_j5 | s1_j6 | 3.59 | 2.0 | 7.45 | 48.2 | routine | 4.5 |
| s1_j6 | s1_j7 | 3.48 | 3.0 | 7.04 | 49.4 | routine | 6.0 |
| s1_j7 | s2_j1 | 4.15 | 0.0 | 8.15 | 50.9 | routine | 4.5 |
| s2_j1 | s2_j2 | 3.66 | 1.0 | 7.82 | 46.8 | routine | 4.5 |
| s2_j2 | s2_j3 | 4.19 | -2.0 | 8.75 | 47.9 | routine | 4.0 |
| s2_j3 | s2_j4 | 4.12 | 3.0 | 7.04 | 58.5 | routine | 4.0 |
| s2_j4 | s2_j5 | 4.55 | 0.0 | 8.15 | 55.8 | routine | 4.0 |
| s2_j5 | s2_j6 | 4.56 | 2.0 | 7.45 | 61.2 | routine | 4.0 |
| s2_j6 | s2_j7 | 4.15 | 3.0 | 7.04 | 58.9 | routine | 6.0 |
| s2_j7 | s3_j1 | 4.86 | 1.0 | 7.82 | 62.1 | routine | 3.5 |
| s3_j1 | s3_j2 | 5.57 | -2.0 | 8.75 | 63.7 | routine | 3.5 |
| s3_j2 | s3_j3 | 4.39 | 3.0 | 7.04 | 62.3 | routine | 3.5 |
| s3_j3 | s3_j4 | 5.87 | 0.0 | 8.15 | 72.0 | routine | 3.5 |
| s3_j4 | s3_j5 | 5.23 | 3.0 | 7.04 | 74.3 | routine | 3.5 |
| s3_j5 | s3_j6 | 6.74 | -2.0 | 8.75 | 77.0 | skill | 3.0 |
| s3_j6 | s3_j7 | 5.94 | 1.0 | 7.82 | 76.0 | skill | 6.0 |
| s3_j7 | s4_j1 | 6.03 | 2.0 | 7.45 | 80.9 | skill | 3.0 |
| s4_j1 | s4_j2 | 6.85 | -2.0 | 8.75 | 78.3 | skill | 3.0 |
| s4_j2 | s4_j3 | 5.63 | 3.0 | 7.04 | 79.9 | skill | 3.0 |
| s4_j3 | s4_j4 | 6.62 | 0.0 | 8.15 | 81.2 | skill | 3.0 |
| s4_j4 | s4_j5 | 6.19 | 3.0 | 7.04 | 87.9 | skill | 2.5 |
| s4_j5 | s4_j6 | 5.77 | 3.0 | 7.04 | 81.9 | skill | 2.5 |
| s4_j6 | s4_j7 | 7.88 | -2.0 | 8.75 | 90.0 | expert | 6.0 |

## Metrics

| Metric | Value |
|---|---|
| obby.band_counts | {'expert': 1, 'intro': 4, 'routine': 15, 'skill': 8} |
| obby.checkpoint_gap_max_seconds | 5.9 |
| obby.clean_run_seconds | 23.5 |
| obby.dead_zone | 0 |
| obby.impossible | 0 |
| obby.jumps | 28 |
| obby.max_percent | 90.0 |
| obby.mean_percent | 62.0 |
| obby.ramp_points | 38.5 |
| obby.spikes | 0 |

> Geometric visibility is not weapon effectiveness or player behaviour. Travel times are kinematic estimates. Automated checks do not predict enjoyment: human multiplayer playtests remain required.
