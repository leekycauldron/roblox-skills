--!nonstrict
-- Rendering audit: counts and ranks the things that usually cost GPU/CPU
-- render time. Read-only.
--
-- Directly available: instance properties, and at runtime on a client the
-- Stats draw-call / triangle counters for the current view.
-- NOT available from scripts: per-mesh triangle counts, texture resolution,
-- overdraw, Lighting.Technology. Those sections are labelled as proxies; use
-- Studio's SceneAnalysisService (see references/rendering-optimization.md) or
-- the MicroProfiler for measured values.

local Lighting = game:GetService("Lighting")
local RunService = game:GetService("RunService")
local Stats = game:GetService("Stats")

local Util = require(script.Parent.Util)

local RenderingAudit = {}

local DEFAULTS = {
	top = 15,
	particleRateHigh = 200, -- particles/second on one emitter
	estLiveParticlesHigh = 5000, -- sum of Rate * max lifetime over enabled emitters
	estLiveParticlesMedium = 2000,
	shadowLightsHigh = 30,
	transparentPartsHigh = 2000,
	preciseMeshesHigh = 500,
	surfaceGuiHigh = 150,
	decalsHigh = 1500,
	highlightsLimit = 31, -- engine renders a limited number of Highlights at once
	viewportFramesHigh = 12,
	drawcallsRef = 600, -- reference range from Roblox's scene-analysis guidance
	trianglesRef = 800000,
}

local LIGHT_CLASSES = { PointLight = true, SpotLight = true, SurfaceLight = true }
local POST_EFFECTS = {
	BloomEffect = true,
	BlurEffect = true,
	ColorCorrectionEffect = true,
	ColorGradingEffect = true,
	DepthOfFieldEffect = true,
	SunRaysEffect = true,
}

local function maxOf(range: NumberRange): number
	return range.Max
end

function RenderingAudit.run(args)
	args = args or {}
	local th = setmetatable(args.thresholds or {}, { __index = DEFAULTS })
	local top = args.top or th.top
	local roots = { workspace }

	local c = {
		baseParts = 0,
		meshParts = 0,
		unions = 0,
		castShadowParts = 0,
		transparentParts = 0, -- 0 < Transparency < 1: blended, never depth-culled
		invisibleParts = 0, -- Transparency == 1
		glassOrForceField = 0,
		neonParts = 0,
		preciseRenderFidelity = 0,
		performanceRenderFidelity = 0,
		automaticRenderFidelity = 0,
		surfaceAppearances = 0,
		decals = 0,
		textures = 0,
		lights = 0,
		shadowLights = 0,
		particleEmitters = 0,
		enabledEmitters = 0,
		beams = 0,
		trails = 0,
		fireSmokeSparkles = 0,
		surfaceGuis = 0,
		billboardGuis = 0,
		alwaysOnTopGuis = 0,
		viewportFrames = 0,
		highlights = 0,
		lodDisabledModels = 0,
		sumEmitterRate = 0,
		estLiveParticles = 0,
	}
	local emitters = {}
	local shadowLightList = {}
	local guiList = {}
	local transparentByContainer = {}

	Util.forEachDescendant(roots, function(inst)
		if Util.isPerfKit(inst) then
			return
		end
		local cn = inst.ClassName
		if inst:IsA("BasePart") then
			c.baseParts += 1
			local t = inst.Transparency
			if t >= 1 then
				c.invisibleParts += 1
			else
				if t > 0 then
					c.transparentParts += 1
					local top1 = inst:FindFirstAncestorWhichIsA("Model") or inst.Parent
					local key = Util.path(top1)
					transparentByContainer[key] = (transparentByContainer[key] or 0) + 1
				end
				if inst.CastShadow then
					c.castShadowParts += 1
				end
			end
			local mat = inst.Material
			if mat == Enum.Material.Glass or mat == Enum.Material.ForceField then
				c.glassOrForceField += 1
			elseif mat == Enum.Material.Neon then
				c.neonParts += 1
			end
			if cn == "MeshPart" then
				c.meshParts += 1
				local rf = Util.safeGet(inst, "RenderFidelity")
				if rf == Enum.RenderFidelity.Precise then
					c.preciseRenderFidelity += 1
				elseif rf == Enum.RenderFidelity.Performance then
					c.performanceRenderFidelity += 1
				else
					c.automaticRenderFidelity += 1
				end
			elseif cn == "UnionOperation" or cn == "PartOperation" or cn == "IntersectOperation" then
				c.unions += 1
				if Util.safeGet(inst, "RenderFidelity") == Enum.RenderFidelity.Precise then
					c.preciseRenderFidelity += 1
				end
			end
		elseif cn == "ParticleEmitter" then
			c.particleEmitters += 1
			if inst.Enabled then
				c.enabledEmitters += 1
				local rate = inst.Rate
				local live = rate * maxOf(inst.Lifetime)
				c.sumEmitterRate += rate
				c.estLiveParticles += live
				table.insert(emitters, { path = Util.path(inst), rate = rate, estLive = Util.round(live, 0) })
			end
		elseif cn == "Beam" then
			c.beams += 1
		elseif cn == "Trail" then
			c.trails += 1
		elseif cn == "Fire" or cn == "Smoke" or cn == "Sparkles" then
			c.fireSmokeSparkles += 1
		elseif LIGHT_CLASSES[cn] then
			c.lights += 1
			if inst.Enabled and inst.Shadows then
				c.shadowLights += 1
				if #shadowLightList < top then
					table.insert(shadowLightList, Util.path(inst))
				end
			end
		elseif cn == "Decal" then
			c.decals += 1
		elseif cn == "Texture" then
			c.textures += 1
		elseif cn == "SurfaceAppearance" then
			c.surfaceAppearances += 1
		elseif cn == "SurfaceGui" or cn == "BillboardGui" then
			if cn == "SurfaceGui" then
				c.surfaceGuis += 1
			else
				c.billboardGuis += 1
			end
			if inst.AlwaysOnTop then
				c.alwaysOnTopGuis += 1
			end
			local n = #inst:GetDescendants()
			table.insert(guiList, { path = Util.path(inst), class = cn, descendants = n })
		elseif cn == "ViewportFrame" then
			c.viewportFrames += 1
		elseif cn == "Highlight" then
			c.highlights += 1
		elseif cn == "Model" then
			if Util.safeGet(inst, "LevelOfDetail") == Enum.ModelLevelOfDetail.Disabled then
				c.lodDisabledModels += 1
			end
		end
	end)

	-- ViewportFrames also live in GUIs.
	local starterGui = Util.service("StarterGui")
	if starterGui then
		for _, inst in starterGui:GetDescendants() do
			if inst.ClassName == "ViewportFrame" then
				c.viewportFrames += 1
			end
		end
	end

	table.sort(emitters, function(a, b)
		return a.estLive > b.estLive
	end)
	for i = #emitters, top + 1, -1 do
		emitters[i] = nil
	end
	table.sort(guiList, function(a, b)
		return a.descendants > b.descendants
	end)
	for i = #guiList, top + 1, -1 do
		guiList[i] = nil
	end

	-- Lighting configuration (config values, each individually guarded).
	local lighting = {}
	local unavailable = {}
	for _, prop in
		{
			"Technology",
			"GlobalShadows",
			"ShadowSoftness",
			"EnvironmentDiffuseScale",
			"EnvironmentSpecularScale",
			"Brightness",
			"LightingStyle",
			"PrioritizeLightingQuality",
			"FogEnd",
		}
	do
		local v, ok = Util.safeGet(Lighting, prop)
		if ok then
			lighting[prop] = if typeof(v) == "EnumItem" then v.Name else v
		else
			table.insert(unavailable, "Lighting." .. prop)
		end
	end
	local post = {}
	for _, inst in Lighting:GetChildren() do
		local cn = inst.ClassName
		if POST_EFFECTS[cn] or cn == "Atmosphere" or cn == "Clouds" or cn == "Sky" then
			local enabled, ok = Util.safeGet(inst, "Enabled")
			table.insert(post, { class = cn, enabled = if ok then enabled else true })
		end
	end
	local cam = workspace.CurrentCamera
	if cam then
		for _, inst in cam:GetChildren() do
			if POST_EFFECTS[inst.ClassName] then
				table.insert(post, { class = inst.ClassName, enabled = inst.Enabled, parent = "Camera" })
			end
		end
	end
	local terrain = workspace:FindFirstChildOfClass("Terrain")
	local decoration = nil
	if terrain then
		local v, ok = Util.safeGet(terrain, "Decoration")
		decoration = if ok then v else nil
	end

	-- Live view counters: only meaningful on a running client.
	local view = nil
	if RunService:IsRunning() and RunService:IsClient() then
		view = { provenance = Util.Provenance.Measured, note = "current camera view only; move the camera and re-run for other views" }
		for _, prop in
			{
				"SceneDrawcallCount",
				"SceneTriangleCount",
				"ShadowsDrawcallCount",
				"ShadowsTriangleCount",
				"UI2DDrawcallCount",
				"UI2DTriangleCount",
				"UI3DDrawcallCount",
				"UI3DTriangleCount",
			}
		do
			local v, ok = Util.safeGet(Stats, prop)
			if ok then
				view[prop] = v
			else
				table.insert(unavailable, "Stats." .. prop)
			end
		end
		local q, okq = pcall(function()
			return UserSettings():GetService("UserGameSettings").SavedQualityLevel.Name
		end)
		view.savedQualityLevel = if okq then q else nil
	end

	local findings = {}
	local function add(id, severity, title, detail, fix, provenance, instances)
		table.insert(findings, {
			id = id,
			severity = severity,
			title = title,
			detail = detail,
			fix = fix,
			provenance = provenance or Util.Provenance.Static,
			instances = instances,
		})
	end

	if c.estLiveParticles >= th.estLiveParticlesMedium then
		add(
			"render.particles.total",
			if c.estLiveParticles >= th.estLiveParticlesHigh then "high" else "medium",
			string.format("~%d particles alive if every enabled emitter is on screen", c.estLiveParticles),
			string.format(
				"%d enabled emitters, combined Rate %d/s. Estimate = Rate x max Lifetime; actual cost depends on what is in view and on the client's quality level (the engine already scales Rate down at low quality).",
				c.enabledEmitters,
				c.sumEmitterRate
			),
			"Scale Rate by distance and quality (QualityManager), shorten Lifetime, and disable emitters outside the play space. Keep gameplay-critical telegraphs intact.",
			Util.Provenance.Estimate
		)
	end
	for _, e in emitters do
		if e.rate >= th.particleRateHigh then
			add(
				"render.particles.emitter",
				"medium",
				string.format("Emitter with Rate %d (%s)", e.rate, e.path),
				string.format("~%d live particles from this one emitter.", e.estLive),
				"Use fewer, larger particles or a flipbook texture; burst with Emit(n) instead of a constant high Rate.",
				Util.Provenance.Config,
				{ e.path }
			)
		end
	end
	if c.shadowLights >= th.shadowLightsHigh then
		add(
			"render.lights.shadows",
			"medium",
			string.format("%d enabled lights cast shadows", c.shadowLights),
			"Each shadow-casting light near the camera renders additional shadow passes.",
			"Turn Shadows off on small, decorative or overlapping lights; keep them on the few lights that define the look.",
			Util.Provenance.Config,
			shadowLightList
		)
	end
	if c.transparentParts >= th.transparentPartsHigh then
		add(
			"render.transparency",
			"medium",
			string.format("%d partially transparent parts", c.transparentParts),
			"Blended geometry cannot be depth-culled and layers into overdraw, which is costly on mobile GPUs. Overdraw itself is not measurable from scripts; this is a proxy.",
			"Use opaque materials where the look allows; avoid stacking transparent layers; check Transparency values such as 0.01 left by accident.",
			Util.Provenance.Estimate,
			(function()
				local list = {}
				for _, e in Util.top(transparentByContainer, 8, "path", "count") do
					table.insert(list, string.format("%s (%d)", e.path, e.count))
				end
				return list
			end)()
		)
	end
	if c.preciseRenderFidelity >= th.preciseMeshesHigh then
		add(
			"render.fidelity.precise",
			"medium",
			string.format("%d meshes/unions use RenderFidelity = Precise", c.preciseRenderFidelity),
			"Precise disables distance-based mesh LOD, so far-away meshes render at full detail.",
			"Set RenderFidelity to Automatic (or Performance) except on hero assets that are always seen up close.",
			Util.Provenance.Config
		)
	end
	if c.surfaceGuis + c.billboardGuis >= th.surfaceGuiHigh then
		add(
			"render.worldgui",
			"medium",
			string.format("%d SurfaceGuis and %d BillboardGuis in Workspace", c.surfaceGuis, c.billboardGuis),
			"Each visible world GUI adds draw calls; text-heavy ones are re-rasterized when they change.",
			"Set MaxDistance, disable or unparent GUIs that are far away, and avoid per-frame text updates on them.",
			Util.Provenance.Static
		)
	end
	if c.decals + c.textures >= th.decalsHigh then
		add(
			"render.decals",
			"low",
			string.format("%d Decal/Texture instances", c.decals + c.textures),
			"Decals and textures on parts add draw calls and transparent layers.",
			"Bake repeated surface detail into a MaterialVariant or SurfaceAppearance where practical.",
			Util.Provenance.Static
		)
	end
	if c.highlights > th.highlightsLimit then
		add(
			"render.highlights",
			"medium",
			string.format("%d Highlight instances (the engine displays a limited number at once)", c.highlights),
			"Extra Highlights are not drawn; relying on them for gameplay information is unreliable.",
			"Enable Highlights only for nearby or selected objects.",
			Util.Provenance.Static
		)
	end
	if c.viewportFrames >= th.viewportFramesHigh then
		add(
			"render.viewportframes",
			"medium",
			string.format("%d ViewportFrames", c.viewportFrames),
			"Each visible ViewportFrame renders its own scene; animated ones re-render every frame.",
			"Render static previews once and cache them (or use images); only keep visible frames populated.",
			Util.Provenance.Static
		)
	end
	if view and view.SceneDrawcallCount and view.SceneDrawcallCount > th.drawcallsRef then
		add(
			"render.view.drawcalls",
			"medium",
			string.format("%d scene draw calls in the current view", view.SceneDrawcallCount),
			string.format(
				"Reference range for holding 60 FPS on most devices is around %d draw calls and %d triangles (Roblox scene-analysis guidance); this view has %d triangles.",
				th.drawcallsRef,
				th.trianglesRef,
				view.SceneTriangleCount or 0
			),
			"Reduce unique material/mesh combinations in view, reuse meshes so they instance, and cut shadow casters.",
			Util.Provenance.Measured
		)
	end

	return {
		schema = "perfkit.rendering/1",
		context = Util.contextName(),
		counts = c,
		topEmitters = emitters,
		largestWorldGuis = guiList,
		lighting = lighting,
		postEffects = post,
		terrainDecoration = decoration,
		currentView = view,
		unavailable = unavailable,
		notAvailableFromScripts = {
			"per-mesh triangle counts",
			"texture resolution and memory per texture",
			"overdraw",
			"occlusion results",
		},
		findings = findings,
		provenance = Util.Provenance.Static,
	}
end

return RenderingAudit
