-- Button: primary / secondary / danger / success / premium / ghost buttons and
-- icon buttons, with idle, hover, pressed, focused, selected, disabled and
-- loading states.
--
--   local b = Button.new({
--       text = "Buy", variant = "primary", size = "md", icon = "rbxassetid://…",
--       onActivated = function() … end, parent = frame,
--   })
--   b.setDisabled(true)  b.setLoading(true)  b.setSelected(true)  b.setText("Owned")  b.destroy()
--
-- Sizing: height comes from button.height.<size>; width is `width` (px), a
-- UDim2 `frameSize`, or automatic from the label. The hit area is never
-- smaller than button.minTouch on touch devices, even for small visuals.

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

local Button = {}

Button.VARIANTS = {
	primary = { fill = "color.primary", text = "color.primaryText" },
	secondary = { fill = "color.secondary", text = "color.secondaryText" },
	success = { fill = "color.semantic.success", text = "auto" },
	danger = { fill = "color.semantic.danger", text = "auto" },
	premium = { fill = "color.currency.premium", text = "auto" },
	accent = { fill = "color.accent", text = "auto" },
	ghost = { fill = nil, text = "color.text" },
}

function Button.new(props)
	props = props or {}
	local variant = Button.VARIANTS[props.variant or "primary"] or Button.VARIANTS.primary
	if variant.text == "auto" then
		-- semantic fills differ per theme; pick whichever text colour reads on them
		local _, path = Tokens.readableOn(Tokens.color(variant.fill))
		variant = { fill = variant.fill, text = path }
	end
	local size = props.size or "md"
	local height = Tokens.number("button.height." .. size, 48)
	local minTouch = Tokens.number("button.minTouch", 44)
	local padX = Tokens.number("button.paddingX", 16)
	local iconOnly = props.icon ~= nil and (props.text == nil or props.text == "")
	local maid = Util.maid()

	local state = { disabled = props.disabled or false, loading = false, selected = props.selected or false, text = props.text or "" }

	local frameSize = props.frameSize
	local automatic = false
	if not frameSize then
		if iconOnly then
			frameSize = UDim2.fromOffset(height, height)
		elseif props.width then
			frameSize = UDim2.fromOffset(props.width, height)
		else
			frameSize = UDim2.fromOffset(0, height)
			automatic = true
		end
	end

	-- The root is the hit area. It is transparent; the visual sits inside it.
	local root = Util.create("TextButton", {
		Name = props.name or (if iconOnly then "IconButton" else "Button"),
		Text = "",
		AutoButtonColor = false,
		BackgroundTransparency = 1,
		BorderSizePixel = 0,
		Size = frameSize,
		LayoutOrder = props.layoutOrder or 0,
		AnchorPoint = props.anchor or Vector2.zero,
		Position = props.position or UDim2.new(),
		Attributes = { NRUIComponent = true, NRUIPrimary = props.primary or nil },
	})
	Util.create("UISizeConstraint", { MinSize = Vector2.new(if iconOnly then minTouch else math.max(minTouch, 64), minTouch), Parent = root })

	local fill = if variant.fill then Tokens.color(variant.fill) else nil
	local surface = nil
	if fill then
		surface = Util.surface({ color = fill, radius = props.radius or "md", parent = root, name = "Visual" })
	end
	local content = Util.create("Frame", {
		Name = "Content",
		BackgroundTransparency = 1,
		Size = UDim2.fromScale(1, 1),
		Parent = if surface then surface.Face else root,
	})
	Util.list(content, "horizontal", "sm", { HorizontalAlignment = Enum.HorizontalAlignment.Center, VerticalAlignment = Enum.VerticalAlignment.Center })

	local icon = nil
	if props.icon then
		local iconPx = Tokens.number("icon.size." .. (if size == "lg" then "lg" else (if size == "sm" then "sm" else "md")), 28)
		icon = Util.create("ImageLabel", {
			Name = "Icon",
			BackgroundTransparency = 1,
			Image = props.icon,
			ImageColor3 = if props.tintIcon == false then Color3.new(1, 1, 1) else Tokens.color(variant.text),
			Size = UDim2.fromOffset(iconPx, iconPx),
			LayoutOrder = 1,
			ScaleType = Enum.ScaleType.Fit,
			Parent = content,
		})
	end
	local label = nil
	if not iconOnly then
		label = Util.text({
			name = "Label",
			text = state.text,
			role = "display",
			size = Tokens.get("button.textSize." .. size, "label"),
			color = variant.text,
			auto = "X",
			frameSize = UDim2.new(0, 0, 1, 0),
		})
		label.LayoutOrder = 2
		label.Parent = content
	end

	-- Automatic width: follow the label's measured size. (AutomaticSize on the
	-- root would fight the scale-sized visual inside it.)
	if automatic and label then
		local gap = Tokens.number("space.sm", 8)
		local function fit()
			local textWidth = label.AbsoluteSize.X
			if textWidth <= 0 then
				textWidth = #state.text * label.TextSize * 0.62 -- before first layout
			end
			local iconWidth = if icon then icon.Size.X.Offset + gap else 0
			root.Size = UDim2.fromOffset(math.ceil(textWidth + iconWidth + padX * 2), height)
		end
		maid.give(label:GetPropertyChangedSignal("AbsoluteSize"):Connect(fit))
		fit()
	end

	-- selection ring (selected state and gamepad focus)
	local ring = Util.create("UIStroke", {
		Name = "Ring",
		ApplyStrokeMode = Enum.ApplyStrokeMode.Border,
		Color = Tokens.color("color.accent"),
		Thickness = 3,
		Enabled = false,
		Parent = if surface then surface.Face else root,
	})
	if not surface then
		Util.corner(root, props.radius or "md")
	end

	local function paint(interaction)
		local inactive = state.disabled or state.loading
		if surface then
			local color = fill
			if inactive then
				color = Tokens.color("color.disabled")
			elseif interaction == "hover" then
				color = Tokens.shade(fill, 0.1)
			elseif interaction == "press" then
				color = Tokens.shade(fill, -0.12)
			end
			surface.setColor(color)
			surface.setPressed(interaction == "press" and not inactive)
		else
			root.BackgroundTransparency = if interaction == "hover" or interaction == "press" then 0.85 else 1
			root.BackgroundColor3 = Tokens.color("color.text")
		end
		local textColor = if inactive then Tokens.color("color.disabledText") else Tokens.color(variant.text)
		if label then
			label.TextColor3 = textColor
			label.Text = if state.loading then "…" else state.text
		end
		if icon and props.tintIcon ~= false then
			icon.ImageColor3 = textColor
		end
		if icon then
			icon.ImageTransparency = if inactive then 0.5 else 0
		end
		ring.Enabled = state.selected or interaction == "focus"
		if inactive then
			Motion.scaleOf(root).Scale = 1
		elseif interaction == "press" then
			Motion.press(root)
		elseif interaction == "hover" then
			Motion.hover(root, true)
		else
			Motion.release(root, false)
		end
	end

	local controller = Util.bindButton(root, {
		sound = props.sound,
		onState = paint,
		onActivated = function()
			if props.onActivated and not state.loading then
				props.onActivated()
			end
		end,
	})
	maid.give(controller.destroy)
	controller.setEnabled(not state.disabled)
	maid.give(Tokens.onChanged(function()
		fill = if variant.fill then Tokens.color(variant.fill) else nil
		paint("idle")
	end))

	local self = { Instance = root, Label = label, Icon = icon }
	function self.setText(text)
		state.text = text
		paint("idle")
	end
	function self.setDisabled(disabled)
		state.disabled = disabled
		controller.setEnabled(not disabled and not state.loading)
	end
	function self.setLoading(loading)
		state.loading = loading
		controller.setEnabled(not loading and not state.disabled)
	end
	function self.setSelected(selected)
		state.selected = selected
		paint("idle")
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

-- Icon-only button: same states, square hit area of at least button.minTouch.
function Button.icon(props)
	props = table.clone(props or {})
	props.text = nil
	return Button.new(props)
end

return Button
