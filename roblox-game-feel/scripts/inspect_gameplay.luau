--[[ inspect_gameplay: build the raw material for a game-feel profile.
Datamodel: any (Edit is enough). Read-only. Run this first.

Reports engine settings that shape feel (movement, camera, respawn, gravity,
authority mode), a census of feel-relevant instances, which mechanics and
accessibility settings the code appears to contain, and a genre guess.
Everything under info.signals and info.genre_guess is INFERRED from names and
code tokens: confirm the genre and the intended experience with the team.
]]
local CONFIG = {
	print = false, -- also print the JSON to the output log (prefix GAMEFEEL_RESULT)
	maxScripts = 1500, -- stop reading sources after this many scripts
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

local R = GF.new("inspect_gameplay", "profile", CONFIG)
local Players = game:GetService("Players")
local StarterPlayer = game:GetService("StarterPlayer")

-- Engine settings -----------------------------------------------------------
local settings = {}
local function grab(group, inst, properties)
	local out = {}
	for _, property in properties do
		local value = GF.get(inst, property)
		if value ~= nil then
			out[property] = typeof(value) == "EnumItem" and value.Name or (type(value) == "number" and GF.round(value, 3)) or value
		end
	end
	settings[group] = out
	return out
end
local sp = grab("StarterPlayer", StarterPlayer, { "CharacterWalkSpeed", "CharacterJumpHeight", "CharacterJumpPower", "CharacterUseJumpPower", "CharacterMaxSlopeAngle", "CameraMode", "CameraMaxZoomDistance", "CameraMinZoomDistance", "DevComputerMovementMode", "DevTouchMovementMode", "DevComputerCameraMovementMode", "DevTouchCameraMovementMode", "AutoJumpEnabled", "EnableMouseLockOption", "HealthDisplayDistance", "NameDisplayDistance" })
local ws = grab("Workspace", workspace, { "Gravity", "StreamingEnabled", "StreamingTargetRadius", "AuthorityMode", "SignalBehavior", "PhysicsSteppingMethod", "FallenPartsDestroyHeight", "UseFixedSimulation" })
local pl = grab("Players", Players, { "RespawnTime", "MaxPlayers", "CharacterAutoLoads" })
grab("SoundService", game:GetService("SoundService"), { "RespectFilteringEnabled", "CharacterSoundsUseNewApi", "DefaultListenerLocation" })
grab("StarterGui", game:GetService("StarterGui"), { "ScreenOrientation", "ShowDevelopmentGui" })
R.info("settings", settings)
R.info("place", { name = game.Name, place_id = game.PlaceId, universe_id = game.GameId })

R.metric("walk_speed_setting", sp.CharacterWalkSpeed)
R.metric("jump_height_setting", sp.CharacterJumpHeight)
R.metric("jump_power_setting", sp.CharacterJumpPower)
R.metric("uses_jump_power", sp.CharacterUseJumpPower)
R.metric("max_slope_deg", sp.CharacterMaxSlopeAngle)
R.metric("gravity", ws.Gravity)
R.metric("respawn_time_s", pl.RespawnTime)
R.metric("max_players", pl.MaxPlayers)
R.metric("authority_mode", ws.AuthorityMode)

-- Custom character and player scripts (overrides of the default controller, camera, Animate).
local overrides = {}
for _, containerName in { "StarterPlayerScripts", "StarterCharacterScripts" } do
	local container = StarterPlayer:FindFirstChild(containerName)
	if container then
		for _, child in container:GetChildren() do
			table.insert(overrides, containerName .. "." .. child.Name)
		end
	end
end
local starterCharacter = StarterPlayer:FindFirstChild("StarterCharacter")
R.info("player_script_overrides", overrides)
R.metric("custom_starter_character", starterCharacter ~= nil)

-- Character dimensions: measured from a live or starter character when one exists.
local sample = starterCharacter
if not sample and GF.datamodel() == "Client" then
	sample = GF.character(3)
end
if sample and sample:IsA("Model") then
	local size = sample:GetExtentsSize()
	R.metric("character_height_studs", size.Y)
	R.metric("character_width_studs", math.max(size.X, size.Z))
	local humanoid = sample:FindFirstChildOfClass("Humanoid")
	if humanoid then
		R.metric("rig_type", humanoid.RigType.Name)
		R.metric("hip_height_studs", humanoid.HipHeight)
	end
else
	R.limit("Character size not measured (no StarterCharacter and no live character). Re-run in the Client datamodel during a playtest to measure the real avatar.")
end

-- Census ----------------------------------------------------------------------
local CLASSES = { "Script", "LocalScript", "ModuleScript", "RemoteEvent", "UnreliableRemoteEvent", "RemoteFunction", "BindableEvent", "Animation", "Sound", "AudioPlayer", "SoundGroup", "ParticleEmitter", "Beam", "Trail", "Highlight", "ScreenGui", "BillboardGui", "GuiButton", "Tool", "Humanoid", "VehicleSeat", "Seat", "ProximityPrompt", "ClickDetector", "InputAction", "InputContext", "ControllerManager", "Constraint", "BasePart" }
local census = {}
for _, className in CLASSES do
	census[className] = 0
end
local unanchored = 0
local scripts = {}
local total = GF.each(GF.ROOTS, function(inst)
	for _, className in CLASSES do
		if inst:IsA(className) then
			census[className] += 1
		end
	end
	if inst:IsA("BasePart") and not inst.Anchored then
		unanchored += 1
	end
	if inst:IsA("LuaSourceContainer") and #scripts < CONFIG.maxScripts then
		table.insert(scripts, inst)
	end
end)
census.UnanchoredBasePart = unanchored
R.info("census", census)
R.metric("instances_scanned", total)
R.metric("scripts_total", census.Script + census.LocalScript + census.ModuleScript)
R.metric("remotes_total", census.RemoteEvent + census.UnreliableRemoteEvent + census.RemoteFunction)

-- Code signals ----------------------------------------------------------------
-- Each group counts the scripts that mention any of its tokens. Plain substring
-- matching: a signal says "worth looking here", nothing more.
local GROUPS = {
	genre_shooters = { "recoil", "Recoil", "ammo", "Ammo", "reload", "Reload", "bullet", "Bullet", "magazine", "hitscan" },
	genre_battlegrounds = { "combo", "Combo", "parry", "Parry", "stun", "Stun", "ragdoll", "Ragdoll", "M1", "uppercut", "knockback", "Knockback" },
	genre_racing = { "VehicleSeat", "drift", "Drift", "lap", "Lap", "throttle", "Throttle", "steer", "Steer", "nitro", "Nitro" },
	genre_platformers = { "checkpoint", "Checkpoint", "doubleJump", "DoubleJump", "coyote", "Coyote", "wallJump", "WallJump", "obby", "Obby" },
	genre_simulators = { "rebirth", "Rebirth", "pet", "Pet", "egg", "Egg", "multiplier", "Multiplier", "sell", "Sell" },
	["genre_incremental-games"] = { "upgrade", "Upgrade", "prestige", "Prestige", "tycoon", "Tycoon", "dropper", "Dropper", "offline", "Offline", "perSecond", "PerSecond" },
	genre_survival = { "hunger", "Hunger", "thirst", "Thirst", "craft", "Craft", "harvest", "Harvest", "stamina", "Stamina", "campfire" },
	["genre_hero-shooters"] = { "ultimate", "Ultimate", "ability", "Ability", "hero", "Hero", "cooldown", "Cooldown" },
	combat = { "TakeDamage", "hitbox", "Hitbox", "Raycast", "damage", "Damage" },
	mech_sprint = { "sprint", "Sprint" },
	mech_dash = { "dash", "Dash" },
	mech_slide = { "slide", "Slide" },
	mech_double_jump = { "doubleJump", "DoubleJump", "double_jump" },
	mech_fly_glide = { "glide", "Glide", "flying", "Flying", "jetpack" },
	mech_wall = { "wallRun", "WallRun", "wallJump", "WallJump", "climb", "Climb" },
	feel_input_buffer = { "buffer", "Buffer", "coyote", "Coyote" },
	feel_hitstop = { "hitstop", "Hitstop", "HitStop", "hitStop", "freezeFrame" },
	feel_camera_shake = { "shake", "Shake", "trauma" },
	feel_pooling = { "pool", "Pool" },
	access_reduced_motion = { "ReducedMotionEnabled" },
	access_shake_setting = { "ShakeScale", "shakeScale", "ShakeIntensity", "ScreenShakeEnabled", "CameraShakeEnabled" },
	access_sensitivity = { "sensitivity", "Sensitivity" },
	access_volume_settings = { "MusicVolume", "SfxVolume", "SFXVolume", "musicVolume", "sfxVolume" },
	input_action_system = { "InputAction", "InputBinding", "InputContext" },
	input_context_action = { "ContextActionService" },
	input_touch_aware = { "TouchEnabled", "PreferredInput", "TouchTap", "TouchStarted" },
	input_gamepad = { "Gamepad", "ButtonR2", "ButtonA", "Thumbstick" },
	net_prediction = { "predict", "Predict", "reconcil", "Reconcil", "rollback", "Rollback", "BindToSimulation" },
	net_ownership = { "SetNetworkOwner" },
	net_server_time = { "GetServerTimeNow" },
	reward_leaderstats = { "leaderstats" },
}
local signals, readable = {}, 0
for name in GROUPS do
	signals[name] = 0
end
for index, inst in scripts do
	if index % 40 == 0 then
		task.wait()
	end
	local source = GF.source(inst)
	if source then
		readable += 1
		for name, tokens in GROUPS do
			for _, token in tokens do
				if string.find(source, token, 1, true) then
					signals[name] += 1
					break
				end
			end
		end
	end
end
R.info("signals", signals)
R.metric("scripts_read", readable)
if readable == 0 and #scripts > 0 then
	R.limit("Script sources could not be read from this context, so code signals and the genre guess are empty. Use script_grep / script_read or the offline static_scan.py instead.")
end

local ranked = {}
for name, count in signals do
	if string.sub(name, 1, 6) == "genre_" and count > 0 then
		table.insert(ranked, { genre = string.sub(name, 7), scripts = count })
	end
end
table.sort(ranked, function(a, b)
	return a.scripts > b.scripts
end)
if census.VehicleSeat > 0 then
	table.insert(ranked, 1, { genre = "racing", scripts = signals.genre_racing, note = "VehicleSeat instances present" })
end
R.info("genre_guess", { source = "inferred", candidates = ranked, note = "Counts of scripts mentioning genre-typical words. Confirm with the team before choosing a genre profile." })

-- Genre-independent findings ---------------------------------------------------
local respawn = pl.RespawnTime
if type(respawn) == "number" and respawn > 5 then
	R.finding({
		id = "RESPAWN_DELAY_LONG",
		category = "pacing",
		severity = respawn > 8 and "major" or "minor",
		basis = "static",
		confidence = "high",
		title = string.format("Respawn takes %.0f seconds", respawn),
		detail = "Players.RespawnTime keeps a defeated player out of the game with nothing to do. Unless a round structure or spectating fills that time, it is pure waiting.",
		evidence = "Players.RespawnTime = " .. tostring(respawn),
		system = "Players.RespawnTime",
		fix = "Bring the delay toward 3 to 5 seconds, or fill it (kill cam, spectate, loadout choice). Check for a custom respawn flow before changing: CharacterAutoLoads = " .. tostring(pl.CharacterAutoLoads) .. ".",
		effort = "S",
	})
end
if census.Sound > 20 and census.SoundGroup == 0 and census.AudioPlayer == 0 then
	R.finding({
		id = "NO_AUDIO_CATEGORIES",
		category = "audio",
		severity = "minor",
		basis = "static",
		confidence = "high",
		title = "No SoundGroups: music, effects and UI audio cannot be balanced or muted separately",
		evidence = census.Sound .. " Sound instances, 0 SoundGroups",
		fix = "Create SoundGroups (for example Music, SFX, UI, Ambience), assign every Sound, and expose per-group volume in settings.",
		effort = "M",
	})
end

R.limit("Static inspection only: nothing here was measured during play.")
return R.finish()
