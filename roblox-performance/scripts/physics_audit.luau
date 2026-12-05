--!nonstrict
-- Physics audit. Read-only: it never changes anchoring, collision or network
-- ownership. Ownership is only readable on the server at runtime.

local PhysicsService = game:GetService("PhysicsService")
local RunService = game:GetService("RunService")
local Stats = game:GetService("Stats")

local Util = require(script.Parent.Util)

local PhysicsAudit = {}

local DEFAULTS = {
	top = 15,
	unanchoredHigh = 2000,
	unanchoredMedium = 500,
	assemblyPartsHigh = 150, -- parts welded into one unanchored assembly
	preciseCollisionHigh = 200,
	touchOnlyHigh = 3000, -- CanTouch parts that do not collide
	constraintsHigh = 1500,
	movingHigh = 400, -- measured moving primitives
	contactsHigh = 4000,
}

function PhysicsAudit.run(args)
	args = args or {}
	local th = setmetatable(args.thresholds or {}, { __index = DEFAULTS })
	local top = args.top or th.top
	local running = RunService:IsRunning()
	local isServer = running and RunService:IsServer()

	local c = {
		baseParts = 0,
		anchored = 0,
		unanchored = 0,
		canCollide = 0,
		nonCollidingButTouchable = 0, -- CanCollide false, CanTouch true: still tracked for Touched
		nonCollidingButQueryable = 0,
		massless = 0,
		preciseCollisionFidelity = 0,
		hullOrBoxFidelity = 0,
		collisionFidelityUnreadable = 0,
		constraints = 0,
		welds = 0,
		ragdollJoints = 0, -- BallSocketConstraints under Humanoid models
		bodyMovers = 0, -- deprecated BodyVelocity etc.
	}
	local constraintClasses = {}
	local unanchoredByContainer = {}
	local assemblies = {} -- root -> part count (runtime only)
	local preciseList = {}

	Util.forEachDescendant({ workspace }, function(inst)
		if Util.isPerfKit(inst) then
			return
		end
		if inst:IsA("BasePart") then
			c.baseParts += 1
			if inst.Anchored then
				c.anchored += 1
			else
				c.unanchored += 1
				local container = inst:FindFirstAncestorWhichIsA("Model") or inst.Parent
				local key = Util.path(container)
				unanchoredByContainer[key] = (unanchoredByContainer[key] or 0) + 1
				if running then
					local root = inst.AssemblyRootPart
					if root then
						assemblies[root] = (assemblies[root] or 0) + 1
					end
				end
				if inst.Massless then
					c.massless += 1
				end
			end
			if inst.CanCollide then
				c.canCollide += 1
			else
				if inst.CanTouch then
					c.nonCollidingButTouchable += 1
				end
				if inst.CanQuery then
					c.nonCollidingButQueryable += 1
				end
			end
			local cn = inst.ClassName
			if cn == "MeshPart" or cn == "UnionOperation" or cn == "PartOperation" then
				local cf = Util.safeGet(inst, "CollisionFidelity")
				if cf == nil then
					c.collisionFidelityUnreadable += 1
				elseif cf == Enum.CollisionFidelity.PreciseConvexDecomposition then
					c.preciseCollisionFidelity += 1
					if #preciseList < top and inst.CanCollide then
						table.insert(preciseList, Util.path(inst))
					end
				elseif cf == Enum.CollisionFidelity.Hull or cf == Enum.CollisionFidelity.Box then
					c.hullOrBoxFidelity += 1
				end
			end
		elseif inst:IsA("Constraint") then
			c.constraints += 1
			local cn = inst.ClassName
			constraintClasses[cn] = (constraintClasses[cn] or 0) + 1
			if cn == "BallSocketConstraint" then
				local model = inst:FindFirstAncestorWhichIsA("Model")
				if model and model:FindFirstChildOfClass("Humanoid") then
					c.ragdollJoints += 1
				end
			end
		elseif inst:IsA("JointInstance") or inst:IsA("WeldConstraint") then
			c.welds += 1
		elseif inst:IsA("BodyMover") then
			c.bodyMovers += 1
		end
	end)

	-- Assemblies and their network owners (server, runtime).
	local assemblyList = {}
	local ownership = nil
	if running then
		local owners = { server = 0, players = 0, auto = 0, unreadable = 0 }
		local assemblyCount = 0
		for root, parts in assemblies do
			assemblyCount += 1
			table.insert(assemblyList, { root = Util.path(root), parts = parts })
			if isServer then
				local ok, owner = pcall(function()
					return root:GetNetworkOwner()
				end)
				if not ok then
					owners.unreadable += 1
				elseif owner then
					owners.players += 1
				else
					owners.server += 1
				end
				local okAuto, auto = pcall(function()
					return root:GetNetworkOwnershipAuto()
				end)
				if okAuto and auto then
					owners.auto += 1
				end
			end
		end
		table.sort(assemblyList, function(a, b)
			return a.parts > b.parts
		end)
		for i = #assemblyList, top + 1, -1 do
			assemblyList[i] = nil
		end
		if isServer then
			owners.assemblies = assemblyCount
			owners.note = "auto = ownership assigned automatically by distance; players = currently simulated by a client"
			ownership = owners
		end
	end

	local measured = nil
	if running then
		measured = { provenance = Util.Provenance.Measured }
		for _, prop in { "PrimitivesCount", "MovingPrimitivesCount", "ContactsCount" } do
			local v, ok = Util.safeGet(Stats, prop)
			measured[prop] = if ok then v else nil
		end
		local step, okStep = Util.safeGet(Stats, "PhysicsStepTime")
		measured.PhysicsStepTimeMs = if okStep then Util.round(step * 1000, 4) else nil
		for _, method in { "GetNumAwakeParts", "GetPhysicsThrottling" } do
			local okM, v = pcall(function()
				return (workspace :: any)[method](workspace)
			end)
			measured[method] = if okM then v else nil
		end
		local okFps, fps = pcall(function()
			return workspace:GetRealPhysicsFPS()
		end)
		measured.RealPhysicsFPS = if okFps then Util.round(fps, 1) else nil
	end

	local groups = {}
	pcall(function()
		for _, g in PhysicsService:GetRegisteredCollisionGroups() do
			table.insert(groups, g.name)
		end
	end)

	local config = { Gravity = workspace.Gravity }
	local unavailable = {}
	for _, prop in { "PhysicsSteppingMethod", "FallenPartsDestroyHeight", "TouchesUseCollisionGroups" } do
		local v, ok = Util.safeGet(workspace, prop)
		if ok then
			config[prop] = if typeof(v) == "EnumItem" then v.Name else v
		else
			table.insert(unavailable, "Workspace." .. prop)
		end
	end
	if not isServer then
		table.insert(unavailable, "network ownership (server runtime only)")
	end
	if not running then
		table.insert(unavailable, "assemblies and measured physics counters (runtime only)")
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

	if c.unanchored >= th.unanchoredMedium then
		local list = {}
		for _, e in Util.top(unanchoredByContainer, 8, "path", "count") do
			table.insert(list, string.format("%s (%d)", e.path, e.count))
		end
		add(
			"physics.unanchored",
			if c.unanchored >= th.unanchoredHigh then "high" else "medium",
			string.format("%d unanchored parts in Workspace", c.unanchored),
			"Unanchored parts are simulated and replicated whenever they are awake. Sleeping parts are cheap; the measured MovingPrimitivesCount shows how many are actually active.",
			"Anchor decorative geometry. Check whether these parts are meant to move before changing them: anchoring gameplay objects changes behaviour.",
			Util.Provenance.Static,
			list
		)
	end
	for _, a in assemblyList do
		if a.parts >= th.assemblyPartsHigh then
			add(
				"physics.assembly",
				"medium",
				string.format("Unanchored assembly of %d parts (%s)", a.parts, a.root),
				"Large moving assemblies are expensive to simulate and to replicate when they move.",
				"Merge or simplify collision on the assembly, set CanCollide/CanTouch/CanQuery false on interior parts, or anchor it and move it by CFrame if physics is not needed.",
				Util.Provenance.Measured,
				{ a.root }
			)
		end
	end
	if c.preciseCollisionFidelity >= th.preciseCollisionHigh then
		add(
			"physics.collisionfidelity",
			"medium",
			string.format("%d meshes/unions use PreciseConvexDecomposition collision", c.preciseCollisionFidelity),
			"Precise decomposition creates many convex pieces per mesh, raising contact and query cost and memory.",
			"Use Box or Hull for props and anything players do not walk on; keep Precise for floors/ramps where shape matters.",
			Util.Provenance.Config,
			preciseList
		)
	end
	if c.nonCollidingButTouchable >= th.touchOnlyHigh then
		add(
			"physics.cantouch",
			"low",
			string.format("%d non-colliding parts still have CanTouch enabled", c.nonCollidingButTouchable),
			"They are still considered for Touched events. This matters mainly when many of them move or overlap moving parts.",
			"Set CanTouch (and CanQuery, if nothing raycasts against them) false on purely decorative non-colliding parts.",
			Util.Provenance.Config
		)
	end
	if c.constraints >= th.constraintsHigh then
		add(
			"physics.constraints",
			"medium",
			string.format("%d constraints", c.constraints),
			"Constraint solving cost scales with active constraints on awake assemblies.",
			"Replace rigid constraint chains with welds, and disable constraints on objects that are far away or idle.",
			Util.Provenance.Static
		)
	end
	if c.bodyMovers > 0 then
		add(
			"physics.bodymovers",
			"low",
			string.format("%d deprecated BodyMover instances", c.bodyMovers),
			"BodyVelocity/BodyGyro/etc. are deprecated in favour of mover constraints.",
			"Migrate when touching that code; not a performance priority by itself.",
			Util.Provenance.Static
		)
	end
	if measured and measured.MovingPrimitivesCount and measured.MovingPrimitivesCount >= th.movingHigh then
		add(
			"physics.moving",
			"high",
			string.format("%d primitives are actively moving", measured.MovingPrimitivesCount),
			string.format("Contacts: %s. Physics step: %s ms.", tostring(measured.ContactsCount), tostring(measured.PhysicsStepTimeMs)),
			"Find what keeps them awake (debris, ragdolls, projectiles). Limit lifetimes, pool, and move cosmetic debris to clients.",
			Util.Provenance.Measured
		)
	end
	if measured and measured.ContactsCount and measured.ContactsCount >= th.contactsHigh then
		add(
			"physics.contacts",
			"medium",
			string.format("%d active contacts", measured.ContactsCount),
			"Contact count tracks how many touching part pairs the solver handles each step.",
			"Use collision groups so things that never need to collide do not generate contacts.",
			Util.Provenance.Measured
		)
	end

	return {
		schema = "perfkit.physics/1",
		context = Util.contextName(),
		counts = c,
		constraintClasses = Util.top(constraintClasses, 12),
		unanchoredByContainer = Util.top(unanchoredByContainer, top, "path", "count"),
		largestAssemblies = assemblyList,
		networkOwnership = ownership,
		measured = measured,
		collisionGroups = groups,
		config = config,
		unavailable = unavailable,
		findings = findings,
		provenance = Util.Provenance.Static,
	}
end

return PhysicsAudit
