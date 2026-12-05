--[[ mobile_audit: touch-readiness of the on-screen interface at the current viewport.
Datamodel: Edit (checks StarterGui) or Client during a playtest (checks the live PlayerGui).
Read-only.

Checks every visible button for touch-target size, overlap with the default
jump button and the dynamic thumbstick area, the top bar, screen edges without
safe-area insets, and overlap with other buttons; plus small text and the
touch-related StarterPlayer settings.

Results are for ONE viewport: the size Studio is showing right now. Before
running, set the device emulator to a phone (Studio skill
rbx-device-simulator-lua, or Test > Device), and repeat for a small phone, a
large phone and a tablet. This is a layout check. It is not a substitute for
holding a real phone: reach, grip, glare and finger occlusion need a device.
]]
local CONFIG = {
	print = false,
	minTouchPx = 44, -- smallest comfortable touch target (Apple HIG 44 pt, Material 48 dp)
	tinyTouchPx = 32, -- below this a target is hard to hit at all
	minTextPx = 11,
	maxList = 8,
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

local here = GF.datamodel()
local R = GF.new("mobile_audit", here == "Client" and "live" or "starter", CONFIG)
local GuiService = game:GetService("GuiService")
local StarterPlayer = game:GetService("StarterPlayer")

local camera = workspace.CurrentCamera
local viewport = camera and camera.ViewportSize or Vector2.new(0, 0)
if viewport.X < 50 then
	R.fail("No usable viewport size.")
	return R.finish()
end
local W, H = viewport.X, viewport.Y
R.metric("viewport_w", W, 0)
R.metric("viewport_h", H, 0)
R.metric("touch_enabled_here", game:GetService("UserInputService").TouchEnabled)
local preferred = GF.get(game:GetService("UserInputService"), "PreferredInput")
R.metric("preferred_input_here", preferred and preferred.Name or nil)
local touchMode = GF.get(StarterPlayer, "DevTouchMovementMode")
R.metric("touch_movement_mode", touchMode and touchMode.Name or nil)
R.metric("auto_jump_enabled", GF.get(StarterPlayer, "AutoJumpEnabled"))

local container
if here == "Client" then
	local player = game:GetService("Players").LocalPlayer
	container = player and player:FindFirstChildOfClass("PlayerGui")
else
	container = game:GetService("StarterGui")
end
if not container then
	R.fail("No GUI container found.")
	return R.finish()
end

-- Approximate default touch-control areas, in pixels of this viewport.
-- Jump button: bottom-right corner. Dynamic thumbstick: touches that begin in
-- the lower-left region start movement.
local jumpSize = (math.min(W, H) <= 500) and 70 or 120
local jumpZone = { x0 = W - jumpSize * 1.5 - 40, y0 = H - jumpSize - 60, x1 = W, y1 = H }
local stickZone = { x0 = 0, y0 = H * 0.4, x1 = W * 0.4, y1 = H }
local topbar = 58

local function visible(gui)
	local node = gui
	while node and node ~= container do
		if node:IsA("GuiObject") and not node.Visible then
			return false
		end
		if node:IsA("LayerCollector") and not node.Enabled then
			return false
		end
		node = node.Parent
	end
	return true
end
local function overlap(a, b)
	local w = math.min(a.x1, b.x1) - math.max(a.x0, b.x0)
	local h = math.min(a.y1, b.y1) - math.max(a.y0, b.y0)
	if w <= 0 or h <= 0 then
		return 0
	end
	return w * h
end

local buttons, smallText = {}, {}
local smallTextCount = 0
for index, inst in container:GetDescendants() do
	if index % 3000 == 0 then
		task.wait()
	end
	if inst:IsA("GuiButton") and visible(inst) and inst.AbsoluteSize.X > 0 and inst.Active ~= false then
		local p, s = inst.AbsolutePosition, inst.AbsoluteSize
		local onScreen = p.X < W and p.Y < H and p.X + s.X > 0 and p.Y + s.Y > 0
		if onScreen then
			local screen = inst:FindFirstAncestorWhichIsA("ScreenGui")
			table.insert(buttons, { inst = inst, x0 = p.X, y0 = p.Y, x1 = p.X + s.X, y1 = p.Y + s.Y, w = s.X, h = s.Y, screen = screen })
		end
	end
	if (inst:IsA("TextLabel") or inst:IsA("TextButton")) and visible(inst) and not inst.TextScaled and inst.TextSize < CONFIG.minTextPx and inst.Text ~= "" then
		smallTextCount += 1
		if #smallText < CONFIG.maxList then
			table.insert(smallText, string.format("%s (%d px)", GF.path(inst), inst.TextSize))
		end
	end
end

local function list(items)
	local out = {}
	for index = 1, math.min(#items, CONFIG.maxList) do
		table.insert(out, items[index])
	end
	return table.concat(out, "; ")
end

local small, tiny, inJump, inStick, underTopbar, atEdge, overlapping = {}, {}, {}, {}, {}, {}, {}
local minSide = math.huge
for i, b in buttons do
	local side = math.min(b.w, b.h)
	minSide = math.min(minSide, side)
	local label = string.format("%s (%dx%d)", GF.path(b.inst), b.w, b.h)
	if side < CONFIG.tinyTouchPx then
		table.insert(tiny, label)
	elseif side < CONFIG.minTouchPx then
		table.insert(small, label)
	end
	local area = b.w * b.h
	if overlap(b, jumpZone) > area * 0.25 then
		table.insert(inJump, GF.path(b.inst))
	elseif overlap(b, stickZone) > area * 0.5 and area < W * H * 0.2 then
		table.insert(inStick, GF.path(b.inst))
	end
	local insets = b.screen and GF.get(b.screen, "ScreenInsets")
	local insetName = insets and insets.Name or "?"
	if b.y0 < topbar and b.x0 < 260 and (insetName == "None" or insetName == "DeviceSafeInsets") then
		table.insert(underTopbar, GF.path(b.inst))
	end
	if insetName == "None" and (b.x0 < 24 or b.x1 > W - 24) then
		table.insert(atEdge, GF.path(b.inst))
	end
	for j = i + 1, #buttons do
		local other = buttons[j]
		if not b.inst:IsDescendantOf(other.inst) and not other.inst:IsDescendantOf(b.inst) then
			local shared = overlap(b, other)
			if shared > math.min(area, other.w * other.h) * 0.25 and #overlapping < 40 then
				table.insert(overlapping, GF.path(b.inst) .. " + " .. other.inst.Name)
			end
		end
	end
end

R.metric("buttons_total", #buttons)
R.metric("small_buttons", #small + #tiny)
R.metric("tiny_buttons", #tiny)
R.metric("min_button_px", #buttons > 0 and minSide or nil, 0)
R.metric("buttons_in_jump_conflict_zone", #inJump)
R.metric("buttons_in_thumbstick_conflict_zone", #inStick)
R.metric("buttons_under_topbar", #underTopbar)
R.metric("buttons_at_unsafe_edge", #atEdge)
R.metric("overlapping_button_pairs", #overlapping)
R.metric("small_text_count", smallTextCount)

if #tiny + #small > 0 then
	R.finding({
		id = "TOUCH_TARGET_SMALL",
		category = "mobile",
		severity = #tiny > 0 and "major" or "minor",
		basis = "static",
		confidence = "medium",
		title = string.format("%d button(s) smaller than %d px at this viewport (%d under %d px)", #tiny + #small, CONFIG.minTouchPx, #tiny, CONFIG.tinyTouchPx),
		detail = "Small targets cause missed and accidental presses, worst in the middle of action. Shrinking a desktop layout to fit a phone is the usual cause.",
		evidence = list(#tiny > 0 and tiny or small),
		fix = "Give touch layouts their own sizes: at least 44 px for anything pressed during play, 56 px or more for primary actions, with 8 px between targets. Enlarge the hit area even if the visible icon stays small.",
		effort = "M",
	})
end
if #inJump > 0 then
	R.finding({
		id = "BUTTON_OVER_JUMP_AREA",
		category = "mobile",
		severity = "major",
		basis = "static",
		confidence = "medium",
		title = #inJump .. " button(s) overlap the default jump button area",
		detail = "The bottom-right corner belongs to the jump button on touch devices. Controls placed there are pressed by accident when jumping, or block the jump.",
		evidence = list(inJump),
		system = inJump[1],
		fix = "Arrange action buttons in an arc above and to the left of the jump button, or replace the default jump button with your own cluster. Disregard if this game hides the default touch controls.",
		effort = "M",
	})
end
if #inStick > 0 then
	R.finding({
		id = "BUTTON_IN_THUMBSTICK_AREA",
		category = "mobile",
		severity = "minor",
		basis = "static",
		confidence = "low",
		title = #inStick .. " button(s) sit inside the movement thumb area",
		detail = "With the dynamic thumbstick, a touch that starts in the lower-left of the screen starts movement. Buttons there either steal movement or get pressed while steering.",
		evidence = list(inStick),
		system = inStick[1],
		fix = "Keep the lower-left clear during play; move menus to the top or side edges.",
		effort = "S",
	})
end
if #underTopbar > 0 then
	R.finding({
		id = "BUTTON_UNDER_TOPBAR",
		category = "mobile",
		severity = "minor",
		basis = "static",
		confidence = "low",
		title = #underTopbar .. " button(s) under the Roblox top bar controls",
		evidence = list(underTopbar),
		system = underTopbar[1],
		fix = "Set the ScreenGui's ScreenInsets to CoreUISafeInsets or TopbarSafeInsets, or offset by GuiService.TopbarInset.",
		effort = "S",
	})
end
if #atEdge > 0 then
	R.finding({
		id = "BUTTON_OUTSIDE_SAFE_AREA",
		category = "mobile",
		severity = "minor",
		basis = "static",
		confidence = "medium",
		title = #atEdge .. " button(s) at a screen edge in a ScreenGui with ScreenInsets = None",
		detail = "On phones with notches and rounded corners these are partly hidden or untouchable.",
		evidence = list(atEdge),
		system = atEdge[1],
		fix = "Use ScreenInsets = DeviceSafeInsets (or CoreUISafeInsets) for interactive UI; keep None for full-bleed backgrounds only.",
		effort = "S",
	})
end
if #overlapping > 0 then
	R.finding({
		id = "BUTTONS_OVERLAP",
		category = "mobile",
		severity = "minor",
		basis = "static",
		confidence = "medium",
		title = #overlapping .. " pair(s) of buttons overlap at this viewport",
		evidence = list(overlapping),
		fix = "Check anchoring and scale constraints at this aspect ratio; add a UIAspectRatioConstraint or a separate phone layout.",
		effort = "M",
	})
end
if smallTextCount > 0 then
	R.finding({
		id = "TEXT_TOO_SMALL",
		category = "mobile",
		severity = "minor",
		basis = "static",
		confidence = "medium",
		title = smallTextCount .. " text element(s) below " .. CONFIG.minTextPx .. " px",
		evidence = list(smallText),
		fix = "Raise TextSize or use TextScaled with a UITextSizeConstraint minimum.",
		effort = "S",
	})
end

R.info("zones_px", { jump = jumpZone, thumbstick = stickZone, topbar_height = topbar })
R.limit(string.format("Checked at one viewport: %d x %d. Repeat under phone and tablet emulation; a desktop-sized Studio viewport hides most touch problems.", W, H))
R.limit("Jump and thumbstick areas are approximations of the default touch controls. Games that hide or replace them should ignore those two findings.")
R.limit("Only GUI that is visible right now is checked; menus, shops and ability bars that open later need their own run while open.")
R.limit("Automated layout check only. Thumb reach, grip, simultaneous presses and accidental input need a physical device.")
return R.finish()
