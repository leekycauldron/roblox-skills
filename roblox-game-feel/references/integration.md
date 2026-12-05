# Integration with other Roblox skills

This skill runs alone. Where a neighbouring skill exists, it exchanges files, not function calls, so either side can be absent or replaced. Shared file formats live in `schemas/`.

## roblox-level-design

Division of labour: level design owns geometry, sightlines, spawn safety and traversal requirements. Game feel owns how the character actually moves and fights. Level design should size spaces from measurements, not from default numbers that the game may have changed.

**What game feel provides**

`<run>/traversal_capabilities.json`, written by `generate_report.py` whenever movement was measured:

```json
{
  "schema_version": 1,
  "generated_at": "2026-01-15T10:22:31+00:00",
  "character": {
    "walk_speed_studs_s":  { "value": 16.0, "source": "measured", "evidence": "movement_audit.max_speed_studs_s" },
    "time_to_max_speed_s": { "value": 0.1,  "source": "measured", "evidence": "movement_audit.time_to_max_speed_s" },
    "stop_distance_studs": { "value": 0.8,  "source": "measured", "evidence": "movement_audit.stop_distance_studs" },
    "jump_height_studs":   { "value": 7.2,  "source": "measured", "evidence": "movement_audit.jump_height_studs" },
    "jump_air_time_s":     { "value": 0.54, "source": "measured", "evidence": "movement_audit.jump_air_time_s" },
    "jump_distance_studs": { "value": 8.5,  "source": "measured", "evidence": "movement_audit.jump_distance_studs" }
  }
}
```

Each value is a fact object (`value`, `source`, `evidence`), the same shape as `schemas/game_profile.json`, so it can be merged straight into the `character` block of a shared `game_profile.json`. Character height and width appear when `inspect_gameplay` measured them.

`game_profile.json` also carries what level design needs from combat: `combat.engagement_distance_studs`, `combat.time_to_kill_s`, and per-ability `range_studs`, `startup_ms`, `cooldown_s`. Fill these from `combat_audit` and from the game's attack definitions, tagged `measured` or `intended`.

Suggested derivations on the level-design side (theirs to own): maximum safe gap about 80 percent of `jump_distance_studs`; maximum step-up about 85 percent of `jump_height_studs`; minimum platform length from `stop_distance_studs` plus character width; cover spacing from sprint speed times the intended exposed time.

**What game feel consumes**

Optional. If level design publishes hazard and occlusion locations, use them to choose where to run `camera_audit` (tight interiors, tall cover) and `movement_audit` (the intended critical path). `camera_audit`'s CHARACTER_OCCLUDED finding is a hand-back: pass the locations to level design.

**Status:** `roblox-level-design` was not installed on the machine where this skill was built, so the exchange format above is this skill's proposal and has not been tested against it. If that skill defines its own profile schema, align on `schemas/game_profile.json`'s fact shape and adjust `feel_lib.traversal()`.

## Future skills

Each interface is a file this skill already writes or reads. None is required.

| Skill | Game feel gives | Game feel takes |
|---|---|---|
| `roblox-ui-design` | `mobile_audit` findings on gameplay controls (touch-target size, jump and thumbstick conflicts); reward presentation requirements from `reward-feedback.md` | layout tokens and safe-area rules, so feedback UI (hit markers, damage numbers, indicators) matches the system. UI design owns menus and HUD layout; game feel owns in-play feedback elements |
| `roblox-economy` | reward cadence measurements (`gameplay_telemetry`: rewards_per_min, reward_gap_s_max, time_to_first_reward_s) | intended reward schedule and tiers, as targets in `feel_profile.json`. Economy owns amounts and prices; game feel owns how a reward is presented |
| `roblox-qa` | `tests/check_expected.py`-style expectations and `audit_results.json` per build; regressions list from `--baseline` runs | test places, device lab results, repro steps for feel bugs |
| `roblox-performance` | effect budgets and where they are exceeded (`vfx_audit`, `performance_audit`, FX_INSTANCE_CHURN); feel-critical effects that must survive every quality tier | profiler captures and device frame-time data; performance owns root-cause analysis |
| `roblox-analytics` | which events are worth instrumenting in production (reward events, deaths, control locks) and the definitions used in tests | production funnels and session data to prioritise feel work. `gameplay_telemetry` stays a local test recorder; production telemetry goes through analytics with its consent and privacy rules |

## Shared conventions

- **Fact objects:** `{ "value": ..., "source": "intended" | "measured" | "inferred", "evidence": "...", "confidence": "high" | "medium" | "low" }`. Omit unknowns; never guess to fill a field.
- **Finding objects:** `schemas/audit_results.json#/$defs/finding`. Stable upper-snake `id`, `category`, `severity`, `basis`.
- **Run folders:** `<project>/feel-audit/<date>-<label>/` with `raw/`, `charts/`, `report.md`, `audit_results.json`. Another skill can read `audit_results.json` without knowing how it was produced.
- **Genre keys:** those of `schemas/genre_profiles.json`.
