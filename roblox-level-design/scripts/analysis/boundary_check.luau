--!rld boundary_check: READ-ONLY. Find places where a character-sized body can leave the map or drop into the void.
--#include ../studio/common.luau
-- Config: root, bounds {x0,z0,x1,z1} of the INTENDED play area (required for the escape test), cell (4), max_samples (1500),
--         agent {width=2, height=5}, reach (12) how far outward to push the body, kill_y (nil) height below which a kill volume exists
-- Uses Blockcast (max 1,024 studs, misses parts already overlapping the cast shape - Creator Hub).
local root = RLD.resolve(RLD.cfg("root", "Workspace"))
if not root then
	error("root not found")
end
local minV, maxV = RLD.bounds(root)
if not minV then
	error("no parts under root")
end
local b = RLD.cfg("bounds", nil)
local agent = RLD.cfg("agent", { width = 2, height = 5 })
local reach = RLD.cfg("reach", 12)
local cell = RLD.cfg("cell", 4)
local params = RLD.rayParams("move")
local samples = RLD.sampleWalkable(minV, maxV, cell, agent.height, 89, nil)
local droppedUnreachable
samples, droppedUnreachable = RLD.reachable(samples, RLD.spawnSeeds(RLD.markers(root)), cell, RLD.cfg("jump_height", 7.2))
local maxSamples = RLD.cfg("max_samples", 1500)
if #samples > maxSamples then
	local thin, step = {}, #samples / maxSamples
	for i = 1, maxSamples do
		table.insert(thin, samples[math.floor((i - 1) * step) + 1])
	end
	samples = thin
end
local size = Vector3.new(agent.width, agent.height - 1, agent.width)
local killY = RLD.cfg("kill_y", workspace.FallenPartsDestroyHeight)
local escapes, voids, outside = {}, {}, {}
local dirs = {}
for k = 0, 7 do
	local a = math.pi / 4 * k
	table.insert(dirs, Vector3.new(math.cos(a), 0, math.sin(a)))
end
for i, s in samples do
	local p = s.pos
	local inB = (not b) or (p.X >= b[1] and p.X <= b[3] and p.Z >= b[2] and p.Z <= b[4])
	if not inB then
		if #outside < 60 then
			table.insert(outside, RLD.v3(p))
		end
	else
		local body = CFrame.new(p + Vector3.new(0, agent.height / 2 + 0.6, 0))
		for _, d in dirs do
			local hit = workspace:Blockcast(body, size, d * reach, params)
			if not hit then
				local endP = p + d * reach
				local floor = workspace:Raycast(endP + Vector3.new(0, agent.height, 0), Vector3.new(0, -400, 0), params)
				local outB = b and (endP.X < b[1] or endP.X > b[3] or endP.Z < b[2] or endP.Z > b[4])
				if outB and floor and #escapes < 80 then
					table.insert(escapes, { from = RLD.v3(p), to = RLD.v3(floor.Position), direction = RLD.v3(d, 2), lands_on = floor.Instance:GetFullName() })
				elseif not floor and #voids < 80 then
					table.insert(voids, { from = RLD.v3(p), direction = RLD.v3(d, 2), note = "open drop with no surface within 400 studs" })
				end
			end
		end
	end
	if i % 150 == 0 then
		task.wait()
	end
end
local findings = {}
if #escapes > 0 then
	table.insert(findings, { type = "boundary_escape", severity = "major", pos = escapes[1].from, method = "engine-raycast",
		title = #escapes .. " place(s) where a player can walk out of the intended bounds onto standable ground", evidence = { first = escapes[1] } })
end
if #outside > 0 then
	table.insert(findings, { type = "walkable_outside_bounds", severity = "minor", pos = outside[1], method = "engine-raycast",
		title = #outside .. "+ walkable sample(s) outside the intended bounds (reachability not tested here)", evidence = {} })
end
if #voids > 0 then
	table.insert(findings, { type = "void_edge", severity = "info", pos = voids[1].from, method = "engine-raycast",
		title = #voids .. " open edge(s) over the void: fine if falling is a rule of the game and resets cleanly (FallenPartsDestroyHeight " .. tostring(killY) .. ")", evidence = {} })
end
return RLD.emit("boundary", {
	method = "engine-raycast", samples = #samples, dropped_unreachable = droppedUnreachable, bounds = b, escapes = escapes, void_edges = voids, walkable_outside = outside, findings = findings,
	caveat = b and "Jumps over low barriers are not simulated here: use the nav analysis (jump/gap edges) and a Play-mode boundary probe for those."
		or "No bounds given: only void edges were tested. Pass bounds = {x0, z0, x1, z1} to test for escapes.",
})
