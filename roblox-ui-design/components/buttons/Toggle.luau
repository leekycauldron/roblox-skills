-- Toggle: an on/off switch. State is shown by knob position AND track colour
-- AND a glyph, never by colour alone.
--
--   local t = Toggle.new({ value = true, label = "Music", onChanged = function(on) … end, parent = row })
--   t.setValue(false)  t.getValue()  t.setDisabled(true)  t.destroy()
--
-- The whole root (label included) is the hit area and is at least
-- button.minTouch tall. Works with mouse, touch and gamepad (A / Enter).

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

local Toggle = {}

function Toggle.new(props)
	props = props or {}
	local maid = Util.maid()
	local minTouch = Tokens.number("button.minTouch", 44)
	local gap = Tokens.number("space.sm", 8)
	local trackH = math.floor(minTouch * 0.64)
	local trackW = math.floor(trackH * 1.9)
	local inset = Tokens.number("space.xxs", 2) + 1
	local knob = trackH - inset * 2
	local state = { value = props.value == true, disabled = props.disabled or false }

	local hasLabel = props.label ~= nil and props.label ~= ""
	local root = Util.create("TextButton", {
		Name = props.name or "Toggle",
		Text = "",
		AutoButtonColor = false,
		BackgroundTransparency = 1,
		BorderSizePixel = 0,
		Size = props.frameSize or UDim2.fromOffset(if hasLabel then (props.width or 220) else math.max(trackW, minTouch), minTouch),
		LayoutOrder = props.layoutOrder or 0,
		AnchorPoint = props.anchor or Vector2.zero,
		Position = props.position or UDim2.new(),
		Attributes = { NRUIComponent = true },
	})
	Util.create("UISizeConstraint", { MinSize = Vector2.new(minTouch, minTouch), Parent = root })

	if hasLabel then
		local label = Util.text({ name = "Label", text = props.label, size = "label", align = "Left", truncate = true })
		label.Size = UDim2.new(1, -(trackW + gap), 1, 0)
		label.Parent = root
	end

	local track = Util.create("Frame", {
		Name = "Track",
		AnchorPoint = Vector2.new(1, 0.5),
		Position = UDim2.new(1, 0, 0.5, 0),
		Size = UDim2.fromOffset(trackW, trackH),
		BorderSizePixel = 0,
		Parent = root,
	})
	Util.corner(track, "pill")
	Util.outline(track)
	local ring = Util.create("UIStroke", {
		Name = "Ring",
		ApplyStrokeMode = Enum.ApplyStrokeMode.Border,
		Color = Tokens.color("color.accent"),
		Thickness = 3,
		Enabled = false,
		Parent = track,
	})
	local knobFrame = Util.create("Frame", {
		Name = "Knob",
		AnchorPoint = Vector2.new(0, 0.5),
		Size = UDim2.fromOffset(knob, knob),
		BorderSizePixel = 0,
		Parent = track,
	})
	Util.corner(knobFrame, "pill")
	-- second cue besides colour: "I" when on, "O" when off
	local glyph = Util.text({ name = "Glyph", text = "", role = "strong", size = "caption", color = "color.textInverse", stroke = false })
	glyph.Parent = knobFrame

	local function paint(interaction, instant)
		local on = state.value
		local trackColor = if state.disabled
			then Tokens.color("color.disabled")
			else (if on then Tokens.color("color.semantic.success") else Tokens.color("color.surfaceSunken"))
		if interaction == "hover" and not state.disabled then
			trackColor = Tokens.shade(trackColor, 0.1)
		end
		local goalPos = UDim2.new(0, if on then trackW - knob - inset else inset, 0.5, 0)
		knobFrame.BackgroundColor3 = if state.disabled then Tokens.color("color.disabledText") else Tokens.color("color.text")
		glyph.Text = if on then "I" else "O"
		if instant then
			track.BackgroundColor3 = trackColor
			knobFrame.Position = goalPos
		else
			Motion.tween(track, "select", { BackgroundColor3 = trackColor })
			Motion.tween(knobFrame, "select", { Position = goalPos })
		end
		ring.Enabled = interaction == "focus"
		root:SetAttribute("Value", on)
	end

	local controller = Util.bindButton(root, {
		sound = "tick",
		onState = function(s)
			paint(s, false)
		end,
		onActivated = function()
			state.value = not state.value
			paint("idle", false)
			if props.onChanged then
				props.onChanged(state.value)
			end
		end,
	})
	maid.give(controller.destroy)
	controller.setEnabled(not state.disabled)
	paint("idle", true)
	maid.give(Tokens.onChanged(function()
		paint("idle", true)
	end))

	local self = { Instance = root }
	function self.getValue()
		return state.value
	end
	-- Does not fire onChanged (use it to reflect state that changed elsewhere).
	function self.setValue(value)
		state.value = value == true
		paint("idle", false)
	end
	function self.setDisabled(disabled)
		state.disabled = disabled
		controller.setEnabled(not disabled)
		paint("idle", true)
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

return Toggle
