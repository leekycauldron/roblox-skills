--!rld playtest_probe: PLAY MODE (datamodel_type = Server). Measure the real character: size, speed, jump apex, reach, timed routes.
--#include ../studio/common.luau
-- Requires a running play session with at least one player character (start_stop_play first).
-- It MOVES that test character (never an existing NPC) and changes nothing else. Stop the session to discard everything.
-- Config: tests {"metrics","walk","jump","reach","routes","boundary"} (default metrics, walk, jump),
--         routes = {{id, x,y,z, x,y,z}} timed MoveTo legs, boundary = {{x,y,z}, ...} points that must NOT be standable,
--         walk_distance (40), timeout (12)
-- Method label: "play-measured" (empirical, one run, this character and this server only).
local RunService = game:GetService("RunService")
if not RunService:IsRunning() then
	error("playtest_probe needs Play mode: call start_stop_play (is_start = true), then run with datamodel_type = Server")
end
local plr = Players:GetPlayers()[1]
if not plr then
	error("no player in the session yet: wait a second after starting play and retry")
end
local char = plr.Character or plr.CharacterAdded:Wait()
local hum = char:WaitForChild("Humanoid", 5)
local hrp = char:WaitForChild("HumanoidRootPart", 5)
if not hum or not hrp then
	error("character has no Humanoid / HumanoidRootPart")
end
local want = {}
for _, t in RLD.cfg("tests", { "metrics", "walk", "jump" }) do
	want[t] = true
end
local timeout = RLD.cfg("timeout", 12)
local out = { method = "play-measured", character = char:GetFullName(), results = {}, notes = {} }

local function groundY()
	local p = RaycastParams.new()
	p.FilterType = Enum.RaycastFilterType.Exclude
	p.FilterDescendantsInstances = { char }
	local hit = workspace:Raycast(hrp.Position, Vector3.new(0, -50, 0), p)
	return hit and hit.Position.Y or nil
end

local function settle()
	local t0 = os.clock()
	repeat
		task.wait(0.1)
	until hum.FloorMaterial ~= Enum.Material.Air or os.clock() - t0 > 3
	task.wait(0.2)
end

if want.metrics then
	local _, size = char:GetBoundingBox()
	local gy = groundY()
	out.results.metrics = {
		bounding_height = RLD.round(size.Y), bounding_width = RLD.round(size.X), bounding_depth = RLD.round(size.Z),
		root_size = RLD.v3(hrp.Size, 2), HipHeight = RLD.round(hum.HipHeight), RigType = hum.RigType.Name,
		WalkSpeed = hum.WalkSpeed, JumpHeight = RLD.round(hum.JumpHeight), JumpPower = RLD.round(hum.JumpPower), UseJumpPower = hum.UseJumpPower,
		MaxSlopeAngle = hum.MaxSlopeAngle, root_height_above_ground = gy and RLD.round(hrp.Position.Y - gy) or nil,
		head_top_above_ground = gy and char:FindFirstChild("Head") and RLD.round(char.Head.Position.Y + char.Head.Size.Y / 2 - gy) or nil,
		gravity = workspace.Gravity,
	}
end

local function moveTo(target, limit)
	local t0 = os.clock()
	local start = hrp.Position
	local reached = false
	local conn = hum.MoveToFinished:Connect(function(ok)
		reached = ok
	end)
	hum:MoveTo(target)
	local last = os.clock()
	while not reached and os.clock() - t0 < limit do
		task.wait(0.05)
		-- MoveTo gives up after 8 s: re-issue it while we are still short of the target
		if os.clock() - last > 6 then
			hum:MoveTo(target)
			last = os.clock()
		end
		if (Vector3.new(hrp.Position.X, 0, hrp.Position.Z) - Vector3.new(target.X, 0, target.Z)).Magnitude < 2.5 then
			reached = true
		end
	end
	conn:Disconnect()
	local dt = os.clock() - t0
	local flat = (Vector3.new(hrp.Position.X, 0, hrp.Position.Z) - Vector3.new(start.X, 0, start.Z)).Magnitude
	return reached, dt, flat
end

if want.walk then
	settle()
	local dist = RLD.cfg("walk_distance", 40)
	local dir = hrp.CFrame.LookVector
	local p = RaycastParams.new()
	p.FilterType = Enum.RaycastFilterType.Exclude
	p.FilterDescendantsInstances = { char }
	-- pick the freest of 8 directions
	local bestDir, bestFree = dir, 0
	for k = 0, 7 do
		local a = math.pi / 4 * k
		local d = Vector3.new(math.cos(a), 0, math.sin(a))
		local hit = workspace:Raycast(hrp.Position, d * dist, p)
		local free = hit and (hit.Position - hrp.Position).Magnitude or dist
		if free > bestFree then
			bestDir, bestFree = d, free
		end
	end
	local run = math.max(6, bestFree - 4)
	local ok, dt, flat = moveTo(hrp.Position + bestDir * run, timeout)
	out.results.walk = { reached = ok, distance = RLD.round(flat), seconds = RLD.round(dt), measured_speed = RLD.round(flat / math.max(dt, 0.01)),
		humanoid_walkspeed = hum.WalkSpeed, note = "includes acceleration from rest; use a run of 30+ studs for a fair figure" }
	if bestFree < 20 then
		table.insert(out.notes, "walk test had only " .. RLD.round(bestFree) .. " studs of free space: speed is underestimated")
	end
end

if want.jump then
	settle()
	local y0 = hrp.Position.Y
	local apex = y0
	hum:ChangeState(Enum.HumanoidStateType.Jumping)
	local t0 = os.clock()
	local air = 0
	repeat
		RunService.Heartbeat:Wait()
		apex = math.max(apex, hrp.Position.Y)
		air = os.clock() - t0
	until (air > 0.15 and hum.FloorMaterial ~= Enum.Material.Air) or air > 4
	out.results.jump = { apex = RLD.round(apex - y0, 2), air_time = RLD.round(air, 2), expected_from_settings = hum.UseJumpPower and RLD.round(hum.JumpPower ^ 2 / (2 * workspace.Gravity), 2) or hum.JumpHeight }
end

if want.reach then
	settle()
	local start = hrp.Position
	local dir = hrp.CFrame.LookVector
	dir = Vector3.new(dir.X, 0, dir.Z).Unit
	hum:MoveTo(start + dir * 60)
	task.wait(1.2) -- get up to speed
	local takeoff = hrp.Position
	hum:ChangeState(Enum.HumanoidStateType.Jumping)
	local t0 = os.clock()
	repeat
		RunService.Heartbeat:Wait()
	until (os.clock() - t0 > 0.15 and hum.FloorMaterial ~= Enum.Material.Air) or os.clock() - t0 > 4
	local land = hrp.Position
	hum:MoveTo(hrp.Position)
	out.results.reach = { flat_reach = RLD.round((Vector3.new(land.X, 0, land.Z) - Vector3.new(takeoff.X, 0, takeoff.Z)).Magnitude, 2),
		air_time = RLD.round(os.clock() - t0, 2), height_change = RLD.round(land.Y - takeoff.Y, 2),
		note = "running jump on the ground the character happened to be on; repeat on a long flat floor and use the median" }
end

if want.routes then
	local rows = {}
	for _, r in RLD.cfg("routes", {}) do
		hrp.CFrame = CFrame.new(r[2], r[3] + 3, r[4])
		settle()
		local ok, dt, flat = moveTo(Vector3.new(r[5], r[6], r[7]), RLD.cfg("route_timeout", 40))
		table.insert(rows, { id = r[1], reached = ok, seconds = RLD.round(dt), straight_distance = RLD.round(flat),
			note = "straight-line MoveTo: fails behind obstacles. Use character_navigation for pathfound legs and time them from the console." })
	end
	out.results.routes = rows
end

if want.boundary then
	local rows = {}
	for i, b in RLD.cfg("boundary", {}) do
		hrp.CFrame = CFrame.new(b[1], b[2] + 3, b[3])
		task.wait(1.0)
		local alive = hum.Health > 0 and hrp.Parent ~= nil
		local stood = alive and hum.FloorMaterial ~= Enum.Material.Air
		table.insert(rows, { index = i, pos = b, standable = stood, fell_or_died = not stood,
			verdict = stood and "PROBLEM: the player can stand here (expected out of bounds)" or "ok: not standable" })
		if not alive then
			char = plr.CharacterAdded:Wait()
			hum = char:WaitForChild("Humanoid")
			hrp = char:WaitForChild("HumanoidRootPart")
		end
	end
	out.results.boundary = rows
end

local m, w, j = out.results.metrics, out.results.walk, out.results.jump
out.profile_fragment = {
	archetypes = { {
		name = "default",
		height = m and { value = m.bounding_height, source = "measured", evidence = "character bounding box in Play mode" } or nil,
		radius = m and { value = RLD.round(math.max(m.root_size[1], m.root_size[3]) / 2, 2), source = "measured", evidence = "HumanoidRootPart half width" } or nil,
		walk_speed = w and w.reached and { value = math.max(w.measured_speed, hum.WalkSpeed), source = "measured", evidence = "timed run / Humanoid.WalkSpeed" } or nil,
		jump_height = j and { value = j.apex, source = "measured", evidence = "jump apex in Play mode" } or nil,
	} },
}
return RLD.emit("playtest_probe", out)
