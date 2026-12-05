-- ProgressBar: XP, quest, loading and health bars.
--
--   local bar = ProgressBar.new({ value = 0.4, color = "color.stat.xp", label = "Level 6", showValue = true, parent = f })
--   bar.set(0.7)                       -- tweens the fill
--   bar.set(0.2, { ghost = true })     -- loss: a pale trailing bar shows what was lost
--
--   local hp = ProgressBar.health({ current = 80, max = 100, parent = f })
--   hp.setHealth(22, 100)              -- turns the low-health colour AND shows a "!" marker
--
-- Only the fill's Size is tweened (one instance), and only when the value changes.

local function use(name)
	local bundle = rawget(_G, "NRUI")
	if bundle and bundle[name] then
		return bundle[name]
	end
	return require(script.Parent.Parent:FindFirstChild(name, true))
end
local Tokens = use("Tokens")
local Motion = use("Motion")
local Util = use("Util")

local ProgressBar = {}

function ProgressBar.new(props)
	props = props or {}
	local maid = Util.maid()
	local height = props.height or Tokens.number("space.lg", 16)
	local colorPath = props.color or "color.primary"
	local value = math.clamp(props.value or 0, 0, 1)

	local root = Util.create("Frame", {
		Name = props.name or "ProgressBar",
		BackgroundTransparency = 1,
		Size = props.frameSize or UDim2.new(1, 0, 0, height),
		LayoutOrder = props.layoutOrder or 0,
		AnchorPoint = props.anchor or Vector2.zero,
		Position = props.position or UDim2.new(),
	})
	local track = Util.create("Frame", {
		Name = "Track",
		BackgroundColor3 = Tokens.color("color.surfaceSunken"),
		BorderSizePixel = 0,
		Size = UDim2.fromScale(1, 1),
		ClipsDescendants = true,
		Parent = root,
	})
	Util.corner(track, props.radius or "pill")
	Util.outline(track)
	local ghost = Util.create("Frame", {
		Name = "Ghost",
		BackgroundColor3 = Tokens.color("color.text"),
		BackgroundTransparency = 0.35,
		BorderSizePixel = 0,
		Size = UDim2.fromScale(value, 1),
		Parent = track,
	})
	Util.corner(ghost, props.radius or "pill")
	local fill = Util.create("Frame", {
		Name = "Fill",
		BackgroundColor3 = Tokens.color(colorPath),
		BorderSizePixel = 0,
		Size = UDim2.fromScale(value, 1),
		Parent = track,
	})
	Util.corner(fill, props.radius or "pill")

	-- optional segment ticks (e.g. one per quest step); purely structural
	if props.segments and props.segments > 1 then
		for i = 1, props.segments - 1 do
			Util.create("Frame", {
				Name = "Tick",
				AnchorPoint = Vector2.new(0.5, 0),
				Position = UDim2.fromScale(i / props.segments, 0),
				Size = UDim2.new(0, 2, 1, 0),
				BackgroundColor3 = Tokens.color("color.outline"),
				BackgroundTransparency = 0.4,
				BorderSizePixel = 0,
				ZIndex = 3,
				Parent = track,
			})
		end
	end

	local text = nil
	if props.label or props.showValue then
		text = Util.text({ name = "Label", size = props.textSize or "caption", role = "strong", stroke = true })
		text.ZIndex = 4
		text.Parent = root
	end
	local labelText = props.label
	local format = props.format or function(v)
		return string.format("%d%%", math.floor(v * 100 + 0.5))
	end
	local function relabel()
		if text then
			local parts = {}
			if labelText and labelText ~= "" then
				table.insert(parts, labelText)
			end
			if props.showValue then
				table.insert(parts, format(value))
			end
			text.Text = table.concat(parts, "  ")
		end
	end
	relabel()

	local self = { Instance = root, Fill = fill, Track = track }
	-- opts = { instant = bool, ghost = bool }
	function self.set(newValue, opts)
		opts = opts or {}
		newValue = math.clamp(newValue, 0, 1)
		local lost = newValue < value
		value = newValue
		relabel()
		if opts.instant then
			fill.Size = UDim2.fromScale(value, 1)
			ghost.Size = fill.Size
			return
		end
		Motion.tween(fill, "progress", { Size = UDim2.fromScale(value, 1) })
		if lost and opts.ghost then
			-- the ghost lingers, then catches up
			task.delay(Motion.duration("slow"), function()
				if ghost.Parent then
					Motion.tween(ghost, "slow", { Size = UDim2.fromScale(value, 1) })
				end
			end)
		else
			ghost.Size = UDim2.fromScale(value, 1)
		end
	end
	function self.get()
		return value
	end
	function self.setLabel(newLabel)
		labelText = newLabel
		relabel()
	end
	function self.setColor(path)
		colorPath = path
		fill.BackgroundColor3 = Tokens.color(path)
	end
	function self.destroy()
		maid.clean()
		root:Destroy()
	end
	maid.give(Tokens.onChanged(function()
		track.BackgroundColor3 = Tokens.color("color.surfaceSunken")
		fill.BackgroundColor3 = Tokens.color(colorPath)
	end))
	if props.parent then
		root.Parent = props.parent
	end
	return self
end

-- Health bar: numbers, damage ghost, and a low-health state that changes colour
-- AND shows a "!" marker that pulses (colour is never the only cue).
-- props = { current, max, lowThreshold = 0.25, showNumbers = true, ... }
function ProgressBar.health(props)
	props = table.clone(props or {})
	local current, max = props.current or props.max or 100, props.max or 100
	local threshold = props.lowThreshold or 0.25
	props.color = props.color or "color.stat.health"
	props.height = props.height or Tokens.number("space.xl", 24)
	props.value = if max > 0 then current / max else 0
	props.name = props.name or "HealthBar"
	local showNumbers = props.showNumbers ~= false
	props.showValue = showNumbers
	props.format = function()
		return string.format("%s / %s", Util.abbreviate(current), Util.abbreviate(max))
	end
	local bar = ProgressBar.new(props)

	local marker = Util.text({ name = "LowMarker", text = "!", role = "display", size = "label", color = "color.stat.healthLow", stroke = true })
	marker.AnchorPoint = Vector2.new(1, 0.5)
	marker.Position = UDim2.new(0, -Tokens.number("space.xs", 4), 0.5, 0)
	marker.Size = UDim2.fromOffset(props.height, props.height)
	marker.Visible = false
	marker.Parent = bar.Instance

	local low = false
	local function refresh()
		local frac = if max > 0 then current / max else 0
		local nowLow = frac <= threshold and current > 0
		if nowLow ~= low then
			low = nowLow
			marker.Visible = low
			bar.setColor(if low then "color.stat.healthLow" else props.color)
			if low then
				Motion.pop(marker, 1.5)
			end
		end
	end
	refresh()

	function bar.setHealth(newCurrent, newMax)
		local before = current
		current, max = math.max(0, newCurrent), newMax or max
		bar.set(if max > 0 then current / max else 0, { ghost = current < before })
		refresh()
		if low and current < before then
			Motion.pop(marker, 1.4) -- re-pulse on each hit while low
		end
	end
	return bar
end

return ProgressBar
