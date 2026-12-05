# Tests

Three layers. The Luau audits depend on Roblox's layout engine, so they are tested inside Studio; the Python tools and repository consistency are tested with `unittest`.

## 1. Python (no Studio)

```bash
python -m unittest discover -s tests -v      # Pillow enables the screenshot tests
```

Covers WCAG contrast maths, the design-system schema and presets (including their declared contrast pairs and that the generated Luau themes are current), bundle construction and the 200,000-character ModuleScript limit, that every rule id in the code is documented in `references/audit-rules.md`, the static scanner against `fixtures/src/bad` and `fixtures/src/healthy`, report scoring (unassessed categories are excluded, categories are not scored when their audits did not run, the redesign outscores the flawed HUD), screenshot annotation scaling, measured contrast, before/after diffing, the SKILL.md frontmatter.

## 2. Fixture audits (Studio)

`fixtures/fixtures.luau` builds one ScreenGui per case: 24 with a planted defect (each lists the rule that must fire and where), plus `intentional_overlap` (must NOT report an error), `healthy_hud` and `healthy_modal` (must produce no errors or warnings).

Edit mode (bridge running, a Studio you own, toolkit loaded as in `references/tooling.md`):

```lua
local T = loadstring(game:GetService("HttpService"):GetAsync("http://127.0.0.1:8765/file/tests/studio/fixture_tests.luau", true))()
return T.runEdit()          -- simulated iPhone 13; saves .nrui-out/test_fixtures_edit.json; cleans up after itself
```

Play mode (runtime sampling and Roblox's real touch controls):

```lua
return T.preparePlay()      -- Edit: builds fixtures, installs the toolkit + test as ModuleScripts
-- start Play, then in the Client datamodel:
return require(game.ReplicatedStorage._NRUI_ClientTest)
-- stop Play, then in Edit:
return T.cleanup()
```

## 3. Components (Studio)

```lua
-- load the full bundle (no ?only=audits), then:
local G = loadstring(game:GetService("HttpService"):GetAsync("http://127.0.0.1:8765/file/tests/studio/component_gallery.luau", true))()
return G.smoke("simulator")                              -- construct, exercise and destroy all 25 components
return G.build(game.StarterGui, "simulator", "controls") -- pages: controls | hud | cards | grid; then screenshot + run_audit
```

`studio/install_components.luau` installs `components/` and `examples/` as ordinary ModuleScripts plus a demo LocalScript, to check the vendored (non-bundle) path at runtime.

Historical capture checks are skipped when their local JSON inputs are absent. The fixture and component runners above can be used in a fresh scratch place.
