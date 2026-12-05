--!rld pathfinding: READ-ONLY. PathfindingService path lengths and times between spawns, objectives and custom points.
--#include ../studio/common.luau
-- Config: root, agent {AgentRadius=2, AgentHeight=5, AgentCanJump=true, AgentCanClimb=false, WaypointSpacing=4, Costs={}},
--         speed (16), pairs = {{"fromId", "toId"}} (default: every spawn group -> every objective/checkpoint/shop/poi),
--         points = {{id, x, y, z}} extra named points, max_pairs (60)
-- Method label: "pathfinding-service" (simulated with Roblox's navmesh and a generic agent, NOT your custom movement).
-- Limits (Creator Hub): start and finish at most 3,000 studs apart in a straight line; very large meshes may fail.
-- Edit-mode support is not documented by Roblox: if every status is NoPath, run it in Play mode (Server) instead.
local PathfindingService = game:GetService("PathfindingService")
local root = RLD.resolve(RLD.cfg("root", "Workspace"))
if not root then
	error("root not found")
end
local speed = RLD.cfg("speed", 16)
local agent = RLD.cfg("agent", { AgentRadius = 2, AgentHeight = 5, AgentCanJump = true, AgentCanClimb = false, WaypointSpacing = 4 })
local named = {}
local sources, targets = {}, {}
for _, m in RLD.markers(root) do
	named[m.id] = m
	if m.kind == "spawn" then
		table.insert(sources, m)
	elseif m.kind == "objective" or m.kind == "checkpoint" or m.kind == "shop" or m.kind == "poi" or m.kind == "pickup" then
		table.insert(targets, m)
	end
end
for _, p in RLD.cfg("points", {}) do
	named[p[1]] = { id = p[1], kind = "point", pos = { p[2], p[3], p[4] } }
end
local pairsList = {}
local given = RLD.cfg("pairs", nil)
if given then
	for _, pr in given do
		if named[pr[1]] and named[pr[2]] then
			table.insert(pairsList, { named[pr[1]], named[pr[2]] })
		end
	end
else
	for _, s in sources do
		for _, t in targets do
			table.insert(pairsList, { s, t })
		end
	end
	-- one spawn per team against one spawn of every other team
	local firstOfTeam = {}
	for _, s in sources do
		local key = tostring(s.team)
		firstOfTeam[key] = firstOfTeam[key] or s
	end
	for ka, a in firstOfTeam do
		for kb, b in firstOfTeam do
			if ka < kb then
				table.insert(pairsList, { a, b })
			end
		end
	end
end
local maxPairs = RLD.cfg("max_pairs", 60)
local rows, okCount = {}, 0
for i, pr in pairsList do
	if i > maxPairs then
		break
	end
	local a = Vector3.new(pr[1].pos[1], pr[1].pos[2], pr[1].pos[3])
	local b = Vector3.new(pr[2].pos[1], pr[2].pos[2], pr[2].pos[3])
	local row = { from = pr[1].id, to = pr[2].id, from_team = pr[1].team, straight = RLD.round((a - b).Magnitude, 1) }
	if (a - b).Magnitude > 3000 then
		row.status = "TooFar (over the 3,000-stud limit)"
	else
		local path = PathfindingService:CreatePath(agent)
		local ok, err = pcall(function()
			path:ComputeAsync(a, b)
		end)
		if not ok then
			row.status = "Error: " .. tostring(err)
		else
			row.status = path.Status.Name
			if path.Status == Enum.PathStatus.Success then
				local wps = path:GetWaypoints()
				local len, jumps = 0, 0
				for k = 2, #wps do
					len += (wps[k].Position - wps[k - 1].Position).Magnitude
					if wps[k].Action == Enum.PathWaypointAction.Jump then
						jumps += 1
					end
				end
				row.length = RLD.round(len, 1)
				row.seconds = RLD.round(len / speed, 2)
				row.jumps = jumps
				row.detour_ratio = RLD.round(len / math.max((a - b).Magnitude, 0.1), 2)
				okCount += 1
				if RLD.cfg("include_waypoints", false) then
					local pts = {}
					for k = 1, #wps, math.max(1, math.floor(#wps / 60)) do
						table.insert(pts, RLD.v3(wps[k].Position))
					end
					row.waypoints = pts
				end
			end
		end
	end
	table.insert(rows, row)
end
local note = nil
if #rows > 0 and okCount == 0 then
	note = "No path succeeded. In Edit mode the navigation mesh may be unavailable: run this tool with datamodel_type = Server during a play session, and check that markers sit on walkable ground."
end
return RLD.emit("pathfinding", {
	method = "pathfinding-service", agent = agent, speed = speed, pairs = #rows, succeeded = okCount, rows = rows, note = note,
	caveat = "Generic navmesh agent: ignores sprint, dashes, flight, teleports and custom controllers. Compare with the nav-estimate table from `rld.py analyze`.",
})
