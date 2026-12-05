--!nonstrict
-- Synthetic stress stages with profiling around each one.
--
--   StressTest.run({ stages = {
--       { type = "idle", seconds = 10 },
--       { type = "npc", count = 100, behaviour = "wander", seconds = 20 },
--       { type = "projectiles", perSecond = 120, lifetime = 2, seconds = 15 },
--       { type = "custom", module = "ServerScriptService.Combat", fn = "debugCastAll", perSecond = 4 },
--   } })
--
-- Synthetic entities are NOT real players: they do not reproduce client
-- input, per-player replication, character appearance loading or device
-- limits. Results are labelled synthetic; confirm with real clients.
--
-- Everything spawned lives under Workspace.__PerfKitStress and is destroyed
-- when the stage ends (also on error). Refuses to run outside Studio unless
-- the kit folder has AllowLive = true AND args.allowLive is true.

local Players = game:GetService("Players")
local RunService = game:GetService("RunService")
local PathfindingService = game:GetService("PathfindingService")

local Util = require(script.Parent.Util)
local RuntimeProfiler = require(script.Parent.RuntimeProfiler)

local StressTest = {}

local FOLDER = "__PerfKitStress"
local REMOTE = "__PerfKitStressRemote"
local rng = Random.new(1234) -- fixed seed: stages are repeatable

local function folder(): Folder
	local f = workspace:FindFirstChild(FOLDER)
	if not f then
		f = Instance.new("Folder")
		f.Name = FOLDER
		f:SetAttribute("PerfKitTemp", true)
		f.Parent = workspace
	end
	return f
end

function StressTest.cleanup()
	local removed = 0
	local f = workspace:FindFirstChild(FOLDER)
	if f then
		removed = #f:GetDescendants()
		f:Destroy()
	end
	local remote = script.Parent:FindFirstChild(REMOTE)
	if remote and RunService:IsServer() then
		remote:Destroy()
	end
	if RunService:IsClient() and Players.LocalPlayer then
		local gui = Players.LocalPlayer:FindFirstChildOfClass("PlayerGui")
		local g = gui and gui:FindFirstChild(FOLDER)
		if g then
			g:Destroy()
		end
	end
	return { removedInstances = removed }
end

-- Client side: swallow the stress remote so events do not queue unheard.
function StressTest.listen()
	local kit = script.Parent
	local function hook(inst)
		if inst.Name == REMOTE and (inst:IsA("RemoteEvent") or inst:IsA("UnreliableRemoteEvent")) then
			(inst :: any).OnClientEvent:Connect(function() end)
		end
	end
	for _, c in kit:GetChildren() do
		hook(c)
	end
	kit.ChildAdded:Connect(hook)
end

local function resolveOrigin(args): Vector3
	if args.origin then
		return Vector3.new(args.origin[1], args.origin[2], args.origin[3])
	end
	local spawn = workspace:FindFirstChildWhichIsA("SpawnLocation", true)
	if spawn then
		return spawn.Position + Vector3.new(0, 6, 0)
	end
	return Vector3.new(0, 20, 0)
end

local function resolvePath(path: string): Instance
	local inst: Instance = game
	for part in string.gmatch(path, "[^%.]+") do
		if part ~= "game" then
			local nextInst = inst:FindFirstChild(part)
			if not nextInst and inst == game then
				local ok, svc = pcall(game.GetService, game, part)
				nextInst = if ok then svc else nil
			end
			if not nextInst then
				error("cannot resolve path " .. path)
			end
			inst = nextInst
		end
	end
	return inst
end

local function syntheticRig(): Model
	local model = Instance.new("Model")
	model.Name = "StressNpc"
	local root = Instance.new("Part")
	root.Name = "HumanoidRootPart"
	root.Size = Vector3.new(2, 2, 1)
	root.Transparency = 0.5
	root.Parent = model
	local head = Instance.new("Part")
	head.Name = "Head"
	head.Size = Vector3.new(1, 1, 1)
	head.CanCollide = false
	head.Parent = model
	local weld = Instance.new("Weld")
	weld.Part0, weld.Part1 = root, head
	weld.C0 = CFrame.new(0, 1.5, 0)
	weld.Parent = root
	local hum = Instance.new("Humanoid")
	hum.HipHeight = 2
	hum.DisplayDistanceType = Enum.HumanoidDisplayDistanceType.None
	hum.Parent = model
	model.PrimaryPart = root
	return model
end

-- Stage implementations: each returns { step = fn(dt)?, stop = fn()?, info = {} }.
local stages = {}

stages.idle = function()
	return { info = { note = "no added workload" } }
end

stages.npc = function(p, ctx)
	local count = p.count or 50
	local behaviour = p.behaviour or "wander"
	local radius = p.radius or math.max(30, math.sqrt(count) * 6)
	local template: Model? = nil
	if p.template then
		template = resolvePath(p.template) :: Model
	end
	local npcs = {}
	local container = Instance.new("Folder")
	container.Name = "Npcs"
	container.Parent = ctx.folder
	local perRow = math.ceil(math.sqrt(count))
	for i = 1, count do
		local npc = if template then template:Clone() else syntheticRig()
		local x = ((i - 1) % perRow - perRow / 2) * 5
		local z = (math.floor((i - 1) / perRow) - perRow / 2) * 5
		npc:PivotTo(CFrame.new(ctx.origin + Vector3.new(x, 0, z)))
		npc.Parent = container
		local hum = npc:FindFirstChildOfClass("Humanoid")
		table.insert(npcs, { model = npc, hum = hum, nextAt = rng:NextNumber(0, 3) })
		if i % 25 == 0 then
			task.wait()
		end
	end
	local clock = 0
	local paths = 0
	local pathBusy = 0
	local interval = p.interval or 3
	return {
		info = { spawned = count, behaviour = behaviour, usesTemplate = template ~= nil, synthetic = template == nil },
		step = function(dt)
			clock += dt
			if behaviour == "idle" then
				return
			end
			for _, npc in npcs do
				if clock >= npc.nextAt and npc.hum and npc.hum.Parent then
					npc.nextAt = clock + interval + rng:NextNumber(0, 1)
					local target = ctx.origin + Vector3.new(rng:NextNumber(-radius, radius), 0, rng:NextNumber(-radius, radius))
					if behaviour == "pathfind" then
						-- Deliberately naive: one ComputeAsync per NPC per interval.
						pathBusy += 1
						task.spawn(function()
							local path = PathfindingService:CreatePath()
							local root = npc.model.PrimaryPart
							if root then
								pcall(path.ComputeAsync, path, root.Position, target)
								paths += 1
								local wps = path:GetWaypoints()
								if #wps > 1 and npc.hum.Parent then
									npc.hum:MoveTo(wps[math.min(#wps, 3)].Position)
								end
							end
							pathBusy -= 1
						end)
					else
						npc.hum:MoveTo(target)
					end
				end
			end
		end,
		finish = function(info)
			info.pathsComputed = paths
			info.pathsStillRunning = pathBusy
		end,
	}
end

stages.projectiles = function(p, ctx)
	local perSecond = p.perSecond or 60
	local lifetime = p.lifetime or 2
	local speed = p.speed or 120
	local mode = p.mode or "raycast" -- "raycast" (scripted, anchored) | "physical"
	local visual = p.visual ~= false
	local container = Instance.new("Folder")
	container.Name = "Projectiles"
	container.Parent = ctx.folder
	local live = {}
	local acc, fired, hits, peak = 0, 0, 0, 0
	local params = RaycastParams.new()
	params.FilterType = Enum.RaycastFilterType.Exclude
	params.FilterDescendantsInstances = { ctx.folder }
	return {
		info = { mode = mode, perSecond = perSecond, lifetime = lifetime },
		step = function(dt)
			acc += perSecond * dt
			while acc >= 1 do
				acc -= 1
				fired += 1
				local dir = Vector3.new(rng:NextNumber(-1, 1), rng:NextNumber(0, 0.3), rng:NextNumber(-1, 1)).Unit
				local part = nil
				if visual or mode == "physical" then
					part = Instance.new("Part")
					part.Size = Vector3.new(0.6, 0.6, 0.6)
					part.Shape = Enum.PartType.Ball
					part.CanCollide = mode == "physical"
					part.CanQuery = false
					part.Anchored = mode ~= "physical"
					part.Position = ctx.origin
					part.Parent = container
					if mode == "physical" then
						part.AssemblyLinearVelocity = dir * speed
					end
				end
				table.insert(live, { part = part, pos = ctx.origin, dir = dir, age = 0 })
			end
			for i = #live, 1, -1 do
				local pr = live[i]
				pr.age += dt
				local dead = pr.age >= lifetime
				if mode == "raycast" and not dead then
					local move = pr.dir * speed * dt
					local hit = workspace:Raycast(pr.pos, move, params)
					if hit then
						hits += 1
						dead = true
					else
						pr.pos += move
						if pr.part then
							pr.part.Position = pr.pos
						end
					end
				end
				if dead then
					if pr.part then
						pr.part:Destroy()
					end
					live[i] = live[#live]
					live[#live] = nil
				end
			end
			if #live > peak then
				peak = #live
			end
		end,
		finish = function(info)
			info.fired = fired
			info.raycastHits = hits
			info.peakLive = peak
		end,
	}
end

stages.physics_debris = function(p, ctx)
	local count = p.count or 300
	local container = Instance.new("Folder")
	container.Name = "Debris"
	container.Parent = ctx.folder
	for i = 1, count do
		local part = Instance.new("Part")
		part.Size = Vector3.new(1, 1, 1) * rng:NextNumber(0.6, 1.6)
		part.Position = ctx.origin + Vector3.new(rng:NextNumber(-12, 12), rng:NextNumber(5, 40), rng:NextNumber(-12, 12))
		part.AssemblyLinearVelocity = Vector3.new(rng:NextNumber(-20, 20), rng:NextNumber(0, 30), rng:NextNumber(-20, 20))
		part.Parent = container
		if i % 100 == 0 then
			task.wait()
		end
	end
	return { info = { spawned = count } }
end

stages.aoe_queries = function(p, ctx)
	local perSecond = p.perSecond or 60
	local radius = p.radius or 25
	local acc, queries, found = 0, 0, 0
	local params = OverlapParams.new()
	return {
		info = { perSecond = perSecond, radius = radius },
		step = function(dt)
			acc += perSecond * dt
			while acc >= 1 do
				acc -= 1
				queries += 1
				local at = ctx.origin + Vector3.new(rng:NextNumber(-40, 40), 0, rng:NextNumber(-40, 40))
				found += #workspace:GetPartBoundsInRadius(at, radius, params)
			end
		end,
		finish = function(info)
			info.queries = queries
			info.meanPartsPerQuery = if queries > 0 then Util.round(found / queries, 1) else 0
		end,
	}
end

stages.particles = function(p, ctx)
	local emitters = p.emitters or 40
	local rate = p.rate or 100
	local container = Instance.new("Folder")
	container.Name = "Particles"
	container.Parent = ctx.folder
	for i = 1, emitters do
		local part = Instance.new("Part")
		part.Anchored = true
		part.CanCollide = false
		part.CanQuery = false
		part.Transparency = 1
		part.Size = Vector3.new(1, 1, 1)
		part.Position = ctx.origin + Vector3.new(rng:NextNumber(-25, 25), rng:NextNumber(0, 8), rng:NextNumber(-25, 25))
		local e = Instance.new("ParticleEmitter")
		e.Rate = rate
		e.Lifetime = NumberRange.new(p.lifetime or 2)
		e.Speed = NumberRange.new(6)
		e.SpreadAngle = Vector2.new(180, 180)
		e.Parent = part
		part.Parent = container
	end
	return { info = { emitters = emitters, rate = rate, estLiveParticles = emitters * rate * (p.lifetime or 2) } }
end

stages.remote_spam = function(p, ctx)
	if not RunService:IsServer() then
		error("remote_spam runs on the server (it fires to clients)")
	end
	local perSecond = p.perSecond or 60
	local payloadBytes = p.payloadBytes or 64
	local class = if p.unreliable then "UnreliableRemoteEvent" else "RemoteEvent"
	local old = script.Parent:FindFirstChild(REMOTE)
	if old then
		old:Destroy()
	end
	local remote = Instance.new(class)
	remote.Name = REMOTE
	remote.Parent = script.Parent
	task.wait(0.5) -- let clients see it and connect
	local payload = string.rep("x", payloadBytes)
	local acc, sent = 0, 0
	return {
		info = { class = class, perSecond = perSecond, payloadBytes = payloadBytes, players = #Players:GetPlayers() },
		step = function(dt)
			acc += perSecond * dt
			while acc >= 1 do
				acc -= 1
				sent += 1;
				(remote :: any):FireAllClients(sent, payload)
			end
		end,
		finish = function(info)
			info.sent = sent
			remote:Destroy()
		end,
	}
end

stages.instance_churn = function(p, ctx)
	local perSecond = p.perSecond or 200
	local container = Instance.new("Folder")
	container.Name = "Churn"
	container.Parent = ctx.folder
	local acc, created = 0, 0
	return {
		info = { perSecond = perSecond },
		step = function(dt)
			acc += perSecond * dt
			container:ClearAllChildren()
			while acc >= 1 do
				acc -= 1
				created += 1
				local part = Instance.new("Part")
				part.Anchored = true
				part.CanCollide = false
				part.Position = ctx.origin + Vector3.new(rng:NextNumber(-20, 20), 3, rng:NextNumber(-20, 20))
				part.Parent = container
			end
		end,
		finish = function(info)
			info.created = created
		end,
	}
end

stages.ui_churn = function(p)
	if not (RunService:IsClient() and Players.LocalPlayer) then
		error("ui_churn runs on a client")
	end
	local perSecond = p.perSecond or 120
	local playerGui = Players.LocalPlayer:WaitForChild("PlayerGui")
	local gui = Instance.new("ScreenGui")
	gui.Name = FOLDER
	gui.ResetOnSpawn = false
	gui.Parent = playerGui
	local acc, created = 0, 0
	return {
		info = { perSecond = perSecond },
		step = function(dt)
			acc += perSecond * dt
			gui:ClearAllChildren()
			while acc >= 1 do
				acc -= 1
				created += 1
				local label = Instance.new("TextLabel")
				label.Size = UDim2.fromOffset(120, 24)
				label.Position = UDim2.fromOffset(rng:NextInteger(0, 600), rng:NextInteger(0, 300))
				label.Text = tostring(created)
				label.Parent = gui
			end
		end,
		finish = function(info)
			info.created = created
			gui:Destroy()
		end,
	}
end

stages.respawn = function(p)
	if not RunService:IsServer() then
		error("respawn runs on the server")
	end
	local interval = p.interval or 1.5
	local acc, cycles = interval, 0
	return {
		info = { interval = interval, players = #Players:GetPlayers(), realPlayers = true },
		step = function(dt)
			acc += dt
			if acc >= interval then
				acc = 0
				cycles += 1
				for _, player in Players:GetPlayers() do
					task.spawn(player.LoadCharacter, player)
				end
			end
		end,
		finish = function(info)
			info.respawnCycles = cycles
		end,
	}
end

-- Calls a function in the game's own code so real abilities/systems can be
-- driven: { type = "custom", module = "ServerScriptService.X", fn = "name",
--           args = {...}, perSecond = 5 }  (omit perSecond to call once).
stages.custom = function(p)
	local m = require(resolvePath(p.module))
	local fn = if p.fn then m[p.fn] else m
	if type(fn) ~= "function" then
		error(string.format("custom stage: %s.%s is not a function", p.module, tostring(p.fn)))
	end
	local callArgs = p.args or {}
	local calls, errors, lastError = 0, 0, nil
	local function call()
		calls += 1
		local ok, err = pcall(RuntimeProfiler.scope, "custom:" .. tostring(p.fn or p.module), fn, table.unpack(callArgs))
		if not ok then
			errors += 1
			lastError = tostring(err)
		end
	end
	local perSecond = p.perSecond
	local acc = 0
	if not perSecond then
		task.spawn(call)
	end
	return {
		info = { module = p.module, fn = p.fn, perSecond = perSecond, synthetic = false },
		step = perSecond and function(dt)
			acc += perSecond * dt
			while acc >= 1 do
				acc -= 1
				task.spawn(call)
			end
		end or nil,
		finish = function(info)
			info.calls = calls
			info.errors = errors
			info.lastError = lastError
		end,
	}
end

StressTest.stageTypes = stages

local function summarizeProfile(report)
	if not report then
		return nil
	end
	local keep = {
		context = report.context,
		durationS = report.durationS,
		frames = report.frames,
		fps = report.fps,
		frameTimeMs = report.frameTimeMs,
		heartbeatMs = report.heartbeatMs,
		spikes = report.spikes,
		worstFrames = report.worstFrames,
		stats = report.stats,
		memory = report.memory,
		overhead = report.overhead,
		confidence = report.confidence,
		scopes = report.scopes,
	}
	return keep
end

function StressTest.run(args)
	args = args or {}
	if not RunService:IsRunning() then
		error("stress stages need a running playtest (they do not run in Edit mode)")
	end
	if not RunService:IsStudio() then
		if not (args.allowLive == true and script.Parent:GetAttribute("AllowLive") == true) then
			error("refusing to stress-test outside Studio without explicit authorization (allowLive + AllowLive attribute)")
		end
	end
	local list = args.stages or { { type = "idle", seconds = 10 } }
	local settle = args.settleS or 2
	local results = {}
	local ctx = { origin = resolveOrigin(args), folder = folder() }
	RuntimeProfiler.resetScopes()

	for index, p in list do
		local impl = stages[p.type]
		local entry = { index = index, type = p.type, name = p.name or p.type, params = p }
		if not impl then
			entry.error = "unknown stage type " .. tostring(p.type)
			table.insert(results, entry)
			continue
		end
		ctx.folder = folder()
		local okSetup, stage = pcall(impl, p, ctx)
		if not okSetup then
			entry.error = "setup failed: " .. tostring(stage)
			StressTest.cleanup()
			table.insert(results, entry)
			continue
		end
		task.wait(p.rampS or 1) -- let spawned content settle before measuring
		local profiler = RuntimeProfiler.new({ label = entry.name, budgetMs = args.budgetMs })
		local stepError = nil
		local conn = nil
		if stage.step then
			conn = RunService.Heartbeat:Connect(function(dt)
				local ok, err = pcall(stage.step, dt)
				if not ok and not stepError then
					stepError = tostring(err)
				end
			end)
		end
		profiler:start()
		task.wait(p.seconds or 10)
		local report = profiler:stop()
		if conn then
			conn:Disconnect()
		end
		local info = stage.info or {}
		if stage.finish then
			pcall(stage.finish, info)
		end
		if stage.stop then
			pcall(stage.stop)
		end
		entry.workload = info
		entry.synthetic = info.synthetic ~= false
		entry.stepError = stepError
		entry.profile = summarizeProfile(report)
		RuntimeProfiler.resetScopes()
		StressTest.cleanup()
		table.insert(results, entry)
		task.wait(settle)
	end

	return {
		schema = "perfkit.stress/1",
		context = Util.contextName(),
		isStudio = RunService:IsStudio(),
		players = #Players:GetPlayers(),
		stages = results,
		caveats = {
			"Synthetic stages approximate load; they are not real players, real abilities or real devices.",
			"In a Studio playtest the client and server share one machine, so each side's numbers include the other's load.",
		},
		provenance = Util.Provenance.Measured,
	}
end

return StressTest
