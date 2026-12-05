# Competitive research

Research during planning exists to settle one decision. It is not a market report and it never replaces
shipping the experiment.

## When

- The founder asks ("research X", "is anyone doing this?", "how big is that game?").
- A major commercial assumption carries the plan and nobody has checked it: "nothing like this exists",
  "this genre is growing", "players pay for this".

Not for confirming things that do not change the plan.

## Time box

Track 1: one focused pass, about ten minutes of tool time, three to six sources. State the question
first ("do active tile-puzzle games use a one-mistake rule?") and stop when it is answered
or when the box runs out; then say what remains unknown. Go deeper only if the founder asks.

## What to look at

- Direct competitors (same loop) and adjacent ones (same theme, different loop; same loop, other theme).
- Current player counts, historical peaks and the direction of travel. Include games that declined or
  failed: a dead niche is information.
- What they sell: passes, products, prices as listed.
- How often they update; how old they are.
- Session-time or retention estimates where a source gives them.
- Saturation: how many near-identical games, and whether the leaders leave room.
- The gap: what the leaders do badly or not at all, that this concept could do.

## Tools, in order

1. `roblox-analytics` Research mode when installed: `references/competitor-research.md` in that skill,
   `scripts/competitor_snapshot.py` for public stats and `scripts/score_opportunities.py` for ranking.
2. Web search and the browser for Roblox game pages, charts and third-party trackers.
3. The founder's own observations.

If no research tool is available, say so and record the assumption as `unvalidated`. Do not answer from
memory as if it were current: Roblox trends move in weeks.

## Evidence classes

Record every finding with `add` to `research` or `competitors`, with `evidence`, `source` and `as_of`:

| Class | What it is | Example |
|---|---|---|
| `verified` | Read directly from an official or first-party page, dated | Player count shown on the game's own Roblox page today |
| `third_party_estimate` | A tracker's or analyst's figure | A tracking site's peak CCU chart; any revenue estimate |
| `founder_observation` | The founder saw or remembers it | "It had 20k players last week" |
| `agent_hypothesis` | Your inference | "The gap is that none of them has a skill input" |
| `unvalidated` | An assumption nobody has checked | "Players prefer shorter rounds" |

Rules:

- Never invent a statistic, a revenue figure or a trend. A missing number is reported as missing.
- Public CCU and visits are not revenue. Third-party revenue numbers are models built on public counts;
  treat them as order-of-magnitude at best and label them.
- An empty market does not prove demand. It may mean nobody wants it, or that it was tried and died.
  Say which you found evidence for, or that you found none.
- A listed price is an asking price, not evidence that it sells.
- Give the date. A figure without a date is not usable.

## Reporting back

Four or five lines: the answer to the question; the two or three facts behind it with their class; what
it changes in the plan (a differentiator to sharpen, a feature to drop, a price anchor); what stays
unknown. Then the next planning question. The findings go into the plan's ledger under "Market evidence"
with their classes, so the execution session does not mistake a hypothesis for a fact.

## Reference games and originality

Learn from mechanics, pacing, monetization structure and presentation principles. Do not plan to copy a
specific game's name, characters, art, maps or text. Record what principle is taken from each reference.
