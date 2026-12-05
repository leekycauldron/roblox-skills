# Joins and spawning

Load when: building any new game (foundation task), placing spawns, moving characters on spawn / respawn, or when
players report "the avatar takes forever to load", "I'm under the map at the start", "it never loads".

## The symptom and why Studio never shows it

Character loading in a local Studio playtest can be much faster than on a live server. While
there is no character on streamed ground, the client shows the camera's starting spot, which is usually under or
inside the map. Three causes, all seen live:

1. **The avatar fetch hangs** [observed in live play]. Roblox's own first character load waits on
   the avatar; on a fresh server (right after a publish) it can stall while the player waits. Calling
   `LoadCharacter` again restarts the stuck fetch, so a naive "retry every N s" makes it worse.
2. **Teleported onto ground the client doesn't have** [observed in live play]. With StreamingEnabled (on by default) the client only has the area around where the character
   appeared (`StreamingMinRadius`, 64 studs). A server `PivotTo` to a pad, plot or lobby further away drops the
   body, which the client simulates, through floor it hasn't received: it falls under the map, often in a
   fall / respawn / teleport loop.
3. **Nothing covers the wait.** With an empty ReplicatedFirst the player sees Roblox's loading screen, then the
   raw camera spot until everything arrives.

## The fix (drop-in, `modules/join/`)

| File | Goes to | Does |
|---|---|---|
| `JoinGuard.luau` | ServerScriptService (e.g. `Core/JoinGuard`), `JoinGuard.start()` in the server entry point | Watchdog per player: no character `FIRST_BODY_SECONDS` (8) after joining -> ONE plain-avatar load (`LoadCharacterWithHumanoidDescription`, nothing to fetch, ordinary colours: a blank description is all black), then the player's own look via `GetHumanoidDescriptionFromUserId` + `ApplyDescription`. One load at a time. Dead and not respawned after `RespawnTime + 5` -> one `LoadCharacter`. Logs every slow join (`[JoinGuard]` warnings: the only record of a live failure). |
| `JoinGuard.teleport(player, character, cf)` | every spawn-time / respawn-time move | Anchors the root, moves it, waits for `Player:RequestStreamAroundAsync`, releases it (always within `STREAM_TIMEOUT + 1` s). |
| `JoinCover.client.luau` | ReplicatedFirst (Rojo: map `ReplicatedFirst` in the project file) | Covers the screen from the first frame (`RemoveDefaultLoadingScreen`) until the character stands on streamed ground; always lifts after 45 s. Set its colours / font to the game's theme (it runs before ReplicatedStorage exists). |

Games that load characters themselves (`CharacterAutoLoads = false`, e.g. after a menu) pass
`JoinGuard.start({ shouldHaveBody = function(player) return <in the world> end })`.

## Rules

- Prefer a SpawnLocation where players should actually start over moving them on spawn; when a move is needed
  (per-player plots / pads), always `JoinGuard.teleport`, never a bare `PivotTo`.
- Don't fight the engine's first load: no loops that call `LoadCharacter` every few seconds.
- Keep `StreamingEnabled` on; spawn areas must not depend on content outside the min radius to stand on.

## How to check

- Studio can't reproduce the slow fetch. Check the code path instead: every `PivotTo` / `CFrame =` on a character
  in server code goes through `JoinGuard.teleport`; ReplicatedFirst has `JoinCover`; the entry point calls
  `JoinGuard.start()`.
- Play mode: the cover appears and lifts on a character standing on the ground; on a teleported spawn the root is
  anchored for a moment and then released (`HumanoidRootPart.Anchored` false afterwards).
- Live: read `[JoinGuard]` lines in the server log (Developer Console -> Server) after joins.
