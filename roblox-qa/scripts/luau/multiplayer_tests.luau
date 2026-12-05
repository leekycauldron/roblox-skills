-- multiplayer_tests: real multi-client scenarios (StudioTestService clients, up to 8).
-- Every test here needs at least two connected clients; with fewer it reports "blocked".
return function(import)
	local U = import("util")
	local Monitor = import("runtime_monitor")
	local Probe = import("state_probe")
	local Players = game:GetService("Players")
	local Teams = game:GetService("Teams")
	local M = {}

	function M.register(R)
		local Lifecycle = import("lifecycle_tests")
		R.suite("multiplayer", { players = 2 }, function(s)
			s.test("simultaneous_join", "Several players joining at once all spawn, without errors", { timeout = 150 }, function(t, ctx)
				local before = ctx.players()
				local add = math.min(ctx.options.joinBurst or 2, 8 - #before)
				if add < 1 then
					t.blocked("the session already has 8 clients, the Studio limit")
				end
				local mark = Monitor.mark()
				local ok, why = ctx.ensurePlayers(#before + add)
				if not ok then
					t.blocked(why)
				end
				local positions = {}
				for _, p in ctx.players() do
					if not table.find(before, p) then
						local char = ctx.waitForCharacter(p, 25)
						t.truthy(char, p.Name .. " joined in a burst and never got a character")
						table.insert(positions, char.HumanoidRootPart.Position)
					end
				end
				ctx.settle(2)
				Lifecycle.reportErrors(t, Monitor.errorsSince(mark), "Script error when players join simultaneously", "join")
				local teams = {}
				for _, team in Teams:GetChildren() do
					if team:IsA("Team") and team.AutoAssignable then
						table.insert(teams, team)
					end
				end
				if #teams >= 2 then
					local lo, hi = math.huge, 0
					local counts = {}
					for _, team in teams do
						local n = #team:GetPlayers()
						counts[team.Name] = n
						lo, hi = math.min(lo, n), math.max(hi, n)
					end
					if hi - lo > 1 then
						t.finding({ title = "Teams are unbalanced after simultaneous joins", severityHint = "P2", confidence = "suspected",
							system = "teams", evidence = counts })
					end
				end
				t.note("players now: " .. #ctx.players())
			end)

			s.test("concurrent_same_action", "Two players doing the same action at the same moment keeps state consistent (profile: remotes)", { timeout = 240 }, function(t, ctx)
				local specs = {}
				for _, spec in ctx.confirmed.remotes or {} do
					if spec.validArgs and not spec.skip and spec.class ~= "RemoteFunction" then
						table.insert(specs, spec)
					end
				end
				if #specs == 0 then
					t.skip("no remotes with validArgs in the game profile")
				end
				local a, b = ctx.player(1), ctx.player(2)
				local currencies = ctx.currencies()
				for _, spec in specs do
					ctx.settle((spec.cooldown or 0) + 0.3)
					local sa, sb = Probe.snapshot(a), Probe.snapshot(b)
					local mark = Monitor.mark()
					task.spawn(function()
						ctx.client(a):fire(spec.path, spec.validArgs, 1)
					end)
					ctx.client(b):fire(spec.path, spec.validArgs, 1)
					ctx.settle((spec.settle or 0.5) + 0.3)
					local da, db = Probe.diff(sa, Probe.snapshot(a)), Probe.diff(sb, Probe.snapshot(b))
					local gainedA, gainedB = #da > 0, #db > 0
					if spec.exclusive and gainedA and gainedB then
						t.finding({ title = "Both players obtained an exclusive result from " .. spec.path, severityHint = "P1", confidence = "confirmed",
							system = spec.system or "multiplayer", evidence = { [a.Name] = da, [b.Name] = db },
							recommendation = "Claim the shared object on the server before any yield so the second request sees it as taken." })
					end
					for _, p in { a, b } do
						for _, v in Probe.violations(Probe.snapshot(p), currencies) do
							t.finding({ title = "Concurrent " .. spec.path .. " leaves " .. v.key .. " at an impossible value", severityHint = "P0",
								confidence = "confirmed", system = spec.system or "multiplayer", evidence = { player = p.Name, key = v.key, value = v.value } })
						end
					end
					Lifecycle.reportErrors(t, Monitor.errorsSince(mark), "Script error under concurrent " .. spec.path, spec.system or "multiplayer")
				end
			end)

			s.test("simultaneous_leave", "Several players leaving in the same moment causes no errors", { timeout = 150 }, function(t, ctx)
				ctx.settle(2) -- let clients requested by earlier tests finish connecting
				local base = ctx.players()
				local ok, why = ctx.ensurePlayers(math.min(8, #base + 2))
				if not ok then
					t.blocked(why)
				end
				local leavers = {}
				for _, p in ctx.players() do
					if not table.find(base, p) then
						table.insert(leavers, p)
					end
				end
				if #leavers == 0 then
					t.blocked("could not add extra clients to leave")
				end
				for _, p in leavers do
					ctx.waitForCharacter(p, 20)
				end
				local mark = Monitor.mark()
				for _, p in leavers do
					task.spawn(function()
						ctx.client(p):leave()
					end)
				end
				U.waitFor(function()
					for _, p in leavers do
						if p.Parent then
							return false
						end
					end
					return true
				end, 15)
				ctx.settle(3)
				Lifecycle.reportErrors(t, Monitor.errorsSince(mark), "Script error when players leave simultaneously", "leave")
				-- judge the leavers themselves: the total can include a client that connected late
				local stuck = {}
				for _, p in leavers do
					if p.Parent then
						table.insert(stuck, p.Name)
					end
				end
				t.equal(#stuck, 0, "clients still connected after leaving (" .. table.concat(stuck, ", ") .. ")")
				local leftovers = {}
				for _, p in leavers do
					for _, d in workspace:GetDescendants() do
						if d:IsA("Model") and d.Name == p.Name and d:FindFirstChildOfClass("Humanoid") then
							table.insert(leftovers, d:GetFullName())
						end
					end
				end
				if #leftovers > 0 then
					t.finding({ title = "Character models remain after players left simultaneously", severityHint = "P2", confidence = "confirmed",
						system = "leave", evidence = leftovers })
				end
			end)

			s.test("full_server", "The server works at MaxPlayers", { timeout = 240 }, function(t, ctx)
				local max = Players.MaxPlayers
				if max > 8 then
					R.limitation("MaxPlayers is " .. max .. "; Studio multi-client tests stop at 8 clients, so a full server was not tested")
					t.blocked("MaxPlayers (" .. max .. ") exceeds the 8-client Studio limit")
				end
				local mark = Monitor.mark()
				local ok, why = ctx.ensurePlayers(max)
				if not ok then
					t.blocked(why)
				end
				for _, p in ctx.players() do
					t.truthy(ctx.waitForCharacter(p, 25), p.Name .. " has no character on a full server")
				end
				ctx.settle(2)
				Lifecycle.reportErrors(t, Monitor.errorsSince(mark), "Script error on a full server", "capacity")
			end)
		end)
	end

	return M
end
