--!nonstrict
-- NPC audit: finds Humanoid-based characters that are not player characters
-- and reports the per-NPC costs that scale with population. Read-only.
-- Pathfinding frequency is not observable from here; see script_audit.py
-- (rule pathfinding-in-loop) and the MicroProfiler for that.

local Players = game:GetService("Players")
local RunService = game:GetService("RunService")

local Util = require(script.Parent.Util)

local NpcAudit = {}

local DEFAULTS = {
	top = 10,
	npcCountMedium = 50,
	npcCountHigh = 150,
	partsPerNpcHigh = 30,
	scriptsPerNpc = 1, -- any script inside each NPC means one loop/VM entry per NPC
}

function NpcAudit.run(args)
	args = args or {}
	local th = setmetatable(args.thresholds or {}, { __index = DEFAULTS })
	local top = args.top or th.top
	local running = RunService:IsRunning()
	local isServer = running and RunService:IsServer()

	local playerChars = {}
	for _, player in Players:GetPlayers() do
		if player.Character then
			playerChars[player.Character] = true
		end
	end

	local roots = { workspace }
	if args.includeStorage ~= false then
		for _, name in { "ReplicatedStorage", "ServerStorage" } do
			local svc = Util.service(name)
			if svc then
				table.insert(roots, svc)
			end
		end
	end

	local npcs = {}
	local totals = {
		inWorkspace = 0,
		templatesInStorage = 0,
		withScripts = 0,
		allStatesEnabled = 0,
		withAnimator = 0,
		playingTracks = 0,
		collidableParts = 0,
		parts = 0,
		clientOwned = 0,
		animationControllers = 0,
		showingNameOrHealth = 0,
	}
	local byName = {}

	Util.forEachDescendant(roots, function(inst)
		if inst.ClassName == "AnimationController" then
			totals.animationControllers += 1
			return
		end
		if inst.ClassName ~= "Humanoid" then
			return
		end
		local model = inst.Parent
		if not model or playerChars[model] or Util.isPerfKit(model) then
			return
		end
		local inWorkspace = model:IsDescendantOf(workspace)
		if inWorkspace then
			totals.inWorkspace += 1
		else
			totals.templatesInStorage += 1
		end
		byName[model.Name] = (byName[model.Name] or 0) + 1

		local parts, collidable, scripts = 0, 0, 0
		for _, d in model:GetDescendants() do
			if d:IsA("BasePart") then
				parts += 1
				if d.CanCollide then
					collidable += 1
				end
			elseif d:IsA("BaseScript") then
				scripts += 1
			end
		end
		local enabledStates, stateCount = 0, 0
		for _, state in Enum.HumanoidStateType:GetEnumItems() do
			if state ~= Enum.HumanoidStateType.None then
				local ok, enabled = pcall(function()
					return inst:GetStateEnabled(state)
				end)
				if ok then
					stateCount += 1
					if enabled then
						enabledStates += 1
					end
				end
			end
		end
		local animator = inst:FindFirstChildOfClass("Animator")
		local tracks = 0
		if animator and running then
			local ok, list = pcall(function()
				return animator:GetPlayingAnimationTracks()
			end)
			tracks = if ok then #list else 0
		end
		local clientOwned = false
		if isServer and inWorkspace then
			local root = model.PrimaryPart or model:FindFirstChild("HumanoidRootPart")
			if root and root:IsA("BasePart") and not root.Anchored then
				local ok, owner = pcall(function()
					return root:GetNetworkOwner()
				end)
				clientOwned = ok and owner ~= nil
			end
		end

		if inWorkspace then
			totals.parts += parts
			totals.collidableParts += collidable
			totals.playingTracks += tracks
			if scripts >= th.scriptsPerNpc then
				totals.withScripts += 1
			end
			if stateCount > 0 and enabledStates == stateCount then
				totals.allStatesEnabled += 1
			end
			if animator then
				totals.withAnimator += 1
			end
			if clientOwned then
				totals.clientOwned += 1
			end
			if inst.DisplayDistanceType ~= Enum.HumanoidDisplayDistanceType.None then
				totals.showingNameOrHealth += 1
			end
		end
		if #npcs < 400 then
			table.insert(npcs, {
				path = Util.path(model),
				inWorkspace = inWorkspace,
				parts = parts,
				collidableParts = collidable,
				scripts = scripts,
				enabledStates = enabledStates,
				playingTracks = tracks,
				clientOwned = clientOwned,
			})
		end
	end)

	table.sort(npcs, function(a, b)
		return a.parts > b.parts
	end)
	local heaviest = {}
	for i = 1, math.min(top, #npcs) do
		heaviest[i] = npcs[i]
	end

	local n = totals.inWorkspace
	local findings = {}
	local function add(id, severity, title, detail, fix, provenance)
		table.insert(findings, {
			id = id,
			severity = severity,
			title = title,
			detail = detail,
			fix = fix,
			provenance = provenance or Util.Provenance.Static,
		})
	end

	if n >= th.npcCountMedium then
		add(
			"npc.population",
			if n >= th.npcCountHigh then "high" else "medium",
			string.format("%d Humanoid NPCs in Workspace", n),
			string.format(
				"%d parts total (%d collidable), %d playing animation tracks. Every Humanoid runs a state machine, ground detection and replication each step.",
				totals.parts,
				totals.collidableParts,
				totals.playingTracks
			),
			"Measure at the target population with the npc stress stage before deciding. Options in rough order of effort: disable unused Humanoid states, remove per-NPC scripts, stagger AI updates, cull animation/AI by distance, and for large crowds replace Humanoids with anchored rigs driven by an AnimationController or client-side cosmetic copies.",
			Util.Provenance.Static
		)
	end
	if n >= 10 and totals.withScripts / n > 0.5 then
		add(
			"npc.per_npc_scripts",
			"medium",
			string.format("%d of %d NPCs contain their own scripts", totals.withScripts, n),
			"One script per NPC usually means one loop and one set of connections per NPC, which scales linearly and cannot be budgeted or staggered centrally.",
			"Drive all NPCs from a single controller that iterates a list and spreads work across frames (assets/runtime/update_scheduler.luau).",
			Util.Provenance.Static
		)
	end
	if n >= 10 and totals.allStatesEnabled / n > 0.5 then
		add(
			"npc.humanoid_states",
			"low",
			string.format("%d of %d NPCs have every HumanoidStateType enabled", totals.allStatesEnabled, n),
			"States such as Climbing, Swimming, Seated or FallingDown are evaluated even if the NPC can never enter them.",
			"Humanoid:SetStateEnabled(state, false) for states the NPC design does not use. Verify movement afterwards: disabling Climbing/Jumping changes behaviour on stairs and ledges.",
			Util.Provenance.Config
		)
	end
	if n > 0 and totals.parts / n >= th.partsPerNpcHigh then
		add(
			"npc.part_count",
			"medium",
			string.format("NPCs average %.0f parts each", totals.parts / n),
			"Accessory and costume parts multiply by population for physics, replication and rendering.",
			"Merge accessories into the body mesh for crowd NPCs and make non-essential parts CanCollide/CanTouch/CanQuery false.",
			Util.Provenance.Static
		)
	end
	if isServer and totals.clientOwned > 0 then
		add(
			"npc.network_owner",
			"medium",
			string.format("%d NPCs are currently simulated by a client", totals.clientOwned),
			"Automatic network ownership hands nearby NPCs to players, which moves physics cost to that client and lets an exploiter control the NPC.",
			"For NPCs whose position matters to gameplay, call SetNetworkOwner(nil) on spawn. This is a security and gameplay decision: do not change it automatically.",
			Util.Provenance.Measured
		)
	end

	return {
		schema = "perfkit.npc/1",
		context = Util.contextName(),
		totals = totals,
		byName = Util.top(byName, 15),
		heaviest = heaviest,
		unavailable = if isServer then {} else { "network ownership (server runtime only)", "playing animation tracks (runtime only)" },
		findings = findings,
		provenance = Util.Provenance.Static,
	}
end

return NpcAudit
