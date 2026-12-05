--[[ audio_audit: how sound is organised, and what actually plays.
Datamodel: Edit for the static part; Client during a playtest adds the runtime part.
Read-only.

Static: Sound instances by group, sounds with no group, very loud sounds,
3D sounds audible across the whole map, empty ids.
Runtime (Client): every Sound that starts during CONFIG.duration seconds, to
find identical back-to-back repeats (same asset, same pitch), stacking (the
same sound started several times in one instant) and peak concurrency.

  action = "run" | "start" | "stop"   (Client only)

Walk, attack, collect and open menus while it records. Mix balance and whether
a sound suits its action need ears; this tool cannot judge them.
]]
local CONFIG = {
	print = false,
	action = "run",
	duration = 12,
	repeatWindow = 2, -- seconds within which two plays of one asset count as back-to-back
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

local TOOL = "audio_audit"

local function static(R)
	local total, ungrouped, loud, global3d, empty, audioPlayers, groups = 0, 0, {}, {}, 0, 0, {}
	local characterSounds = 0
	GF.each(GF.ROOTS, function(inst)
		if inst:IsA("Sound") and inst.Parent and inst.Parent.Name == "HumanoidRootPart" and inst.Parent.Parent and inst.Parent.Parent:FindFirstChildOfClass("Humanoid") then
			-- Default character sounds (footsteps, jump, death) are created by the engine
			-- with no group; they are not the project's mix.
			characterSounds += 1
		elseif inst:IsA("Sound") then
			total += 1
			if not inst.SoundGroup then
				ungrouped += 1
			end
			if inst.Volume > 1.5 and #loud < 8 then
				table.insert(loud, string.format("%s (%.1f)", GF.path(inst), inst.Volume))
			end
			if inst.SoundId == "" then
				empty += 1
			end
			local parent = inst.Parent
			if parent and (parent:IsA("BasePart") or parent:IsA("Attachment")) and inst.RollOffMaxDistance >= 10000 and not inst.Looped then
				if #global3d < 8 then
					table.insert(global3d, GF.path(inst))
				end
			end
		elseif inst:IsA("SoundGroup") then
			table.insert(groups, inst.Name)
		elseif inst.ClassName == "AudioPlayer" then
			audioPlayers += 1
		end
	end)
	R.metric("sounds_total", total)
	R.metric("character_default_sounds_excluded", characterSounds)
	R.metric("audio_players_total", audioPlayers)
	R.metric("sound_groups", #groups)
	R.metric("sounds_empty_id", empty)
	if total > 0 then
		R.metric("sounds_ungrouped_pct", ungrouped / total * 100, 0)
	end
	R.info("sound_groups", groups)
	if total >= 10 and #groups >= 1 and ungrouped / total > 0.3 then
		R.finding({
			id = "SOUNDS_UNGROUPED",
			category = "audio",
			severity = "minor",
			basis = "static",
			confidence = "high",
			title = string.format("%.0f%% of sounds are not in any SoundGroup", ungrouped / total * 100),
			detail = "Ungrouped sounds ignore the game's volume categories, so a player who turns effects down still hears them at full level.",
			evidence = ungrouped .. " of " .. total .. " Sound instances",
			fix = "Assign every Sound to a group; set SoundGroup in the code path that creates or clones sounds.",
			effort = "S",
		})
	end
	if #loud > 0 then
		R.finding({
			id = "SOUND_VERY_LOUD",
			category = "audio",
			severity = "minor",
			basis = "static",
			title = "Sound(s) with Volume above 1.5",
			detail = "Volume far above 1 usually compensates for a quiet asset and clips or drowns the mix when several play together.",
			evidence = table.concat(loud, "; "),
			fix = "Normalise the source asset and bring Volume back toward 0.5 to 1; balance categories with SoundGroup volume.",
			effort = "S",
		})
	end
	if #global3d > 0 then
		R.finding({
			id = "SOUND_3D_NO_ROLLOFF",
			category = "audio",
			severity = "minor",
			basis = "static",
			confidence = "medium",
			title = "Positional one-shot sound(s) left at the default 10,000-stud roll-off",
			detail = "These can be heard across the whole map, so players hear fights and pickups that are nowhere near them, and local feedback is masked.",
			evidence = table.concat(global3d, "; "),
			fix = "Set RollOffMaxDistance (and RollOffMinDistance) to the range at which the event matters, typically 40 to 150 studs.",
			effort = "S",
		})
	end
	if audioPlayers > 0 then
		R.limit(audioPlayers .. " AudioPlayer instance(s) use the newer audio graph; this tool inspects and hooks Sound instances only.")
	end
end

if GF.datamodel() ~= "Client" then
	local R = GF.new(TOOL, "static", CONFIG)
	static(R)
	R.limit("Static pass only. Run in the Client datamodel during play to measure repetition, stacking and concurrency.")
	return R.finish()
end

local function begin()
	local R = GF.new(TOOL, "record", CONFIG)
	static(R)
	local plays, sounds, connections = {}, {}, {}
	local hooked = 0
	local t0 = os.clock()
	local function hook(inst)
		if inst:IsA("Sound") and hooked < 6000 then
			hooked += 1
			table.insert(sounds, inst)
			table.insert(connections, inst.Played:Connect(function()
				if #plays < 5000 then
					table.insert(plays, { t = os.clock() - t0, id = inst.SoundId, speed = inst.PlaybackSpeed, volume = inst.Volume, name = inst.Name, looped = inst.Looped })
				end
			end))
		end
	end
	local player = game:GetService("Players").LocalPlayer
	local roots = { workspace, game:GetService("SoundService"), player:FindFirstChildOfClass("PlayerGui") }
	for _, root in roots do
		for index, inst in root:GetDescendants() do
			if index % 5000 == 0 then
				task.wait()
			end
			hook(inst)
		end
		table.insert(connections, root.DescendantAdded:Connect(function(inst)
			hook(inst)
			if inst:IsA("Sound") and inst.IsPlaying and #plays < 5000 then
				table.insert(plays, { t = os.clock() - t0, id = inst.SoundId, speed = inst.PlaybackSpeed, volume = inst.Volume, name = inst.Name, looped = inst.Looped })
			end
		end))
	end
	local peak, xs, ys = 0, {}, {}
	local accumulator = 0
	table.insert(connections, RunService.Heartbeat:Connect(function(dt)
		accumulator += dt
		if accumulator < 0.2 then
			return
		end
		accumulator = 0
		local playing = 0
		for _, sound in sounds do
			if sound.IsPlaying then
				playing += 1
			end
		end
		peak = math.max(peak, playing)
		table.insert(xs, os.clock() - t0)
		table.insert(ys, playing)
	end))

	return function()
		for _, connection in connections do
			connection:Disconnect()
		end
		local byId = {}
		for _, play in plays do
			if not play.looped and play.id ~= "" then
				byId[play.id] = byId[play.id] or { name = play.name, list = {} }
				table.insert(byId[play.id].list, play)
			end
		end
		local pairsTotal, pairsIdentical, stacks = 0, 0, {}
		local offenders = {}
		for id, entry in byId do
			local list = entry.list
			local identical, stacked, close = 0, 0, 0
			for index = 2, #list do
				local a, b = list[index - 1], list[index]
				local gap = b.t - a.t
				if gap <= CONFIG.repeatWindow then
					pairsTotal += 1
					close += 1
					if math.abs(a.speed - b.speed) < 0.005 then
						pairsIdentical += 1
						identical += 1
					end
				end
				if gap < 0.03 then
					stacked += 1
				end
			end
			-- Random pitch lands on near-equal values now and then, so a sound is only
			-- repetitive when most of its back-to-back plays are identical.
			if identical >= 3 and identical / close >= 0.5 then
				table.insert(offenders, { name = entry.name, id = id, plays = #list, identical_repeats = identical })
			end
			if stacked >= 3 then
				table.insert(stacks, string.format("%s x%d", entry.name, stacked + 1))
			end
		end
		table.sort(offenders, function(a, b)
			return a.identical_repeats > b.identical_repeats
		end)
		R.metric("sounds_hooked", hooked)
		R.metric("plays_recorded", #plays)
		R.metric("concurrent_playing_max", peak)
		if pairsTotal >= 5 then
			R.metric("repeat_identical_pct", pairsIdentical / pairsTotal * 100, 0)
		end
		R.metric("stacked_sounds", #stacks)
		R.info("most_repeated_identical", { table.unpack(offenders, 1, math.min(#offenders, 8)) })
		R.line("concurrency", "Sounds playing at once", "seconds", "sounds", xs, ys)

		if #offenders > 0 then
			R.finding({
				id = "AUDIO_REPETITIVE",
				category = "audio",
				severity = "minor",
				title = #offenders .. " sound(s) repeat back to back with no pitch variation",
				detail = "The same sample at the same pitch several times in a row is quickly recognised and becomes fatiguing; it is the audio equivalent of a tiled texture.",
				evidence = string.format("%s: %d identical repeats in %d plays", offenders[1].name, offenders[1].identical_repeats, offenders[1].plays),
				system = offenders[1].id,
				fix = "Vary PlaybackSpeed by about 5 to 10 percent and volume slightly per play, or rotate 3 to 5 variants without immediate repeats (see modules/AudioVariation.luau).",
				effort = "S",
			})
		end
		if #stacks > 0 then
			R.finding({
				id = "AUDIO_STACKING",
				category = "audio",
				severity = "major",
				title = "The same sound is started several times in the same instant",
				detail = "Copies of one sample starting together add up to a loud, phasey spike. It usually means a sound is played once per hit part, per target or per replicated event instead of once per action.",
				evidence = table.concat(stacks, ", ", 1, math.min(#stacks, 5)),
				fix = "Play once per action, and cap concurrent instances per sound with a minimum interval of 30 to 50 ms.",
				effort = "S",
			})
		end
		if peak > 40 then
			R.finding({
				id = "AUDIO_CONCURRENCY_HIGH",
				category = "audio",
				severity = "minor",
				title = peak .. " sounds playing at once",
				detail = "Past a couple of dozen voices nothing is distinguishable and important cues are masked.",
				evidence = "peak concurrent Sound.IsPlaying = " .. peak,
				fix = "Give each category a voice budget, drop or duck low-priority sounds, and shorten tails.",
				effort = "M",
			})
		end
		R.limit("Only Sound instances that existed in Workspace, SoundService or PlayerGui are hooked; sounds played from other containers or through AudioPlayer are not seen.")
		R.limit("Loudness balance, timing against animation and audio-visual sync are not measured.")
		return R.finish()
	end
end

return GF.record(TOOL, CONFIG, begin)
