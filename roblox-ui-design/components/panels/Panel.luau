-- Panel: a window with a scrim, a header (title + close button, always top
-- right) and a body. The base for shops, inventories, settings and dialogs.
--
--   local panel = Panel.new({
--       title = "Shop", size = Vector2.new(560, 380), layer = "panel",
--       parent = playerGui, onClose = function() … end, footer = true,
--   })
--   SomeContent.Parent = panel.Body
--   panel.open()  panel.close()  panel.isOpen()  panel.setTitle("…")  panel.destroy()
--
-- The window never overflows: `size` is the design size, and on screens too
-- small for it (plus margins) the whole window scales down with a UIScale.
-- While closed nothing is Active, so the HUD underneath keeps its input.
-- B / Escape close it; the binding exists only while the panel is open.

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
local Button = use("Button")

local ContextActionService = game:GetService("ContextActionService")

local Panel = {}
local nextId = 0

function Panel.new(props)
	props = props or {}
	local maid = Util.maid()
	nextId += 1
	local actionName = "NRUI_PanelClose_" .. nextId
	local layer = props.layer or "panel"
	local size = props.size or Vector2.new(520, 360)
	local margin = Tokens.number("space.lg", 16)
	local headerH = Tokens.number("panel.headerHeight", 52)
	local closeSize = Tokens.number("panel.closeSize", 44)
	local pad = Tokens.number("space.md", 12)
	local footerH = if props.footer then Tokens.number("button.height.md", 48) + pad * 2 else 0
	local scrimT = Tokens.number("panel.backdropTransparency", 0.45)
	local closable = props.closable ~= false
	local state = { open = false, restoreFocus = nil }

	local host = props.parent
	local ownGui = nil
	if host and not host:IsA("ScreenGui") then
		ownGui = Util.screenGui(props.name or "Panel", layer, host)
		host = ownGui
		maid.give(ownGui)
	end

	local root = Util.create("Frame", {
		Name = props.name or "PanelRoot",
		BackgroundTransparency = 1,
		Size = UDim2.fromScale(1, 1),
		Visible = false,
		ZIndex = props.zIndex or 1,
	})
	-- A second, inset-free layer is not needed: the scrim is oversized instead so
	-- it reaches the screen edges from inside the safe area.
	local scrim = Util.create("Frame", {
		Name = "Scrim",
		AnchorPoint = Vector2.new(0.5, 0.5),
		Position = UDim2.fromScale(0.5, 0.5),
		Size = UDim2.new(1, 400, 1, 400),
		BackgroundColor3 = Tokens.color("color.scrim"),
		BackgroundTransparency = 1,
		BorderSizePixel = 0,
		Active = false,
		Attributes = { NRUIDecorative = true },
		Parent = root,
	})
	local window = Util.create("Frame", {
		Name = "Window",
		AnchorPoint = Vector2.new(0.5, 0.5),
		Position = UDim2.fromScale(0.5, 0.5),
		Size = UDim2.fromOffset(size.X, size.Y),
		BackgroundColor3 = Tokens.color("color.surface"),
		BorderSizePixel = 0,
		Active = true,
		Attributes = { NRUIModal = true },
		Parent = root,
	})
	Util.corner(window, "lg")
	Util.outline(window)
	local fit = Util.create("UIScale", { Name = "FitScale", Parent = window })

	local header = Util.create("Frame", {
		Name = "Header",
		Size = UDim2.new(1, 0, 0, headerH),
		BackgroundColor3 = Tokens.color("color.surfaceRaised"),
		BorderSizePixel = 0,
		Parent = window,
	})
	Util.corner(header, "lg")
	local titleText = props.title or ""
	if Tokens.get("typography.upperCaseTitles", false) then
		titleText = string.upper(titleText)
	end
	local title = Util.text({ name = "Title", text = titleText, role = "display", size = "title", align = "Left", truncate = true })
	title.Position = UDim2.fromOffset(pad + Tokens.number("space.xs", 4), 0)
	title.Size = UDim2.new(1, -(closeSize + pad * 3), 1, 0)
	title.Parent = header

	local self = { Instance = root, Window = window, Header = header, Gui = host }

	local closeButton = nil
	if closable then
		closeButton = Button.new({
			name = "Close",
			text = "X",
			variant = "danger",
			size = "sm",
			sound = "close",
			frameSize = UDim2.fromOffset(closeSize, closeSize),
			anchor = Vector2.new(1, 0.5),
			position = UDim2.new(1, -math.max(pad / 2, (headerH - closeSize) / 2), 0.5, 0),
			onActivated = function()
				self.close()
			end,
			parent = header,
		})
		maid.give(closeButton.destroy)
	end
	self.CloseButton = closeButton

	local body = Util.create("Frame", {
		Name = "Body",
		Position = UDim2.fromOffset(pad, headerH + pad),
		Size = UDim2.new(1, -pad * 2, 1, -(headerH + pad * 2 + footerH)),
		BackgroundTransparency = 1,
		ClipsDescendants = true,
		Parent = window,
	})
	self.Body = body
	if props.footer then
		local footer = Util.create("Frame", {
			Name = "Footer",
			AnchorPoint = Vector2.new(0, 1),
			Position = UDim2.new(0, pad, 1, -pad),
			Size = UDim2.new(1, -pad * 2, 0, footerH - pad),
			BackgroundTransparency = 1,
			Parent = window,
		})
		Util.list(footer, "horizontal", "md", { HorizontalAlignment = Enum.HorizontalAlignment.Right, VerticalAlignment = Enum.VerticalAlignment.Center })
		self.Footer = footer
	end

	local function refit()
		local area = root.AbsoluteSize
		if area.X <= 0 or area.Y <= 0 then
			return
		end
		fit.Scale = math.min(1, (area.X - margin * 2) / size.X, (area.Y - margin * 2) / size.Y)
	end
	maid.give(root:GetPropertyChangedSignal("AbsoluteSize"):Connect(refit))

	local function unbind()
		ContextActionService:UnbindAction(actionName)
	end
	maid.give(unbind)

	function self.isOpen()
		return state.open
	end

	function self.open()
		if state.open then
			return
		end
		state.open = true
		refit()
		root.Visible = true
		scrim.Active = true
		Sound.play("open")
		Motion.tween(scrim, "fade", { BackgroundTransparency = scrimT })
		window.Position = UDim2.fromScale(0.5, 0.5)
		Motion.enter(window, UDim2.fromOffset(0, Tokens.number("space.xl", 24)))
		state.restoreFocus = Util.focus(props.focus or body)
		if closable then
			ContextActionService:BindActionAtPriority(actionName, function(_, inputState)
				if inputState == Enum.UserInputState.Begin then
					self.close()
				end
				return Enum.ContextActionResult.Sink
			end, false, Enum.ContextActionPriority.High.Value, Enum.KeyCode.ButtonB, Enum.KeyCode.Escape)
		end
		if props.onOpen then
			props.onOpen()
		end
	end

	function self.close(silent)
		if not state.open then
			return
		end
		state.open = false
		unbind()
		scrim.Active = false -- input returns to the HUD immediately, before the exit animation ends
		Motion.tween(scrim, "fade", { BackgroundTransparency = 1 })
		Motion.exit(window, UDim2.fromOffset(0, Tokens.number("space.xl", 24)), function()
			if not state.open then
				root.Visible = false
			end
			window.Visible = true
		end)
		if state.restoreFocus then
			state.restoreFocus()
			state.restoreFocus = nil
		end
		if not silent and props.onClose then
			props.onClose()
		end
	end

	function self.setTitle(text)
		title.Text = if Tokens.get("typography.upperCaseTitles", false) then string.upper(text) else text
	end

	function self.destroy()
		state.open = false
		maid.clean()
		root:Destroy()
	end

	if host then
		root.Parent = host
	end
	if props.open then
		self.open()
	end
	return self
end

return Panel
