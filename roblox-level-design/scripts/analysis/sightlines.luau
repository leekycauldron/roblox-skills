--!rld sightlines: READ-ONLY. Engine-raycast sightline, exposure and spawn-visibility audit on the real geometry.
--#include ../studio/common.luau
-- Config: root, bounds, cell (4), max_samples (500), jump_height (7.2), eye_heights {4.5} (one per archetype), chest_height (2.5),
--         n_az (24), pitches {0} (degrees, e.g. {0, -20, 20}), max_range (400), max_sightline (250), agent_height (5),
--         collision_group, page
-- Method label for every number here: "engine-raycast" (measured against real collision geometry in Edit mode).
-- Geometric visibility only: it is not weapon effectiveness and not player behaviour.
local function compute()
	local root = RLD.resolve(RLD.cfg("root", "Workspace"))
	if not root then
		error("root not found")
	end
	local minV, maxV = RLD.bounds(root)
	if not minV then
		error("no parts under root")
	end
	local cell = RLD.cfg("cell", 4)
	local eyes = RLD.cfg("eye_heights", { 4.5 })
	local chest = RLD.cfg("chest_height", 2.5)
	local nAz = RLD.cfg("n_az", 24)
	local pitches = RLD.cfg("pitches", { 0 })
	local maxRange = RLD.cfg("max_range", 400)
	local limit = RLD.cfg("max_sightline", 250)
	local t0 = os.clock()
	local markers = RLD.markers(root)
	local all = RLD.sampleWalkable(minV, maxV, cell, RLD.cfg("agent_height", 5), 89, nil)
	local samples, dropped = RLD.reachable(all, RLD.spawnSeeds(markers), cell, RLD.cfg("jump_height", 7.2))
	local maxSamples = RLD.cfg("max_samples", 500)
	if #samples > maxSamples then
		local thin, step = {}, #samples / maxSamples
		for i = 1, maxSamples do
			table.insert(thin, samples[math.floor((i - 1) * step) + 1])
		end
		samples = thin
	end
	local sight = RLD.rayParams("sight")
	local n = #samples
	local rays = 0
	local eye = eyes[1]
	local mean, maxd, up = table.create(n, 0), table.create(n, 0), table.create(n, 0)
	for i, s in samples do
		local o = s.pos + Vector3.new(0, eye, 0)
		local sum, best, bestUp = 0, 0, 0
		for k = 0, nAz - 1 do
			local a = 2 * math.pi * k / nAz
			for _, pd in pitches do
				local pr = math.rad(pd)
				local dir = Vector3.new(math.cos(a) * math.cos(pr), math.sin(pr), math.sin(a) * math.cos(pr)) * maxRange
				local hit, d = RLD.sightCast(o, dir, sight)
				d = d or maxRange
				rays += 1
				if pd == 0 then
					sum += d
					best = math.max(best, d)
				else
					bestUp = math.max(bestUp, d)
				end
			end
		end
		mean[i], maxd[i], up[i] = sum / nAz, best, bestUp
		if i % 40 == 0 then
			task.wait()
		end
	end
	-- sample-to-sample visibility (eye -> chest), every eye height tested
	local seenBy = table.create(n, 0)
	local longest = {}
	local perEye = {}
	for ei, eh in eyes do
		local pairsVisible = 0
		for i = 1, n do
			local a = samples[i].pos
			for j = i + 1, n do
				local b = samples[j].pos
				local d = (a - b).Magnitude
				if d <= maxRange and d > 1 then
					rays += 1
					if RLD.clear(a + Vector3.new(0, eh, 0), b + Vector3.new(0, chest, 0), sight) then
						pairsVisible += 1
						if ei == 1 then
							seenBy[i] += 1
							seenBy[j] += 1
							if d > limit * 0.6 then
								table.insert(longest, { d, i, j })
							end
						end
					end
				end
			end
			if i % 12 == 0 then
				task.wait()
			end
		end
		perEye[ei] = { eye_height = eh, visible_pairs = pairsVisible }
	end
	table.sort(longest, function(x, y)
		return x[1] > y[1]
	end)
	local top = {}
	for _, L in longest do
		local a, b = samples[L[2]].pos, samples[L[3]].pos
		local dup = false
		for _, t in top do
			local ta, tb = Vector3.new(t.a[1], t.a[2], t.a[3]), Vector3.new(t.b[1], t.b[2], t.b[3])
			if ((ta - a).Magnitude < 16 and (tb - b).Magnitude < 16) or ((ta - b).Magnitude < 16 and (tb - a).Magnitude < 16) then
				dup = true
				break
			end
		end
		if not dup then
			table.insert(top, { length = RLD.round(L[1], 1), a = RLD.v3(a), b = RLD.v3(b), over_limit = L[1] > limit })
		end
		if #top >= 10 then
			break
		end
	end
	-- spawns
	local spawnRows = {}
	for _, m in markers do
		if m.kind == "spawn" then
			local sp = Vector3.new(m.pos[1], m.pos[2], m.pos[3])
			local c, far, elevated, worst = 0, 0, 0, nil
			for i = 1, n do
				local p = samples[i].pos
				local d = (p - sp).Magnitude
				if d > 6 and d <= maxRange then
					rays += 1
					if RLD.clear(p + Vector3.new(0, eye, 0), sp + Vector3.new(0, chest, 0), sight) then
						c += 1
						if d > far then
							far, worst = d, p
						end
						if p.Y >= sp.Y + 6 then
							elevated += 1
						end
					end
				end
			end
			local direct = {}
			for _, o in markers do
				if o.kind == "spawn" and o ~= m and (m.team == nil or o.team ~= m.team) then
					local op = Vector3.new(o.pos[1], o.pos[2], o.pos[3])
					if (op - sp).Magnitude <= maxRange and RLD.clear(op + Vector3.new(0, eye, 0), sp + Vector3.new(0, chest, 0), sight) then
						table.insert(direct, { spawn = o.id, distance = RLD.round((op - sp).Magnitude, 1) })
					end
				end
			end
			table.insert(spawnRows, {
				id = m.id, team = m.team, pos = m.pos, path = m.path, visible_from_samples = c, visible_from_share = RLD.round(c / math.max(n, 1), 3),
				farthest_threat = RLD.round(far, 1), farthest_threat_pos = worst and RLD.v3(worst) or nil, elevated_overlooks = elevated,
				direct_line_to_enemy_spawns = direct,
			})
		end
	end
	-- compact per-sample layer: x, y, z, mean view, max view, exposure share, pitched max
	local pts = table.create(n)
	local expVals = table.create(n)
	for i, s in samples do
		local e = seenBy[i] / math.max(n - 1, 1)
		expVals[i] = e
		pts[i] = { RLD.round(s.pos.X, 1), RLD.round(s.pos.Y, 1), RLD.round(s.pos.Z, 1), RLD.round(mean[i], 1), RLD.round(maxd[i], 1), RLD.round(e, 3), RLD.round(up[i], 1) }
	end
	table.sort(expVals)
	local findings = {}
	for _, L in top do
		if L.over_limit then
			table.insert(findings, { type = "long_sightline", severity = L.length > 1.25 * limit and "major" or "minor", pos = L.a, title = string.format("Unbroken %.0f-stud sightline (limit %.0f)", L.length, limit), evidence = L, method = "engine-raycast" })
		end
	end
	for _, r in spawnRows do
		if #r.direct_line_to_enemy_spawns > 0 then
			table.insert(findings, { type = "spawn_sees_spawn", severity = "critical", pos = r.pos, title = "Spawn '" .. r.id .. "' has a direct line to an enemy spawn", evidence = r, method = "engine-raycast" })
		elseif r.visible_from_share >= 0.12 or r.elevated_overlooks > 0 then
			table.insert(findings, { type = "exposed_spawn", severity = r.visible_from_share >= 0.25 and "critical" or "major", pos = r.pos,
				title = string.format("Spawn '%s' is visible from %.0f%% of sampled positions (%d elevated)", r.id, r.visible_from_share * 100, r.elevated_overlooks), evidence = r, method = "engine-raycast" })
		end
	end
	return {
		method = "engine-raycast", root = root:GetFullName(), cell = cell, samples = n, rays = rays, seconds = RLD.round(os.clock() - t0, 2),
		standable_samples = #all, dropped_unreachable = dropped,
		sample_basis = dropped > 0 and "reachable on foot from a spawn" or "all standable surfaces (no spawn markers found, or nothing unreachable)",
		columns = { "x", "y", "z", "sight_mean", "sight_max", "exposure", "pitched_max" }, points = pts,
		longest = top, spawns = spawnRows, eye_heights = perEye, findings = findings,
		metrics = {
			["sight.longest"] = top[1] and top[1].length or 0,
			["sight.exposure_median"] = n > 0 and RLD.round(expVals[math.max(1, math.floor(n / 2))], 3) or 0,
			["sight.exposure_p90"] = n > 0 and RLD.round(expVals[math.max(1, math.floor(n * 0.9))], 3) or 0,
			["sight.over_limit_sightlines"] = #findings > 0 and (function()
				local c = 0
				for _, f in findings do
					if f.type == "long_sightline" then
						c += 1
					end
				end
				return c
			end)() or 0,
		},
		caveat = "Sampled at " .. cell .. "-stud spacing: thin gaps between samples can be missed. Geometric visibility only.",
	}
end

return RLD.emit("sightlines", RLD.cached("sightlines", compute))
