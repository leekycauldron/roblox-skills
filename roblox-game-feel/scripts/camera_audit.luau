--[[ camera_audit: how the camera behaves while the game is played.
Datamodel: Client, during a playtest. Does not change the place.

Samples the camera after it has been updated each frame and reports field of
view changes, how far the camera's focus trails the character, shake (the
high-frequency part of rotation), roll, how often the character is hidden
behind geometry or off screen, and whether shake respects reduced motion.

  action = "run" | "start" | "stop"

Trigger the things that move the camera while it records: sprint, land from a
height, attack, take damage, use abilities. Do not move the mouse or right
stick during automated runs, so that all rotation jitter is the game's own.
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

local TOOL = "camera_audit"

local function begin()
	local R = GF.new(TOOL, "record", CONFIG)
	if not R.requires("Client") then
		return R.finish()
	end
	local character, humanoid, root = GF.character(10)
	if not character then
		R.fail("No live character for the local player.")
		return R.finish()
	end
	local camera = workspace.CurrentCamera
	local head = character:FindFirstChild("Head") or root
	local rayParams = RaycastParams.new()
	rayParams.FilterType = Enum.RaycastFilterType.Exclude
	rayParams.FilterDescendantsInstances = { character }

	local samples = {}
	local t0 = os.clock()
	local bindName = "__GameFeelCamera"
	local frame = 0
	RunService:BindToRenderStep(bindName, Enum.RenderPriority.Last.Value, function()
		frame += 1
		if #samples >= 20000 then
			return
		end
		local cf = camera.CFrame
		local rx, ry, rz = cf:ToOrientation() -- pitch, yaw, roll
		local sample = { t = os.clock() - t0, fov = camera.FieldOfView, pitch = rx, yaw = ry, roll = rz, offset = camera.Focus.Position - root.Position, distance = (cf.Position - head.Position).Magnitude }
		local _, onScreen = camera:WorldToViewportPoint(head.Position)
		sample.onScreen = onScreen
		if frame % 3 == 0 and sample.distance > 1 then -- occlusion check every third frame
			local hit = workspace:Raycast(cf.Position, head.Position - cf.Position, rayParams)
			sample.occluded = hit ~= nil and hit.Instance.Transparency < 0.5
			sample.checked = true
		end
		table.insert(samples, sample)
	end)

	return function()
		RunService:UnbindFromRenderStep(bindName)
		local n = #samples
		if n < 30 then
			R.fail("Too few camera samples recorded.")
			return R.finish()
		end
		local GuiService = game:GetService("GuiService")
		local reducedMotion = GF.get(GuiService, "ReducedMotionEnabled")
		R.metric("camera_type", camera.CameraType.Name)
		R.metric("camera_subject", camera.CameraSubject and camera.CameraSubject.ClassName or "none")
		R.metric("reduced_motion_enabled", reducedMotion)
		R.metric("samples", n)

		-- Field of view.
		local fovMin, fovMax, fovRate = math.huge, -math.huge, 0
		local times, fovs = {}, {}
		for index, s in samples do
			fovMin = math.min(fovMin, s.fov)
			fovMax = math.max(fovMax, s.fov)
			table.insert(times, s.t)
			table.insert(fovs, s.fov)
			if index > 1 then
				local dt = s.t - samples[index - 1].t
				if dt > 0 then
					fovRate = math.max(fovRate, math.abs(s.fov - samples[index - 1].fov) / dt)
				end
			end
		end
		R.metric("fov_min_deg", fovMin, 1)
		R.metric("fov_max_deg", fovMax, 1)
		R.metric("fov_range_deg", fovMax - fovMin, 1)
		R.metric("fov_rate_max_deg_s", fovRate, 0)

		-- Follow lag: how far the focus point strays from its usual offset to the character.
		local ox, oy, oz = {}, {}, {}
		for _, s in samples do
			table.insert(ox, s.offset.X)
			table.insert(oy, s.offset.Y)
			table.insert(oz, s.offset.Z)
		end
		local rest = Vector3.new(GF.median(ox), GF.median(oy), GF.median(oz))
		local lags, lagSeries = {}, {}
		for _, s in samples do
			local lag = (s.offset - rest).Magnitude
			table.insert(lags, lag)
			table.insert(lagSeries, lag)
		end
		local lagStats = GF.stats(lags)
		R.metric("follow_lag_studs_p50", lagStats.median)
		R.metric("follow_lag_studs_p95", lagStats.p95)
		R.metric("camera_distance_studs_p50", GF.median((function()
			local d = {}
			for _, s in samples do
				table.insert(d, s.distance)
			end
			return d
		end)()))

		-- Shake: rotation left over after removing the smooth trend (a 7-frame
		-- moving average), so deliberate turns do not count.
		local function unwrap(a, b)
			local d = b - a
			if d > math.pi then
				d -= 2 * math.pi
			elseif d < -math.pi then
				d += 2 * math.pi
			end
			return d
		end
		local residuals, speeds, shakeFrames = {}, {}, 0
		local peak, sumSquares, rollPeak = 0, 0, 0
		local cumYaw, cumPitch, cumRoll = { 0 }, { 0 }, { 0 }
		for index = 2, n do
			local a, b = samples[index - 1], samples[index]
			cumYaw[index] = cumYaw[index - 1] + unwrap(a.yaw, b.yaw)
			cumPitch[index] = cumPitch[index - 1] + unwrap(a.pitch, b.pitch)
			cumRoll[index] = cumRoll[index - 1] + unwrap(a.roll, b.roll)
			local dt = b.t - a.t
			if dt > 0 then
				table.insert(speeds, math.deg(math.sqrt(unwrap(a.yaw, b.yaw) ^ 2 + unwrap(a.pitch, b.pitch) ^ 2)) / dt)
			end
			rollPeak = math.max(rollPeak, math.abs(math.deg(b.roll)))
		end
		for index = 1, n do
			local from, to = math.max(1, index - 3), math.min(n, index + 3)
			local my, mp, mr = 0, 0, 0
			for k = from, to do
				my += cumYaw[k]
				mp += cumPitch[k]
				mr += cumRoll[k]
			end
			local count = to - from + 1
			local residual = math.deg(math.sqrt((cumYaw[index] - my / count) ^ 2 + (cumPitch[index] - mp / count) ^ 2 + (cumRoll[index] - mr / count) ^ 2))
			residuals[index] = residual
			peak = math.max(peak, residual)
			sumSquares += residual * residual
			if residual > 0.1 then
				shakeFrames += 1
			end
		end
		R.metric("shake_peak_deg", peak)
		R.metric("shake_rms_deg", math.sqrt(sumSquares / n), 3)
		R.metric("shake_active_pct", shakeFrames / n * 100, 1)
		R.metric("roll_peak_deg", rollPeak, 1)
		local speedStats = GF.stats(speeds)
		if speedStats then
			R.metric("angular_speed_p95_deg_s", speedStats.p95, 0)
		end

		-- Visibility.
		local checked, occluded, offScreen = 0, 0, 0
		for _, s in samples do
			if s.checked then
				checked += 1
				if s.occluded then
					occluded += 1
				end
			end
			if not s.onScreen and s.distance > 1.5 then
				offScreen += 1
			end
		end
		if checked > 0 then
			R.metric("occluded_pct", occluded / checked * 100, 1)
		end
		R.metric("subject_offscreen_pct", offScreen / n * 100, 1)

		R.line("fov", "Field of view over time", "seconds", "degrees", times, fovs)
		R.line("shake", "Camera shake (rotation after removing smooth motion)", "seconds", "degrees", times, residuals)
		R.line("follow_lag", "Camera focus distance from its resting offset", "seconds", "studs", times, lagSeries)

		if peak > 6 then
			R.finding({
				id = "CAMERA_SHAKE_EXCESSIVE",
				category = "camera",
				severity = "major",
				title = string.format("Camera shake peaks at %.1f degrees", peak),
				detail = "Shake this strong moves the whole scene by a large part of the screen. It hides what is happening at the moment the player most needs to see it, fights aiming, and is a common motion-sickness trigger.",
				evidence = string.format("peak %.1f deg, RMS %.2f deg, active on %.0f%% of frames", peak, math.sqrt(sumSquares / n), shakeFrames / n * 100),
				fix = "Clamp rotational shake to roughly 1 to 3 degrees (less in aiming games), scale it by event importance, let it decay within 0.2 to 0.5 s, and prefer a short directional impulse over sustained noise (see modules/CameraFeedback.luau).",
				effort = "S",
			})
		end
		if reducedMotion == true and peak > 0.3 then
			R.finding({
				id = "SHAKE_IGNORES_REDUCED_MOTION",
				category = "camera",
				severity = "major",
				confidence = "high",
				title = "Camera shakes although the player has Reduced Motion turned on",
				detail = "GuiService.ReducedMotionEnabled reflects an accessibility choice the player made in Roblox settings.",
				evidence = string.format("ReducedMotionEnabled = true, shake peak %.1f deg", peak),
				fix = "Scale shake and FOV kicks to zero (or near zero) when GuiService.ReducedMotionEnabled is true.",
				effort = "S",
			})
		end
		if fovRate > 300 and fovMax - fovMin > 3 then
			R.finding({
				id = "FOV_SNAPS",
				category = "camera",
				severity = "minor",
				title = string.format("Field of view jumps instantly (%.0f degrees in one frame)", fovRate * (samples[n].t / n)),
				detail = "An FOV change with no easing reads as a cut, not as speed or impact.",
				evidence = string.format("FOV %.0f to %.0f, peak rate %.0f deg/s", fovMin, fovMax, fovRate),
				fix = "Ease FOV with a spring or exponential smoothing over 0.1 to 0.3 s.",
				effort = "S",
			})
		end
		if checked > 20 and occluded / checked > 0.15 then
			R.finding({
				id = "CHARACTER_OCCLUDED",
				category = "camera",
				severity = "minor",
				title = string.format("Character hidden behind geometry on %.0f%% of sampled frames", occluded / checked * 100),
				detail = "The player loses sight of their own character. Where it happened depends on the route taken during the recording.",
				evidence = string.format("%d of %d ray checks from camera to head were blocked", occluded, checked),
				fix = "Check the camera's occlusion mode (Zoom or Invisicam), collision groups of thin props, and tight spaces; hand the locations to level design.",
				effort = "M",
			})
		end
		if offScreen / n > 0.05 then
			R.finding({
				id = "CHARACTER_OFFSCREEN",
				category = "camera",
				severity = "major",
				title = string.format("Character off screen on %.0f%% of frames", offScreen / n * 100),
				detail = "The camera lost the character: too much follow lag for the movement speed, or a scripted camera that does not track.",
				evidence = string.format("%d of %d frames; follow lag p95 %.1f studs", offScreen, n, lagStats.p95),
				fix = "Tighten follow smoothing as speed rises, or widen FOV with speed so the subject stays in frame.",
				effort = "M",
			})
		end

		R.limit("Shake is estimated from rotation only; positional shake shows up in follow_lag instead.")
		R.limit("Mouse or stick input during the recording adds to angular speed and can leak into the shake estimate. Automated runs should leave the camera alone.")
		R.limit("Motion comfort is not measurable; treat shake, roll and FOV numbers as inputs to a human check, especially on a phone held close.")
		return R.finish()
	end
end

return GF.record(TOOL, CONFIG, begin)
