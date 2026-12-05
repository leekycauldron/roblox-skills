-- memory_monitor: looks for leaks by repeating a gameplay cycle and comparing measurements.
-- Instance counts are exact, so steady per-cycle growth there is reported as confirmed.
-- Memory totals are noisy (garbage collection, caches), so growth there is only "suspected".
-- Deeper profiling belongs to roblox-performance.
return function(import)
	local U = import("util")
	local Stats = game:GetService("Stats")
	local Players = game:GetService("Players")
	local M = {}

	local CONTAINERS = { "Workspace", "ReplicatedStorage", "ServerStorage", "ServerScriptService", "Lighting", "SoundService" }
	local TAGS = { "LuaHeap", "Instances", "Signals", "Script", "PhysicsParts" }

	function M.sample()
		local s = { memoryMb = Stats:GetTotalMemoryUsageMb(), instances = Stats.InstanceCount, containers = {}, tags = {}, names = {} }
		for _, name in CONTAINERS do
			local svc = game:GetService(name)
			local n = 0
			for _, d in svc:GetDescendants() do
				if not U.isKit(d) then
					n += 1
				end
			end
			s.containers[name] = n
			for _, child in svc:GetChildren() do
				if not Players:GetPlayerFromCharacter(child) and not U.isKit(child) then
					local key = name .. "." .. child.Name
					s.names[key] = (s.names[key] or 0) + 1 + #child:GetDescendants()
				end
			end
		end
		for _, tag in TAGS do
			local ok, v = pcall(function()
				return Stats:GetMemoryUsageMbForTag(Enum.DeveloperMemoryTag[tag])
			end)
			if ok then
				s.tags[tag] = v
			end
		end
		return s
	end

	-- samples: one per cycle (after a warm-up cycle). Returns counters that rose on every cycle.
	function M.growth(samples)
		local out = { confirmed = {}, suspected = {} }
		local n = #samples
		if n < 3 then
			return out
		end
		local function series(get)
			local values = {}
			for i, s in samples do
				values[i] = get(s) or 0
			end
			local rises = 0
			for i = 2, n do
				if values[i] > values[i - 1] then
					rises += 1
				end
			end
			return values, rises, values[n] - values[1]
		end
		for _, name in CONTAINERS do
			local values, rises, total = series(function(s)
				return s.containers[name]
			end)
			if rises == n - 1 and total >= n - 1 then
				local growing = {}
				for key in samples[n].names do
					local v, r, d = series(function(s)
						return s.names[key]
					end)
					if r >= n - 2 and d > 0 then
						table.insert(growing, { path = key, perCycle = d / (n - 1), counts = v })
					end
				end
				table.insert(out.confirmed, { container = name, counts = values, perCycle = total / (n - 1), growingChildren = growing })
			end
		end
		for _, tag in TAGS do
			local values, rises, total = series(function(s)
				return s.tags[tag]
			end)
			if rises == n - 1 and total / (n - 1) >= 0.5 then
				table.insert(out.suspected, { tag = tag, mb = values, mbPerCycle = total / (n - 1) })
			end
		end
		return out
	end

	local function report(t, growth, cycleName)
		for _, g in growth.confirmed do
			t.finding({ title = string.format("Leak: %s gains %.1f instances per %s", g.container, g.perCycle, cycleName), severityHint = "P2",
				confidence = "confirmed", system = "memory", evidence = g,
				recommendation = "Something created each " .. cycleName .. " is never destroyed. Destroy it when the character or player is removed." })
		end
		for _, g in growth.suspected do
			t.finding({ title = string.format("Memory tag %s rises %.2f MB per %s", g.tag, g.mbPerCycle, cycleName), severityHint = "P3",
				confidence = "suspected", system = "memory", evidence = g,
				recommendation = "May be cache growth or delayed garbage collection. Confirm with more cycles before treating it as a leak." })
		end
	end

	function M.register(R)
		R.suite("memory", function(s)
			s.test("respawn_growth", "Repeated respawns do not accumulate instances or memory", { timeout = 300 }, function(t, ctx)
				local p = ctx.player(1)
				t.truthy(ctx.waitForCharacter(p, 20), "player has no character")
				local cycles = ctx.options.memoryCycles or 5
				t.truthy(ctx.respawn(p), "warm-up respawn failed")
				ctx.settle(1.5)
				local samples = { M.sample() }
				for i = 1, cycles do
					t.truthy(ctx.respawn(p), "respawn " .. i .. " failed")
					ctx.settle(1.5)
					table.insert(samples, M.sample())
				end
				local first, last = samples[1], samples[#samples]
				t.note(string.format("instances %d -> %d, memory %.1f -> %.1f MB over %d respawns", first.instances, last.instances,
					first.memoryMb, last.memoryMb, cycles))
				report(t, M.growth(samples), "respawn")
			end)

			s.test("join_leave_growth", "Repeated join and leave does not accumulate instances or memory", { timeout = 420 }, function(t, ctx)
				local base = #ctx.players()
				local cycles = ctx.options.joinLeaveCycles or 4
				local function cycle()
					local before = ctx.players()
					local ok, why = ctx.ensurePlayers(base + 1)
					if not ok then
						t.blocked(why)
					end
					for _, p in ctx.players() do
						if not table.find(before, p) then
							ctx.waitForCharacter(p, 20)
							task.wait(1)
							if not ctx.client(p):leave() then
								t.blocked("client could not leave the test")
							end
						end
					end
					task.wait(2.5)
				end
				cycle()
				local samples = { M.sample() }
				for _ = 1, cycles do
					cycle()
					table.insert(samples, M.sample())
				end
				local first, last = samples[1], samples[#samples]
				t.note(string.format("instances %d -> %d, memory %.1f -> %.1f MB over %d join/leave cycles", first.instances, last.instances,
					first.memoryMb, last.memoryMb, cycles))
				report(t, M.growth(samples), "join/leave")
			end)
		end)
	end

	return M
end
