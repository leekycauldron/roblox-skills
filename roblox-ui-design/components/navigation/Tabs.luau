-- Tabs: a horizontal tab strip.
--
--   local tabs = Tabs.new({
--       tabs = { { id = "featured", text = "Featured" }, { id = "pets", text = "Pets", icon = "rbxassetid://…", badge = 2 } },
--       selected = "featured",
--       onSelected = function(id) … end,
--       parent = panel.Body,
--   })
--   tabs.select("pets")  tabs.setBadge("pets", 0)  tabs.getSelected()  tabs.destroy()
--
-- The selected tab is marked by a raised fill AND an underline bar, so it does
-- not rely on colour. When the tabs do not fit, the strip scrolls sideways.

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

local Tabs = {}

function Tabs.new(props)
	props = props or {}
	local maid = Util.maid()
	local minTouch = Tokens.number("button.minTouch", 44)
	local height = math.max(minTouch, Tokens.number("button.height.md", 48))
	local padX = Tokens.number("button.paddingX", 16)
	local gap = Tokens.number("space.xs", 4)
	local selected = props.selected or (props.tabs and props.tabs[1] and props.tabs[1].id)
	local entries = {}

	local root = Util.create("ScrollingFrame", {
		Name = props.name or "Tabs",
		BackgroundTransparency = 1,
		BorderSizePixel = 0,
		Size = props.frameSize or UDim2.new(1, 0, 0, height),
		LayoutOrder = props.layoutOrder or 0,
		Position = props.position or UDim2.new(),
		CanvasSize = UDim2.new(),
		AutomaticCanvasSize = Enum.AutomaticSize.X,
		ScrollingDirection = Enum.ScrollingDirection.X,
		ScrollBarThickness = 0,
		ScrollingEnabled = props.scrollable ~= false,
	})
	Util.list(root, "horizontal", math.max(gap, Tokens.number("space.sm", 8)), { VerticalAlignment = Enum.VerticalAlignment.Center })

	local function paint(entry, interaction)
		local isSelected = entry.id == selected
		local fill = if isSelected then Tokens.color("color.surfaceRaised") else Tokens.color("color.surfaceSunken")
		if interaction == "hover" or interaction == "press" then
			fill = Tokens.shade(fill, if interaction == "press" then -0.1 else 0.1)
		end
		Motion.tween(entry.button, "select", { BackgroundColor3 = fill })
		entry.underline.Visible = isSelected
		entry.label.TextColor3 = if isSelected then Tokens.color("color.text") else Tokens.color("color.textMuted")
		if entry.icon then
			entry.icon.ImageTransparency = if isSelected then 0 else 0.35
		end
		entry.ring.Enabled = interaction == "focus"
		entry.button:SetAttribute("Selected", isSelected)
	end

	local self = { Instance = root }

	function self.select(id, silent)
		if id == selected then
			return
		end
		selected = id
		for _, entry in pairs(entries) do
			paint(entry, "idle")
		end
		if not silent and props.onSelected then
			props.onSelected(id)
		end
	end

	for index, tab in ipairs(props.tabs or {}) do
		local button = Util.create("TextButton", {
			Name = "Tab_" .. tostring(tab.id),
			Text = "",
			AutoButtonColor = false,
			BorderSizePixel = 0,
			BackgroundColor3 = Tokens.color("color.surfaceSunken"),
			Size = UDim2.fromOffset(minTouch, height),
			LayoutOrder = index,
			Attributes = { NRUIComponent = true },
			Parent = root,
		})
		Util.corner(button, "sm")
		local ring = Util.create("UIStroke", {
			Name = "Ring",
			ApplyStrokeMode = Enum.ApplyStrokeMode.Border,
			Color = Tokens.color("color.accent"),
			Thickness = 3,
			Enabled = false,
			Parent = button,
		})
		local content = Util.create("Frame", { Name = "Content", BackgroundTransparency = 1, Size = UDim2.fromScale(1, 1), Parent = button })
		Util.list(content, "horizontal", "xs", { HorizontalAlignment = Enum.HorizontalAlignment.Center, VerticalAlignment = Enum.VerticalAlignment.Center })
		local icon = nil
		local iconPx = 0
		if tab.icon then
			iconPx = Tokens.number("icon.size.sm", 20)
			icon = Util.create("ImageLabel", {
				Name = "Icon",
				BackgroundTransparency = 1,
				Image = tab.icon,
				Size = UDim2.fromOffset(iconPx, iconPx),
				ScaleType = Enum.ScaleType.Fit,
				LayoutOrder = 1,
				Parent = content,
			})
		end
		local label = Util.text({ name = "Label", text = tab.text or tostring(tab.id), role = "display", size = "label", auto = "X", frameSize = UDim2.new(0, 0, 1, 0) })
		label.LayoutOrder = 2
		label.Parent = content
		local underline = Util.create("Frame", {
			Name = "Underline",
			AnchorPoint = Vector2.new(0.5, 1),
			Position = UDim2.new(0.5, 0, 1, 0),
			Size = UDim2.new(1, -padX, 0, 4),
			BackgroundColor3 = Tokens.color("color.accent"),
			BorderSizePixel = 0,
			Visible = false,
			Parent = button,
		})
		Util.corner(underline, "pill")
		-- badge: a count with a shape, top-right
		local badge = Util.text({ name = "Badge", text = "", role = "strong", size = "caption", color = select(2, Tokens.readableOn(Tokens.color("color.semantic.danger"))), stroke = false })
		badge.AnchorPoint = Vector2.new(1, 0)
		badge.Position = UDim2.new(1, -2, 0, 2)
		badge.Size = UDim2.fromOffset(20, 20)
		badge.BackgroundTransparency = 0
		badge.BackgroundColor3 = Tokens.color("color.semantic.danger")
		badge.Visible = false
		badge.ZIndex = 2
		badge.Parent = button
		Util.corner(badge, "pill")

		local function fit()
			local textWidth = label.AbsoluteSize.X
			if textWidth <= 0 then
				textWidth = #label.Text * label.TextSize * 0.62
			end
			local iconWidth = if icon then iconPx + Tokens.number("space.xs", 4) else 0
			button.Size = UDim2.fromOffset(math.max(minTouch, math.ceil(textWidth + iconWidth + padX * 2)), height)
		end
		maid.give(label:GetPropertyChangedSignal("AbsoluteSize"):Connect(fit))
		fit()

		local entry = { id = tab.id, button = button, label = label, icon = icon, underline = underline, ring = ring, badge = badge }
		entries[tab.id] = entry
		local controller = Util.bindButton(button, {
			sound = "tick",
			onState = function(s)
				paint(entry, s)
			end,
			onActivated = function()
				self.select(tab.id)
			end,
		})
		maid.give(controller.destroy)
		paint(entry, "idle")
		if tab.badge then
			badge.Text = if tab.badge > 99 then "99+" else tostring(tab.badge)
			badge.Visible = tab.badge > 0
		end
	end

	maid.give(Tokens.onChanged(function()
		for _, entry in pairs(entries) do
			paint(entry, "idle")
		end
	end))

	function self.getSelected()
		return selected
	end
	-- n = 0 or nil hides the badge
	function self.setBadge(id, n)
		local entry = entries[id]
		if entry then
			n = n or 0
			entry.badge.Text = if n > 99 then "99+" else tostring(n)
			entry.badge.Visible = n > 0
			if n > 0 then
				Motion.pop(entry.badge)
			end
		end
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

return Tabs
