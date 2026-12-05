--[[ movement_audit: measure how the character actually moves.
Datamodel: Client, during a playtest. Does not change the place.

mode = "drive"   The tool steers the local character itself (Humanoid:Move and
                 Humanoid.Jump) through a fixed routine: accelerate, stop,
                 reverse, standing jumps, running jump, air control. Needs
                 about 50 studs of clear flat ground ahead of the character.
                 Works for Humanoid-driven characters. For about 15 seconds the
                 player's own movement input is overridden.
mode = "observe" The tool only records for CONFIG.duration seconds while
                 something else moves the character: a person playing, or the
                 agent sending keys with the Studio MCP keyboard tool. Use this
                 for custom controllers, vehicles, dashes and sprint.
                 action = "start" / "stop" splits it across two calls.

The numbers are measurements, not verdicts: whether 0.1 s or 0.6 s to top speed
is right depends on the intended feel. Only run-to-run inconsistency and slow
input response are flagged here; targets come from the feel profile.
]]
local CONFIG = {
	print = false,
	mode = "drive",
	action = "run", -- observe mode only: "run", "start" or "stop"
	duration = 10, -- observe mode: seconds to record
	runSeconds = 2.5, -- drive mode: length of the acceleration run
	jumps = 5, -- drive mode: standing jumps to compare
}

--#region prelude
-- Shared helpers. Source of truth: scripts/_prelude.luau. Copied into every
-- tool by scripts/sync_embeds.py; edit it there, never in a tool file.
local HttpService = game:GetService("HttpService")
local RunService = game:GetService("RunService")
local GF = {}

-- When the tool is loaded through the bridge (loadstring(source)(overrides)),
-- the table passed in overrides CONFIG. Pasted directly, there is nothing to apply.
local OVERRIDES = ...
if type(OVERRIDES) == "table" then
	for key, value in OVERRIDES do
		CONFIG[key] = value
	end
end

function GF.round(n, places)
	if type(n) ~= "number" or n ~= n or n == math.huge or n == -math.huge then
		return nil
	end
	local m = 10 ^ (places or 2)
	return math.floor(n * m + 0.5) / m
end

-- n, min, max, mean, median, p95, p99, stdev of a list of numbers (nil when empty).
function GF.stats(values)
	local n = #values
	if n == 0 then
		return nil
	end
	local sorted = table.clone(values)
	table.sort(sorted)
	local sum = 0
	for _, v in sorted do
		sum += v
	end
	local mean = sum / n
	local var = 0
	for _, v in sorted do
		var += (v - mean) ^ 2
	end
	local function pct(p)
		local k = (n - 1) * p + 1
		local lo = math.floor(k)
		local hi = math.min(n, lo + 1)
		return sorted[lo] + (sorted[hi] - sorted[lo]) * (k - lo)
	end
	return { n = n, min = sorted[1], max = sorted[n], mean = mean, median = pct(0.5), p95 = pct(0.95), p99 = pct(0.99), stdev = math.sqrt(var / n) }
end

function GF.median(values)
	local s = GF.stats(values)
	return s and s.median or nil
end

-- Evenly thin two parallel lists to at most maxPoints, rounded for transport.
function GF.downsample(xs, ys, maxPoints)
	local n = math.min(#xs, #ys)
	local ox, oy = {}, {}
	if n == 0 then
		return ox, oy
	end
	local step = math.max(1, n / maxPoints)
	local i = 1
	while math.floor(i + 0.5) <= n do
		local k = math.floor(i + 0.5)
		table.insert(ox, GF.round(xs[k], 3) or 0)
		table.insert(oy, GF.round(ys[k], 3) or 0)
		i += step
	end
	return ox, oy
end

function GF.datamodel()
	if not RunService:IsRunning() then
		return "Edit"
	end
	return RunService:IsClient() and "Client" or "Server"
end

function GF.path(inst)
	local ok, name = pcall(function()
		return inst:GetFullName()
	end)
	return ok and name or "?"
end

function GF.get(inst, property)
	local ok, value = pcall(function()
		return inst[property]
	end)
	if ok then
		return value
	end
	return nil
end

-- Script source, or nil when this context is not allowed to read it.
function GF.source(inst)
	local src = GF.get(inst, "Source")
	if type(src) == "string" and src ~= "" then
		return src
	end
	local ok, edited = pcall(function()
		return game:GetService("ScriptEditorService"):GetEditorSource(inst)
	end)
	if ok and type(edited) == "string" and edited ~= "" then
		return edited
	end
	return nil
end

GF.ROOTS = { "Workspace", "ReplicatedFirst", "ReplicatedStorage", "ServerScriptService", "ServerStorage", "StarterGui", "StarterPack", "StarterPlayer", "SoundService", "Lighting" }

-- Visit every descendant of the named services, yielding now and then so a
-- large place does not freeze Studio.
function GF.each(rootNames, fn)
	local count = 0
	for _, name in rootNames do
		local ok, service = pcall(function()
			return game:GetService(name)
		end)
		if ok and service then
			for _, inst in service:GetDescendants() do
				count += 1
				if count % 5000 == 0 then
					task.wait()
				end
				fn(inst, name)
			end
		end
	end
	return count
end

-- Result builder. Every tool returns R.finish(): one JSON string shaped like
-- 'tool_result' in schemas/audit_results.json.
function GF.new(tool, mode, config)
	local result = { tool = tool, version = 1, ok = true, datamodel = GF.datamodel(), mode = mode, config = config, metrics = {}, info = {}, findings = {}, series = {}, limitations = {} }
	local R = { result = result }
	function R.metric(key, value, places)
		if type(value) == "number" then
			value = GF.round(value, places or 2)
		end
		result.metrics[key] = value
	end
	function R.info(key, value)
		result.info[key] = value
	end
	function R.finding(f)
		f.confidence = f.confidence or "medium"
		f.basis = f.basis or "measured"
		table.insert(result.findings, f)
	end
	function R.line(name, title, xlabel, ylabel, xs, ys)
		local dx, dy = GF.downsample(xs, ys, 90)
		if #dx > 1 then
			result.series[name] = { kind = "line", title = title, xlabel = xlabel, ylabel = ylabel, x = dx, y = dy }
		end
	end
	function R.hist(name, title, xlabel, values)
		local out = {}
		local step = math.max(1, #values / 300)
		local i = 1
		while math.floor(i + 0.5) <= #values do
			table.insert(out, GF.round(values[math.floor(i + 0.5)], 2) or 0)
			i += step
		end
		if #out > 1 then
			result.series[name] = { kind = "hist", title = title, xlabel = xlabel, values = out }
		end
	end
	function R.timeline(name, title, xlabel, events)
		local out = {}
		for i = 1, math.min(#events, 160) do
			local e = events[i]
			table.insert(out, { t = GF.round(e.t, 3), t2 = e.t2 and GF.round(e.t2, 3) or nil, lane = e.lane, label = e.label })
		end
		if #out > 0 then
			result.series[name] = { kind = "timeline", title = title, xlabel = xlabel, events = out }
		end
	end
	function R.limit(text)
		table.insert(result.limitations, text)
	end
	function R.fail(message)
		result.ok = false
		result.error = message
	end
	function R.finish()
		local ok, json = pcall(function()
			return HttpService:JSONEncode(result)
		end)
		if not ok then
			json = HttpService:JSONEncode({ tool = tool, version = 1, ok = false, error = "could not encode result: " .. tostring(json), metrics = {}, findings = {} })
		end
		if config and config.print then
			print("GAMEFEEL_RESULT " .. json)
		end
		return json
	end
	-- Guard: returns true when the tool may continue in this datamodel.
	function R.requires(...)
		local here = result.datamodel
		for _, wanted in { ... } do
			if wanted == here then
				return true
			end
		end
		R.fail(tool .. " must run in the " .. table.concat({ ... }, " or ") .. " datamodel (start a playtest first); this call ran in " .. here .. ".")
		return false
	end
	return R
end

-- Local player's character once it is fully spawned: character, humanoid, root, player.
function GF.character(timeout)
	local player = game:GetService("Players").LocalPlayer
	if not player then
		return nil
	end
	local started = os.clock()
	while true do
		local character = player.Character
		if character and character.Parent then
			local humanoid = character:FindFirstChildOfClass("Humanoid")
			local root = character:FindFirstChild("HumanoidRootPart")
			if humanoid and root and humanoid.Health > 0 then
				return character, humanoid, root, player
			end
		end
		if os.clock() - started > (timeout or 10) then
			return nil
		end
		task.wait(0.1)
	end
end

-- Recorder lifecycle shared by the tools that observe play over time.
--   action "run":   record for config.duration seconds, then return the result.
--   action "start": begin recording and return at once; play, then call again with
--   action "stop":  to end the recording and get the result.
-- Recording state lives in a BindableFunction inside the running playtest, so
-- nothing is written to the place file.
function GF.record(tool, config, begin)
	local store = game:GetService("ReplicatedStorage")
	local key = "__GameFeel_" .. tool
	local existing = store:FindFirstChild(key)
	local function plain(tbl)
		return HttpService:JSONEncode(tbl)
	end
	if GF.datamodel() == "Edit" then
		return plain({ tool = tool, version = 1, ok = false, error = tool .. " records live play; start a playtest and run it in the Client or Server datamodel.", metrics = {}, findings = {} })
	end
	if config.action == "stop" then
		if not existing then
			return plain({ tool = tool, version = 1, ok = false, error = "no recording in progress; call with action = 'start' first.", metrics = {}, findings = {} })
		end
		local ok, json = pcall(function()
			return existing:Invoke()
		end)
		existing:Destroy()
		if ok then
			return json
		end
		return plain({ tool = tool, version = 1, ok = false, error = "recording failed: " .. tostring(json), metrics = {}, findings = {} })
	end
	if existing then
		pcall(function()
			existing:Invoke()
		end)
		existing:Destroy()
	end
	local finish = begin()
	if type(finish) ~= "function" then
		return finish -- begin() already produced a failure result
	end
	if config.action == "start" then
		local fn = Instance.new("BindableFunction")
		fn.Name = key
		fn.OnInvoke = finish
		fn.Parent = store
		return plain({ tool = tool, version = 1, ok = true, started = true, note = "recording; call again with action = 'stop' to collect the result", metrics = {}, findings = {} })
	end
	task.wait(config.duration or 10)
	return finish()
end
--#endregion

local TOOL = "movement_audit"

local function begin()
	local R = GF.new(TOOL, CONFIG.mode, CONFIG)
	if not R.requires("Client") then
		return R.finish()
	end
	local character, humanoid, root = GF.character(10)
	if not character then
		R.fail("No live character for the local player.")
		return R.finish()
	end

	-- Humanoid.FloorMaterial lags takeoff by several frames, so airborne is read
	-- from the humanoid state first.
	local function airborne()
		local state = humanoid:GetState()
		return state == Enum.HumanoidStateType.Freefall or state == Enum.HumanoidStateType.Jumping or humanoid.FloorMaterial == Enum.Material.Air
	end

	-- Sampling: one row per simulation step.
	local samples = {}
	local t0 = os.clock()
	local phase = "idle"
	local sampler = RunService.Heartbeat:Connect(function()
		local v = root.AssemblyLinearVelocity
		local p = root.Position
		table.insert(samples, {
			t = os.clock() - t0,
			x = p.X,
			y = p.Y,
			z = p.Z,
			speed = Vector3.new(v.X, 0, v.Z).Magnitude,
			vy = v.Y,
			air = airborne(),
			move = humanoid.MoveDirection.Magnitude > 0.05,
			phase = phase,
		})
	end)

	-- Drive routine ----------------------------------------------------------
	local marks = {}
	local blocked = false
	local function drive()
		local direction = Vector3.zero
		local wantJump = false
		local forward = Vector3.new(root.CFrame.LookVector.X, 0, root.CFrame.LookVector.Z).Unit
		-- The default control script calls Move every frame at Input priority with
		-- the player's (idle) input; binding just after it makes this routine win.
		local bindName = "__GameFeelDrive"
		RunService:BindToRenderStep(bindName, Enum.RenderPriority.Input.Value + 1, function()
			humanoid:Move(direction, false)
			if wantJump then
				humanoid.Jump = true
			end
		end)
		local function settle(maxSeconds)
			direction = Vector3.zero
			local started = os.clock()
			while os.clock() - started < maxSeconds do
				RunService.Heartbeat:Wait()
				if root.AssemblyLinearVelocity.Magnitude < 0.3 and not airborne() and os.clock() - started > 0.3 then
					break
				end
			end
		end
		local function jump(maxSeconds)
			wantJump = true
			local started = os.clock()
			while not airborne() and os.clock() - started < 0.5 do
				RunService.Heartbeat:Wait()
			end
			wantJump = false
			while airborne() and os.clock() - started < maxSeconds do
				RunService.Heartbeat:Wait()
			end
		end
		local ok, err = pcall(function()
			settle(1.5)
			phase = "accel"
			marks.accel = os.clock() - t0
			direction = forward
			task.wait(CONFIG.runSeconds)
			phase = "stop"
			marks.stop = os.clock() - t0
			settle(3)

			phase = "reverse_run" -- head back toward the start
			direction = -forward
			task.wait(1.4)
			phase = "reverse"
			marks.reverse = os.clock() - t0
			direction = forward
			task.wait(1.4)
			phase = "idle"
			settle(3)

			for index = 1, CONFIG.jumps do
				phase = "jump"
				jump(4)
				phase = "idle"
				settle(1.5)
			end

			phase = "runjump_run"
			direction = -forward
			task.wait(1.2)
			phase = "runjump"
			jump(4)
			phase = "idle"
			settle(3)

			phase = "aircontrol"
			marks.airJump = os.clock() - t0
			wantJump = true
			local started = os.clock()
			while not airborne() and os.clock() - started < 0.5 do
				RunService.Heartbeat:Wait()
			end
			wantJump = false
			direction = forward -- push only once airborne
			while airborne() and os.clock() - started < 4 do
				RunService.Heartbeat:Wait()
			end
			marks.airLand = os.clock() - t0
			phase = "idle"
			settle(2)
		end)
		RunService:UnbindFromRenderStep(bindName)
		humanoid:Move(Vector3.zero, false)
		if not ok then
			R.limit("Drive routine stopped early: " .. tostring(err))
		end
	end

	-- Analysis ---------------------------------------------------------------
	local function finish()
		sampler:Disconnect()
		local n = #samples
		if n < 30 then
			R.fail("Too few samples recorded.")
			return R.finish()
		end
		R.metric("walk_speed_setting", humanoid.WalkSpeed)
		R.metric("samples", n)
		R.metric("recorded_s", samples[n].t)

		-- Top ground speed: 95th percentile of speed while grounded and moving.
		local moving = {}
		for _, s in samples do
			if not s.air and s.speed > 1 then
				table.insert(moving, s.speed)
			end
		end
		local movingStats = GF.stats(moving)
		if not movingStats then
			R.fail(CONFIG.mode == "drive" and "The character never moved under Humanoid:Move. This game probably uses a custom controller: use mode = 'observe' and drive it with real input." or "The character never moved during the recording.")
			return R.finish()
		end
		local top = movingStats.p95
		R.metric("max_speed_studs_s", top)
		if CONFIG.mode == "drive" and top < humanoid.WalkSpeed * 0.6 then
			blocked = true
			R.limit(string.format("Top speed %.1f is far below WalkSpeed %.1f: the run was probably blocked by geometry or the controller overrides Humanoid movement. Timings from this run are unreliable.", top, humanoid.WalkSpeed))
		end

		-- Episodes found from the samples themselves, so both modes share this code.
		local accelTimes, inputDelays, stopTimes, stopDistances = {}, {}, {}, {}
		local accelSeries
		local i = 2
		while i <= n do
			local s, prev = samples[i], samples[i - 1]
			-- Start of movement: speed crosses 0.5 from rest, on the ground.
			if not s.air and prev.speed < 0.5 and s.speed >= 0.5 then
				local startT = prev.t
				-- Input onset: the first sample (looking back up to 0.4 s) where MoveDirection became non-zero.
				local inputT
				for k = i, math.max(2, i - 40), -1 do
					if samples[k].move and not samples[k - 1].move then
						inputT = samples[k].t
						break
					end
					if s.t - samples[k].t > 0.4 then
						break
					end
				end
				for k = i, n do
					local c = samples[k]
					if c.air or (c.speed < 0.5 and c.t - startT > 0.2) then
						break
					end
					if c.speed >= top * 0.9 then
						table.insert(accelTimes, c.t - (inputT or startT))
						if inputT then
							table.insert(inputDelays, math.max(0, (s.t - inputT) * 1000))
						end
						if not accelSeries then
							accelSeries = { from = math.max(1, i - 5), to = math.min(n, k + 20) }
						end
						break
					end
				end
			end
			-- Stop: input released (or, without input data, speed starts falling from near top) until rest.
			local released = prev.move and not s.move
			if released and not s.air and prev.speed >= top * 0.8 then
				local px, pz = s.x, s.z
				local distance = 0
				for k = i + 1, n do
					local c = samples[k]
					if c.air or c.move then
						break
					end
					distance += math.sqrt((c.x - px) ^ 2 + (c.z - pz) ^ 2)
					px, pz = c.x, c.z
					if c.speed < 0.5 then
						table.insert(stopTimes, c.t - s.t)
						table.insert(stopDistances, distance)
						break
					end
				end
			end
			i += 1
		end
		R.metric("accel_episodes", #accelTimes)
		R.metric("time_to_max_speed_s", GF.median(accelTimes), 3)
		R.metric("input_to_motion_ms", GF.median(inputDelays), 1)
		R.metric("stop_time_s", GF.median(stopTimes), 3)
		R.metric("stop_distance_studs", GF.median(stopDistances), 2)

		-- Steady-state consistency: speed variation once at top speed.
		local steady = {}
		for _, s in samples do
			if not s.air and s.move and s.speed >= top * 0.9 then
				table.insert(steady, s.speed)
			end
		end
		local steadyStats = GF.stats(steady)
		if steadyStats and steadyStats.n > 20 then
			R.metric("speed_cv_pct", steadyStats.stdev / steadyStats.mean * 100)
		end

		-- Jumps: airborne stretches that start with upward velocity.
		local heights, airTimes, apexTimes, fallRatios, distances = {}, {}, {}, {}, {}
		local jumpSeries
		i = 2
		while i <= n do
			if samples[i].air and not samples[i - 1].air and samples[i].vy > 2 then
				local startIndex = i - 1
				local start = samples[startIndex]
				local apexY, apexT, endIndex = start.y, start.t, nil
				for k = i, n do
					local c = samples[k]
					if c.y > apexY then
						apexY, apexT = c.y, c.t
					end
					if not c.air then
						endIndex = k
						break
					end
				end
				if endIndex then
					local landed = samples[endIndex]
					local air = landed.t - start.t
					local rise = apexT - start.t
					if air > 0.15 and math.abs(landed.y - start.y) < 1.5 then -- level ground only
						table.insert(heights, apexY - start.y)
						table.insert(airTimes, air)
						table.insert(apexTimes, rise)
						if rise > 0.02 then
							table.insert(fallRatios, (air - rise) / rise)
						end
						if start.phase == "runjump" or (CONFIG.mode == "observe" and start.speed > top * 0.8) then
							table.insert(distances, math.sqrt((landed.x - start.x) ^ 2 + (landed.z - start.z) ^ 2))
						end
						if not jumpSeries then
							jumpSeries = { from = startIndex, to = endIndex, baseY = start.y, baseT = start.t }
						end
					end
					i = endIndex
				end
			end
			i += 1
		end
		local heightStats = GF.stats(heights)
		R.metric("jumps_measured", #heights)
		if heightStats then
			R.metric("jump_height_studs", heightStats.median)
			R.metric("jump_air_time_s", GF.median(airTimes), 3)
			R.metric("jump_time_to_apex_s", GF.median(apexTimes), 3)
			R.metric("jump_fall_ratio", GF.median(fallRatios), 2)
			if heightStats.n >= 3 and heightStats.mean > 0 then
				R.metric("jump_height_cv_pct", heightStats.stdev / heightStats.mean * 100)
			end
		end
		if #distances > 0 then
			R.metric("jump_distance_studs", GF.median(distances))
		elseif heightStats then
			-- Estimate a running jump as top speed held for the measured air time.
			R.metric("jump_distance_studs_estimated", top * GF.median(airTimes))
		end

		-- Drive-only measurements that need to know when the routine changed input.
		if CONFIG.mode == "drive" and not blocked then
			if marks.reverse then
				-- Time from flipping input until moving at 90% of top speed the other way.
				local reverseStart
				local dirX, dirZ
				for index, s in samples do
					if s.phase == "reverse_run" and index > 3 and s.speed > top * 0.7 then
						local back = samples[index - 3]
						dirX, dirZ = s.x - back.x, s.z - back.z
					end
					if s.t >= marks.reverse and not reverseStart then
						reverseStart = index
					end
				end
				if reverseStart and dirX then
					local length = math.sqrt(dirX ^ 2 + dirZ ^ 2)
					if length > 0 then
						dirX, dirZ = dirX / length, dirZ / length
						for index = reverseStart + 1, n do
							local s, back = samples[index], samples[index - 1]
							local dt = s.t - back.t
							if dt > 0 then
								local along = ((s.x - back.x) * dirX + (s.z - back.z) * dirZ) / dt -- positive = still going the old way
								if -along >= top * 0.9 then
									R.metric("reversal_time_s", s.t - marks.reverse, 3)
									break
								end
							end
							if s.phase ~= "reverse" then
								break
							end
						end
					end
				end
			end
			if marks.airJump and marks.airLand then
				local best = 0
				for _, s in samples do
					if s.t >= marks.airJump and s.t <= marks.airLand and s.air then
						best = math.max(best, s.speed)
					end
				end
				R.metric("air_control_ratio", best / top, 2)
			end
		end

		-- Series for charts.
		if accelSeries then
			local xs, ys = {}, {}
			local base = samples[accelSeries.from].t
			for k = accelSeries.from, accelSeries.to do
				table.insert(xs, samples[k].t - base)
				table.insert(ys, samples[k].speed)
			end
			R.line("acceleration", "Acceleration from rest", "seconds", "studs per second", xs, ys)
		end
		if jumpSeries then
			local xs, ys = {}, {}
			for k = jumpSeries.from, jumpSeries.to do
				table.insert(xs, samples[k].t - jumpSeries.baseT)
				table.insert(ys, samples[k].y - jumpSeries.baseY)
			end
			R.line("jump_trajectory", "Jump height over time", "seconds", "studs above takeoff", xs, ys)
		end
		do
			local xs, ys = {}, {}
			for _, s in samples do
				table.insert(xs, s.t)
				table.insert(ys, s.speed)
			end
			R.line("speed_over_time", "Horizontal speed over the whole recording", "seconds", "studs per second", xs, ys)
		end

		-- Findings that hold whatever the genre.
		local cv = R.result.metrics.jump_height_cv_pct
		if cv and cv > 5 then
			R.finding({
				id = "JUMP_INCONSISTENT",
				category = "movement",
				severity = cv > 12 and "major" or "minor",
				confidence = "high",
				title = string.format("Jump height varies %.0f%% between identical jumps", cv),
				detail = "The same input should produce the same jump. Variation usually means the jump impulse is applied in a frame-dependent way, or something else writes velocity during the jump.",
				evidence = string.format("%d jumps: min %.2f, median %.2f, max %.2f studs", heightStats.n, heightStats.min, heightStats.median, heightStats.max),
				fix = "Apply the jump as a single impulse or fixed takeoff velocity, not as per-frame force; check for scripts that set AssemblyLinearVelocity or JumpHeight while airborne.",
				effort = "M",
			})
		end
		local speedCv = R.result.metrics.speed_cv_pct
		if speedCv and speedCv > 8 then
			R.finding({
				id = "SPEED_UNSTABLE",
				category = "movement",
				severity = "minor",
				title = string.format("Speed fluctuates %.0f%% while holding one direction on flat ground", speedCv),
				detail = "Steady input on flat ground should give steady speed. Fluctuation reads as stutter and usually comes from competing writers of velocity or WalkSpeed, or from rough collision geometry.",
				evidence = string.format("speed at full input: mean %.2f, stdev %.2f studs/s", steadyStats.mean, steadyStats.stdev),
				fix = "Find every script that writes WalkSpeed or velocity (script_grep) and make one system own it; check the floor collision under the test run.",
				effort = "M",
			})
		end
		local delay = R.result.metrics.input_to_motion_ms
		if delay and delay > 100 then
			R.finding({
				id = "INPUT_TO_MOTION_SLOW",
				category = "movement",
				severity = "major",
				title = string.format("Character starts moving %.0f ms after the move input", delay),
				detail = "Movement should begin on the frame after input. A delay this long means something waits (an animation, a tween, a server reply) before velocity changes.",
				evidence = string.format("median over %d starts", #inputDelays),
				fix = "Start local movement immediately and layer the wind-up as animation, not as a delay before motion.",
				effort = "M",
			})
		end

		if CONFIG.mode == "drive" then
			R.limit("Drive mode exercises Humanoid movement only. Sprint, dash, slide, vehicles and custom controllers need observe mode with real input.")
		else
			R.limit("Observe mode reports whatever happened during the recording; make sure the run included starts from rest, full stops and jumps on level ground.")
		end
		R.limit("One frame rate only. To test frame-rate dependence, repeat the same run with a different frame cap or device and compare the two results with generate_report.py --baseline.")
		R.limit("Positions are sampled once per frame, so times are quantised to the frame interval (about 17 ms at 60 FPS).")
		return R.finish()
	end

	if CONFIG.mode == "drive" then
		drive()
		return finish()
	end
	return finish -- observe: GF.record decides when to call it
end

if CONFIG.mode == "drive" then
	if GF.datamodel() ~= "Client" then
		local R = GF.new(TOOL, CONFIG.mode, CONFIG)
		R.requires("Client")
		return R.finish()
	end
	return begin()
end
return GF.record(TOOL, CONFIG, begin)
