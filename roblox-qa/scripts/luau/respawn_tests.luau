-- respawn_tests: death and respawn. Detects duplicated GUIs and characters, state that
-- survives death, and remote handlers that multiply with each spawn.
return function(import)
	local U = import("util")
	local Monitor = import("runtime_monitor")
	local Probe = import("state_probe")
	local M = {}

	local function numericDeltas(changes)
		local out = {}
		for _, c in changes do
			if c.delta and c.delta ~= 0 then
				out[c.key] = c.delta
			end
		end
		return out
	end
	M.numericDeltas = numericDeltas

	function M.register(R)
		local Lifecycle = import("lifecycle_tests")
		R.suite("respawn", function(s)
			s.test("respawn_cycle", "Three deaths in a row leave GUIs, characters and state as they were", { timeout = 150 }, function(t, ctx)
				local p = ctx.player(1)
				t.truthy(p, "no player in the session")
				t.truthy(ctx.waitForCharacter(p, 20), "player has no character")
				ctx.settle(1)
				local client = ctx.client(p)
				local okGui, gui0 = client:gui()
				local base = Probe.snapshot(p)
				local mark = Monitor.mark()
				local cycles = ctx.options.respawnCycles or 3
				for i = 1, cycles do
					local char, why = ctx.respawn(p)
					t.truthy(char, "respawn " .. i .. " failed: " .. tostring(why))
					ctx.settle(1)
				end
				Lifecycle.reportErrors(t, Monitor.errorsSince(mark), "Script error during death or respawn", "respawn")

				local okGui2, gui1 = client:gui()
				if okGui and okGui2 then
					for name, after in gui1.screenGuis do
						local before = gui0.screenGuis[name]
						if before and after.count > before.count then
							t.finding({ title = "ScreenGui \"" .. name .. "\" is duplicated on respawn", severityHint = "P2", confidence = "confirmed",
								system = "ui", evidence = { before = before.count, afterRespawns = after.count, respawns = cycles },
								recommendation = "The GUI is cloned on each spawn while an earlier copy persists (ResetOnSpawn=false plus a manual clone, or a clone made in CharacterAdded)." })
						elseif before and after.descendants > before.descendants * 1.5 + 5 then
							t.finding({ title = "ScreenGui \"" .. name .. "\" grows on every respawn", severityHint = "P3", confidence = "suspected",
								system = "ui", evidence = { descendantsBefore = before.descendants, descendantsAfter = after.descendants, respawns = cycles } })
						end
					end
				else
					t.note("client GUI snapshot unavailable")
				end
				local okInfo, info = client:info()
				if okInfo and info.characterCount > 1 then
					t.finding({ title = "More than one character model exists for the player after respawning", severityHint = "P1", confidence = "confirmed",
						system = "respawn", evidence = info })
				end
				local changes = Probe.diff(base, Probe.snapshot(p))
				if #changes > 0 then
					local grew = {}
					for _, c in changes do
						if c.key:find("^backpack%.") and c.delta and c.delta > 0 then
							table.insert(grew, c)
						end
					end
					if #grew > 0 then
						t.finding({ title = "Tools are duplicated in the Backpack on respawn", severityHint = "P2", confidence = "confirmed",
							system = "inventory", evidence = grew })
					end
					t.finding({ title = "Player state differs after dying " .. cycles .. " times with no other input", severityHint = "P3", confidence = "info",
						system = "respawn", evidence = changes,
						recommendation = "Expected for death counters. Unexpected for speed, health, abilities or currency." })
				end
			end)

			s.test("temporary_state_reset", "Temporary effects are cleared by death (profile: temporaryState)", { timeout = 120 }, function(t, ctx)
				local specs = ctx.confirmed.temporaryState
				if not specs or #specs == 0 then
					t.skip("no temporaryState entries in the game profile")
				end
				local p = ctx.player(1)
				t.truthy(ctx.waitForCharacter(p, 20), "player has no character")
				for _, spec in specs do
					ctx.settle(0.5)
					local base = Probe.snapshot(p)
					local ok, res = ctx.client(p):fire(spec.trigger.remote, spec.trigger.args or {})
					t.truthy(ok and res.fired == 1, "could not fire trigger " .. tostring(spec.trigger.remote) .. ": " .. U.json(res))
					ctx.settle(spec.settle or 0.6)
					local during = Probe.snapshot(p)
					if during[spec.key] == base[spec.key] then
						t.note("trigger for " .. spec.key .. " had no observable effect; cannot test its reset")
						continue
					end
					local char, why = ctx.respawn(p)
					t.truthy(char, "respawn failed: " .. tostring(why))
					ctx.settle(1.5)
					local after = Probe.snapshot(p)
					if after[spec.key] ~= base[spec.key] then
						t.finding({ title = "Temporary effect survives respawn: " .. spec.key, severityHint = "P1", confidence = "confirmed",
							system = spec.system or "abilities",
							evidence = { key = spec.key, baseline = base[spec.key], whileActive = during[spec.key], afterRespawn = after[spec.key] },
							recommendation = "Clear the effect and its bookkeeping when the character dies or is removed, not only when its timer ends." })
					end
				end
			end)

			s.test("handler_multiplicity", "Remote handlers do not multiply across respawns (profile: remotes with validArgs)", { timeout = 180 }, function(t, ctx)
				local specs = {}
				for _, spec in ctx.confirmed.remotes or {} do
					if spec.validArgs and not spec.skip and not spec.idempotent and not spec.oncePerSession then
						table.insert(specs, spec)
					end
				end
				if #specs == 0 then
					t.skip("no remotes with validArgs in the game profile")
				end
				local p = ctx.player(1)
				t.truthy(ctx.waitForCharacter(p, 20), "player has no character")
				local client = ctx.client(p)
				local function measure(spec)
					ctx.settle(spec.cooldown and spec.cooldown + 0.2 or 0.3)
					local before = Probe.snapshot(p)
					client:fire(spec.path, spec.validArgs)
					ctx.settle(spec.settle or 0.5)
					return numericDeltas(Probe.diff(before, Probe.snapshot(p)))
				end
				-- three measurements with a respawn between each; an effect that grows every time
				-- means another listener was added per spawn
				local rounds = {}
				for round = 1, 3 do
					if round > 1 then
						t.truthy(ctx.respawn(p), "respawn failed")
						ctx.settle(1)
					end
					rounds[round] = {}
					for _, spec in specs do
						rounds[round][spec] = measure(spec)
					end
				end
				for _, spec in specs do
					for key, d1 in rounds[1][spec] do
						local d2, d3 = rounds[2][spec][key], rounds[3][spec][key]
						if d2 and d3 and math.abs(d2) > math.abs(d1) and math.abs(d3) > math.abs(d2) then
							t.finding({ title = "One request to " .. spec.path .. " has a larger effect after every respawn",
								severityHint = "P1", confidence = "confirmed", system = spec.system or "remotes",
								evidence = { key = key, effectPerRequest = { d1, d2, d3 }, respawnsBetweenMeasurements = 1, args = U.describeArgs(spec.validArgs) },
								recommendation = "A listener is connected on every spawn. Connect once, or disconnect the previous connection when the character is removed." })
						end
					end
				end
			end)
		end)
	end

	return M
end
