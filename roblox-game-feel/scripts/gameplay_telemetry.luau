--[[ gameplay_telemetry: lightweight session recorder for controlled playtests (pacing and rewards).
Datamodel: Client, during a playtest. Lives only in the running playtest; writes
nothing to the place, sends nothing anywhere, stores no player identity.

Records for one play session: inputs (times only), Humanoid state changes,
deaths and respawns, reward events (changes to the player's leaderstats and to
any values named in CONFIG.rewardValues), whether each reward had feedback,
stretches where control was taken away, and frame time.

  action = "start"  call as early as possible after the playtest begins
  action = "stop"   call at the end to get the result
  action = "run"    record CONFIG.duration seconds in one call

Start it right after spawn if time-to-first-reward matters: times are measured
from the moment recording starts. This is test instrumentation. Do not turn it
into always-on production telemetry without explicit approval; for that use
AnalyticsService (Studio skill rbx-instrument-analytics).
]]
local CONFIG = {
	print = false,
	action = "run",
	duration = 60,
	rewardValues = {}, -- extra ValueBase names under the Player to treat as rewards, e.g. { "Coins", "XP" }
	feedbackWindow = 0.35, -- seconds around a reward in which sound, effect or UI counts as its presentation
	lockSeconds = 1.5, -- control lost for longer than this counts as an interruption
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

--#region watch
-- Feedback watcher. Source of truth: scripts/_watch.luau (copied in by
-- sync_embeds.py). Timestamps every perceivable local response it can see:
-- animations starting, sounds starting, effect instances appearing or being
-- switched on, GUI objects appearing, and remotes arriving from the server.
-- It cannot see ParticleEmitter:Emit() calls or tweens of existing GUI, so a
-- "no feedback" result needs a visual check before it is reported.
function GF.watch(character, player, options)
	options = options or {}
	local W = { anim = {}, sound = {}, vfx = {}, gui = {}, remote = {}, tracks = {} }
	local connections = {}
	local hooked = 0
	local FX = { ParticleEmitter = true, Beam = true, Trail = true, Highlight = true, Explosion = true, PointLight = true, SpotLight = true, SurfaceLight = true, BillboardGui = true, Sparkles = true, Fire = true, Smoke = true }
	local TOGGLED = { ParticleEmitter = true, Beam = true, Trail = true, Highlight = true, PointLight = true, SpotLight = true }

	local function push(list, label)
		if #list < 3000 then
			table.insert(list, { t = os.clock(), label = label })
		end
	end
	local function connect(signal, fn)
		table.insert(connections, signal:Connect(fn))
	end
	-- Sound.Played does not fire when Play() restarts a sound that is still
	-- playing, so playing sounds are polled: a non-looped sound whose
	-- TimePosition moves backwards was restarted.
	local playing = {}
	connect(game:GetService("RunService").Heartbeat, function()
		for sound, last in playing do
			if not sound.IsPlaying then
				playing[sound] = nil
			else
				local position = sound.TimePosition
				if position < last - 0.001 and not sound.Looped then
					push(W.sound, sound.SoundId)
				end
				playing[sound] = position
			end
		end
	end)
	local function hook(inst)
		if hooked >= 4000 then
			return
		end
		if inst:IsA("Sound") then
			hooked += 1
			connect(inst.Played, function()
				push(W.sound, inst.SoundId)
				playing[inst] = 0
			end)
		elseif TOGGLED[inst.ClassName] then
			hooked += 1
			connect(inst:GetPropertyChangedSignal("Enabled"), function()
				if inst.Enabled then
					push(W.vfx, inst.ClassName .. " " .. inst.Name)
				end
			end)
		end
	end
	local function added(inst)
		if inst:IsA("Sound") then
			hook(inst)
			if inst.IsPlaying then
				push(W.sound, inst.SoundId)
			end
		elseif FX[inst.ClassName] then
			push(W.vfx, inst.ClassName .. " " .. inst.Name)
			hook(inst)
		end
	end

	local humanoid = character and character:FindFirstChildOfClass("Humanoid")
	local animator = humanoid and humanoid:FindFirstChildOfClass("Animator")
	if animator then
		connect(animator.AnimationPlayed, function(track)
			local id = track.Animation and track.Animation.AnimationId or "?"
			push(W.anim, id)
			if #W.tracks < 400 then
				table.insert(W.tracks, { t = os.clock(), track = track, id = id, name = track.Name })
			end
		end)
	end

	local roots = { workspace, game:GetService("SoundService") }
	local playerGui = player and player:FindFirstChildOfClass("PlayerGui")
	for _, root in roots do
		for index, inst in root:GetDescendants() do
			if index % 5000 == 0 then
				task.wait()
			end
			hook(inst)
		end
		connect(root.DescendantAdded, added)
	end
	if playerGui then
		for _, inst in playerGui:GetDescendants() do
			hook(inst)
		end
		connect(playerGui.DescendantAdded, function(inst)
			if inst:IsA("Sound") then
				added(inst)
			elseif inst:IsA("GuiObject") or inst:IsA("LayerCollector") then
				push(W.gui, inst.ClassName .. " " .. inst.Name)
			end
		end)
	end
	if options.remotes then
		local count = 0
		for _, inst in game:GetService("ReplicatedStorage"):GetDescendants() do
			if (inst:IsA("RemoteEvent") or inst:IsA("UnreliableRemoteEvent")) and count < 300 and string.sub(inst.Name, 1, 10) ~= "__GameFeel" then
				count += 1
				connect(inst.OnClientEvent, function()
					push(W.remote, inst.Name)
				end)
			end
		end
	end

	function W.stop()
		for _, connection in connections do
			connection:Disconnect()
		end
		table.clear(connections)
	end
	-- First event in list at or after t0 and before t0 + window.
	function W.first(list, t0, window)
		for _, event in list do
			if event.t >= t0 then
				if event.t - t0 <= window then
					return event
				end
				return nil
			end
		end
		return nil
	end
	-- Earliest local (non-network) response after t0: event, channel name.
	function W.firstLocal(t0, window)
		local best, channel
		for _, name in { "anim", "sound", "vfx", "gui" } do
			local event = W.first(W[name], t0, window)
			if event and (not best or event.t < best.t) then
				best, channel = event, name
			end
		end
		return best, channel
	end
	return W
end
--#endregion

local TOOL = "gameplay_telemetry"

local function begin()
	local R = GF.new(TOOL, "record", CONFIG)
	if not R.requires("Client") then
		return R.finish()
	end
	local Players = game:GetService("Players")
	local UserInputService = game:GetService("UserInputService")
	local player = Players.LocalPlayer
	local character, humanoid, root = GF.character(15)
	local W = GF.watch(character, player, { remotes = false })
	local t0 = os.clock()
	local connections = {}
	local inputs, rewards, states, deaths, respawns, locks = {}, {}, {}, {}, {}, {}
	local frameSum, frameCount, frameSeries, frameTimes = 0, 0, {}, {}
	local lockedSince

	local function now()
		return os.clock() - t0
	end
	table.insert(connections, UserInputService.InputBegan:Connect(function(input)
		local kind = input.UserInputType
		if (kind == Enum.UserInputType.Keyboard or kind == Enum.UserInputType.MouseButton1 or kind == Enum.UserInputType.Touch or kind == Enum.UserInputType.Gamepad1) and #inputs < 20000 then
			table.insert(inputs, now())
		end
	end))

	-- Rewards: numeric values going up.
	local function watchValue(value)
		if not value:IsA("ValueBase") or type(value.Value) ~= "number" then
			return
		end
		local last = value.Value
		table.insert(connections, value.Changed:Connect(function(new)
			if type(new) == "number" then
				if new > last and #rewards < 5000 then
					table.insert(rewards, { t = now(), clock = os.clock(), name = value.Name, amount = new - last })
				end
				last = new
			end
		end))
	end
	local function watchFolder(folder)
		for _, child in folder:GetChildren() do
			watchValue(child)
		end
		table.insert(connections, folder.ChildAdded:Connect(watchValue))
	end
	local leaderstats = player:FindFirstChild("leaderstats")
	if leaderstats then
		watchFolder(leaderstats)
	end
	table.insert(connections, player.ChildAdded:Connect(function(child)
		if child.Name == "leaderstats" then
			watchFolder(child)
		end
	end))
	for _, name in CONFIG.rewardValues do
		local value = player:FindFirstChild(name, true)
		if value then
			watchValue(value)
		end
	end

	local function attach(newCharacter)
		local newHumanoid = newCharacter:WaitForChild("Humanoid", 5)
		if not newHumanoid then
			return
		end
		humanoid, root = newHumanoid, newCharacter:WaitForChild("HumanoidRootPart", 5)
		table.insert(connections, newHumanoid.StateChanged:Connect(function(_, new)
			if #states < 5000 then
				table.insert(states, { t = now(), state = new.Name })
			end
		end))
		table.insert(connections, newHumanoid.Died:Connect(function()
			table.insert(deaths, now())
		end))
	end
	if character then
		attach(character)
	end
	table.insert(connections, player.CharacterAdded:Connect(function(newCharacter)
		if #deaths > #respawns then
			table.insert(respawns, now() - deaths[#deaths])
		end
		attach(newCharacter)
	end))

	local accumulator = 0
	table.insert(connections, RunService.Heartbeat:Connect(function(dt)
		frameSum += dt
		frameCount += 1
		accumulator += dt
		if accumulator >= 1 then
			table.insert(frameTimes, now())
			table.insert(frameSeries, frameSum / frameCount * 1000)
			frameSum, frameCount, accumulator = 0, 0, 0
		end
		-- Control taken away: alive, but unable to move.
		local locked = humanoid and humanoid.Parent and humanoid.Health > 0 and (humanoid.WalkSpeed <= 0.01 or (root and root.Anchored) or humanoid.PlatformStand)
		if locked and not lockedSince then
			lockedSince = now()
		elseif not locked and lockedSince then
			if now() - lockedSince >= CONFIG.lockSeconds then
				table.insert(locks, { t = lockedSince, t2 = now() })
			end
			lockedSince = nil
		end
	end))

	return function()
		for _, connection in connections do
			connection:Disconnect()
		end
		W.stop()
		local session = now()
		if lockedSince and session - lockedSince >= CONFIG.lockSeconds then
			table.insert(locks, { t = lockedSince, t2 = session })
		end
		R.metric("session_s", session, 1)
		R.metric("inputs", #inputs)
		R.metric("inputs_per_min", #inputs / session * 60, 1)
		R.metric("time_to_first_input_s", inputs[1])
		R.metric("rewards", #rewards)
		R.metric("time_to_first_reward_s", rewards[1] and rewards[1].t or nil)
		R.metric("rewards_per_min", #rewards / session * 60, 1)

		-- Reward presentation: any sound, effect or new UI near the value change.
		local silent, silentNames = 0, {}
		for _, reward in rewards do
			local found = W.firstLocal(reward.clock - CONFIG.feedbackWindow, CONFIG.feedbackWindow * 2)
			if not found then
				silent += 1
				silentNames[reward.name] = (silentNames[reward.name] or 0) + 1
			end
		end
		if #rewards > 0 then
			R.metric("rewards_without_feedback_pct", silent / #rewards * 100, 0)
		end

		-- Longest stretch with neither an input nor a reward.
		local marks = { 0 }
		for _, t in inputs do
			table.insert(marks, t)
		end
		for _, reward in rewards do
			table.insert(marks, reward.t)
		end
		table.insert(marks, session)
		table.sort(marks)
		local longest, gapSum, gaps = 0, 0, {}
		for index = 2, #marks do
			longest = math.max(longest, marks[index] - marks[index - 1])
		end
		R.metric("longest_idle_gap_s", longest, 1)
		for index = 2, #rewards do
			table.insert(gaps, rewards[index].t - rewards[index - 1].t)
		end
		local gapStats = GF.stats(gaps)
		if gapStats then
			R.metric("reward_gap_s_p50", gapStats.median, 1)
			R.metric("reward_gap_s_max", gapStats.max, 1)
		end

		local lockedTotal, longestLock = 0, 0
		for _, lock in locks do
			lockedTotal += lock.t2 - lock.t
			longestLock = math.max(longestLock, lock.t2 - lock.t)
		end
		R.metric("control_locked_s", lockedTotal, 1)
		R.metric("control_locked_pct", lockedTotal / session * 100, 1)
		R.metric("interruptions", #locks)
		R.metric("deaths", #deaths)
		local respawnStats = GF.stats(respawns)
		if respawnStats then
			R.metric("respawn_delay_s", respawnStats.mean, 1)
		end
		local frameStats = GF.stats(frameSeries)
		if frameStats then
			R.metric("frame_ms_avg", frameStats.mean, 1)
			R.metric("frame_ms_worst_second", frameStats.max, 1)
		end
		local stateCounts = {}
		for _, entry in states do
			stateCounts[entry.state] = (stateCounts[entry.state] or 0) + 1
		end
		R.info("humanoid_state_changes", stateCounts)
		R.info("silent_rewards_by_value", silentNames)

		local events = {}
		for index = 1, math.min(#rewards, 60) do
			table.insert(events, { t = rewards[index].t, lane = "reward", label = rewards[index].name })
		end
		for _, t in deaths do
			table.insert(events, { t = t, lane = "death" })
		end
		for _, lock in locks do
			table.insert(events, { t = lock.t, t2 = lock.t2, lane = "control locked" })
		end
		local step = math.max(1, math.floor(#inputs / 60))
		for index = 1, #inputs, step do
			table.insert(events, { t = inputs[index], lane = "input (sampled)" })
		end
		R.timeline("session", "Session timeline", "seconds", events)
		R.line("frame_time", "Average frame time per second", "seconds", "ms", frameTimes, frameSeries)

		if respawnStats and respawnStats.mean > 8 then
			R.finding({
				id = "RESPAWN_SLOW",
				category = "pacing",
				severity = "major",
				confidence = "high",
				title = string.format("Respawning took %.1f seconds on average", respawnStats.mean),
				detail = "Time between dying and having a character again, as the player experienced it.",
				evidence = string.format("%d respawn(s), longest %.1f s", respawnStats.n, respawnStats.max),
				fix = "Shorten Players.RespawnTime or the custom respawn flow, or fill the wait with something to watch or choose.",
				effort = "S",
			})
		end
		if longestLock > 5 then
			R.finding({
				id = "CONTROL_LOCKED_LONG",
				category = "pacing",
				severity = "minor",
				title = string.format("Control was taken away for %.1f seconds at a stretch", longestLock),
				detail = "The character was alive but could not move (WalkSpeed 0, anchored or PlatformStand). Long locks for cutscenes, stuns or unskippable animations break flow, more so when repeated.",
				evidence = string.format("%d interruption(s), %.1f s in total (%.0f%% of the session)", #locks, lockedTotal, lockedTotal / session * 100),
				fix = "Shorten or make skippable; keep stuns under about 1.5 s; let the camera or UI stay interactive during locks.",
				effort = "M",
			})
		end
		if #rewards >= 3 and silent / #rewards > 0.5 then
			local names = {}
			for name, count in silentNames do
				table.insert(names, name .. " x" .. count)
			end
			R.finding({
				id = "REWARD_NO_FEEDBACK",
				category = "pacing",
				severity = "major",
				confidence = "medium",
				title = string.format("%.0f%% of rewards arrived with no detectable sound, effect or new UI", silent / #rewards * 100),
				detail = "The number went up and nothing marked the moment. Rewards are only as satisfying as their presentation.",
				evidence = table.concat(names, ", "),
				fix = "Give each reward type a sound and a visible beat scaled to its size: a tick and counter pulse for small gains, a distinct sting and effect for milestones. Verify visually first: tweens of existing UI are invisible to this tool.",
				effort = "M",
			})
		end

		if #rewards == 0 then
			R.limit("No reward events seen. This game may not use leaderstats: set CONFIG.rewardValues to the names of the values that represent currency, XP or score under the Player.")
		end
		R.limit("Times are measured from when recording started, not from when the player joined. One session by one tester (or an agent) is an anecdote; compare several.")
		R.limit("Reward feedback detection misses tweens of existing UI and Emit()-based effects.")
		R.limit("Whether rewards feel earned, and whether pacing suits the audience, is a design judgement: see references/reward-feedback.md.")
		return R.finish()
	end
end

return GF.record(TOOL, CONFIG, begin)
