# Privacy and compliance

Many Roblox players are children. Analytics here exists to improve the game, and collects the
minimum needed for that. This file is working guidance, not legal advice; the studio owner is
responsible for compliance with Roblox's Terms, Community Standards and applicable law.

What could be confirmed from official pages on 2026-11-30: HttpService guidance to send
requests only to trusted third-party platforms and to keep credentials in Secrets; the paid
random items policy and `PolicyService`; Roblox's own analytics uses aggregated, thresholded
reporting. A current official page stating detailed rules for creator-run analytics on player
data was **not found**; older guidance treats user IDs as personal information. Where the rules
are unclear, take the more protective option and check the current Terms.

## Collect only what answers a question

| Allowed | Not allowed |
| --- | --- |
| gameplay events tied to a UserId on Roblox's own AnalyticsService | usernames, display names, real names |
| pseudonymous player ids in your own backend (hash with a secret salt) | chat messages, voice, images, free text typed by players |
| coarse device category, coarse region aggregate, acquisition source | IP addresses, precise location, device fingerprints, contact details |
| in-experience purchases and economy flows | anything about the player outside your experience |
| experiment variant | inferred sensitive traits (age guesses, health, ethnicity, family income, and so on) |

Every event in the catalog needs a description naming the decision it informs. No decision, no
event. The validators reject event or field names that look like personal data, and the Luau
module refuses a player's name, display name or UserId as a field value.

## Prefer aggregates

- Report cohorts and segments, not individuals. Do not put single-player rows in reports.
- Suppress or merge segments under about 30 players, both for privacy and because the numbers
  mean little.
- Roblox's demographic breakdowns (age group, gender) are aggregate dashboard features. Use them
  there; do not try to reconstruct them per player.
- Do not use analytics to work around age restrictions, or to target offers at players because
  they appear young, vulnerable or prone to overspending.

## Your own event backend (the optional `sink`)

Only if you need player-level analysis that dashboards cannot give:

- Use a backend the studio controls or is contractually authorised to use. Do not send player
  data to third-party analytics or AI services without the owner's explicit decision and a
  check against Roblox's Terms.
- Store a salted hash instead of the UserId where the analysis allows
  (`import_analytics.py --hash-ids SALT` does this on import; keep the salt secret and out of
  the repo).
- Credentials go in Roblox Secrets / environment variables, never in scripts, catalogs,
  profiles or reports.
- Set a retention policy and follow it (`data_retention` in the profile): for example raw
  events 180 days, aggregates 2 years. Delete on schedule.
- Be able to delete one player's data on request (creators can receive right-to-erasure
  requests for data they store; confirm the current process in Roblox's documentation): keep the id mapping needed to find their rows, and remove them from raw stores.

## Handling data in this skill

- Analysis is local. Scripts read files and write reports; the only network calls are the two
  optional fetchers (Roblox's official analytics API for your own experience, and public game
  endpoints for competitor snapshots).
- `import_analytics.py` drops columns that look like personal data and says so.
- API keys: read from `ROBLOX_ANALYTICS_API_KEY` only. Never ask the user to paste a key into
  chat, never echo one, never write one to disk, never commit `.env` files.
- Do not upload exports, reports or event logs to external services (pastebins, online chart
  tools, third-party trackers).
- Synthetic test data is labelled SYNTHETIC in file names, profiles and report headers. Never
  present it as real.

## Authorisation boundaries

This skill does not, without the owner's explicit instruction for that specific action:

- publish a place or change production scripts,
- change prices, products, regional pricing or Price Optimization settings,
- create, edit, pause or re-budget ad campaigns,
- create or change API keys, permissions or experience settings,
- start or stop Roblox Experiments.

It never bypasses authentication, access restrictions, rate limits or a 403. If access is
missing, it says what is needed and falls back to manual exports.

## Monetization and children

Follow Roblox's policies on paid random items (odds shown before purchase; honour
`ArePaidRandomItemsRestricted`), advertising standards and age-based restrictions. Beyond
policy, the studio rule in this skill is stricter: no deceptive interfaces, artificial urgency,
coercive prompts or undisclosed random purchases, for any audience.
