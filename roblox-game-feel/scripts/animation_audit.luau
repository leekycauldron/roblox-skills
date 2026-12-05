--[[ animation_audit: animation assets, and what actually plays on the character.
Datamodel: Edit for the static part; Client during a playtest for the runtime part.
Read-only.

Static (any datamodel): Animation instances with missing or duplicated ids.
Runtime (Client): samples the local character's playing tracks every frame for
CONFIG.duration seconds and reports tracks that failed to load, action tracks
at low priority, locomotion with no movement animation, zero-fade starts, and
track count against the Server Authority limit.

  action = "run" | "start" | "stop"   (Client only)

Move, jump, attack and use abilities while it records. Clipping, weak
anticipation and unclear telegraphs need eyes: capture video with the Studio
MCP and judge against references/animation-design.md.
]]
local CONFIG = {
	print = false,
	action = "run",
	duration = 10,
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

local TOOL = "animation_audit"

local function static(R)
	local total, missing = 0, 0
	local byId, missingPaths = {}, {}
	GF.each(GF.ROOTS, function(inst)
		if inst:IsA("Animation") then
			total += 1
			local id = inst.AnimationId
			if id == "" or id == "rbxassetid://0" or id == "rbxassetid://" then
				missing += 1
				if #missingPaths < 8 then
					table.insert(missingPaths, GF.path(inst))
				end
			else
				byId[id] = (byId[id] or 0) + 1
			end
		end
	end)
	local unique = 0
	for _ in byId do
		unique += 1
	end
	R.metric("animations_total", total)
	R.metric("animations_unique_ids", unique)
	R.metric("animations_missing_id", missing)
	if missing > 0 then
		R.finding({
			id = "ANIMATION_MISSING_ID",
			category = "animation",
			severity = "major",
			basis = "static",
			confidence = "high",
			title = missing .. " Animation instance(s) have no AnimationId",
			detail = "These will play nothing. The action they belong to has no visible animation.",
			evidence = table.concat(missingPaths, ", "),
			system = missingPaths[1],
			fix = "Assign the uploaded animation id, or remove the unused instance.",
			effort = "S",
		})
	end
end

if GF.datamodel() ~= "Client" then
	local R = GF.new(TOOL, "static", CONFIG)
	static(R)
	R.limit("Static pass only. Run in the Client datamodel during a playtest to see which tracks play, at what priority, and whether they loaded.")
	return R.finish()
end

local function begin()
	local R = GF.new(TOOL, "record", CONFIG)
	local character, humanoid, root = GF.character(10)
	local animator = humanoid and humanoid:FindFirstChildOfClass("Animator")
	if not animator then
		R.fail("The local character has no Humanoid Animator. Custom rigs driven by AnimationController need that Animator passed in by editing this script.")
		return R.finish()
	end
	static(R)

	local seen = {} -- track -> record
	local order = {}
	local t0 = os.clock()
	local frames, movingFrames, movingNoLocomotion, maxConcurrent = 0, 0, 0, 0
	local newThisFrame = {}
	local played = animator.AnimationPlayed:Connect(function(track)
		newThisFrame[track] = os.clock()
	end)
	local sampler = RunService.Heartbeat:Connect(function()
		frames += 1
		local now = os.clock() - t0
		local tracks = animator:GetPlayingAnimationTracks()
		maxConcurrent = math.max(maxConcurrent, #tracks)
		local speed = Vector3.new(root.AssemblyLinearVelocity.X, 0, root.AssemblyLinearVelocity.Z).Magnitude
		local grounded = humanoid.FloorMaterial ~= Enum.Material.Air
		local locomotion = false
		for _, track in tracks do
			local record = seen[track]
			if not record then
				local priority = GF.get(track, "Priority")
				record = { name = track.Name, id = track.Animation and track.Animation.AnimationId or "?", priority = priority and priority.Name or "?", looped = track.Looped, first = now, last = now, plays = 0, maxWeight = 0, zeroFade = false }
				-- The default Animate script plays a facial 'mood' animation that has no
				-- length on avatars without an animatable head; it is not a failed load.
				record.mood = track.Animation ~= nil and track.Animation.Parent ~= nil and track.Animation.Parent.Name == "mood"
				-- A track at full weight on the frame it starts was played with no fade-in.
				if newThisFrame[track] and track.WeightCurrent >= 0.99 then
					record.zeroFade = true
				end
				seen[track] = record
				table.insert(order, track)
			end
			if newThisFrame[track] then
				record.plays += 1
			end
			record.last = now
			record.length = track.Length
			record.maxWeight = math.max(record.maxWeight, track.WeightCurrent)
			if track.Looped and track.WeightCurrent > 0.3 and (record.priority == "Core" or record.priority == "Idle" or record.priority == "Movement") and math.abs(track.Speed) > 0.05 then
				-- Any looping low-priority track that is not the idle pose counts as locomotion.
				if not string.find(string.lower(record.name), "idle", 1, true) then
					locomotion = true
				end
			end
		end
		table.clear(newThisFrame)
		if grounded and speed > 4 then
			movingFrames += 1
			if not locomotion then
				movingNoLocomotion += 1
			end
		end
	end)

	return function()
		played:Disconnect()
		sampler:Disconnect()
		local recorded = os.clock() - t0
		local events, unloaded, zeroFade, actionLow = {}, {}, {}, {}
		local count = 0
		for _, track in order do
			local record = seen[track]
			count += 1
			table.insert(events, { t = record.first, t2 = record.last, lane = record.priority, label = record.name })
			if (record.length or 0) == 0 and record.last - record.first > 1 and not record.mood then
				table.insert(unloaded, record.name .. " " .. record.id)
			end
			if record.zeroFade and not record.looped and (record.priority == "Action" or string.sub(record.priority, 1, 6) == "Action") then
				table.insert(zeroFade, record.name)
			end
			if not record.looped and record.plays > 0 and (record.priority == "Core" or record.priority == "Idle") then
				table.insert(actionLow, record.name .. " (" .. record.priority .. ")")
			end
		end
		R.metric("recorded_s", recorded)
		R.metric("tracks_seen", count)
		R.metric("max_concurrent_tracks", maxConcurrent)
		R.metric("tracks_not_loaded", #unloaded)
		R.metric("tracks_zero_fade", #zeroFade)
		if movingFrames > 30 then
			R.metric("moving_without_locomotion_anim_pct", movingNoLocomotion / movingFrames * 100, 1)
		end
		R.timeline("tracks", "Animation tracks by priority", "seconds", events)

		if #unloaded > 0 then
			R.finding({
				id = "ANIMATION_NOT_LOADED",
				category = "animation",
				severity = "major",
				confidence = "medium",
				title = #unloaded .. " playing track(s) never loaded (length 0)",
				detail = "The track is 'playing' but has no keyframes, so the character does not animate. The usual causes are an animation owned by a different creator or group than the place, a moderated asset, or a wrong id.",
				evidence = table.concat(unloaded, "; ", 1, math.min(#unloaded, 5)),
				fix = "Open the Output window for 'failed to load animation' messages; re-upload the animation under the place's owner (user or group).",
				effort = "S",
			})
		end
		if #actionLow > 0 then
			R.finding({
				id = "ONE_SHOT_ANIM_LOW_PRIORITY",
				category = "animation",
				severity = "major",
				confidence = "medium",
				title = "One-shot animation(s) playing at Core or Idle priority",
				detail = "Non-looping tracks are almost always actions. At Core or Idle priority the walk and run animations override them.",
				evidence = table.concat(actionLow, ", ", 1, math.min(#actionLow, 6)),
				fix = "Set Priority to Action on these tracks.",
				effort = "S",
			})
		end
		if movingFrames > 60 and movingNoLocomotion / movingFrames > 0.3 then
			R.finding({
				id = "MOVING_WITHOUT_LOCOMOTION_ANIM",
				category = "animation",
				severity = "major",
				confidence = "medium",
				title = string.format("Character slides: no movement animation on %.0f%% of frames while running", movingNoLocomotion / movingFrames * 100),
				detail = "The character was moving on the ground with no looping movement track at meaningful weight. Either the Animate script is missing or replaced, or an action track is masking locomotion.",
				evidence = string.format("%d of %d moving frames", movingNoLocomotion, movingFrames),
				fix = "Check StarterCharacterScripts for a replaced Animate script and for looping Action-priority tracks that never stop.",
				effort = "M",
			})
		end
		if #zeroFade > 0 then
			R.finding({
				id = "ACTION_ANIM_ZERO_FADE",
				category = "animation",
				severity = "minor",
				confidence = "low",
				title = "Action animation(s) start with no blend-in",
				detail = "Starting at full weight on the first frame makes the pose pop. A very short fade (0.03 to 0.08 s) removes the pop without adding perceptible delay. Fighting games sometimes want the pop; treat as a style check.",
				evidence = table.concat(zeroFade, ", ", 1, math.min(#zeroFade, 6)),
				fix = "Call track:Play(0.05) for attacks; keep the default 0.1 or longer for non-urgent actions.",
				effort = "S",
			})
		end
		local authority = GF.get(workspace, "AuthorityMode")
		if authority and authority.Name == "Server" and maxConcurrent >= 8 then
			R.finding({
				id = "ANIM_TRACK_LIMIT",
				category = "animation",
				severity = "major",
				confidence = "medium",
				title = "Playing-track count reached the Server Authority limit of 8 per Animator",
				evidence = "max concurrent tracks = " .. maxConcurrent,
				fix = "Stop finished tracks, merge layered additive tracks, and avoid leaving zero-weight tracks playing.",
				effort = "M",
			})
		end

		R.limit("Only the local character's Animator is sampled. NPC and other players' animation needs a separate run with that Animator.")
		R.limit("Foot sliding from mismatched animation speed, clipping, anticipation and follow-through are not measured; review recorded video.")
		R.limit("Marker timing is not checked here: compare animation markers with combat_audit's damage times for hit-frame alignment.")
		return R.finish()
	end
end

return GF.record(TOOL, CONFIG, begin)
