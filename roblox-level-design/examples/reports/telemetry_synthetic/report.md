# Telemetry report

Empirical data from 10 session(s), 300 s, 6424 events. Geometric visibility is not weapon effectiveness or player behaviour. Travel times are kinematic estimates. Automated checks do not predict enjoyment: human multiplayer playtests remain required.

## Findings
| ID | Severity | Type | Position (x, y, z) | Finding | Method |
|---|---|---|---|---|---|
|  | major | telemetry_spawn_deaths | - | 16% of deaths happen within 5 s of spawning | telemetry |

- **telemetry_spawn_deaths**: 16% of deaths happen within 5 s of spawning Fix: Cross-check with the spawn exposure audit and the death heatmap around spawns.

## Archetypes

| Archetype | Sessions | Kills | Deaths | K/D | Ability uses |
|---|---|---|---|---|---|
| soldier | 10 | 138 | 138 | 1.0 | 0 |

## Avoided areas and likely causes (correlation, not proof)

| Centre | Area (sq studs) | Likely causes | Suggested change |
|---|---|---|---|
| [-91.8, 0.0, -37.0] | 296.0 | no shortest route between spawns and objectives passes through it | Give players a reason to come: objective, pickup, power position, or make it the fastest flank. |
| [91.7, 0.0, 40.6] | 200.0 | no shortest route between spawns and objectives passes through it | Give players a reason to come: objective, pickup, power position, or make it the fastest flank. |
| [58.0, 0.0, 46.0] | 176.0 | no shortest route between spawns and objectives passes through it | Give players a reason to come: objective, pickup, power position, or make it the fastest flank. |
| [-64.0, 0.0, 46.0] | 128.0 | no shortest route between spawns and objectives passes through it | Give players a reason to come: objective, pickup, power position, or make it the fastest flank. |

## Metrics

| Metric | Value |
|---|---|
| telemetry.duration_seconds | 299.5 |
| telemetry.events | 6424 |
| telemetry.sessions | 10 |
| telemetry.spawn_death_share | 0.159 |
| telemetry.used_area_share | 0.889 |

## Figures

- [telemetry_traffic.svg](telemetry_traffic.svg) - Player traffic heatmap.
- [telemetry_deaths.svg](telemetry_deaths.svg) - Deaths heatmap.
- [telemetry_kills.svg](telemetry_kills.svg) - Eliminations (killer position) heatmap.
- [telemetry_combat.svg](telemetry_combat.svg) - Combat density heatmap.
- [telemetry_avoided.svg](telemetry_avoided.svg) - Avoided areas over the traffic heatmap.

> only 300 s of play recorded
