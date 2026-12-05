-- physics_tests: network ownership and, for racing games, checkpoint and lap logic.
-- Movement feel and track fairness belong to roblox-game-feel and roblox-level-design.
return function(import)
	local U = import("util")
	local Probe = import("state_probe")
	local Players = game:GetService("Players")
	local M = {}

	-- Move the character onto a part so the server's Touched handlers fire.
	local function touch(char, part, dwell)
		char:PivotTo(part.CFrame + Vector3.new(0, 3, 0))
		local root = char:FindFirstChild("HumanoidRootPart")
		if root then
			root.AssemblyLinearVelocity = Vector3.zero
		end
		task.wait(dwell or 0.5)
	end
	M.touch = touch

	function M.register(R)
		R.suite("physics", function(s)
			s.test("network_ownership", "Gameplay-critical parts are not simulated by clients (profile: serverAuthoritativePaths)", function(t, ctx)
				local critical = ctx.confirmed.serverAuthoritativePaths or {}
				local owned, unanchored = 0, 0
				local offenders = {}
				for _, d in workspace:GetDescendants() do
					if d:IsA("BasePart") and not d.Anchored then
						local model = d:FindFirstAncestorWhichIsA("Model")
						if model and Players:GetPlayerFromCharacter(model) then
							continue
						end
						unanchored += 1
						local ok, owner = pcall(d.GetNetworkOwner, d)
						if ok and owner then
							owned += 1
							local path = d:GetFullName()
							for _, prefix in critical do
								if path:sub(1, #prefix) == prefix and #offenders < 10 then
									table.insert(offenders, { part = path, owner = owner.Name })
								end
							end
						end
					end
				end
				t.note(string.format("%d unanchored non-character parts, %d currently simulated by a client", unanchored, owned))
				if #offenders > 0 then
					t.finding({ title = "A client has network ownership of server-authoritative parts", severityHint = "P1", confidence = "confirmed",
						system = "physics", evidence = offenders,
						recommendation = "Call SetNetworkOwner(nil) on parts whose position decides gameplay outcomes." })
				elseif #critical == 0 and owned > 0 then
					t.note("no serverAuthoritativePaths in the profile, so client-owned parts were counted but not judged")
				end
			end)

			s.test("checkpoint_sequence", "Laps count only when checkpoints are passed in order (profile: racing)", { timeout = 180 }, function(t, ctx)
				local racing = ctx.confirmed.racing
				if not racing or not racing.checkpoints or not racing.finish or not racing.lapKey then
					t.skip("no racing block (checkpoints, finish, lapKey) in the game profile")
				end
				local p = ctx.player(1)
				local char = ctx.waitForCharacter(p, 20)
				t.truthy(char, "player has no character")
				local cps = {}
				for i, path in racing.checkpoints do
					cps[i] = U.resolve(path)
					t.truthy(cps[i], "checkpoint not found: " .. path)
				end
				local finish = U.resolve(racing.finish)
				t.truthy(finish, "finish not found: " .. racing.finish)
				local start = racing.start and U.resolve(racing.start) or nil
				local function laps()
					return Probe.snapshot(p)[racing.lapKey] or 0
				end
				local function reset()
					if racing.resetRemote then
						ctx.client(p):fire(racing.resetRemote, racing.resetArgs or {})
					end
					if start then
						touch(char, start, 0.4)
					end
					task.wait(0.3)
				end
				local function run(order)
					reset()
					local before = laps()
					for _, part in order do
						touch(char, part, racing.dwell or 0.45)
					end
					task.wait(0.4)
					return laps() - before
				end
				local n = #cps
				local reversed, skipped, repeated = {}, {}, {}
				for i = n, 1, -1 do
					table.insert(reversed, cps[i])
				end
				table.insert(reversed, finish)
				for i = 1, n do
					if i ~= math.ceil(n / 2) then
						table.insert(skipped, cps[i])
					end
				end
				table.insert(skipped, finish)
				for _ = 1, n do
					table.insert(repeated, cps[1])
				end
				table.insert(repeated, finish)
				local cases = {
					{ "crossing the finish line without any checkpoint", { finish } },
					{ "skipping checkpoint " .. math.ceil(n / 2), skipped },
					{ "touching the first checkpoint " .. n .. " times", repeated },
				}
				if n >= 2 then
					table.insert(cases, { "passing checkpoints in reverse order", reversed })
				end
				for _, case in cases do
					local gained = run(case[2])
					if gained > 0 then
						t.finding({ title = "A lap is counted after " .. case[1], severityHint = "P1", confidence = "confirmed", system = "racing",
							evidence = { case = case[1], lapsGained = gained, lapKey = racing.lapKey },
							recommendation = "Track the next expected checkpoint per player on the server and count a lap only when every checkpoint was passed in order." })
					end
				end
				local valid = {}
				for i = 1, n do
					table.insert(valid, cps[i])
				end
				table.insert(valid, finish)
				local gained = run(valid)
				if gained ~= 1 then
					t.finding({ title = "A correct lap is not counted exactly once", severityHint = "P1", confidence = "confirmed", system = "racing",
						evidence = { lapsGained = gained, expected = 1 } })
				end
				local double = run({ finish })
				if double > 0 and gained == 1 then
					t.note("after a valid lap, touching the finish again counted " .. double .. " more lap(s); reported above as a skipped-checkpoint case")
				end
			end)
		end)
	end

	return M
end
