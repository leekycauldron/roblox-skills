# Sources

Load this when you need to check where a claim in the reference library came from, cite a source in a
report, or re-verify a fact that may have changed. Grep it for a topic rather than reading it whole.

Research date: 2026-11-30. URLs are the ones the research for this skill actually reported. Roblox
documentation pages were read from the `Roblox/creator-docs` repository source; the live page for a path
is `https://create.roblox.com/docs/<path>`. Platform rules change: re-check policy pages before shipping.

## Tags used across the library

| Tag | Meaning |
|---|---|
| `[official]` | Stated by Roblox, W3C, Apple or Microsoft documentation, or a Roblox DevForum staff post, as reported by the research |
| `[measured]` | Measured in Roblox Studio while building this skill |
| `[convention]` | Widely seen practice or general design knowledge; no citable source |
| `[unverified]` | Looked for and not confirmed |

## Roblox engine and UI

- https://create.roblox.com/docs/reference/engine/classes/ScreenGui : `ScreenInsets`, `SafeAreaCompatibility`, `ClipToDeviceSafeArea`, `IgnoreGuiInset`.
- https://create.roblox.com/docs/reference/engine/classes/UIStroke : stroke properties.
- https://create.roblox.com/docs/reference/engine/classes/TextLabel : text properties, maximum text size.
- https://create.roblox.com/docs/reference/engine/classes/StudioDeviceSimulatorService : scripted device simulation.
- Docs paths (under create.roblox.com/docs): `ui/list-flex-layouts`, `ui/size-modifiers`, `ui/appearance-modifiers`, `ui/buttons`, `ui/rich-text`, `ui/styling` (index, compatibility, editor, css-comparisons) : layout, modifiers, buttons, style sheets.
- https://create.roblox.com/docs/ui/styling/editor : Style Editor and token sheets.
- https://create.roblox.com/docs/input/mobile : screen orientation, `PreferredInput`, haptics.
- https://create.roblox.com/docs/studio/mcp : built-in Studio MCP server and its tools.
- Docs path `studio/device-simulator` : Device Simulator (beta) capabilities.
- https://devforum.roblox.com/t/studio-beta-new-device-simulator-toolbar-and-network-simulator/4861695 : Device Simulator beta announcement.
- Docs paths `performance-optimization/microprofiler/tag-table`, `performance-optimization/improve` : UI layout and render tags, texture memory, preloading.
- https://devforum.roblox.com/t/studio-beta-for-experience-controls-available-now/2567355 and https://devforum.roblox.com/t/how-tall-is-the-roblox-top-bar/3248916 : top bar height (DevForum only).
- https://devforum.roblox.com/t/introducing-builder-font-deprecating-gotham-and-arial/2868222 : font deprecations.
- https://devforum.roblox.com/t/new-fonts-are-live/821617 : designer comment on Fredoka One.
- Archived `Roblox/Core-Scripts` repository, PlayerScripts ControlScript (TouchJump, DynamicThumbstick, TouchThumbstick) : native touch control sizes and positions. Old source; current engine may differ.

## Roblox design guidance

- https://create.roblox.com/docs/production/game-design/ui-ux-design : hierarchy, colour conventions, states, genre conventions.
- https://create.roblox.com/docs/en-us/production/publishing/adaptive-design : touch control corners, cross-input reachability, TV-safe area.
- Docs path `production/publishing/accessibility` : `ReducedMotionEnabled`, `PreferredTransparency`, `PreferredTextSize`, colour and sound guidance.
- https://devforum.roblox.com/t/creator-spotlight-how-unroot-designs-ui-for-marbles-mermaids-and-more/3077233 : mobile-first, wireframe-first process; points to Interface In Game and Game UI Database.

## Roblox monetization and policy

- https://create.roblox.com/docs/production/monetization : deceptive purchase rules, discounts, timers, wording.
- Docs path `production/monetization/paid-random-items` : odds disclosure rules and options for restricted users.
- Docs path `production/monetization/regional-pricing` : Managed Pricing, runtime price fetching, Dynamic Price Check.
- PolicyService and MarketplaceService class pages under create.roblox.com/docs/reference/engine/classes/ : policy keys, `ProcessReceipt`, prompts, ownership checks.

## Accessibility and touch standards

- https://www.w3.org/WAI/WCAG22/Understanding/ : SC 1.4.1, 1.4.3, 1.4.6, 1.4.11, 2.3.1, 2.3.3, 2.5.5, 2.5.8; relative luminance and contrast ratio.
- https://developer.apple.com/design/human-interface-guidelines/buttons and https://developer.apple.com/design/tips : 44 x 44 pt touch targets.
- https://learn.microsoft.com/en-us/gaming/accessibility/xbox-accessibility-guidelines/101 : text size minimums and block-text rules.
- https://gameaccessibilityguidelines.com/basic/ : basic-tier UI items.

## Agent skill formats

- https://agentskills.io/specification : skill folder layout and frontmatter.
- https://code.claude.com/docs/en/skills : Claude Code skill locations and fields.
- https://learn.chatgpt.com/docs/build-skills (redirect target of https://developers.openai.com/codex/skills) : Codex skill locations and `agents/openai.yaml`.
- https://create.roblox.com/docs/en-us/assistant/skills.md and https://devforum.roblox.com/t/assistant-updates-introducing-creator-authored-skills/4728447 : Roblox Assistant skills.

## Existing open-source work reviewed

| Project | Licence as reported | Note |
|---|---|---|
| https://github.com/TabooHarmony/roblox-brain | MIT | Roblox fact skills; its UI skill was not read |
| https://github.com/hungrykelvin123/dstack (roblox-ui skill) | MIT | Short rules checklist |
| https://github.com/brockmartin/roblox-game-skill | Not verified | Router skill with lazy references |
| https://github.com/sentinelcore/roblox-skills | Not verified | GUI basics |
| https://github.com/Roblox/studio-rust-mcp-server | MIT, archived | Superseded by the built-in MCP server |
| Fusion (dphfox/Fusion), react-lua (jsdotlua/react-lua), Vide (centau/vide), spr (Fraktality/spr), Flipper (Reselim/Flipper), Otter (Roblox/otter) | MIT | UI and animation libraries |
| Roact (Roblox/roact), Rodux (Roblox/rodux) | Apache-2.0 | Roact is archived |
| TopbarPlus (1ForeverHD/TopbarPlus) | Custom credit licence, not MIT | Read before bundling |
| Hoarcekat (Kampfkarren/hoarcekat) | MPL-2.0 | Storybook plugin |
| UI Labs (PepeElToro41/ui-labs) | GPL-3.0 | Storybook plugin; matters if redistributed |
| UILint (https://devforum.roblox.com/t/plugin-uilint-v2-import-figma-ui-into-roblox-studio/4765869) | Closed source | Its check list informed the audit set |
| InvisibleGui (https://devforum.roblox.com/t/invisiblegui-see-why-your-guis-arent-showing/1874554) | Not checked | |
| https://pypi.org/project/godot-mobile-ui-doctor/0.1.11/ | Not checked | Non-Roblox analogue of the check set |

No third-party code or assets are bundled with this skill. Verify a licence from the project's own
LICENSE file before adding any dependency.

## Measured in Studio for this skill

- Play-mode GUI inset `0, 58`; `GuiService.TopbarInset` reported as `164, 0, 1018, 58` on a 1018 x 400 viewport.
- Roblox menu hit area 44 x 44 at screen (16, 12); two adjacent top-bar buttons 36 x 36.
- `AbsolutePosition` origin sits below the inset even with `ScreenInsets = None`; screenshot pixel =
  `AbsolutePosition + inset`.
- Emulated phone viewports are in points (for example iPhone 13 as 844 x 390).
These are one Studio build on one machine; re-measure rather than hardcode.

## Not verified

- Top bar pixel height in official documentation (DevForum only).
- Current PlayerModule touch control sizes (numbers come from an archived repository).
- A Roblox-published minimum touch target size (none found).
- A Roblox-published text expansion allowance for localisation (none found).
- General-availability status of the UI styling system.
- Whether the Gotham and Arial removal completed.
- Material Design's 8 dp spacing figure and exact wording (the 48 dp target came from a search summary).
- A maximum texture size of 1024 x 1024; official ScrollingFrame virtualisation advice.
- Xbox Accessibility Guideline 102 contrast ratios (not read).
- Third-party article claims (https://www.creation.dev/blog/roblox-ui-design-best-practices) were seen
  only as a search summary and are not relied on.
