--!nonstrict
-- Deliberately broken implementations and healthy controls used by the
-- PerfKit self-tests. Each pair does the same job; only the "bad" one has the
-- defect the tools are supposed to detect.

local RunService = game:GetService("RunService")

local kit = script.Parent
local Tracker = require(kit.ConnectionTracker)

local Fixtures = {}

-- Not prefixed with __PerfKit on purpose: the audits ignore PerfKit's own instances.
local FOLDER = "PerfFixtureScene"

function Fixtures.folder(): Folder
	local f = workspace:FindFirstChild(FOLDER)
	if not f then
		f = Instance.new("Folder")
		f.Name = FOLDER
		f.Parent = workspace
	end
	return f
end

local signal = Instance.new("BindableEvent")
local cache = {}
local boundedCache = {}
local rounds = {}
local cacheSerial = 0

function Fixtures.reset()
	local f = workspace:FindFirstChild(FOLDER)
	if f then
		f:Destroy()
	end
	Tracker.reset()
	table.clear(cache)
	table.clear(boundedCache)
	for _, round in rounds do
		for _, inst in round.props do
			inst:Destroy()
		end
	end
	table.clear(rounds)
end

-- 1. Event connections ----------------------------------------------------------
function Fixtures.leakyConnections()
	-- BUG: connects on every call and never disconnects.
	Tracker.connect(signal.Event, function() end, "Fixture.leakyConn")
end

function Fixtures.healthyConnections()
	local conn = Tracker.connect(signal.Event, function() end, "Fixture.healthyConn")
	signal:Fire()
	conn:Disconnect()
end

-- 2. Projectile instances -----------------------------------------------------------
local function projectile(): Part
	local p = Instance.new("Part")
	p.Name = "FixtureProjectile"
	p.Anchored = true
	p.CanCollide = false
	p.Size = Vector3.new(0.5, 0.5, 0.5)
	p.Position = Vector3.new(0, 200, 0)
	return p
end

function Fixtures.leakyProjectiles()
	-- BUG: projectiles are parented and never removed.
	for _ = 1, 5 do
		projectile().Parent = Fixtures.folder()
	end
end

function Fixtures.healthyProjectiles()
	local made = {}
	for _ = 1, 5 do
		local p = projectile()
		p.Parent = Fixtures.folder()
		table.insert(made, p)
	end
	for _, p in made do
		p:Destroy()
	end
end

-- 3. Caches -----------------------------------------------------------------------------
function Fixtures.unboundedCache()
	-- BUG: keyed by an ever-increasing id, nothing is ever evicted.
	for _ = 1, 2000 do
		cacheSerial += 1
		cache[cacheSerial] = { id = cacheSerial, payload = string.rep("x", 64) .. cacheSerial }
	end
end

function Fixtures.boundedCache()
	for i = 1, 2000 do
		cacheSerial += 1
		boundedCache[i] = { id = cacheSerial, payload = string.rep("x", 64) .. cacheSerial }
	end
end

-- 4. Round transitions ----------------------------------------------------------------
function Fixtures.leakyRound()
	-- BUG: finished rounds stay in a module table together with instances that
	-- were unparented but never destroyed.
	local round = { props = {} }
	for _ = 1, 10 do
		local p = projectile()
		p.Parent = Fixtures.folder()
		table.insert(round.props, p)
	end
	for _, p in round.props do
		p.Parent = nil
	end
	table.insert(rounds, round)
end

function Fixtures.healthyRound()
	local props = {}
	for _ = 1, 10 do
		local p = projectile()
		p.Parent = Fixtures.folder()
		table.insert(props, p)
	end
	for _, p in props do
		p:Destroy()
	end
end

-- 5. Per-frame work ------------------------------------------------------------------------
local heavyConn: RBXScriptConnection? = nil

function Fixtures.startPerFrameHeavy(ms: number?)
	Fixtures.stopPerFrameHeavy()
	local burn = (ms or 12) / 1000
	-- BUG: a nested scan repeated every frame.
	heavyConn = RunService.Heartbeat:Connect(function()
		local t0 = os.clock()
		local acc = 0
		while os.clock() - t0 < burn do
			for i = 1, 200 do
				for j = 1, 20 do
					acc += (i * j) % 7
				end
			end
		end
	end)
end

function Fixtures.stopPerFrameHeavy()
	if heavyConn then
		heavyConn:Disconnect()
		heavyConn = nil
	end
end

-- 6. Scene content for the static audits --------------------------------------------
function Fixtures.spawnParticleStorm(emitters: number?, rate: number?)
	local host = Instance.new("Part")
	host.Name = "ParticleStorm"
	host.Anchored = true
	host.Position = Vector3.new(0, 300, 0)
	for _ = 1, emitters or 30 do
		local e = Instance.new("ParticleEmitter")
		e.Rate = rate or 400
		e.Lifetime = NumberRange.new(3)
		e.Parent = host
	end
	host.Parent = Fixtures.folder()
	return host
end

function Fixtures.spawnLooseParts(count: number, anchored: boolean)
	local container = Instance.new("Model")
	container.Name = if anchored then "AnchoredProps" else "LooseProps"
	for i = 1, count do
		local p = Instance.new("Part")
		p.Anchored = anchored
		p.Size = Vector3.new(1, 1, 1)
		p.Position = Vector3.new((i % 30) * 2, 400 + math.floor(i / 30) * 2, 0)
		p.Parent = container
	end
	container.Parent = Fixtures.folder()
	return container
end

function Fixtures.spawnNpcs(count: number, withScripts: boolean)
	local container = Instance.new("Folder")
	container.Name = "FixtureNpcs"
	for i = 1, count do
		local model = Instance.new("Model")
		model.Name = "FixtureNpc"
		local root = Instance.new("Part")
		root.Name = "HumanoidRootPart"
		root.Anchored = true
		root.Position = Vector3.new(i * 4, 500, 0)
		root.Parent = model
		Instance.new("Humanoid").Parent = model
		if withScripts then
			local s = Instance.new("Script")
			s.Name = "Brain"
			s.Disabled = true
			s.Parent = model
		end
		model.PrimaryPart = root
		model.Parent = container
	end
	container.Parent = Fixtures.folder()
	return container
end

-- 7. "Abilities" for the custom stress stage ------------------------------------------
function Fixtures.castAbility(effects: number?)
	local f = Fixtures.folder()
	local made = {}
	for _ = 1, effects or 8 do
		local p = projectile()
		p.Parent = f
		table.insert(made, p)
	end
	task.delay(0.2, function()
		for _, p in made do
			p:Destroy()
		end
	end)
end

-- 8. Target selection: the same job done naively and with a spatial hash ------
local SpatialHash = require(kit.SpatialHash)
local targetRng = Random.new(99)
local entities = {}
for i = 1, 400 do
	entities[i] = Vector3.new(targetRng:NextNumber(-400, 400), 0, targetRng:NextNumber(-400, 400))
end
local grid = SpatialHash.new(48)
for i, pos in entities do
	grid:set(i, pos)
end
local optimized = false

function Fixtures.setOptimized(value: boolean)
	optimized = value
end

-- Every entity finds its nearest neighbour within 60 studs.
function Fixtures.targetingPass(): number
	local found = 0
	if optimized then
		for i, pos in entities do
			if grid:nearest(pos, 60, i) then
				found += 1
			end
		end
	else
		-- BUG: all-pairs distance checks.
		for i, pos in entities do
			local best, bestDist = nil, 60
			for j, other in entities do
				if i ~= j then
					local d = (other - pos).Magnitude
					if d < bestDist then
						best, bestDist = j, d
					end
				end
			end
			if best then
				found += 1
			end
		end
	end
	return found
end

return Fixtures
