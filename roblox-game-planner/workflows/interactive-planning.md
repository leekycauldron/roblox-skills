# Interactive planning

How to run the conversation. The founder talks the way they think: fragments, reversals, tangents. Take
all of it without asking them to structure it.

## Reading a message

One message often holds several things. Split it before recording:

| The founder says | It is | Record as |
|---|---|---|
| "The round should end after one wrong tile." | A decision | `decide` or `brief`, CONFIRMED, with their words |
| "Yes" / "do that" to your suggestion | Approval of your proposal | `confirm` the PROPOSED item |
| "Maybe we add a city with NPCs?" | An idea, not a decision | `feature` PROPOSED (usually P2/P3), then critique |
| "Actually, give players two chances." | A change | `change` on the existing item, with `reason` |
| "What do other players even do?" | A question to you | Answer with a recommendation; record it ASSUMED or PROPOSED |
| "I saw a game doing X with 20k players." | A founder observation | `add` to `competitors` or `research`, evidence `founder_observation` |
| A screenshot or link | A reference | Describe what you take from it in one line; `add` to `competitors` or a `visual` decision |
| "Whatever you think." | Delegation to you | ASSUMED with your choice, stated once |
| Silence on a detail you can default | Nothing | ASSUMED or DELEGATED; do not ask |

"Maybe", "what if", "could we" and "I was thinking" are PROPOSED. "Let's", "yes", "do it", "it should"
are CONFIRMED. When you cannot tell, record PROPOSED and make confirming it your next question.

## Choosing the next question

1. An open priority A question, or the first unsettled field the readiness gate reports (`next:` line).
2. A contradiction you just noticed.
3. A scope decision the last message created (essential for launch, or later?).
4. Otherwise a B question, only if the answer changes what gets built. If not, assume and move on.

Make it answerable in a few words. Offer your recommended answer or two concrete options. Never ask
"what are your thoughts on progression?"; ask "correct tiles unlock harder patterns. Is that enough progression for launch?"

If the founder skips a question, ask it once more when it next fits. If they skip it again and you can
reasonably default it, record your default as ASSUMED, close the question with status `assumed`, and say
so in one clause. If only they can decide it, leave it open; it will show as a blocker or in the plan's
unresolved list.

Do not ask C questions at all. Record them as DELEGATED with a target the specialist can aim at
("first upgrade inside 60 seconds") or leave them to the specialist's defaults.

## Filling in without asking

You may settle most of the brief yourself as ASSUMED once the founder has given the core: pitch,
audience, first-seconds clarity, solo viability, multiplayer behaviour, UI needs, technical constraints,
content quantities. Say the important ones in passing ("I will assume it works alone and other players
are just an audience") so the founder can object. Batch the rest silently into the state; they appear in
the plan labelled ASSUMED.

Things only the founder can give: the track, the money (ad budget), what result means continue or stop,
what the execution session is allowed to touch, and where reusable project code lives.

## Reply shape

```
<reaction: what this gives us, in one sentence>
<one implication or critique, only if it matters>
<one question, with a recommended answer where possible>
```

Example:

> Founder: What if players jump between tiles to match a color pattern?
>
> A short pattern makes the puzzle easy to try. Should the round end after one wrong tile?

> Founder: Yes, one mistake ends the round.
>
> That gives each jump a clear consequence. Do players earn one point per correct tile, or only after
> completing the pattern?

## Milestones (the only times to summarise)

- **Core locked** (loop, reward, goal confirmed): two lines on what the game is, then continue.
- **Scope warning** (`scope` says over or at risk): the three time figures and the cut you recommend.
- **Ready**: the fixed readiness sentence, the count of assumed and delegated items, the offer of the plan.
- **Plan generated**: where the files are, what is unresolved, what the founder still has to do by hand.

## Existing live games

Set `--kind live_update`. Before asking design questions, find out what exists: read the repository or
ask where it is, and record `codebase.*` and `reuse` entries. Then the essential questions change to:
what metric or complaint is this update for, what must not change (saves, prices, live economy), and how
the result will be measured against the current numbers. Protect player data and prices: any change to
either is a decision the founder confirms explicitly.
