--[[ source_scan: apply the shared code heuristics to every script in the place.
Datamodel: Edit (sources are most reliably readable there). Read-only.

Same rules and same matching as scripts/static_scan.py (offline). Every finding
has basis "heuristic": a pattern matched near a line of code. Read the flagged
code (script_read) before reporting any of them as a real problem.
]]
local CONFIG = {
	print = false,
	maxFindings = 60, -- total findings returned
	maxPerRule = 8, -- findings returned per rule (the full count is still reported in metrics)
	maxSourceBytes = 300000, -- skip very large (usually generated or vendored) scripts
	skipNames = { "PlayerModule", "CameraModule", "ControlModule", "Animate", "Health", "RbxCharacterSounds", "ChatScript", "BubbleChat", "Packages", "_Index", "node_modules", "DevPackages" },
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

--#region rules
-- Generated from schemas/source_rules.json by sync_embeds.py.
local RULES_JSON = [==[[{"id":"FRAME_DEP_MOTION","category":"physics","severity":"major","confidence":"medium","scope":"any","anchor":["RenderStepped:Connect(function()","Heartbeat:Connect(function()","Stepped:Connect(function()","PreRender:Connect(function()","PreSimulation:Connect(function()","PostSimulation:Connect(function()","PreAnimation:Connect(function()"],"before":0,"after":14,"near_any":[".CFrame =",".CFrame *=",".Position =",".Position +=",".Position -=","AssemblyLinearVelocity =","AssemblyLinearVelocity +=",".Velocity =",":Lerp(",":PivotTo("],"near_none":["os.clock()","tick()","time()","deltaTime","GetServerTimeNow"],"title":"Per-frame motion ignores delta time","detail":"A frame callback that takes no delta-time argument moves or interpolates something, so the result changes with frame rate (a 144 FPS client moves faster or smooths harder than a 30 FPS phone).","fix":"Take the dt argument and scale by it: position += velocity * dt; for smoothing use alpha = 1 - math.exp(-rate * dt) in place of a constant Lerp alpha.","effort":"S"},{"id":"CONSTANT_LERP_SMOOTHING","category":"camera","severity":"minor","confidence":"low","scope":"client","anchor":[":Lerp("],"before":12,"after":0,"near_any":["RenderStepped","PreRender","BindToRenderStep","Heartbeat"],"near_none":["math.exp","deltaTime","* dt","*dt","dt *","dt*","dt /","dt/","/ dt"],"title":"Smoothing uses a constant Lerp alpha per frame","detail":"Lerp(target, constant) every frame converges at a speed tied to frame rate, so camera or follow smoothing feels different on every device.","fix":"Use alpha = 1 - math.exp(-rate * dt), or a spring stepped with dt.","effort":"S","per_file":true},{"id":"INPUT_HANDLER_YIELDS","category":"input","severity":"major","confidence":"medium","scope":"client","anchor":["InputBegan:Connect(","Activated:Connect(","MouseButton1Click:Connect(","MouseButton1Down:Connect(","TouchTap:Connect(",".Pressed:Connect(","BindAction("],"before":0,"after":8,"near_any":["task.wait("," wait(","\twait(",":InvokeServer(",":WaitForChild("],"title":"Input handler yields before giving local feedback","detail":"The handler waits (a timer, WaitForChild, or a server round trip via InvokeServer) within a few lines of receiving the input, so the first perceivable response is delayed by that wait plus network latency.","fix":"Play the local acknowledgement (animation, sound, UI press state) on the same frame as the input, then send the request with FireServer and reconcile when the server answers.","effort":"M"},{"id":"CLIENT_APPLIES_DAMAGE","category":"combat","severity":"major","confidence":"medium","scope":"client","anchor":[":TakeDamage(",".Health -=",".Health = "],"before":0,"after":0,"near_none":["MaxHealth","--"],"title":"Client script changes Humanoid health directly","detail":"Health changed on a client does not replicate for other players' characters, and on the local character it is a client-authoritative write. Either it is a silent desync or an exploit surface.","fix":"Send a request to the server, validate range, timing and line of sight there, apply damage on the server. Keep only cosmetic prediction (hit marker, flash) on the client.","effort":"M"},{"id":"SERVER_TRUSTS_CLIENT_DAMAGE","category":"combat","severity":"critical","confidence":"medium","scope":"server","anchor":["OnServerEvent:Connect(function("],"before":0,"after":14,"anchor_line_any":["damage","Damage","dmg","amount","Amount"],"near_any":[":TakeDamage(",".Health -=",".Health = "],"title":"Server applies a damage value sent by the client","detail":"The remote handler receives a damage-like argument from the client and applies health changes nearby. A modified client can send any number.","fix":"Send only intent (which attack, aim direction, target id). Look up damage on the server from the attack definition and validate cooldown, range and line of sight.","effort":"M"},{"id":"REMOTE_FIRED_EVERY_FRAME","category":"network","severity":"major","confidence":"medium","scope":"client","anchor":["RenderStepped:Connect(","Heartbeat:Connect(","PreRender:Connect(","PreSimulation:Connect(","PostSimulation:Connect(","BindToRenderStep("],"before":0,"after":18,"near_any":[":FireServer(",":InvokeServer("],"near_none":["os.clock()","tick()","accum","Accum","lastSend","lastSent","LastSend","SEND_RATE","SEND_INTERVAL","sendInterval","sendRate","throttle","Throttle"],"title":"Remote fired from a per-frame callback with no throttle","detail":"Firing a remote every frame sends 60 or more messages a second per player (more on high-refresh clients), which crowds out other replication and scales badly with player count.","fix":"Send at a fixed rate (10 to 20 Hz) with an accumulator, send only on change, and use UnreliableRemoteEvent for continuous state such as aim direction.","effort":"S"},{"id":"TOUCHED_DAMAGE_NO_DEBOUNCE","category":"combat","severity":"major","confidence":"medium","scope":"server","anchor":[".Touched:Connect("],"before":2,"after":14,"near_any":[":TakeDamage(",".Health -=",".Health = "],"near_none":["debounce","Debounce","cooldown","Cooldown","os.clock()","tick()","lastHit","LastHit","alreadyHit","AlreadyHit","hitList","HitList","table.find(","hitHumanoids","[humanoid]","[hum]"],"title":"Touched-based damage with no per-target debounce","detail":"Touched fires once per overlapping part pair and keeps firing while parts move, so one swing can hit many times or not at all depending on physics timing. Hit timing will not match the animation.","fix":"Open a hit window from an animation marker, query once per frame with GetPartsInPart or a shapecast, and record each humanoid hit during the window so it is damaged once.","effort":"M"},{"id":"ACTION_ANIM_LOW_PRIORITY","category":"animation","severity":"major","confidence":"medium","scope":"any","anchor":["Enum.AnimationPriority.Core","Enum.AnimationPriority.Idle"],"before":6,"after":2,"near_any":["ttack","lash","wing","hoot","unch","ick","ast","bility","eload","ash"],"title":"Attack or ability animation given Core or Idle priority","detail":"Core and Idle are the lowest priorities; the default walk and jump animations override them, so the action animation is partly or fully hidden while moving.","fix":"Set Enum.AnimationPriority.Action (or Action2 to Action4 for layered overrides) on action tracks, in the asset or on the track before Play.","effort":"S"},{"id":"ANIM_PRIORITY_NOT_SET","category":"animation","severity":"info","confidence":"low","scope":"any","anchor":[":LoadAnimation("],"before":0,"after":0,"file_none":[".Priority"],"title":"Animation tracks loaded without setting a priority in code","detail":"Priority then comes from each uploaded asset. That is fine when assets are authored carefully; verify with animation_audit during a playtest that action tracks are not overridden by movement.","fix":"Check the runtime priorities reported by animation_audit; set track.Priority in code where an asset is wrong.","effort":"S","per_file":true},{"id":"DEPRECATED_HUMANOID_LOADANIMATION","category":"animation","severity":"minor","confidence":"high","scope":"any","anchor":["umanoid:LoadAnimation(","hum:LoadAnimation(","Hum:LoadAnimation("],"before":0,"after":0,"title":"Humanoid:LoadAnimation is deprecated","detail":"Loading through the Humanoid can create a second Animator on the client and break animation replication.","fix":"Use the Animator: humanoid:WaitForChild(\"Animator\"):LoadAnimation(animation).","effort":"S","per_file":true},{"id":"SOUND_NO_VARIATION","category":"audio","severity":"minor","confidence":"low","scope":"any","anchor":[":Play()"],"before":0,"after":0,"file_any":["Sound","sound","Sfx","SFX","sfx"],"file_none":["PlaybackSpeed","PitchShift","Pitch","AudioVariation","SoundVariation"],"title":"Sounds played with no pitch or volume variation","detail":"This script plays sounds but never varies PlaybackSpeed. Frequently repeated sounds (footsteps, hits, collects) become fatiguing when identical every time.","fix":"Randomise PlaybackSpeed by about plus or minus 5 to 10 percent and volume by a few percent for repeated sounds, or rotate between variants (see modules/AudioVariation.luau).","effort":"S","per_file":true},{"id":"CAMERA_SHAKE_NO_SETTING","category":"camera","severity":"minor","confidence":"medium","scope":"client","anchor":["Shake","shake"],"before":0,"after":0,"file_any":["Camera","camera"],"project_none":["ReducedMotionEnabled","ShakeScale","shakeScale","ShakeIntensity","shakeIntensity","ScreenShakeEnabled","screenShakeEnabled","CameraShakeEnabled"],"title":"Camera shake with no intensity setting or reduced-motion check","detail":"The project shakes the camera but nothing reads GuiService.ReducedMotionEnabled or a shake-intensity setting, so players who get motion sick cannot turn it down.","fix":"Route shake through one controller with an intensity scale, default the scale to 0 when GuiService.ReducedMotionEnabled is true, and expose a slider (see modules/FeedbackController.luau).","effort":"S","per_file":true},{"id":"UNBOUNDED_RANDOM_SHAKE","category":"camera","severity":"minor","confidence":"low","scope":"client","anchor":["math.random("],"before":3,"after":3,"near_any":["amera.CFrame =","amera.CFrame *=","CameraOffset"],"title":"Camera shake built from raw math.random each frame","detail":"White-noise shake has no falloff curve and jumps discontinuously, which reads as jitter and is the usual cause of excessive or nauseating shake.","fix":"Use trauma-based shake: keep a 0..1 trauma value that decays over time, shake amount = trauma squared, sample smooth noise (math.noise) and clamp to a maximum angle (see modules/CameraFeedback.luau).","effort":"S","per_file":true},{"id":"KEYBOARD_ONLY_ACTION","category":"mobile","severity":"minor","confidence":"low","scope":"client","anchor":["Enum.KeyCode."],"before":0,"after":0,"file_none":["TouchEnabled","PreferredInput","ContextActionService","TouchTap","TouchStarted","InputAction","InputBinding","Enum.KeyCode.Button","Activated","MouseButton1"],"title":"Action bound to a keyboard key with no touch or gamepad path in the same script","detail":"This script reads keyboard keys and contains no touch, gamepad or button handling. If no other script exposes the same action, touch players cannot use it.","fix":"Bind through the Input Action System (InputAction with keyboard, gamepad and UIButton bindings) or add an on-screen button that calls the same function.","effort":"M","per_file":true},{"id":"RUNTIME_EFFECT_INSTANCING","category":"performance","severity":"minor","confidence":"low","scope":"any","anchor":["Instance.new(\"ParticleEmitter\"","Instance.new(\"Sound\"","Instance.new(\"Beam\"","Instance.new(\"Trail\"","Instance.new(\"Explosion\""],"before":0,"after":0,"file_none":["Pool","pool"],"title":"Effect instances created at runtime without pooling","detail":"Creating and destroying emitters or sounds per event costs allocation and replication (if on the server) and causes hitches when many fire at once.","fix":"Clone from prebuilt templates through a pool with a concurrency budget (see modules/EffectPool.luau).","effort":"M","per_file":true},{"id":"SERVER_DRIVEN_COSMETICS","category":"network","severity":"minor","confidence":"low","scope":"server","anchor":["TweenService:Create(",":Emit(","Instance.new(\"ParticleEmitter\""],"before":0,"after":0,"title":"Cosmetic effects driven from the server","detail":"Tweens and particle bursts run on the server replicate at the network rate, arrive late for every client, look stepped, and cost server time and bandwidth.","fix":"Have the server fire one event describing what happened; each client plays the tween or particles locally. Keep gameplay-relevant state on the server.","effort":"M","per_file":true},{"id":"LEGACY_WAIT","category":"performance","severity":"info","confidence":"high","scope":"any","anchor":["wait("],"anchor_word":true,"before":0,"after":0,"title":"Legacy wait() used","detail":"Global wait() throttles and resumes late under load (commonly 1/30 s or worse), which adds timing error to anything gameplay-facing.","fix":"Use task.wait(), or drive timing from a frame signal with dt.","effort":"S","per_file":true}]]==]
--#endregion

local R = GF.new("source_scan", "source", CONFIG)
local rules = HttpService:JSONDecode(RULES_JSON)

local function containsAny(text, needles)
	for _, needle in needles do
		if string.find(text, needle, 1, true) then
			return true
		end
	end
	return false
end

local CLIENT_ROOTS = { StarterPlayer = true, StarterGui = true, ReplicatedFirst = true, StarterPack = true }
local SERVER_ROOTS = { ServerScriptService = true, ServerStorage = true }
local function sideOf(inst, rootName)
	if inst:IsA("LocalScript") then
		return "client"
	end
	if inst:IsA("Script") then
		local context = GF.get(inst, "RunContext")
		if context == Enum.RunContext.Client then
			return "client"
		end
		return "server"
	end
	if CLIENT_ROOTS[rootName] then
		return "client"
	end
	if SERVER_ROOTS[rootName] then
		return "server"
	end
	return "shared"
end

local function skipped(inst)
	local node = inst
	while node and node ~= game do
		if table.find(CONFIG.skipNames, node.Name) then
			return true
		end
		node = node.Parent
	end
	return false
end

-- Collect sources.
local files, unreadable, tooLarge = {}, 0, 0
GF.each({ "Workspace", "ReplicatedFirst", "ReplicatedStorage", "ServerScriptService", "ServerStorage", "StarterGui", "StarterPack", "StarterPlayer" }, function(inst, rootName)
	if not inst:IsA("LuaSourceContainer") or skipped(inst) then
		return
	end
	local source = GF.source(inst)
	if not source then
		unreadable += 1
	elseif #source > CONFIG.maxSourceBytes then
		tooLarge += 1
	else
		table.insert(files, { path = GF.path(inst), side = sideOf(inst, rootName), text = string.gsub(source, "\r\n", "\n") })
	end
end)

local function isWordStart(line, index)
	if index == 1 then
		return true
	end
	local previous = string.sub(line, index - 1, index - 1)
	return not string.match(previous, "[%w%._:]")
end

local function anchorHit(rule, line)
	for _, anchor in rule.anchor do
		local at = string.find(line, anchor, 1, true)
		while at do
			if not rule.anchor_word or isWordStart(line, at) then
				return true
			end
			at = string.find(line, anchor, at + 1, true)
		end
	end
	return false
end

local hitCounts, returned = {}, 0
for ruleIndex, rule in rules do
	hitCounts[rule.id] = 0
	local suppressed = false
	if rule.project_none then
		for _, file in files do
			if containsAny(file.text, rule.project_none) then
				suppressed = true
				break
			end
		end
	end
	if not suppressed then
		for fileIndex, file in files do
			if fileIndex % 60 == 0 then
				task.wait()
			end
			local scope = rule.scope or "any"
			local applies = not ((scope == "client" and file.side == "server") or (scope == "server" and file.side ~= "server"))
			if applies and rule.file_any and not containsAny(file.text, rule.file_any) then
				applies = false
			end
			if applies and rule.file_none and containsAny(file.text, rule.file_none) then
				applies = false
			end
			if applies then
				file.lines = file.lines or string.split(file.text, "\n")
				local lines = file.lines
				local before, after = rule.before or 0, rule.after or 0
				for index, line in lines do
					local ok = anchorHit(rule, line) and not string.match(line, "^%s*%-%-")
					if ok and rule.anchor_line_any and not containsAny(line, rule.anchor_line_any) then
						ok = false
					end
					if ok then
						local window = table.concat(lines, "\n", math.max(1, index - before), math.min(#lines, index + after))
						if rule.near_all then
							for _, needle in rule.near_all do
								if not string.find(window, needle, 1, true) then
									ok = false
									break
								end
							end
						end
						if ok and rule.near_any and not containsAny(window, rule.near_any) then
							ok = false
						end
						if ok and rule.near_none and containsAny(window, rule.near_none) then
							ok = false
						end
					end
					if ok then
						hitCounts[rule.id] += 1
						if hitCounts[rule.id] <= CONFIG.maxPerRule and returned < CONFIG.maxFindings then
							returned += 1
							R.finding({
								id = rule.id,
								category = rule.category,
								severity = rule.severity,
								basis = "heuristic",
								confidence = rule.confidence or "medium",
								title = rule.title,
								detail = rule.detail,
								evidence = string.sub(string.gsub(line, "^%s+", ""), 1, 160),
								system = file.path .. ":" .. index,
								fix = rule.fix,
								effort = rule.effort or "M",
							})
						end
						if rule.per_file then
							break
						end
					end
				end
			end
		end
	end
end

local totalHits = 0
for id, count in hitCounts do
	totalHits += count
	if count > 0 then
		R.metric("hits_" .. id, count)
	end
end
R.metric("files_scanned", #files)
R.metric("rules_applied", #rules)
R.metric("heuristic_hits", totalHits)
R.metric("scripts_unreadable", unreadable)
R.metric("scripts_skipped_large", tooLarge)

if totalHits > returned then
	R.limit(string.format("%d pattern hits found, %d returned (see hits_* metrics for full counts per rule).", totalHits, returned))
end
if #files == 0 and unreadable > 0 then
	R.fail("No script source could be read from this context. Run in the Edit datamodel, or export the source and use scripts/static_scan.py.")
end
R.limit("Pattern matches are leads. Read each flagged location before reporting it as a problem.")
R.limit("Default Roblox player scripts and package folders are skipped: " .. table.concat(CONFIG.skipNames, ", ") .. ".")
return R.finish()
