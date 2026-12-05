# DESIGN workflow - a new map from a game concept

Output: a profile, 2-4 audited candidate layouts with plans, a recommendation with trade-offs, and a greybox
layout file ready for BUILD. Nothing in the place changes in this mode.

Load: `references/design-fundamentals.md` plus the one genre file that matches (see SKILL.md routing).

## 1. Understand the game (do not skip)

1. Profile: `python scripts/rld.py profile-init --genre <genre> --out run/profile.json`.
2. If Studio is connected: run `probe` (read-only), merge its `profile_fragment`; `script_grep` for movement,
   ability, weapon and respawn code; `search_game_tree` for existing maps, spawn systems, map loaders, tags the
   game already uses; `screen_capture` of an existing map for the visual style.
3. If a play session is acceptable to the user: `playtest_probe` for real size, speed, jump and reach.
4. One archetype per distinct movement or combat kit. Record ranges (short / mid / long, `max_sightline`) from
   weapon and ability data, not guesses.
5. Ask the user only for what cannot be found: target feel, audience, modes, player counts, must-have features.
6. `python scripts/rld.py profile-check run/profile.json` and list remaining assumptions in your notes.

How the new map must plug into the game: where maps live, how spawns are found (SpawnLocation, tags, a spawn
module), how objectives are registered, team names. Match those; the default convention is in SKILL.md.

## 2. State the experience and requirements

Write the brief with `templates/map-brief.md`: player experience in one sentence, the one geometric idea of the
map, modes and player counts, per-archetype needs ("melee needs approach cover", "flyer needs a ceiling or indoor
refuge"), must-haves, and measurable targets (time to first contact, spawn-to-objective time, sightline cap, routes).

## 3. Derive the scale

`python scripts/rld.py metrics --profile run/profile.json --out run/metrics.json`

Door and corridor widths, unjumpable wall height, cover heights, jump reach and gap bands, cover spacing, spawn
separation from the target contact time, area per player, spawn counts, and for vehicles track width, corner radii
and sight distance. Each line shows its basis. Use these numbers; if one looks wrong, fix the profile, not the map.

## 4. Generate and compare candidates

`python scripts/rld.py candidates --profile run/profile.json --out run/candidates [--templates a,b] [--seeds 1,2,3]`

- Templates: `lanes` (team lanes with connectors and a mezzanine), `hub_spoke` (objective hub ringed by connected
  rooms), `arena_ffa` (ring arena with contestable centre), `circuit` (racing), `obby_linear`, `sim_hub`,
  `open_world`. Parameters: `python scripts/rld.py generate <t> --param key=value` (see `scripts/rldlib/layoutgen.py`).
- Choose templates because of the game, not by habit. Hand-author a layout JSON when no template fits
  (asymmetric attack/defend, vertical towers, a specific fiction); `schemas/layout.schema.json` and the examples
  in `examples/layouts/` show the format, and `scripts/rldlib/model.py: Builder` builds one in a few lines of Python.
- `candidates.md` ranks them with strengths and weaknesses. The score ranks greyboxes for further work only.
- Look at each `<name>.svg`. Reject candidates whose structure is wrong even if the score is fine, and say why.

Recommend one: what it does best, what it gives up, which findings remain and how you will fix them.

## 5. Refine the chosen layout

Edit the layout JSON (or regenerate with parameters), then loop:

```
python scripts/rld.py analyze run/layout.json --profile run/profile.json --out run/audit
```

Work findings from critical down. Typical moves: break a sightline with an offset doorway rather than a random
wall; give a power position a second access and a line onto it; equalise team times by moving the objective, not
the spawns; add a flank where a chokepoint is the only connection. Re-run after each change; use `compare` when a
change is meant to fix one thing so you see what else moved.

Racing: `python scripts/rld.py racing ...` (calibrate `archetypes[0].vehicle` first). Obstacle courses:
`python scripts/rld.py obby ...`. Both replace `analyze` for their part of the map; walkable hubs still use `analyze`.

## 6. Document

- `python scripts/rld.py plan run/layout.json --out run/plans` -> annotated plan and elevations.
- Design notes: the brief, the metrics table, candidate comparison, the final audit summary, open risks,
  assumptions still unmeasured, and the playtest questions (`templates/playtest-plan.md`).
- Landmarks and regional identity are part of the layout: place `landmark` markers and note intended sightlines to
  them so POLISH has a target (`references/wayfinding.md`).

Hand over to BUILD only when: no critical findings, majors are fixed or consciously accepted in writing, every
objective and spawn is reachable by every archetype that should reach it, and the user has seen the plan.
