-- state_machine_tests: softlock and recovery checks for round / match state machines declared
-- in the game profile: stateMachines = { { name, path, attribute?, maxDwellSeconds, maxDwell = {State=sec},
-- minPlayers?, restStates = {...}, transitions = { A = {"B","C"} } } }
return function(import)
	local U = import("util")
	local Monitor = import("runtime_monitor")
	local Players = game:GetService("Players")
	local M = {}

	local function reader(machine)
		local inst = U.resolve(machine.path)
		if not inst then
			return nil, "state holder not found: " .. tostring(machine.path)
		end
		return function()
			if machine.attribute then
				return tostring(inst:GetAttribute(machine.attribute))
			end
			local ok, v = pcall(function()
				return (inst :: any).Value
			end)
			return ok and tostring(v) or "?"
		end
	end

	local function limit(machine, state)
		return (machine.maxDwell and machine.maxDwell[state]) or machine.maxDwellSeconds or 60
	end

	local function isRest(machine, state)
		return machine.restStates and table.find(machine.restStates, state) ~= nil
	end

	-- Watch until `stop(state, transitions)` is true, a non-rest state outlives its limit, or
	-- `seconds` pass. Returns transitions, the stuck record (or nil) and the last state.
	local function watch(machine, read, seconds, stop)
		local transitions = {}
		local state, since = read(), os.clock()
		local t0 = os.clock()
		while os.clock() - t0 < seconds do
			task.wait(0.1)
			local now = read()
			if now ~= state then
				table.insert(transitions, { from = state, to = now, afterSeconds = math.floor((os.clock() - since) * 10) / 10 })
				state, since = now, os.clock()
			end
			if stop and stop(state, transitions) then
				return transitions, nil, state
			end
			if not isRest(machine, state) and os.clock() - since > limit(machine, state) + 1 then
				return transitions, { state = state, seconds = math.floor(os.clock() - since), limit = limit(machine, state) }, state
			end
		end
		return transitions, nil, state
	end

	function M.register(R)
		R.suite("state", function(s)
			s.test("progresses", "Each state machine keeps moving and uses only allowed transitions (profile: stateMachines)", { timeout = 300 }, function(t, ctx)
				local machines = ctx.confirmed.stateMachines
				if not machines or #machines == 0 then
					t.skip("no stateMachines in the game profile")
				end
				for _, machine in machines do
					local read, why = reader(machine)
					t.truthy(read, why)
					local need = machine.minPlayers or 1
					local ok, whyP = ctx.ensurePlayers(need)
					if not ok then
						t.blocked(whyP)
					end
					local observe = machine.observeSeconds or math.min(120, limit(machine, read()) * 3)
					local transitions, stuck = watch(machine, read, observe)
					t.note(machine.name .. ": " .. #transitions .. " transitions in " .. observe .. "s, players=" .. #Players:GetPlayers())
					if stuck then
						t.finding({ title = "Softlock: \"" .. machine.name .. "\" stays in " .. stuck.state, severityHint = "P0", confidence = "confirmed",
							system = "rounds", evidence = { stuck = stuck, players = #Players:GetPlayers(), transitionsBefore = transitions },
							recommendation = "Give every state an exit that does not depend on player input: a timer, and a re-check when players leave or die." })
					elseif #transitions == 0 then
						t.note(machine.name .. ": no transition observed; the machine stayed in rest state " .. read())
					end
					for _, tr in transitions do
						local allowed = machine.transitions and machine.transitions[tr.from]
						if allowed and not table.find(allowed, tr.to) then
							t.finding({ title = "Invalid transition in \"" .. machine.name .. "\": " .. tr.from .. " -> " .. tr.to, severityHint = "P1",
								confidence = "confirmed", system = "rounds", evidence = tr })
						end
					end
				end
			end)

			s.test("leave_during_active_state", "A player leaving at the start of a state does not strand the machine (profile: stateMachines)",
				{ timeout = 420, players = 2 }, function(t, ctx)
				local machines = ctx.confirmed.stateMachines
				if not machines or #machines == 0 then
					t.skip("no stateMachines in the game profile")
				end
				for _, machine in machines do
					local read, why = reader(machine)
					t.truthy(read, why)
					local need = math.max(2, machine.minPlayers or 2)
					local tested = {}
					-- one leave per distinct non-rest state, at the moment the state is entered
					for round = 1, machine.leaveRounds or 2 do
						local ok, whyP = ctx.ensurePlayers(need)
						if not ok then
							t.blocked(whyP)
						end
						local _, stuckEarly, state = watch(machine, read, machine.reachSeconds or 90, function(st, trs)
							return #trs > 0 and not isRest(machine, st) and not tested[st]
						end)
						if stuckEarly then
							t.finding({ title = "Softlock: \"" .. machine.name .. "\" stays in " .. stuckEarly.state .. " with " .. need .. " players",
								severityHint = "P0", confidence = "confirmed", system = "rounds", evidence = stuckEarly })
							break
						end
						if isRest(machine, state) or tested[state] then
							if round == 1 then
								t.note(machine.name .. ": never entered an active state within the wait; leave test not run")
							end
							break
						end
						tested[state] = true
						local list = ctx.players()
						local leaver = list[#list]
						local mark = Monitor.mark()
						if not ctx.client(leaver):leave() then
							t.blocked("client could not leave the test")
						end
						-- the machine must get back to a rest state without any state outliving its limit
						local transitions, stuck = watch(machine, read, machine.recoverSeconds or 120, function(st, trs)
							return #trs > 0 and isRest(machine, st)
						end)
						t.note(string.format("%s: %s left on entering %s; %d transitions afterwards%s", machine.name, leaver.Name, state, #transitions,
							stuck and (", stuck in " .. stuck.state) or ""))
						if stuck then
							t.finding({ title = "Softlock: \"" .. machine.name .. "\" is stuck in " .. stuck.state .. " after a player left during " .. state,
								severityHint = "P0", confidence = "confirmed", system = "rounds",
								evidence = { stuckIn = stuck.state, secondsInState = stuck.seconds, limitSeconds = stuck.limit, playerWhoLeft = leaver.Name,
									leftDuring = state, playersRemaining = #Players:GetPlayers(), transitionsAfterLeave = transitions },
								recommendation = "Something waits on the departed player. Skip players whose Parent is nil, never wait on a per-player signal without a timeout, and give the state a maximum duration." })
						end
						local errs = Monitor.errorsSince(mark)
						for _, e in errs do
							if e.message:find(leaver.Name, 1, true) or (e.trace and tostring(e.script):lower():find("round", 1, true)) then
								t.finding({ title = "Script error after a player left during " .. state .. ": " .. e.message:sub(1, 100), severityHint = "P1",
									confidence = "confirmed", system = "rounds", evidence = e })
								break
							end
						end
						if stuck then
							-- recovery: with players restored, does the machine move again?
							ctx.ensurePlayers(need)
							local after = read()
							local tr2 = watch(machine, read, limit(machine, after) * 2 + 5, function(st)
								return st ~= after
							end)
							t.note(machine.name .. (#tr2 > 0 and ": recovered after players rejoined" or ": did not recover after players rejoined"))
							break
						end
					end
				end
			end)
		end)
	end

	return M
end
