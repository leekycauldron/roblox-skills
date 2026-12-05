-- Toasts: a FIFO notification queue.
--
--   local toasts = Toasts.new({ parent = playerGui, maxVisible = 3 })   -- align = "right" for a top-right feed
--   toasts.push({ text = "Upgraded to Cyan Bar!", kind = "success" })
--   toasts.push({ text = "Not enough money!", kind = "error", duration = 3 })
--   toasts.clear()
--
-- Behaviour that fixes the usual toast bugs:
--   * more than maxVisible messages wait in a queue; nothing is overwritten;
--   * the same message pushed again while visible becomes "… x3" instead of a stack;
--   * every toast stays at least 2.5 s and carries a glyph as well as a colour;
--   * toasts sit top-centre under the top bar, clear of the thumbstick and jump
--     zones, and are never Active, so they cannot swallow a tap.

local function use(name)
	local bundle = rawget(_G, "NRUI")
	if bundle and bundle[name] then
		return bundle[name]
	end
	return require(script.Parent.Parent:FindFirstChild(name, true))
end
local Tokens = use("Tokens")
local Motion = use("Motion")
local Sound = use("Sound")
local Util = use("Util")

local Toasts = {}

Toasts.KINDS = {
	info = { glyph = "i", color = "color.semantic.info", sound = "tick" },
	success = { glyph = "✓", color = "color.semantic.success", sound = "success" },
	warning = { glyph = "!", color = "color.semantic.warning", sound = "tick" },
	error = { glyph = "✕", color = "color.semantic.danger", sound = "error" },
}
Toasts.MIN_DWELL = 2.5

function Toasts.new(props)
	props = props or {}
	local maid = Util.maid()
	local maxVisible = props.maxVisible or 3
	local gap = Tokens.number("space.sm", 8)

	local gui = props.parent
	local ownsGui = false
	if not gui or not gui:IsA("LayerCollector") then
		gui = Util.screenGui("Toasts", "toast", props.parent)
		ownsGui = true
	end
	local top = (props.position or "top") == "top"
	local right = props.align == "right"
	local stack = Util.create("Frame", {
		Name = "ToastStack",
		BackgroundTransparency = 1,
		-- align = "center" (default): centre column, 50% wide at most, clear of both
		-- bottom corners on phones. align = "right": a top-right feed (kill feed),
		-- which leaves top-centre for match state.
		AnchorPoint = Vector2.new(if right then 1 else 0.5, if top then 0 else 1),
		Position = if right
			then UDim2.new(1, -gap, 0, gap)
			else (if top then UDim2.new(0.5, 0, 0, gap) else UDim2.new(0.5, 0, 0.62, 0)),
		Size = UDim2.new(if right then 0.36 else 0.5, 0, 0, 0),
		AutomaticSize = Enum.AutomaticSize.Y,
		Attributes = { NRUIAllowOverlap = true },
		Parent = gui,
	})
	Util.create("UISizeConstraint", { MinSize = Vector2.new(220, 0), MaxSize = Vector2.new(460, math.huge), Parent = stack })
	Util.list(stack, "vertical", "xs", { HorizontalAlignment = if right then Enum.HorizontalAlignment.Right else Enum.HorizontalAlignment.Center, VerticalAlignment = if top then Enum.VerticalAlignment.Top else Enum.VerticalAlignment.Bottom })

	local queue = {} -- waiting { text, kind, icon, duration }
	local visible = {} -- showing { frame, label, text, kind, count, expires, token }
	local pool = {}
	local serial = 0
	local self = { Instance = stack }

	local function acquire()
		local entry = table.remove(pool)
		if entry then
			return entry
		end
		local frame = Util.create("Frame", {
			Name = "Toast",
			BackgroundColor3 = Tokens.color("color.surface"),
			BorderSizePixel = 0,
			AutomaticSize = Enum.AutomaticSize.XY,
			Active = false,
		})
		Util.corner(frame, "md")
		local stroke = Util.create("UIStroke", { ApplyStrokeMode = Enum.ApplyStrokeMode.Border, Thickness = 2, Parent = frame })
		Util.padding(frame, "sm", "md")
		Util.list(frame, "horizontal", "sm", { VerticalAlignment = Enum.VerticalAlignment.Center })
		local glyph = Util.text({ name = "Glyph", role = "display", size = "label", stroke = false, auto = "XY" })
		glyph.LayoutOrder = 1
		glyph.Parent = frame
		local label = Util.text({ name = "Message", size = "body", align = "Left", auto = "XY" })
		label.LayoutOrder = 2
		label.Parent = frame
		Util.create("UISizeConstraint", { MaxSize = Vector2.new(380, math.huge), Parent = label })
		label.TextWrapped = true
		return { frame = frame, glyph = glyph, label = label, stroke = stroke, scale = Motion.scaleOf(frame) }
	end

	local pump

	local function dismiss(entry)
		local index = table.find(visible, entry)
		if not index then
			return
		end
		table.remove(visible, index)
		local function finish()
			entry.frame.Parent = nil
			table.insert(pool, entry)
			pump()
		end
		local tween = Motion.tween(entry.frame, "toastOut", { BackgroundTransparency = 1 })
		Motion.tween(entry.label, "toastOut", { TextTransparency = 1 })
		Motion.tween(entry.glyph, "toastOut", { TextTransparency = 1 })
		if tween then
			tween.Completed:Once(finish)
		else
			finish()
		end
	end

	local function schedule(entry, duration)
		entry.token += 1
		local token = entry.token
		task.delay(math.max(Toasts.MIN_DWELL, duration or Toasts.MIN_DWELL), function()
			if entry.token == token and table.find(visible, entry) then
				dismiss(entry)
			end
		end)
	end

	local function show(message)
		local kind = Toasts.KINDS[message.kind or "info"] or Toasts.KINDS.info
		local entry = acquire()
		serial += 1
		entry.text, entry.kind, entry.count, entry.token = message.text, message.kind or "info", 1, 0
		entry.frame.BackgroundColor3 = Tokens.color("color.surface")
		entry.frame.BackgroundTransparency = 0
		entry.stroke.Color = Tokens.color(kind.color)
		entry.glyph.Text = message.icon or kind.glyph
		entry.glyph.TextColor3 = Tokens.color(kind.color)
		entry.glyph.TextTransparency = 0
		entry.label.Text = message.text
		entry.label.TextColor3 = Tokens.color("color.text")
		entry.label.TextTransparency = 0
		entry.frame.LayoutOrder = serial
		entry.frame.Parent = stack
		table.insert(visible, entry)
		if not Motion.reduced() then
			entry.scale.Scale = 0.85
			Motion.tween(entry.scale, "toastIn", { Scale = 1 })
		end
		Sound.play(kind.sound)
		schedule(entry, message.duration)
	end

	function pump()
		while #visible < maxVisible and #queue > 0 do
			show(table.remove(queue, 1))
		end
	end

	-- message = { text, kind = "info"|"success"|"warning"|"error", icon?, duration? }
	function self.push(message)
		if type(message) == "string" then
			message = { text = message }
		end
		-- same message already on screen: count it instead of stacking a duplicate
		for _, entry in ipairs(visible) do
			if entry.text == message.text and entry.kind == (message.kind or "info") then
				entry.count += 1
				entry.label.Text = string.format("%s  x%d", entry.text, entry.count)
				Motion.pop(entry.frame, 1.06)
				schedule(entry, message.duration)
				return
			end
		end
		local last = queue[#queue]
		if last and last.text == message.text and last.kind == message.kind then
			return -- identical message already waiting
		end
		table.insert(queue, message)
		pump()
	end
	function self.pending()
		return #queue, #visible
	end
	function self.clear()
		table.clear(queue)
		for i = #visible, 1, -1 do
			local entry = visible[i]
			entry.token += 1
			entry.frame.Parent = nil
			table.insert(pool, entry)
			visible[i] = nil
		end
	end
	function self.destroy()
		self.clear()
		for _, entry in ipairs(pool) do
			entry.frame:Destroy()
		end
		maid.clean()
		stack:Destroy()
		if ownsGui then
			gui:Destroy()
		end
	end
	return self
end

return Toasts
