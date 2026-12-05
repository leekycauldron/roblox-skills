# Examples

| File | What it is |
|---|---|
| `flawed_simulator_hud.luau` | a "before": grey dashboard panels, tiny low-contrast text, buttons on the thumbstick and jump button, a quest window over the play area. Raw instances, hard-coded values. |
| `simulator_hud.luau` | the redesign: simulator theme, currencies top-left, one big action bottom-centre, menu rail top-right, contextual quest tracker, toasts. |
| `competitive_hud.luau` | shooter/battlegrounds HUD: empty centre, vitals bottom-centre on touch and bottom-left with a keyboard, abilities around the jump button, top-right feed. |
| `rpg_inventory.luau` | RPG status bars, quest tracker and an inventory panel with tabs and a virtualised grid. |

Each returns `function(parent, N)` where `N` gives access to the components (`N.Button`, `N.Tokens`, …): the bundle's `_G.NRUI` in a Studio preview, or a table of your own `require`s in a game (see `tests/studio/install_components.luau` for a ten-line resolver).

Adapt these generic examples to the project's own design and test them on target devices.
