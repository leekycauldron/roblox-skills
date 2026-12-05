# Rendering optimization

Purpose: reduce GPU and render-thread cost without changing how the game looks to the player. Most wins come from fewer draw calls (asset reuse), less overdraw, smaller textures, and scaling cosmetic detail by distance and quality. Never mass-delete effects: the visual identity of the game is a requirement. Scale detail, do not remove it.

Contents
1. Measured vs estimated
2. Reference range
3. Draw calls vs triangles
4. Asset reuse and instancing
5. RenderFidelity and LOD
6. Transparency and overdraw
7. Shadows and lighting
8. Particles, beams, trails
9. Textures, decals, SurfaceAppearance
10. GUI in the world
11. Occlusion culling and streaming
12. Distance-based detail
13. Sources

## 1. What is directly measurable vs estimated

| Quantity | Status | How |
|---|---|---|
| Draw calls and triangles for the current view | Measured | `Stats.SceneDrawcallCount`, `SceneTriangleCount`, `ShadowsDrawcallCount`, `ShadowsTriangleCount`, `UI2D*`, `UI3D*` (client; server value UNVERIFIED, expect 0) |
| Render CPU / GPU time per frame | Measured | `Stats.RenderCPUFrameTime`, `RenderGPUFrameTime`, `FrameTime` (client scripts only) |
| Triangle composition (Shadows, Opaque, Transparent, Terrain, Grass, Particles, Sky, UI) | Measured, view-dependent | `SceneAnalysisService:GetTriangleCompositionAsync()` in Studio play mode (Studio's built-in `rbx-scene-analysis` skill). Live-server use is UNVERIFIED. |
| Per-mesh triangle count | Not readable | No property. Only `AssetService:CreateEditableMeshAsync` then `#EditableMesh:GetFaces()`, which needs "Allow Mesh / Image APIs", asset permission, and fits a client memory budget. Treat as a proxy. |
| Texture resolution | Not readable | No property on Decal/Texture/ImageLabel. `AssetService:CreateEditableImageAsync` then `EditableImage.Size` (same permission and budget limits). Proxy otherwise: file names, import notes. |
| Overdraw | Not readable | No API. Proxy: count and size of transparent parts, particle rate times lifetime times size, full-screen GUIs. Confirm with `RenderGPUFrameTime` before and after. |
| Lighting technology | Not readable | `Lighting.Technology` is deprecated and unreadable even from plugins. Read `Lighting.LightingStyle` and `PrioritizeLightingQuality` instead. |

Details: [Stats](https://create.roblox.com/docs/reference/engine/classes/Stats), [SceneAnalysisService](https://create.roblox.com/docs/reference/engine/classes/SceneAnalysisService), [scene-analysis](https://create.roblox.com/docs/performance-optimization/scene-analysis). PerfKit command `rendering` collects these counters; `instances` counts parts and classes; `profile` captures frame time. Always report the camera position and view used, because counters change with the view.

## 2. Reference range

Roblox's scene-analysis guidance gives roughly 800,000 triangles and 600 draw calls as about where most devices can hold 60 FPS. Present this as context only. [design](https://create.roblox.com/docs/performance-optimization/design) gives a different illustrative example (under 1,000 draw calls and 1,000,000 triangles) to show how to derive a limit for a chosen baseline device. Neither is a pass/fail rule. Derive the real budget from frame time on the baseline device (see mobile-optimization.md).

## 3. Draw calls vs triangles

| Symptom | Likely cause | Check | Fix direction |
|---|---|---|---|
| High `SceneDrawcallCount`, modest triangles | Many unique meshes/materials/textures | MicroProfiler `Prepare`, `Perform/Scene/queryFrustumOrdered` | Reuse assets, merge variants |
| High `SceneTriangleCount`, modest draw calls | Dense meshes, high-poly terrain props | `GetTriangleCompositionAsync` category sizes | LOD, `RenderFidelity`, lower-poly distant versions |
| High `ShadowsDrawcallCount` | Too many shadow casters | `Shadows*` counters, `Scene/Shadows` tag | Section 7 |
| High GPU time, normal counts | Overdraw or heavy effects | `RenderGPUFrameTime`, red frame bars | Sections 6, 8 |

Measure first. A scene can be bound by draw calls on a low-end CPU or by fill-rate on its GPU; the fix differs.

## 4. Asset reuse and instancing

Rule from [improve](https://create.roblox.com/docs/performance-optimization/improve): parts with the same `MeshContent` plus an identical `SurfaceAppearance` (or identical `TextureContent`, or identical `Material` when neither exists) batch into one draw call.

- Reuse the same mesh and texture across a set instead of near-duplicate uploads.
- Share one `SurfaceAppearance` configuration; do not tweak maps per instance.
- Use `Color` for variation (it does not break batching in the research file's rule set; confirm with `SceneDrawcallCount`).
- Measure: `SceneDrawcallCount` before/after in the same view. Risk: forced uniformity can flatten variety; keep variety through color and placement.

## 5. RenderFidelity and LOD

`MeshPart.RenderFidelity`: Automatic 0, Precise 1, Performance 2. Automatic selects detail by distance (under 250 studs highest, 250-500 medium, 500+ lowest). `Model.LevelOfDetail` (ModelLevelOfDetail: Automatic, StreamingMesh, Disabled, SLIM) is edit-time only (`PluginOrOpenCloud` capability). SLIM needs StreamingEnabled, a saved place and Team Create ([streaming](https://create.roblox.com/docs/workspace/streaming/slim)).

| Action | Measure | Risk |
|---|---|---|
| Set `Performance` on small or distant props | `SceneTriangleCount` in a far-view camera | Visible simplification up close |
| Leave hero assets on Automatic or Precise | none | Higher triangles for focal objects |
| Provide lower-poly mesh swaps by distance (script) | triangles and frame time at distance | Pop-in at swap point; hide with distance and fade |

Collision fidelity is separate: `CollisionFidelity` cannot be read or changed by scripts at runtime. Do not tie it to visual LOD.

## 6. Transparency and overdraw

Transparent surfaces render in a separate pass (`Scene/Id_Transparent`) and stack per pixel. Large overlapping transparent parts, glass, fog cards and full-screen GUI layers are the usual cost on mobile GPUs.

| Action | Measure | Risk |
|---|---|---|
| Replace many stacked transparent parts with one | `RenderGPUFrameTime`, `GetTriangleCompositionAsync` Transparent bucket | Look of layered glass changes |
| Use `Transparency = 1` parts only when needed (they are still instances); prefer `CanQuery`/`CanTouch` flags for hitboxes | `InstanceCount`, physics tags | None for visuals |
| Cut size, not count, of effect cards | GPU time on baseline phone | Effect looks smaller |

## 7. Shadows and lighting

- `BasePart.CastShadow = false` on small, low-impact parts (trim, tiny props, parts under other shadows). The docs say it is "not designed for performance enhancement" but it can help in complex scenes. Measure `ShadowsDrawcallCount` and `ShadowsTriangleCount`. Risk: missing contact shadows; keep shadows on large and hero objects.
- Light `Shadows` property on PointLight, SpotLight, SurfaceLight: enable only for lights that matter visually. Many shadowed lights multiply shadow work (`Perform/Scene/computeLightingPerform/ShadowMapSystem`). Risk: flat-looking lighting.
- `Lighting.GlobalShadows` is readable and writable by scripts. Shadows already do not run below quality level 4.
- Lighting mode: use `Lighting.LightingStyle` and `PrioritizeLightingQuality`. Do not try to read `Lighting.Technology`. Changing lighting style is a look change: ask the developer first.
- Measure with `rendering` and the `Perform/Scene/computeLightingPerform` tag in MicroProfiler.

## 8. Particles, beams, trails

- Per-emitter knobs readable and writable by script: `ParticleEmitter.Rate`, `Lifetime`, `Enabled`.
- Particle cost is mostly overdraw (size times count times lifetime). Reducing `Rate` or `Lifetime` by quality or distance keeps the effect and cuts pixels. MicroProfiler tag `Perform/Scene/UpdateView/updateParticles`; Stats triangle composition has a Particles bucket.
- Scale, do not delete. Use `quality_manager.luau` with the emitters tagged cosmetic; it applies scaling with hysteresis so effects do not flicker.
- Disable emitters (`Enabled = false`) only when far from the camera or off-screen, and re-enable on approach.
- Measure: `RenderGPUFrameTime` and Particles triangle bucket in a heavy-effect scene. Risk: thinner effects; keep hit-feedback and gameplay-critical effects at full rate.
- Beams and trails: fewer segments and shorter lifetime at distance; same measure.

## 9. Textures, decals, SurfaceAppearance

From [improve](https://create.roblox.com/docs/performance-optimization/improve): textures are usually at most 512x512; minor images under 256x256; a 1024x1024 texture uses 4x the memory of 512x512. `EditableImage` is capped at 1024x1024.

| Action | Measure | Risk |
|---|---|---|
| Downsize textures on small or distant objects | `Stats:GetMemoryUsageMbForTag(Enum.DeveloperMemoryTag.GraphicsTexture)`; Developer Console Memory | Blur up close |
| Drop unused SurfaceAppearance maps (normal, metalness, roughness) where not visible | same tags; look comparison | Material feel changes |
| Stacked decals/textures on one surface | `Scene/Id_Decals` time | Merge into one texture |

Script note: in game scripts read `ColorMapContent` etc.; the non-Content variants are PluginSecurity. The skill cannot read resolution without EditableImage; report texture size as unmeasured unless the developer supplies it.

## 10. GUI in the world

SurfaceGui, BillboardGui and ViewportFrame each add UI draw work counted in `Stats.UI3D*`. Highlight cost is not quantified in the research file (UNVERIFIED); measure it with the counters below. Rules:
- Limit simultaneous BillboardGuis (nameplates, health bars); enable only within a distance (use `MaxDistance`) and for the nearest N. Risk: fewer visible labels.
- ViewportFrame renders a second scene: avoid many live ones; cache a still image where possible.
- Highlight: cap simultaneous highlights; use sparingly on crowds.
- Measure `UI3DDrawcallCount`, `UI3DTriangleCount`, and the `Perform/fillGuiVertices` tag. PerfKit `ui` covers GUI counts.

## 11. Occlusion culling and streaming

Occlusion culling is automatic and has no API: the engine skips objects outside the frustum and occluded parts, meshes and terrain ([improve](https://create.roblox.com/docs/performance-optimization/improve), [announcement](https://devforum.roblox.com/t/occlusion-culling-now-live-in-roblox-client/3300953)). Help it with solid, large occluders (walls, terrain) and interior layouts. Do not build scripts that fake culling.

Streaming is a render-distance and memory tool because unloaded content is not drawn. It carries gameplay risk; see streaming-strategy.md and never enable it without the compatibility audit and developer approval.

## 12. Distance-based detail

Pattern: a per-frame or staggered check, via `update_scheduler.luau`, moves cosmetic objects between detail levels by camera distance (emitter rate, light shadows, mesh swaps, animation rate). Use thresholds with hysteresis so objects do not flip at the boundary. Camera distance only: do not alter gameplay colliders. Measure frame time at near, mid and far camera positions with the same scene.

## 13. Sources

- https://create.roblox.com/docs/performance-optimization/improve
- https://create.roblox.com/docs/performance-optimization/design
- https://create.roblox.com/docs/performance-optimization/scene-analysis
- https://create.roblox.com/docs/performance-optimization/microprofiler/tag-table
- https://create.roblox.com/docs/reference/engine/classes/Stats
- https://create.roblox.com/docs/reference/engine/classes/SceneAnalysisService
- https://create.roblox.com/docs/reference/engine/classes/MeshPart
- https://create.roblox.com/docs/reference/engine/classes/Lighting
- https://create.roblox.com/docs/reference/engine/classes/SurfaceAppearance
- https://create.roblox.com/docs/reference/engine/classes/EditableMesh
- https://create.roblox.com/docs/reference/engine/classes/EditableImage
- https://create.roblox.com/docs/workspace/streaming/slim
- https://devforum.roblox.com/t/occlusion-culling-now-live-in-roblox-client/3300953
- Research file: research_roblox.md (verified 2026-11-30)
