--[[ input_latency_audit: time from each input to the first response the player can perceive.
Datamodel: Client, during a playtest. Does not change the place.

Records every button, key and touch press, then pairs each with the first
local response after it (animation start, sound start, effect appearing, GUI
appearing, character velocity or state change) and with the first remote
arriving from the server.

  action = "run"    record for CONFIG.duration seconds, then return the result
  action = "start"  begin and return; play or send inputs; then
  action = "stop"   end the recording and return the result

Inputs can come from a person playing or from the Studio MCP keyboard and mouse
tools. Leave at least CONFIG.window seconds between test presses so responses
are attributed to the right input.

What this is and is not: engine-level timing, quantised to frames. It excludes
touch-panel, OS and display latency (typically another 30 to 100 ms on phones),
which only a high-speed camera or hardware probe can measure.
]]
local CONFIG = {
	print = false,
	action = "run",
	duration = 12,
	window = 0.6, -- seconds after an input in which a response is credited to it
	watchRemotes = true, -- also time the first server-to-client remote after each input
	ignoreKeys = { "W", "A", "S", "D", "Up", "Down", "Left", "Right", "LeftShift", "Unknown" }, -- movement is covered by the motion channel; set {} to include them as inputs
	includeMovementKeys = false,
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

local TOOL = "input_latency_audit"

local function begin()
	local R = GF.new(TOOL, "record", CONFIG)
	if not R.requires("Client") then
		return R.finish()
	end
	local character, humanoid, root, player = GF.character(10)
	if not character then
		R.fail("No live character for the local player.")
		return R.finish()
	end
	local UserInputService = game:GetService("UserInputService")
	local W = GF.watch(character, player, { remotes = CONFIG.watchRemotes })
	local inputs, motion, frames = {}, {}, {}
	local connections = {}
	local lastFrame = os.clock()
	local lastDt = 0
	local lastVelocity = root.AssemblyLinearVelocity

	table.insert(connections, RunService.Heartbeat:Connect(function()
		local now = os.clock()
		lastDt = now - lastFrame
		lastFrame = now
		if #frames < 20000 then
			table.insert(frames, lastDt * 1000)
		end
		local velocity = root.AssemblyLinearVelocity
		if (velocity - lastVelocity).Magnitude > 2 and #motion < 3000 then
			table.insert(motion, { t = now, label = "velocity" })
		end
		lastVelocity = velocity
	end))
	table.insert(connections, humanoid.StateChanged:Connect(function(_, new)
		if #motion < 3000 then
			table.insert(motion, { t = os.clock(), label = new.Name })
		end
	end))
	local PRESS = { [Enum.UserInputType.MouseButton1] = true, [Enum.UserInputType.MouseButton2] = true, [Enum.UserInputType.Touch] = true, [Enum.UserInputType.Keyboard] = true, [Enum.UserInputType.Gamepad1] = true }
	table.insert(connections, UserInputService.InputBegan:Connect(function(input, processed)
		if not PRESS[input.UserInputType] then
			return
		end
		local label = input.UserInputType == Enum.UserInputType.Keyboard and input.KeyCode.Name or (input.UserInputType == Enum.UserInputType.Gamepad1 and input.KeyCode.Name or input.UserInputType.Name)
		if not CONFIG.includeMovementKeys and table.find(CONFIG.ignoreKeys, label) then
			return
		end
		if UserInputService:GetFocusedTextBox() then
			return -- typing in a text box is not gameplay input
		end
		if #inputs < 500 then
			table.insert(inputs, { t = os.clock(), label = label, processed = processed, frameMs = lastDt * 1000 })
		end
	end))

	return function()
		for _, connection in connections do
			connection:Disconnect()
		end
		W.stop()
		local window = CONFIG.window
		local channels = { anim = {}, sound = {}, vfx = {}, gui = {}, motion = {} }
		local anyMs, serverMs, frameAt, events = {}, {}, {}, {}
		local unanswered, afterServer, answered = 0, 0, 0
		local first = inputs[1] and inputs[1].t or 0
		local unansweredLabels = {}
		for index, input in inputs do
			local bestT, bestChannel
			local lists = { anim = W.anim, sound = W.sound, vfx = W.vfx, gui = W.gui, motion = motion }
			for name, list in lists do
				local event = W.first(list, input.t, window)
				if event then
					table.insert(channels[name], (event.t - input.t) * 1000)
					if not bestT or event.t < bestT then
						bestT, bestChannel = event.t, name
					end
				end
			end
			local remote = W.first(W.remote, input.t, window)
			if remote then
				table.insert(serverMs, (remote.t - input.t) * 1000)
			end
			if bestT then
				answered += 1
				table.insert(anyMs, (bestT - input.t) * 1000)
				table.insert(frameAt, input.frameMs)
				if remote and remote.t <= bestT then
					afterServer += 1
				end
			else
				unanswered += 1
				unansweredLabels[input.label] = (unansweredLabels[input.label] or 0) + 1
			end
			if index <= 12 then
				table.insert(events, { t = input.t - first, lane = "input", label = input.label })
				if bestT then
					table.insert(events, { t = bestT - first, lane = "first " .. bestChannel, label = input.label })
				end
				if remote then
					table.insert(events, { t = remote.t - first, lane = "server remote", label = remote.label })
				end
			end
		end

		R.metric("inputs_recorded", #inputs)
		R.metric("inputs_answered", answered)
		if #inputs > 0 then
			R.metric("unanswered_inputs_pct", unanswered / #inputs * 100)
		end
		local any = GF.stats(anyMs)
		if any then
			R.metric("input_to_any_feedback_ms_p50", any.median, 1)
			R.metric("input_to_any_feedback_ms_p95", any.p95, 1)
			R.metric("input_to_any_feedback_ms_stdev", any.stdev, 1)
		end
		-- Metric names per channel, written out so they can be searched for.
		local names = { anim = "input_to_anim_ms", sound = "input_to_sound_ms", vfx = "input_to_vfx_ms", gui = "input_to_gui_ms", motion = "input_to_motion_ms" }
		for name, list in channels do
			local s = GF.stats(list)
			if s then
				R.metric(names[name] .. "_p50", s.median, 1)
				R.metric(names[name] .. "_p95", s.p95, 1)
				R.metric("inputs_with_" .. name, s.n)
			end
		end
		local server = GF.stats(serverMs)
		if server then
			R.metric("input_to_server_remote_ms_p50", server.median, 1)
			R.metric("input_to_server_remote_ms_p95", server.p95, 1)
		end
		local okPing, ping = pcall(function()
			return player:GetNetworkPing() * 1000
		end)
		if okPing then
			R.metric("ping_ms", ping, 1)
		end
		local frameStats = GF.stats(frames)
		if frameStats then
			R.metric("frame_ms_p50_during_test", frameStats.median, 1)
		end
		-- Does latency follow frame time? Pearson correlation between the frame
		-- length at the moment of input and the response delay.
		if #anyMs >= 8 then
			local n, sx, sy, sxx, syy, sxy = #anyMs, 0, 0, 0, 0, 0
			for index = 1, n do
				local x, y = frameAt[index], anyMs[index]
				sx += x
				sy += y
				sxx += x * x
				syy += y * y
				sxy += x * y
			end
			local denominator = math.sqrt((n * sxx - sx * sx) * (n * syy - sy * sy))
			if denominator > 0 then
				R.metric("latency_frame_time_correlation", (n * sxy - sx * sy) / denominator, 2)
			end
		end
		R.info("unanswered_by_input", unansweredLabels)
		if any then
			R.hist("latency", "Input to first local feedback", "milliseconds", anyMs)
		end
		R.timeline("first_inputs", "First inputs and their responses", "seconds", events)

		if #inputs < 5 then
			R.limit(string.format("Only %d inputs recorded; percentiles need at least 10 to 20 presses of the action under test.", #inputs))
		end
		if #inputs >= 5 and unanswered / #inputs > 0.2 then
			local worst = {}
			for label, count in unansweredLabels do
				table.insert(worst, label .. " x" .. count)
			end
			R.finding({
				id = "INPUT_NO_FEEDBACK",
				category = "input",
				severity = "major",
				confidence = "medium",
				title = string.format("%.0f%% of inputs produced no detectable response within %.0f ms", unanswered / #inputs * 100, window * 1000),
				detail = "A press with no animation, sound, effect or UI change feels dropped, even when the game registered it (for example an ability on cooldown or an attack that needs a target).",
				evidence = "unanswered: " .. table.concat(worst, ", "),
				fix = "Give every press an acknowledgement, including the refused ones (a dull click and a shake on the cooldown icon). Confirm visually first: effects fired with Emit() and tweens of existing UI are invisible to this tool.",
				effort = "S",
			})
		end
		if answered >= 5 and afterServer / answered >= 0.5 and any and any.median > 60 then
			R.finding({
				id = "FEEDBACK_WAITS_FOR_SERVER",
				category = "input",
				severity = "major",
				confidence = "medium",
				title = "First feedback arrives only after the server replies",
				detail = "For most inputs a server remote arrived before any local response appeared, so the player's ping is added to every press. In Studio the round trip is near zero; live it will be 60 to 250 ms.",
				evidence = string.format("%d of %d answered inputs; median delay %.0f ms; ping in this session %.0f ms", afterServer, answered, any.median, okPing and ping or -1),
				fix = "Play the acknowledgement (animation, sound, UI) locally on input, send the request, and correct only if the server refuses.",
				effort = "M",
			})
		end
		if any and any.n >= 8 and any.p95 > 80 and any.p95 > any.median * 3 then
			R.finding({
				id = "INPUT_LATENCY_VARIABLE",
				category = "input",
				severity = "minor",
				title = string.format("Response time is inconsistent: median %.0f ms, p95 %.0f ms", any.median, any.p95),
				detail = "Players adapt to a constant delay far better than to a variable one. Wide spread usually comes from yields (task.wait, WaitForChild), asset loading on first use, or frame spikes.",
				evidence = string.format("n = %d, stdev %.0f ms, correlation with frame time %s", any.n, any.stdev, tostring(R.result.metrics.latency_frame_time_correlation)),
				fix = "Preload animations and sounds, remove yields from the input path, and check the correlation metric: near 1 means frame spikes are the cause.",
				effort = "M",
			})
		end

		R.limit("Engine-level timing, quantised to the frame interval. Touch-panel, OS and display latency are not included.")
		R.limit("Responses produced by ParticleEmitter:Emit() or by tweening existing GUI are not detected; verify 'no feedback' results with a screen capture.")
		R.limit("Server-reply timing here is Studio's near-zero latency. Use network simulation, or the echo modes of network_audit, for realistic numbers.")
		if CONFIG.watchRemotes then
			R.limit("The 'server remote' pairing credits the first remote of any kind after the input; it may be unrelated traffic.")
		end
		return R.finish()
	end
end

return GF.record(TOOL, CONFIG, begin)
