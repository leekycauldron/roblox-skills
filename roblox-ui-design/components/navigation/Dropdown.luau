-- Dropdown: pick one option from a list.
--
--   local d = Dropdown.new({
--       options = { { id = "low", text = "Low" }, { id = "high", text = "High" } },
--       value = "high", placeholder = "Quality",
--       onChanged = function(id) … end, parent = row,
--   })
--   d.setValue("low")  d.getValue()  d.setOptions(list)  d.setDisabled(true)  d.close()  d.destroy()
--
-- The option list opens under the field on a high ZIndex, scrolls when longer
-- than maxVisible rows, and closes on selection, on a tap anywhere else, or on
-- the gamepad B button. Rows are at least button.minTouch tall.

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

local GuiService = game:GetService("GuiService")
local UserInputService = game:GetService("UserInputService")

local Dropdown = {}
local OVERLAY_Z = 50

function Dropdown.new(props)
	props = props or {}
	local maid = Util.maid()
	local openMaid = Util.maid()
	local minTouch = Tokens.number("button.minTouch", 44)
	local padX = Tokens.number("space.md", 12)
	local rowH = math.max(minTouch, Tokens.number("button.height.sm", 36))
	local maxVisible = props.maxVisible or 5
	local state = { value = props.value, options = props.options or {}, open = false, disabled = props.disabled or false }

	local root = Util.create("TextButton", {
		Name = props.name or "Dropdown",
		Text = "",
		AutoButtonColor = false,
		BackgroundTransparency = 1,
		BorderSizePixel = 0,
		Size = props.frameSize or UDim2.fromOffset(props.width or 200, math.max(minTouch, Tokens.number("button.height.md", 48))),
		LayoutOrder = props.layoutOrder or 0,
		AnchorPoint = props.anchor or Vector2.zero,
		Position = props.position or UDim2.new(),
		Attributes = { NRUIComponent = true },
	})
	local field = Util.create("Frame", { Name = "Field", Size = UDim2.fromScale(1, 1), BackgroundColor3 = Tokens.color("color.surfaceSunken"), BorderSizePixel = 0, Parent = root })
	Util.corner(field, "md")
	Util.outline(field)
	local ring = Util.create("UIStroke", {
		Name = "Ring",
		ApplyStrokeMode = Enum.ApplyStrokeMode.Border,
		Color = Tokens.color("color.accent"),
		Thickness = 3,
		Enabled = false,
		Parent = field,
	})
	local label = Util.text({ name = "Label", text = "", size = "label", align = "Left", truncate = true })
	label.Position = UDim2.fromOffset(padX, 0)
	label.Size = UDim2.new(1, -(padX * 2 + 20), 1, 0)
	label.Parent = field
	local arrow = Util.text({ name = "Arrow", text = "v", role = "strong", size = "label", color = "color.textMuted", stroke = false })
	arrow.AnchorPoint = Vector2.new(1, 0)
	arrow.Position = UDim2.new(1, -padX, 0, 0)
	arrow.Size = UDim2.new(0, 20, 1, 0)
	arrow.Parent = field

	local function textFor(id)
		for _, option in ipairs(state.options) do
			if option.id == id then
				return option.text or tostring(option.id)
			end
		end
		return nil
	end

	local function paint(interaction)
		local text = textFor(state.value)
		label.Text = text or (props.placeholder or "Select…")
		label.TextColor3 = if state.disabled
			then Tokens.color("color.disabledText")
			else (if text then Tokens.color("color.text") else Tokens.color("color.textMuted"))
		local fill = if state.disabled then Tokens.color("color.disabled") else Tokens.color("color.surfaceSunken")
		if interaction == "hover" and not state.disabled then
			fill = Tokens.shade(fill, 0.08)
		end
		field.BackgroundColor3 = fill
		arrow.Rotation = if state.open then 180 else 0
		ring.Enabled = interaction == "focus" or state.open
	end

	local self = { Instance = root }

	function self.close()
		if not state.open then
			return
		end
		state.open = false
		openMaid.clean()
		Sound.play("close")
		paint("idle")
	end

	local function choose(id)
		local changed = id ~= state.value
		state.value = id
		self.close()
		if Util.inputKind() == "gamepad" then
			GuiService.SelectedObject = root
		end
		if changed and props.onChanged then
			props.onChanged(id)
		end
	end

	local function open()
		if state.open or state.disabled or #state.options == 0 then
			return
		end
		state.open = true
		Sound.play("open")
		local visible = math.min(maxVisible, #state.options)
		local gap = Tokens.number("space.xxs", 2)
		local listH = visible * rowH + (visible - 1) * gap + gap * 2
		-- open upwards when there is no room below
		local camera = workspace.CurrentCamera
		local below = (camera and camera.ViewportSize.Y or 720) - (root.AbsolutePosition.Y + root.AbsoluteSize.Y)
		local upward = below < listH + gap and root.AbsolutePosition.Y > listH
		local list = Util.create("ScrollingFrame", {
			Name = "Options",
			AnchorPoint = Vector2.new(0, if upward then 1 else 0),
			Position = if upward then UDim2.new(0, 0, 0, -gap) else UDim2.new(0, 0, 1, gap),
			Size = UDim2.new(1, 0, 0, listH),
			BackgroundColor3 = Tokens.color("color.surfaceRaised"),
			BorderSizePixel = 0,
			CanvasSize = UDim2.new(),
			AutomaticCanvasSize = Enum.AutomaticSize.Y,
			ScrollingDirection = Enum.ScrollingDirection.Y,
			ScrollBarThickness = if #state.options > visible then 6 else 0,
			ZIndex = OVERLAY_Z,
			Active = true,
			Attributes = { NRUIAllowOverlap = true },
			Parent = root,
		})
		Util.corner(list, "md")
		Util.outline(list)
		Util.list(list, "vertical", gap)
		Util.padding(list, gap, gap)
		openMaid.give(list)
		local first = nil
		for index, option in ipairs(state.options) do
			local row = Util.create("TextButton", {
				Name = "Option_" .. tostring(option.id),
				Text = "",
				AutoButtonColor = false,
				BorderSizePixel = 0,
				BackgroundColor3 = Tokens.color("color.surfaceRaised"),
				Size = UDim2.new(1, 0, 0, rowH),
				LayoutOrder = index,
				ZIndex = OVERLAY_Z + 1,
				Parent = list,
			})
			Util.corner(row, "sm")
			local isCurrent = option.id == state.value
			local rowLabel = Util.text({
				name = "Label",
				text = (if isCurrent then "> " else "") .. (option.text or tostring(option.id)),
				role = if isCurrent then "strong" else "body",
				size = "label",
				align = "Left",
				truncate = true,
			})
			rowLabel.Position = UDim2.fromOffset(padX, 0)
			rowLabel.Size = UDim2.new(1, -padX * 2, 1, 0)
			rowLabel.ZIndex = OVERLAY_Z + 2
			rowLabel.Parent = row
			local controller = Util.bindButton(row, {
				sound = "tick",
				onState = function(s)
					local base = Tokens.color("color.surfaceRaised")
					row.BackgroundColor3 = if s == "hover" or s == "focus" or s == "press" then Tokens.shade(base, 0.14) else base
				end,
				onActivated = function()
					choose(option.id)
				end,
			})
			openMaid.give(controller.destroy)
			if isCurrent or not first then
				first = row
			end
		end
		if Util.inputKind() == "gamepad" and first then
			GuiService.SelectedObject = first
		end
		if not Motion.reduced() then
			list.Size = UDim2.new(1, 0, 0, 0)
			Motion.tween(list, "fade", { Size = UDim2.new(1, 0, 0, listH) })
		end
		-- outside tap / B closes. Listeners live only while the list is open.
		openMaid.give(UserInputService.InputBegan:Connect(function(input)
			if input.KeyCode == Enum.KeyCode.ButtonB or input.KeyCode == Enum.KeyCode.Escape then
				self.close()
				return
			end
			local kind = input.UserInputType
			if kind == Enum.UserInputType.MouseButton1 or kind == Enum.UserInputType.Touch then
				local p = input.Position
				local function inside(gui)
					local a, s = gui.AbsolutePosition, gui.AbsoluteSize
					return p.X >= a.X and p.X <= a.X + s.X and p.Y >= a.Y and p.Y <= a.Y + s.Y
				end
				if not inside(list) and not inside(root) then
					self.close()
				end
			end
		end))
		paint("idle")
	end

	local controller = Util.bindButton(root, {
		onState = paint,
		onActivated = function()
			if state.open then
				self.close()
			else
				open()
			end
		end,
	})
	maid.give(controller.destroy)
	maid.give(openMaid.clean)
	controller.setEnabled(not state.disabled)
	maid.give(Tokens.onChanged(function()
		paint("idle")
	end))
	paint("idle")

	function self.getValue()
		return state.value
	end
	function self.setValue(id)
		state.value = id
		paint("idle")
	end
	function self.setOptions(options)
		self.close()
		state.options = options or {}
		paint("idle")
	end
	function self.setDisabled(disabled)
		state.disabled = disabled
		if disabled then
			self.close()
		end
		controller.setEnabled(not disabled)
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

return Dropdown
