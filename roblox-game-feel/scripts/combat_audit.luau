--[[ combat_audit: timeline of real attacks, from input to confirmed damage to feedback.
Datamodel: Client, during a playtest. Does not change the place.

For each attack input it records: when the attack animation started and how
long it ran, when any other Humanoid lost health (damage confirmation as this
client sees it), and when the first impact feedback appeared after that damage.
It also checks feedback when the local player takes damage.

  action = "run" | "start" | "stop"   (see input_latency_audit for the pattern)

Needs something to hit: a training dummy, an NPC or a second player in range.
Set CONFIG.attackInputs to the inputs that attack in this game. Attack with
at least CONFIG.window seconds between presses when measuring single attacks.

This tool observes; it never fires the game's remotes and never applies damage.
]]
local CONFIG = {
	print = false,
	action = "run",
	duration = 15,
	attackInputs = { "MouseButton1" }, -- KeyCode names ("E", "Q", "ButtonR2") or UserInputType names ("MouseButton1", "Touch")
	window = 1.5, -- seconds after an attack input in which animation and damage are credited to it
	feedbackWindow = 0.25, -- seconds after damage in which impact feedback counts as belonging to the hit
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

local TOOL = "combat_audit"

local function begin()
	local R = GF.new(TOOL, "record", CONFIG)
	if not R.requires("Client") then
		return R.finish()
	end
	local character, humanoid, _, player = GF.character(10)
	if not character then
		R.fail("No live character for the local player.")
		return R.finish()
	end
	local UserInputService = game:GetService("UserInputService")
	local W = GF.watch(character, player, { remotes = true })
	local connections = {}
	local attacks, damage, taken, deaths = {}, {}, {}, {}
	local firstDamage = {}

	table.insert(connections, UserInputService.InputBegan:Connect(function(input)
		local label = (input.UserInputType == Enum.UserInputType.Keyboard or input.UserInputType == Enum.UserInputType.Gamepad1) and input.KeyCode.Name or input.UserInputType.Name
		if table.find(CONFIG.attackInputs, label) and #attacks < 300 and not UserInputService:GetFocusedTextBox() then
			table.insert(attacks, { t = os.clock(), label = label })
		end
	end))

	local tracked = 0
	local function trackHumanoid(target)
		if tracked >= 300 or not target:IsA("Humanoid") then
			return
		end
		tracked += 1
		local last = target.Health
		local own = target == humanoid
		table.insert(connections, target.HealthChanged:Connect(function(health)
			local lost = last - health
			last = health
			if lost > 0.01 then
				local list = own and taken or damage
				if #list < 1000 then
					table.insert(list, { t = os.clock(), amount = lost, target = target })
				end
				if not own and not firstDamage[target] then
					firstDamage[target] = os.clock()
				end
				if not own and health <= 0 and firstDamage[target] then
					table.insert(deaths, os.clock() - firstDamage[target])
					firstDamage[target] = nil
				end
			end
		end))
	end
	for index, inst in workspace:GetDescendants() do
		if index % 5000 == 0 then
			task.wait()
		end
		trackHumanoid(inst)
	end
	table.insert(connections, workspace.DescendantAdded:Connect(trackHumanoid))

	return function()
		for _, connection in connections do
			connection:Disconnect()
		end
		W.stop()

		local animMs, lengths, startupMs, feedbackMs, amounts, cadence = {}, {}, {}, {}, {}, {}
		local withAnim, hits, hitsNoFeedback = 0, 0, 0
		local priorities, lowPriority = {}, {}
		local events = {}
		local origin = attacks[1] and attacks[1].t or 0
		local usedDamage = {}
		for index, attack in attacks do
			local nextT = attacks[index + 1] and attacks[index + 1].t or math.huge
			local limit = math.min(CONFIG.window, nextT - attack.t)
			if attacks[index + 1] then
				table.insert(cadence, nextT - attack.t)
			end
			-- Animation credited to this input: the first track started after it.
			local track
			for _, entry in W.tracks do
				if entry.t >= attack.t and entry.t - attack.t <= math.min(0.4, limit) then
					track = entry
					break
				end
			end
			if index <= 10 then
				table.insert(events, { t = attack.t - origin, lane = "input", label = attack.label })
			end
			if track then
				withAnim += 1
				table.insert(animMs, (track.t - attack.t) * 1000)
				local length = GF.get(track.track, "Length") or 0
				local speed = math.abs(GF.get(track.track, "Speed") or 1)
				local priority = GF.get(track.track, "Priority")
				local priorityName = priority and priority.Name or "?"
				priorities[priorityName] = (priorities[priorityName] or 0) + 1
				if priorityName == "Core" or priorityName == "Idle" or priorityName == "Movement" then
					lowPriority[track.id] = priorityName
				end
				if length > 0 then
					local played = length / (speed > 0.01 and speed or 1)
					table.insert(lengths, played * 1000)
					if index <= 10 then
						table.insert(events, { t = track.t - origin, t2 = track.t - origin + played, lane = "animation", label = track.name })
					end
				end
			end
			-- Damage credited to this input: first unclaimed damage event inside the window.
			for damageIndex, hit in damage do
				if not usedDamage[damageIndex] and hit.t >= attack.t and hit.t - attack.t <= limit then
					usedDamage[damageIndex] = true
					hits += 1
					table.insert(startupMs, (hit.t - attack.t) * 1000)
					table.insert(amounts, hit.amount)
					local feedback, channel = W.firstLocal(hit.t - 0.03, CONFIG.feedbackWindow + 0.03)
					if feedback then
						table.insert(feedbackMs, math.max(0, (feedback.t - hit.t) * 1000))
					else
						hitsNoFeedback += 1
					end
					if index <= 10 then
						table.insert(events, { t = hit.t - origin, lane = "damage", label = string.format("%.0f", hit.amount) })
						if feedback then
							table.insert(events, { t = feedback.t - origin, lane = "impact " .. channel, label = feedback.label })
						end
					end
					break
				end
			end
		end

		local takenNoFeedback = 0
		for _, hit in taken do
			if not W.firstLocal(hit.t - 0.03, CONFIG.feedbackWindow + 0.03) then
				takenNoFeedback += 1
			end
		end

		R.info("watcher_event_counts", { anim = #W.anim, sound = #W.sound, vfx = #W.vfx, gui = #W.gui, remote = #W.remote })
		R.metric("attacks_recorded", #attacks)
		R.metric("hits", hits)
		R.metric("humanoids_tracked", tracked)
		if #attacks > 0 then
			R.metric("attacks_with_anim_pct", withAnim / #attacks * 100)
		end
		local anim = GF.stats(animMs)
		if anim then
			R.metric("input_to_anim_ms_p50", anim.median, 1)
			R.metric("input_to_anim_ms_p95", anim.p95, 1)
		end
		R.metric("attack_anim_length_ms", GF.median(lengths), 0)
		R.metric("attack_startup_ms", GF.median(startupMs), 0)
		local feedback = GF.stats(feedbackMs)
		if feedback then
			R.metric("damage_to_feedback_ms_p50", feedback.median, 1)
			R.metric("damage_to_feedback_ms_p95", feedback.p95, 1)
		end
		if hits > 0 then
			R.metric("attacks_without_feedback_pct", hitsNoFeedback / hits * 100)
			R.metric("damage_per_hit", GF.median(amounts))
		end
		local gap = GF.median(cadence)
		if gap and gap > 0 then
			R.metric("attack_cadence_per_s", 1 / gap)
		end
		R.metric("time_to_kill_s", GF.median(deaths))
		R.metric("damage_taken_events", #taken)
		if #taken > 0 then
			R.metric("damage_taken_without_feedback_pct", takenNoFeedback / #taken * 100)
		end
		local startup, animLength = R.result.metrics.attack_startup_ms, R.result.metrics.attack_anim_length_ms
		if startup and animLength and animLength > startup then
			R.metric("attack_recovery_ms", animLength - startup, 0)
		end
		R.info("attack_animation_priorities", priorities)
		R.timeline("attack_timeline", "Attack timeline (first attacks)", "seconds", events)
		if #startupMs > 1 then
			R.hist("input_to_damage", "Attack input to confirmed damage", "milliseconds", startupMs)
		end

		if #attacks >= 4 and withAnim / #attacks < 0.5 then
			R.finding({
				id = "ATTACK_NO_ANIMATION",
				category = "combat",
				severity = "major",
				title = string.format("Only %.0f%% of attack inputs started an animation on the local character", withAnim / #attacks * 100),
				detail = "The attack animation is the anticipation and the main read of an attack. Either it is missing, starts late (after a server reply), or is not played through the character's Animator.",
				evidence = string.format("%d of %d inputs (%s)", withAnim, #attacks, table.concat(CONFIG.attackInputs, ", ")),
				fix = "Play the attack track on the client the moment the input is accepted. If many presses were made during cooldown, give refused presses their own small acknowledgement.",
				effort = "M",
			})
		end
		for id, priorityName in lowPriority do
			R.finding({
				id = "ATTACK_ANIM_LOW_PRIORITY",
				category = "animation",
				severity = "major",
				confidence = "high",
				title = "Attack animation plays at " .. priorityName .. " priority",
				detail = "Movement animations override it, so the attack is hidden or blended away while the player is moving.",
				evidence = id,
				system = id,
				fix = "Set the track's Priority to Action (in the animation asset or in code before Play).",
				effort = "S",
			})
		end
		if hits >= 3 and hitsNoFeedback / hits > 0.2 then
			R.finding({
				id = "HIT_NO_FEEDBACK",
				category = "combat",
				severity = "major",
				title = string.format("%.0f%% of confirmed hits had no detectable impact feedback", hitsNoFeedback / hits * 100),
				detail = "Damage landed but no sound, effect or UI appeared within the feedback window. The player cannot tell a hit from a miss without watching a health bar.",
				evidence = string.format("%d of %d hits within %.0f ms", hitsNoFeedback, hits, CONFIG.feedbackWindow * 1000),
				fix = "Add at least a hit sound and a hit marker or flash on confirmation (see modules/HitFeedback.luau). Check visually first: Emit()-based effects are invisible to this tool.",
				effort = "S",
			})
		end
		if feedback and feedback.n >= 3 and feedback.median > 100 then
			R.finding({
				id = "HIT_FEEDBACK_LATE",
				category = "combat",
				severity = "major",
				title = string.format("Impact feedback trails the damage by %.0f ms", feedback.median),
				detail = "Feedback that arrives well after the health change is read as a separate event, not as the impact.",
				evidence = string.format("median %.0f ms, p95 %.0f ms over %d hits", feedback.median, feedback.p95, feedback.n),
				fix = "Trigger impact feedback from the same event that reports the hit; avoid yields and asset loads between the two (preload sounds and effects).",
				effort = "S",
			})
		end
		if #taken >= 3 and takenNoFeedback / #taken > 0.3 then
			R.finding({
				id = "DAMAGE_TAKEN_NO_FEEDBACK",
				category = "combat",
				severity = "minor",
				title = string.format("%.0f%% of damage taken by the player had no detectable feedback", takenNoFeedback / #taken * 100),
				detail = "Players need to know they are being hit and from where: a sound, a screen-edge indicator or a flash.",
				evidence = string.format("%d of %d events", takenNoFeedback, #taken),
				fix = "Add a hurt sound and a directional damage indicator driven by the server's damage event.",
				effort = "M",
			})
		end

		if #attacks == 0 then
			R.limit("No attack inputs seen. Set CONFIG.attackInputs to this game's attack inputs (currently: " .. table.concat(CONFIG.attackInputs, ", ") .. ").")
		end
		if hits == 0 and #attacks > 0 then
			R.limit("No damage to another Humanoid was observed, so hit timing and impact feedback were not measured. Attack a dummy or NPC during the recording.")
		end
		R.limit("Damage is timed when the health change reaches this client, which already includes server processing and replication. In Studio that delay is near zero; on live servers add the player's ping.")
		R.limit("attack_startup_ms is input to first damage, so it includes travel time for projectiles. attack_recovery_ms assumes the animation length equals the committed time, which is wrong if attacks can be cancelled.")
		R.limit("Hitbox accuracy, telegraph readability and counterplay are not measurable here; assess them with references/combat-design.md.")
		return R.finish()
	end
end

return GF.record(TOOL, CONFIG, begin)
