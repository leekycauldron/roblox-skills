-- lifecycle_tests: join, spawn, late join and leave. Generic: needs no game profile.
return function(import)
	local U = import("util")
	local Monitor = import("runtime_monitor")
	local Probe = import("state_probe")
	local Players = game:GetService("Players")
	local M = {}

	local function reportErrors(t, errors, title, system)
		local seen = {}
		for _, e in errors do
			local key = e.message
			if not seen[key] then
				seen[key] = true
				t.finding({
					title = title .. ": " .. e.message:sub(1, 120), severityHint = "P1", confidence = "confirmed", system = system,
					evidence = { message = e.message, trace = e.trace, script = e.script, atSeconds = e.t },
					recommendation = "Fix the cause at the reported line; do not wrap it in pcall to hide it.",
				})
			end
		end
	end
	M.reportErrors = reportErrors

	function M.register(R)
		R.suite("lifecycle", function(s)
			s.test("boot_errors", "Server and clients start without script errors", function(t, ctx)
				ctx.settle(1)
				local errors = Monitor.errorsSince(0)
				reportErrors(t, errors, "Script error during startup or first join", "startup")
				for _, p in ctx.players() do
					local ok, logs = ctx.client(p):logs(0)
					if ok then
						for _, g in logs.entries do
							if g.fromScript then
								t.finding({ title = "Client script error on " .. p.Name .. ": " .. g.message:sub(1, 120), severityHint = "P1",
									confidence = "confirmed", system = "startup", evidence = g })
							end
						end
					else
						t.note("client log unavailable for " .. p.Name .. ": " .. tostring(logs))
					end
				end
				local summary = Monitor.summary(0)
				for _, g in summary do
					if g.repeated then
						t.note(string.format("repeated %s x%d: %s", g.kind, g.count, g.message:sub(1, 160)))
					end
				end
			end)

			s.test("join_spawn", "Every player gets a living character at a safe position", function(t, ctx)
				if not Players.CharacterAutoLoads then
					t.note("CharacterAutoLoads is off; waiting for the game to spawn characters itself")
				end
				for _, p in ctx.players() do
					local char = ctx.waitForCharacter(p, 20)
					t.truthy(char, p.Name .. " has no living character 20s after joining")
					task.wait(1.5)
					local root = char:FindFirstChild("HumanoidRootPart")
					t.truthy(root and root.Parent, p.Name .. "'s character was removed right after spawning")
					t.truthy(root.Position.Y > workspace.FallenPartsDestroyHeight + 50,
						p.Name .. " is falling out of the world after spawn (y=" .. math.floor(root.Position.Y) .. ")")
					local ok, info = ctx.client(p):info()
					if ok then
						t.equal(info.characterCount, 1, p.Name .. " sees more than one character model for itself")
					end
				end
			end)

			s.test("late_join", "A player joining an existing server gets the same state as earlier players", { timeout = 90 }, function(t, ctx)
				local before = ctx.players()
				local reference = before[1] and Probe.snapshot(before[1]) or nil
				local mark = Monitor.mark()
				local ok, why = ctx.ensurePlayers(#before + 1)
				if not ok then
					t.blocked(why)
				end
				local newcomer
				for _, p in ctx.players() do
					if not table.find(before, p) then
						newcomer = p
					end
				end
				t.truthy(newcomer, "no new player appeared")
				t.truthy(ctx.waitForCharacter(newcomer, 20), "late joiner " .. newcomer.Name .. " never got a character")
				ctx.settle(2)
				reportErrors(t, Monitor.errorsSince(mark), "Script error when a player joins an existing server", "join")
				if reference then
					local snap = Probe.snapshot(newcomer)
					local missing = {}
					for key in reference do
						if snap[key] == nil and not key:find("^char%.attr") and not key:find("^datastore") and not key:find("^equipped")
							and not key:find("^backpack") then
							table.insert(missing, key)
						end
					end
					if #missing > 0 then
						table.sort(missing)
						t.finding({ title = "Late joiner is missing state that earlier players have", severityHint = "P2", confidence = "suspected",
							system = "join", evidence = { player = newcomer.Name, missingKeys = missing },
							recommendation = "Check that per-player setup runs for players who join after the server has started (and for players already present when the script starts)." })
					end
				end
			end)

			s.test("leave_cleanup", "A player leaving mid-session causes no errors and leaves nothing behind", { players = 2, timeout = 90 }, function(t, ctx)
				local list = ctx.players()
				local leaver = list[#list]
				local name = leaver.Name
				t.truthy(ctx.waitForCharacter(leaver, 20), "leaver never spawned")
				local mark = Monitor.mark()
				local left, res = ctx.client(leaver):leave()
				if not left then
					t.blocked("client could not leave the test: " .. U.json(res))
				end
				ctx.settle(3)
				reportErrors(t, Monitor.errorsSince(mark), "Script error after a player left", "leave")
				local leftovers = {}
				for _, d in workspace:GetDescendants() do
					if d:IsA("Model") and d.Name == name and d:FindFirstChildOfClass("Humanoid") then
						table.insert(leftovers, d:GetFullName())
					end
				end
				if #leftovers > 0 then
					t.finding({ title = "Character model remains in Workspace after its player left", severityHint = "P2", confidence = "confirmed",
						system = "leave", evidence = { player = name, models = leftovers } })
				end
				t.note("Rejoining as the same user is not possible in a Studio multi-client test; persistence across a rejoin is covered by the datastore suite with a mock store.")
				ctx.ensurePlayers(#list)
			end)
		end)
	end

	return M
end
