-- Slider: a horizontal value slider.
--
--   local s = Slider.new({
--       min = 0, max = 100, step = 5, value = 60,
--       formatValue = function(v) return v .. "%" end,
--       onChanged = function(v) … end,   -- while dragging
--       onCommit = function(v) … end,    -- on release / key step (save here)
--       parent = row,
--   })
--   s.setValue(40)  s.getValue()  s.setDisabled(true)  s.destroy()
--
-- Drag with mouse or touch anywhere on the track; DPad / arrow keys step it
-- while it has gamepad or keyboard focus. The thumb's hit area is at least
-- button.minTouch even though the drawn thumb is smaller.

local function use(name)
	local bundle = rawget(_G, "NRUI")
	if bundle and bundle[name] then
		return bundle[name]
	end
	return require(script.Parent.Parent:FindFirstChild(name, true))
end
local Tokens = use("Tokens")
local Sound = use("Sound")
local Util = use("Util")

local UserInputService = game:GetService("UserInputService")

local Slider = {}

function Slider.new(props)
	props = props or {}
	local maid = Util.maid()
	local dragMaid = Util.maid()
	local minTouch = Tokens.number("button.minTouch", 44)
	local gap = Tokens.number("space.sm", 8)
	local lo, hi = props.min or 0, props.max or 1
	local step = props.step or (hi - lo) / 20
	local format = props.formatValue or function(v)
		return tostring(math.floor(v * 100 + 0.5) / 100)
	end
	local state = { value = math.clamp(props.value or lo, lo, hi), disabled = props.disabled or false, dragging = false, focused = false }
	local valueWidth = props.valueWidth or 56
	local thumbPx = math.floor(minTouch * 0.5)
	local barH = math.max(6, math.floor(minTouch * 0.18))

	local root = Util.create("Frame", {
		Name = props.name or "Slider",
		BackgroundTransparency = 1,
		Size = props.frameSize or UDim2.fromOffset(props.width or 240, minTouch),
		LayoutOrder = props.layoutOrder or 0,
		AnchorPoint = props.anchor or Vector2.zero,
		Position = props.position or UDim2.new(),
	})
	-- the track button is the full-height hit area
	local track = Util.create("TextButton", {
		Name = "Track",
		Text = "",
		AutoButtonColor = false,
		BackgroundTransparency = 1,
		Size = UDim2.new(1, -(valueWidth + gap), 1, 0),
		Attributes = { NRUIComponent = true },
		Parent = root,
	})
	local bar = Util.create("Frame", {
		Name = "Bar",
		AnchorPoint = Vector2.new(0, 0.5),
		Position = UDim2.new(0, thumbPx / 2, 0.5, 0),
		Size = UDim2.new(1, -thumbPx, 0, barH),
		BackgroundColor3 = Tokens.color("color.surfaceSunken"),
		BorderSizePixel = 0,
		Parent = track,
	})
	Util.corner(bar, "pill")
	Util.outline(bar)
	local fill = Util.create("Frame", { Name = "Fill", Size = UDim2.fromScale(0, 1), BorderSizePixel = 0, Parent = bar })
	Util.corner(fill, "pill")
	local thumb = Util.create("Frame", {
		Name = "Thumb",
		AnchorPoint = Vector2.new(0.5, 0.5),
		Size = UDim2.fromOffset(thumbPx, thumbPx),
		BorderSizePixel = 0,
		Parent = bar,
	})
	Util.corner(thumb, "pill")
	Util.outline(thumb, math.max(1, Tokens.number("border.thickness", 0)), "color.outline")
	local ring = Util.create("UIStroke", {
		Name = "Ring",
		ApplyStrokeMode = Enum.ApplyStrokeMode.Border,
		Color = Tokens.color("color.accent"),
		Thickness = 3,
		Enabled = false,
		Parent = bar,
	})
	local valueLabel = Util.text({ name = "Value", text = "", role = "strong", size = "label", align = "Right" })
	valueLabel.AnchorPoint = Vector2.new(1, 0)
	valueLabel.Position = UDim2.fromScale(1, 0)
	valueLabel.Size = UDim2.new(0, valueWidth, 1, 0)
	valueLabel.Parent = root

	local function snap(v)
		if step > 0 then
			v = lo + math.floor((v - lo) / step + 0.5) * step
		end
		return math.clamp(v, lo, hi)
	end

	local function paint()
		local alpha = if hi > lo then (state.value - lo) / (hi - lo) else 0
		fill.Size = UDim2.fromScale(alpha, 1)
		thumb.Position = UDim2.fromScale(alpha, 0.5)
		local accent = if state.disabled then Tokens.color("color.disabled") else Tokens.color("color.primary")
		fill.BackgroundColor3 = accent
		thumb.BackgroundColor3 = if state.disabled then Tokens.color("color.disabledText") else Tokens.color("color.text")
		thumb.Size = UDim2.fromOffset(thumbPx, thumbPx) + (if state.dragging then UDim2.fromOffset(4, 4) else UDim2.new())
		valueLabel.Text = format(state.value)
		valueLabel.TextColor3 = if state.disabled then Tokens.color("color.disabledText") else Tokens.color("color.text")
		ring.Enabled = state.focused
		root:SetAttribute("Value", state.value)
	end

	local function set(v, fire)
		v = snap(v)
		if v ~= state.value then
			state.value = v
			paint()
			if fire then
				Sound.play("tick")
				if props.onChanged then
					props.onChanged(v)
				end
			end
		end
	end

	local function fromX(x)
		local width = math.max(1, bar.AbsoluteSize.X)
		return lo + math.clamp((x - bar.AbsolutePosition.X) / width, 0, 1) * (hi - lo)
	end

	local function endDrag()
		if state.dragging then
			state.dragging = false
			dragMaid.clean()
			paint()
			if props.onCommit then
				props.onCommit(state.value)
			end
		end
	end
	maid.give(endDrag)

	maid.give(track.InputBegan:Connect(function(input)
		if state.disabled then
			return
		end
		local kind = input.UserInputType
		if kind == Enum.UserInputType.MouseButton1 or kind == Enum.UserInputType.Touch then
			state.dragging = true
			set(fromX(input.Position.X), true)
			paint()
			-- global listeners exist only for the length of the drag
			dragMaid.give(UserInputService.InputChanged:Connect(function(moved)
				if moved.UserInputType == Enum.UserInputType.MouseMovement or moved == input then
					set(fromX(moved.Position.X), true)
				end
			end))
			dragMaid.give(UserInputService.InputEnded:Connect(function(ended)
				if ended == input or ended.UserInputType == Enum.UserInputType.MouseButton1 then
					endDrag()
				end
			end))
		elseif input.KeyCode == Enum.KeyCode.DPadLeft or input.KeyCode == Enum.KeyCode.Left then
			set(state.value - step, true)
			if props.onCommit then
				props.onCommit(state.value)
			end
		elseif input.KeyCode == Enum.KeyCode.DPadRight or input.KeyCode == Enum.KeyCode.Right then
			set(state.value + step, true)
			if props.onCommit then
				props.onCommit(state.value)
			end
		end
	end))
	maid.give(track.SelectionGained:Connect(function()
		state.focused = true
		paint()
	end))
	maid.give(track.SelectionLost:Connect(function()
		state.focused = false
		paint()
	end))
	maid.give(Tokens.onChanged(paint))
	track.Interactable = not state.disabled
	paint()

	local self = { Instance = root }
	function self.getValue()
		return state.value
	end
	function self.setValue(v)
		set(v, false)
	end
	function self.setDisabled(disabled)
		state.disabled = disabled
		track.Interactable = not disabled
		track.Selectable = not disabled
		endDrag()
		paint()
	end
	function self.destroy()
		maid.clean()
		root:Destroy()
	end
	if props.parent then
		root.Parent = props.parent
	end
	return self
end

return Slider
