# Map brief: <map name>

Game: <name> | Genre: <genre> | Profile: `<path/profile.json>` | Date: <yyyy-mm-dd> | Author: <who>

## 1. Experience
- One sentence the player should say after a match: "<...>"
- The one geometric idea of this map (what makes it this map and not another): <...>
- Mood / fiction (one line; details go in the art direction page): <...>

## 2. Game facts (from the profile; mark each measured / user / assumed)
| Fact | Value | Source |
|---|---|---|
| Modes and team sizes | | |
| Players max / typical | | |
| Match length | | |
| Camera and FOV | | |
| Base move speed / sprint | | |
| Jump apex / running-jump reach | | |
| Archetypes and their special movement | | |
| Weapon / ability ranges (short, mid, long, max sightline) | | |
| Time to kill, respawn rules, spawn protection | | |
| Objectives and how they are captured | | |
| Target devices and performance constraints | | |

## 3. Requirements
- Must have: <...>
- Must not: <...>
- Per archetype, where it should shine and what counters it there:
  | Archetype | Excels at | Counterplay the map must provide |
  |---|---|---|

## 4. Measurable targets (checked by `rld.py analyze` / `racing` / `obby`)
| Target | Metric | Range | Why |
|---|---|---|---|
| Time to first contact | `trav.contact_seconds` | | |
| Spawn to objective | `trav.spawn_to_objective_mean` | | |
| Team fairness | `trav.asymmetry_max` | <= 0.05 | |
| Longest sightline | `sight.longest` | <= `combat.max_sightline` | |
| Routes between teams | `space.route_diversity_min` | >= 2 | |
| Spawn exposure | `spawn.visible_share_max` | | |
| (racing) overtaking zones, lap time | `track.overtaking_zones`, `track.lap_seconds_racing_line` | | |
| (obby) hardest jump | `obby.max_percent` | <= 90 | |

## 5. Scale (from `rld.py metrics`)
Paste the metrics table. Note any value you override and why.

## 6. Spaces and routes
- Key spaces (name, purpose, intended range band, who it favours): <...>
- Primary routes, secondary routes, loops, shortcuts and what each costs: <...>
- Landmarks: map-wide <...>; per region <...>
- Spawn plan: <team rooms / dynamic / wave>, counts, exits
- Verticality: levels, access to each, counterplay to high ground

## 7. Candidates considered
| Candidate | Topology | Score (coverage) | Strengths | Weaknesses | Decision |
|---|---|---|---|---|---|

## 8. Open questions and risks
- <assumption still unmeasured, mechanic not modelled, thing only a playtest can answer>
