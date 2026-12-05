-- CurrencyDisplay: icon + abbreviated amount, with gain/loss feedback.
--
--   local coins = CurrencyDisplay.new({ currency = "coins", amount = 1250, icon = "rbxassetid://…",
--       onAdd = openShop, parent = hud })
--   coins.set(1900)                       -- counts up, pops the icon, floats "+650"
--   coins.set(400, { animate = false })
--
-- By default there is NO backing panel: an outlined number reads over the world
-- and costs less screen. Pass chip = true for a designed pill behind it.
-- The colour comes from color.currency.<currency>; use the same key everywhere
-- that currency appears (prices, bars, icons).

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

local CurrencyDisplay = {}

function CurrencyDisplay.new(props)
	props = props or {}
	local maid = Util.maid()
	local currency = props.currency or "coins"
	local colorPath = "color.currency." .. currency
	local compact = props.compact or false
	local iconPx = Tokens.number("icon.size." .. (if compact then "sm" else "md"), 28)
	local gap = Tokens.number("space.xs", 4)
	local minTouch = Tokens.number("button.minTouch", 44)
	local height = if props.onAdd then math.max(minTouch, iconPx + gap * 2) else iconPx + gap * 2
	local amount = props.amount or 0
	local format = props.format or Util.abbreviate

	local root = Util.create("Frame", {
		Name = props.name or ("Currency_" .. currency),
		BackgroundTransparency = 1,
		BorderSizePixel = 0,
		AutomaticSize = Enum.AutomaticSize.X,
		Size = UDim2.fromOffset(0, height),
		LayoutOrder = props.layoutOrder or 0,
		AnchorPoint = props.anchor or Vector2.zero,
		Position = props.position or UDim2.new(),
	})
	if props.chip then
		root.BackgroundTransparency = 0
		root.BackgroundColor3 = Tokens.color("color.surfaceSunken")
		Util.corner(root, "pill")
		Util.outline(root)
	end
	Util.list(root, "horizontal", "xs", { VerticalAlignment = Enum.VerticalAlignment.Center })
	Util.create("UIPadding", {
		PaddingLeft = UDim.new(0, if props.chip then gap * 2 else 0),
		PaddingRight = UDim.new(0, if props.chip and not props.onAdd then gap * 3 else 0),
		Parent = root,
	})

	local icon
	if props.icon then
		icon = Util.create("ImageLabel", {
			Name = "Icon",
			BackgroundTransparency = 1,
			Image = props.icon,
			Size = UDim2.fromOffset(iconPx, iconPx),
			ScaleType = Enum.ScaleType.Fit,
			LayoutOrder = 1,
			Parent = root,
		})
	else
		-- fallback: a coloured coin shape with the currency's initial (shape + letter, not colour alone)
		icon = Util.create("Frame", {
			Name = "Icon",
			BackgroundColor3 = Tokens.color(colorPath),
			BorderSizePixel = 0,
			Size = UDim2.fromOffset(iconPx, iconPx),
			LayoutOrder = 1,
			Parent = root,
		})
		Util.corner(icon, "pill")
		Util.outline(icon, math.max(1, Tokens.number("border.thickness", 0)), "color.outline")
		local initial = Util.text({ name = "Initial", text = string.upper(string.sub(currency, 1, 1)), role = "display", size = "caption", color = "color.textInverse", stroke = false })
		initial.Parent = icon
	end

	local label = Util.text({
		name = "Amount",
		text = format(amount),
		role = "display",
		size = if compact then "body" else "label",
		color = if props.tintText then colorPath else "color.text",
		stroke = if props.chip then nil else true,
		auto = "X",
		frameSize = UDim2.new(0, 0, 1, 0),
		align = "Left",
	})
	label.LayoutOrder = 2
	label.Parent = root

	local addButton = nil
	if props.onAdd then
		local Button = use("Button")
		addButton = Button.new({
			name = "Add",
			text = "+",
			variant = "success",
			size = "sm",
			frameSize = UDim2.fromOffset(minTouch, minTouch),
			layoutOrder = 3,
			onActivated = props.onAdd,
			parent = root,
		})
		maid.give(addButton.destroy)
	end

	-- one pooled delta label, reused for every change
	local delta = Util.text({ name = "Delta", text = "", role = "display", size = "body", stroke = true, auto = "XY" })
	delta.AnchorPoint = Vector2.new(0, 1)
	delta.Visible = false
	delta.ZIndex = 5
	delta.Parent = root
	-- keep it out of the list layout
	local deltaHolder = Util.create("Frame", { Name = "DeltaAnchor", BackgroundTransparency = 1, Size = UDim2.new(), LayoutOrder = 99, Parent = root })
	delta.Parent = deltaHolder
	local deltaToken = 0

	local function showDelta(change)
		deltaToken += 1
		local token = deltaToken
		local gain = change > 0
		delta.Text = (if gain then "+" else "-") .. format(math.abs(change))
		delta.TextColor3 = Tokens.color(if gain then "color.semantic.success" else "color.semantic.danger")
		delta.TextTransparency = 0
		local stroke = delta:FindFirstChildOfClass("UIStroke")
		if stroke then
			stroke.Transparency = 0
		end
		delta.Position = UDim2.fromOffset(0, 0)
		delta.Visible = true
		Motion.tween(delta, "slow", { Position = UDim2.fromOffset(0, -iconPx) })
		task.delay(Motion.duration("slow") + Motion.duration("base"), function()
			if token == deltaToken and delta.Parent then
				local fade = Motion.tween(delta, "fade", { TextTransparency = 1 })
				if stroke then
					Motion.tween(stroke, "fade", { Transparency = 1 })
				end
				if fade then
					fade.Completed:Once(function()
						if token == deltaToken then
							delta.Visible = false
						end
					end)
				else
					delta.Visible = false
				end
			end
		end)
	end

	local self = { Instance = root, Icon = icon, Label = label }
	-- opts = { animate = true, showDelta = true }
	function self.set(newAmount, opts)
		opts = opts or {}
		local previous = amount
		amount = newAmount
		if opts.animate == false or previous == newAmount then
			label:SetAttribute("CountToken", (label:GetAttribute("CountToken") or 0) + 1)
			label.Text = format(newAmount)
			return
		end
		Motion.countTo(label, previous, newAmount, format)
		if newAmount > previous then
			Motion.pop(icon, 1.25)
		end
		if opts.showDelta ~= false then
			showDelta(newAmount - previous)
		end
	end
	function self.get()
		return amount
	end
	function self.destroy()
		maid.clean()
		root:Destroy()
	end
	maid.give(Tokens.onChanged(function()
		if icon:IsA("Frame") then
			icon.BackgroundColor3 = Tokens.color(colorPath)
		end
		label.TextColor3 = Tokens.color(if props.tintText then colorPath else "color.text")
	end))
	if props.parent then
		root.Parent = props.parent
	end
	return self
end

return CurrencyDisplay
