-- state_audit: game-state validation helpers.
--
-- A script cannot know how to drive an arbitrary game into "insufficient
-- currency" or "round transition". The agent (or a tester) puts the game in
-- each state; this module records what the UI looks like in that state, audits
-- it, and diffs it against the previous state so regressions are visible.
--
--   State.capture("empty-inventory")        -> summary + diff vs previous capture
--   State.watchStart("PlayerGui.HUD.Shop")  -> begin recording property changes
--   ... click / tap the control with the input tool ...
--   State.watchStop()                       -> did anything visibly react?
--   State.checklist()                       -> which required states are still uncaptured

local function use(name)
	local bundle = rawget(_G, "NRUI")
	if bundle and bundle[name] then
		return bundle[name]
	end
	return require(script.Parent:FindFirstChild(name))
end
local Core = use("nrui_core")
local Inspector = use("ui_inspector")

local State = { name = "state", history = {}, order = {} }

-- The states from the validation brief. A project lists the ones that apply in
-- its game_ui_profile.json; anything else is reported as "not applicable".
State.REQUIRED = {
	"first-join",
	"returning-player",
	"loading",
	"empty-inventory",
	"full-inventory",
	"insufficient-currency",
	"purchase-success",
	"purchase-failed",
	"owned-product",
	"locked-content",
	"max-progression",
	"death-respawn",
	"spectating",
	"round-transition",
	"reconnect",
	"rapid-input",
	"multiple-notifications",
	"menu-transition",
	"orientation-change",
}

local VISUAL_PROPS = {
	Size = true,
	Position = true,
	Rotation = true,
	BackgroundColor3 = true,
	BackgroundTransparency = true,
	ImageColor3 = true,
	ImageTransparency = true,
	TextColor3 = true,
	TextTransparency = true,
	Visible = true,
	Scale = true,
	Thickness = true,
	Color = true,
	Transparency = true,
	GroupTransparency = true,
	GroupColor3 = true,
	Offset = true,
	Image = true,
	Text = true,
}

local function runAudits(snapshot, cfg, audits)
	local Run = use("run_audit")
	return Run.auditSnapshot(snapshot, cfg, { audits = audits, sample = false })
end

local function findingKey(f)
	return f.rule .. "|" .. tostring(f.path)
end

-- Record the UI in its current state. opts = { root, config, audits }
function State.capture(label, opts)
	opts = opts or {}
	local cfg = Core.config(opts.config)
	local snapshot = Inspector.inspect({ root = opts.root, config = opts.config, label = label })
	local results = runAudits(snapshot, cfg, opts.audits)
	local visible, interactive = {}, {}
	for _, n in ipairs(Core.rendered(snapshot)) do
		visible[n.path] = true
		if n.interactive then
			interactive[n.path] = true
		end
	end
	local keys = {}
	for _, f in ipairs(results.findings) do
		keys[findingKey(f)] = f
	end
	local entry = {
		label = label,
		time = os.time(),
		viewport = snapshot.meta.viewport,
		summary = results.summary,
		visible = visible,
		interactive = interactive,
		findingKeys = keys,
		results = results,
	}
	local previousLabel = State.order[#State.order]
	local previous = previousLabel and State.history[previousLabel]
	State.history[label] = entry
	table.insert(State.order, label)

	local diff = nil
	if previous and previous ~= entry then
		diff = { from = previous.label, appeared = {}, disappeared = {}, newFindings = {}, resolvedFindings = {} }
		for path in pairs(visible) do
			if not previous.visible[path] then
				table.insert(diff.appeared, path)
			end
		end
		for path in pairs(previous.visible) do
			if not visible[path] then
				table.insert(diff.disappeared, path)
			end
		end
		for key, f in pairs(keys) do
			if not previous.findingKeys[key] then
				table.insert(diff.newFindings, { rule = f.rule, severity = f.severity, path = f.path, message = f.message })
			end
		end
		for key, f in pairs(previous.findingKeys) do
			if not keys[key] then
				table.insert(diff.resolvedFindings, { rule = f.rule, path = f.path })
			end
		end
		table.sort(diff.appeared)
		table.sort(diff.disappeared)
		for _, list in ipairs({ diff.appeared, diff.disappeared }) do
			while #list > 40 do
				table.remove(list)
			end
		end
	end
	local visibleCount, interactiveCount = 0, 0
	for _ in pairs(visible) do
		visibleCount += 1
	end
	for _ in pairs(interactive) do
		interactiveCount += 1
	end
	return {
		label = label,
		viewport = snapshot.meta.viewport,
		visibleElements = visibleCount,
		interactiveElements = interactiveCount,
		summary = { error = results.summary.error, warn = results.summary.warn, info = results.summary.info, byRule = results.summary.byRule },
		diff = diff,
	}
end

-- Which required states have been captured. `applicable` (optional array) limits
-- the list to the states this game actually has.
function State.checklist(applicable)
	local wanted = applicable or State.REQUIRED
	local captured, missing = {}, {}
	for _, label in ipairs(wanted) do
		if State.history[label] then
			local s = State.history[label].summary
			table.insert(captured, { state = label, error = s.error, warn = s.warn })
		else
			table.insert(missing, label)
		end
	end
	return { captured = captured, missing = missing, note = "A state counts as validated only if it was reached in a running game and captured here." }
end

function State.reset()
	State.history = {}
	State.order = {}
end

-- ---------------------------------------------------------------- press / motion probe

local watch = nil

-- Start recording visual property changes under `target` (Instance or path).
function State.watchStart(target)
	if watch then
		State.watchStop()
	end
	local inst = Inspector.resolveRoot(target)
	local rec = { target = inst:GetFullName(), started = os.clock(), changes = {}, connections = {}, firstAt = nil, lastAt = nil, total = 0 }
	local function hook(obj)
		table.insert(
			rec.connections,
			obj.Changed:Connect(function(prop)
				if VISUAL_PROPS[prop] then
					local now = os.clock() - rec.started
					rec.firstAt = rec.firstAt or now
					rec.lastAt = now
					rec.total += 1
					local key = obj.Name .. "." .. prop
					rec.changes[key] = (rec.changes[key] or 0) + 1
				end
			end)
		)
	end
	hook(inst)
	for _, d in ipairs(inst:GetDescendants()) do
		if d:IsA("GuiObject") or d:IsA("UIScale") or d:IsA("UIStroke") or d:IsA("UIGradient") then
			hook(d)
		end
	end
	watch = rec
	return "watching " .. rec.target
end

-- Stop recording. `reacted` is false when nothing visual changed.
function State.watchStop()
	if not watch then
		return { error = "no watch in progress" }
	end
	local rec = watch
	watch = nil
	for _, c in ipairs(rec.connections) do
		c:Disconnect()
	end
	local props = {}
	for key, count in pairs(rec.changes) do
		table.insert(props, { property = key, changes = count })
	end
	table.sort(props, function(a, b)
		return a.changes > b.changes
	end)
	while #props > 12 do
		table.remove(props)
	end
	local duration = rec.firstAt and (rec.lastAt - rec.firstAt) or 0
	return {
		target = rec.target,
		watchedSeconds = Core.round(os.clock() - rec.started, 2),
		reacted = rec.total > 0,
		firstChangeAfter = rec.firstAt and Core.round(rec.firstAt, 3) or nil,
		animationSeconds = Core.round(duration, 3),
		changes = props,
		basis = "measured",
		note = if rec.total == 0
			then "No visual property changed while watching: the control gave no feedback (or the input never reached it)."
			else nil,
	}
end

return State
