--!nonstrict
-- Instance census: how many instances exist, where they live, and how much
-- asset reuse there is. Read-only. Works in Edit mode and at runtime.

local Util = require(script.Parent.Util)

local InstanceAudit = {}

local DEFAULTS = {
	totalHigh = 100000, -- instances across authored services
	totalMedium = 50000,
	containerLarge = 5000, -- descendants under one model/folder
	top = 15,
}

function InstanceAudit.run(args)
	args = args or {}
	local th = setmetatable(args.thresholds or {}, { __index = DEFAULTS })
	local top = args.top or th.top

	local perService = {}
	local classCounts = {}
	local meshIds, textureIds = {}, {}
	local scripts = { Script = 0, LocalScript = 0, ModuleScript = 0 }
	local total = 0

	for _, root in Util.defaultRoots() do
		local count = Util.forEachDescendant({ root }, function(inst)
			if Util.isPerfKit(inst) then
				return
			end
			local cn = inst.ClassName
			classCounts[cn] = (classCounts[cn] or 0) + 1
			if cn == "MeshPart" then
				local id = inst.MeshId
				if id ~= "" then
					meshIds[id] = (meshIds[id] or 0) + 1
				end
				local tex = inst.TextureID
				if tex ~= "" then
					textureIds[tex] = (textureIds[tex] or 0) + 1
				end
			elseif cn == "Decal" or cn == "Texture" then
				local tex = inst.Texture
				if tex ~= "" then
					textureIds[tex] = (textureIds[tex] or 0) + 1
				end
			elseif cn == "SpecialMesh" then
				local id = inst.MeshId
				if id ~= "" then
					meshIds[id] = (meshIds[id] or 0) + 1
				end
			elseif scripts[cn] ~= nil then
				scripts[cn] += 1
			end
		end)
		perService[root.Name] = count
		total += count
	end

	-- Largest containers two levels below the main services.
	local containers = {}
	for _, svcName in { "Workspace", "ReplicatedStorage", "ServerStorage", "StarterGui" } do
		local svc = Util.service(svcName)
		if svc then
			for _, child in svc:GetChildren() do
				if not Util.isPerfKit(child) then
					local n = #child:GetDescendants()
					if n > 0 then
						containers[Util.path(child)] = n
					end
					if n >= th.containerLarge then
						for _, grand in child:GetChildren() do
							local m = #grand:GetDescendants()
							if m > 0 then
								containers[Util.path(grand)] = m
							end
						end
					end
				end
			end
			task.wait()
		end
	end

	local uniqueMeshes, meshUses = 0, 0
	for _, n in meshIds do
		uniqueMeshes += 1
		meshUses += n
	end
	local uniqueTextures = 0
	for _ in textureIds do
		uniqueTextures += 1
	end

	local findings = {}
	if total >= th.totalMedium then
		table.insert(findings, {
			id = "instances.total",
			severity = if total >= th.totalHigh then "high" else "medium",
			title = string.format("%d instances across authored services", total),
			detail = "Instance count drives join time, replication and memory. The effect on a given device is an estimate until measured.",
			provenance = Util.Provenance.Static,
			fix = "Find the largest containers below; consider instance streaming, merging static geometry, and removing unused assets.",
		})
	end
	for path, n in containers do
		if n >= th.containerLarge * 4 then
			table.insert(findings, {
				id = "instances.container",
				severity = "medium",
				title = string.format("%s holds %d descendants", path, n),
				detail = "Very large single hierarchies replicate and stream as a unit when atomic or persistent, and slow down GetDescendants-style scans.",
				provenance = Util.Provenance.Static,
				instances = { path },
				fix = "Split into spatial chunks so streaming and searches can work on parts of it.",
			})
		end
	end

	return {
		schema = "perfkit.instances/1",
		context = Util.contextName(),
		total = total,
		perService = perService,
		topClasses = Util.top(classCounts, 25),
		largestContainers = Util.top(containers, top, "path", "descendants"),
		scripts = scripts,
		assets = {
			uniqueMeshIds = uniqueMeshes,
			meshUses = meshUses,
			meshReuseRatio = if uniqueMeshes > 0 then Util.round(meshUses / uniqueMeshes, 2) else 0,
			mostUsedMeshes = Util.top(meshIds, 10, "meshId", "uses"),
			uniqueTextureIds = uniqueTextures,
			note = "Asset ids only: mesh triangle counts and texture resolutions are not readable from scripts.",
		},
		findings = findings,
		provenance = Util.Provenance.Static,
	}
end

return InstanceAudit
