--!nonstrict
-- Streaming and world-layout audit. Read-only: it never changes
-- StreamingEnabled or any model's streaming mode. Use the result together
-- with script_audit.py --streaming (client code that assumes the whole map
-- exists) before recommending that streaming be turned on.

local Util = require(script.Parent.Util)

local StreamingAudit = {}

local DEFAULTS = {
	top = 12,
	largeModel = 2000, -- descendants in one atomic/persistent unit
	persistentPartsHigh = 5000, -- BaseParts kept loaded for every player
	mapLargeStuds = 2048, -- extent beyond which non-streamed maps get expensive
}

local STREAM_PROPS = {
	"StreamingEnabled",
	"StreamingMinRadius",
	"StreamingTargetRadius",
	"StreamingIntegrityMode",
	"StreamOutBehavior",
	"ModelStreamingBehavior",
	"PredictiveStreamingMode",
}

function StreamingAudit.run(args)
	args = args or {}
	local th = setmetatable(args.thresholds or {}, { __index = DEFAULTS })
	local top = args.top or th.top

	local config, unavailable = {}, {}
	for _, prop in STREAM_PROPS do
		local v, ok = Util.safeGet(workspace, prop)
		if ok then
			config[prop] = if typeof(v) == "EnumItem" then v.Name else v
		else
			table.insert(unavailable, "Workspace." .. prop)
		end
	end

	local modes = { Default = 0, Atomic = 0, Persistent = 0, PersistentPerPlayer = 0, Nonatomic = 0 }
	local persistentParts = 0
	local persistentModels = {}
	local atomicLarge = {}
	local minV, maxV = Vector3.new(math.huge, math.huge, math.huge), Vector3.new(-math.huge, -math.huge, -math.huge)
	local partCount = 0
	local spawns = {}
	local modelsWithoutPrimary = 0
	local models = 0

	Util.forEachDescendant({ workspace }, function(inst)
		if Util.isPerfKit(inst) then
			return
		end
		if inst:IsA("BasePart") then
			if inst.ClassName ~= "Terrain" then
				partCount += 1
				local p = inst.Position
				minV = minV:Min(p)
				maxV = maxV:Max(p)
			end
			if inst.ClassName == "SpawnLocation" then
				table.insert(spawns, { path = Util.path(inst), position = { Util.round(inst.Position.X, 0), Util.round(inst.Position.Y, 0), Util.round(inst.Position.Z, 0) } })
			end
		elseif inst.ClassName == "Model" then
			models += 1
			if not inst.PrimaryPart then
				modelsWithoutPrimary += 1
			end
			local mode, ok = Util.safeGet(inst, "ModelStreamingMode")
			if ok then
				local name = mode.Name
				modes[name] = (modes[name] or 0) + 1
				if name == "Persistent" or name == "PersistentPerPlayer" then
					local parts = 0
					for _, d in inst:GetDescendants() do
						if d:IsA("BasePart") then
							parts += 1
						end
					end
					persistentParts += parts
					table.insert(persistentModels, { path = Util.path(inst), parts = parts, mode = name })
				elseif name == "Atomic" then
					local n = #inst:GetDescendants()
					if n >= th.largeModel then
						table.insert(atomicLarge, { path = Util.path(inst), descendants = n })
					end
				end
			end
		end
	end)

	table.sort(persistentModels, function(a, b)
		return a.parts > b.parts
	end)
	for i = #persistentModels, top + 1, -1 do
		persistentModels[i] = nil
	end

	local extent = nil
	if partCount > 0 then
		local size = maxV - minV
		extent = {
			studsX = Util.round(size.X, 0),
			studsY = Util.round(size.Y, 0),
			studsZ = Util.round(size.Z, 0),
			note = "bounding box of BasePart positions in Workspace (terrain excluded)",
			provenance = Util.Provenance.Static,
		}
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

	local streaming = config.StreamingEnabled
	if streaming == false and extent and math.max(extent.studsX, extent.studsZ) >= th.mapLargeStuds then
		add(
			"streaming.disabled_large_map",
			"medium",
			string.format("Streaming is off and the map spans %d x %d studs with %d parts", extent.studsX, extent.studsZ, partCount),
			"Every client loads and keeps the whole map: longer joins and higher memory, which low-end mobile feels first.",
			"Evaluate instance streaming. Do NOT just switch it on: run script_audit.py --streaming and follow references/streaming-strategy.md to check client code, then test the failure cases listed there.",
			Util.Provenance.Config
		)
	end
	if streaming == true then
		if persistentParts >= th.persistentPartsHigh then
			local list = {}
			for _, m in persistentModels do
				table.insert(list, string.format("%s (%d parts)", m.path, m.parts))
			end
			add(
				"streaming.persistent_budget",
				"high",
				string.format("%d parts are in Persistent models", persistentParts),
				"Persistent models are sent to every client before PersistentLoaded and never stream out, so they defeat streaming for that content.",
				"Keep Persistent for small gameplay-critical objects only; make large scenery Default/Atomic.",
				Util.Provenance.Static,
				list
			)
		end
		for i = 1, math.min(#atomicLarge, 5) do
			local m = atomicLarge[i]
			add(
				"streaming.atomic_large",
				"medium",
				string.format("Atomic model with %d descendants (%s)", m.descendants, m.path),
				"Atomic models stream in and out as one unit, so a large one causes a hitch when it arrives.",
				"Split into smaller atomic units along natural boundaries.",
				Util.Provenance.Static,
				{ m.path }
			)
		end
		if config.StreamingIntegrityMode == "Disabled" or config.StreamingIntegrityMode == "Default" then
			add(
				"streaming.integrity",
				"low",
				"StreamingIntegrityMode does not pause players in unloaded regions",
				"Fast vehicles, flying characters or teleports can outrun streaming and fall through or see missing geometry.",
				"For fast movement or teleports, test with PauseOutsideLoadedArea / MinimumRadiusPause, and call Player:RequestStreamAroundAsync before teleporting.",
				Util.Provenance.Config
			)
		end
	end

	return {
		schema = "perfkit.streaming/1",
		context = Util.contextName(),
		config = config,
		modelStreamingModes = modes,
		models = models,
		modelsWithoutPrimaryPart = modelsWithoutPrimary,
		persistentParts = persistentParts,
		persistentModels = persistentModels,
		largeAtomicModels = atomicLarge,
		mapExtent = extent,
		workspaceParts = partCount,
		spawnLocations = spawns,
		unavailable = unavailable,
		findings = findings,
		provenance = Util.Provenance.Static,
	}
end

return StreamingAudit
