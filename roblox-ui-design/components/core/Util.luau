-- Util: the building blocks every component shares: instance creation,
-- cleanup, token-driven text and surfaces, unified press/hover/focus handling,
-- number formatting and device classification.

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

local GuiService = game:GetService("GuiService")
local UserInputService = game:GetService("UserInputService")

local Util = {}

-- ---------------------------------------------------------------- instances

-- Util.create("Frame", { Name = "X", Parent = p }, { child, child })
function Util.create(class, props, children)
	local inst = Instance.new(class)
	local parent = nil
	for key, value in pairs(props or {}) do
		if key == "Parent" then
			parent = value
		elseif key == "Attributes" then
			for name, v in pairs(value) do
				inst:SetAttribute(name, v)
			end
		else
			inst[key] = value
		end
	end
	for _, child in ipairs(children or {}) do
		child.Parent = inst
	end
	if parent then
		inst.Parent = parent
	end
	return inst
end

-- Collects connections / instances / functions and releases them together.
function Util.maid()
	local tasks = {}
	local maid = {}
	function maid.give(task_)
		table.insert(tasks, task_)
		return task_
	end
	function maid.clean()
		for i = #tasks, 1, -1 do
			local t = tasks[i]
			tasks[i] = nil
			local kind = typeof(t)
			if kind == "RBXScriptConnection" then
				t:Disconnect()
			elseif kind == "Instance" then
				t:Destroy()
			elseif kind == "function" then
				t()
			elseif kind == "table" and t.Destroy then
				t:Destroy()
			end
		end
	end
	return maid
end

-- ---------------------------------------------------------------- formatting

local SUFFIXES = { "", "K", "M", "B", "T", "Qa", "Qi", "Sx", "Sp", "Oc", "No", "Dc" }

-- 1234 -> "1.23K", 15300000 -> "15.3M". Keeps three significant digits.
function Util.abbreviate(n)
	if n ~= n then
		return "0"
	end
	local sign = if n < 0 then "-" else ""
	n = math.abs(n)
	if n < 1000 then
		return sign .. tostring(math.floor(n + 0.5))
	end
	local tier = math.min(#SUFFIXES - 1, math.floor(math.log10(n) / 3))
	local scaled = n / (10 ^ (tier * 3))
	local text
	if scaled >= 100 then
		text = string.format("%d", math.floor(scaled))
	elseif scaled >= 10 then
		text = string.format("%.1f", math.floor(scaled * 10) / 10)
	else
		text = string.format("%.2f", math.floor(scaled * 100) / 100)
	end
	if string.find(text, ".", 1, true) then
		text = string.gsub(string.gsub(text, "0+$", ""), "%.$", "")
	end
	return sign .. text .. SUFFIXES[tier + 1]
end

-- 1234567 -> "1,234,567"
function Util.commas(n)
	local s = tostring(math.floor(math.abs(n) + 0.5))
	local out = string.reverse(string.gsub(string.reverse(s), "(%d%d%d)", "%1,"))
	out = string.gsub(out, "^,", "")
	return (if n < 0 then "-" else "") .. out
end

-- 95 -> "1:35", 3725 -> "1:02:05"
function Util.clock(seconds)
	seconds = math.max(0, math.floor(seconds))
	local h, m, s = math.floor(seconds / 3600), math.floor(seconds % 3600 / 60), seconds % 60
	if h > 0 then
		return string.format("%d:%02d:%02d", h, m, s)
	end
	return string.format("%d:%02d", m, s)
end

-- ---------------------------------------------------------------- device

-- "touch" | "gamepad" | "mouse"
function Util.inputKind()
	local ok, preferred = pcall(function()
		return UserInputService.PreferredInput
	end)
	if ok and preferred then
		local name = preferred.Name
		if name == "Touch" then
			return "touch"
		elseif name == "Gamepad" or name == "MicroGamepad" then
			return "gamepad"
		end
		return "mouse"
	end
	if UserInputService.GamepadEnabled and not UserInputService.MouseEnabled then
		return "gamepad"
	end
	return if UserInputService.TouchEnabled and not UserInputService.MouseEnabled then "touch" else "mouse"
end

-- "phone" | "tablet" | "desktop" | "tv"
function Util.screenClass()
	local ok, display = pcall(function()
		return GuiService.ViewportDisplaySize
	end)
	if ok and display and display.Name == "Large" then
		return "tv"
	end
	local camera = workspace.CurrentCamera
	local size = camera and camera.ViewportSize or Vector2.new(1280, 720)
	local minAxis = math.min(size.X, size.Y)
	local touch = UserInputService.TouchEnabled
	if minAxis <= Tokens.number("responsive.phoneMaxMinAxis", 500) then
		return "phone"
	end
	if touch and minAxis <= Tokens.number("responsive.tabletMaxMinAxis", 900) then
		return "tablet"
	end
	return "desktop"
end

function Util.isPortrait()
	local camera = workspace.CurrentCamera
	return camera ~= nil and camera.ViewportSize.Y > camera.ViewportSize.X
end

-- Calls fn(screenClass, inputKind, portrait) now and whenever any of them changes.
-- Use it to switch between layouts, not to scale one layout.
function Util.onLayoutChanged(fn)
	local maid = Util.maid()
	local last = ""
	local function check()
		local class, input, portrait = Util.screenClass(), Util.inputKind(), Util.isPortrait()
		local key = class .. "|" .. input .. "|" .. tostring(portrait)
		if key ~= last then
			last = key
			fn(class, input, portrait)
		end
	end
	local camera = workspace.CurrentCamera
	if camera then
		maid.give(camera:GetPropertyChangedSignal("ViewportSize"):Connect(check))
	end
	pcall(function()
		maid.give(UserInputService:GetPropertyChangedSignal("PreferredInput"):Connect(check))
	end)
	check()
	return maid.clean
end

-- ---------------------------------------------------------------- styling

function Util.corner(inst, radiusToken)
	local px = if type(radiusToken) == "number" then radiusToken else Tokens.number("radius." .. (radiusToken or "md"), 10)
	local corner = inst:FindFirstChildOfClass("UICorner") or Instance.new("UICorner")
	corner.CornerRadius = if px >= 999 then UDim.new(1, 0) else UDim.new(0, px)
	corner.Parent = inst
	return corner
end

-- Container outline from the border tokens. Returns nil when thickness is 0.
function Util.outline(inst, thickness, colorPath)
	thickness = thickness or Tokens.number("border.thickness", 0)
	if thickness <= 0 then
		return nil
	end
	local stroke = Instance.new("UIStroke")
	stroke.Name = "Outline"
	stroke.ApplyStrokeMode = Enum.ApplyStrokeMode.Border
	stroke.Thickness = thickness
	stroke.Color = Tokens.color(colorPath or "border.color")
	stroke.Transparency = Tokens.number("border.transparency", 0)
	stroke.Parent = inst
	return stroke
end

function Util.padding(inst, all, horizontal)
	local v = if type(all) == "number" then all else Tokens.number("space." .. (all or "md"), 12)
	local h = if horizontal == nil then v else (if type(horizontal) == "number" then horizontal else Tokens.number("space." .. horizontal, 12))
	return Util.create("UIPadding", {
		PaddingTop = UDim.new(0, v),
		PaddingBottom = UDim.new(0, v),
		PaddingLeft = UDim.new(0, h),
		PaddingRight = UDim.new(0, h),
		Parent = inst,
	})
end

function Util.list(inst, direction, gapToken, extra)
	local props = {
		FillDirection = if direction == "horizontal" then Enum.FillDirection.Horizontal else Enum.FillDirection.Vertical,
		Padding = UDim.new(0, if type(gapToken) == "number" then gapToken else Tokens.number("space." .. (gapToken or "sm"), 8)),
		SortOrder = Enum.SortOrder.LayoutOrder,
		Parent = inst,
	}
	for k, v in pairs(extra or {}) do
		props[k] = v
	end
	return Util.create("UIListLayout", props)
end

-- A text label styled from typography tokens.
-- opts = { text, size = "label"|number, role = "body"|"display"|"strong", color = "color.text",
--          stroke = true|false|nil (nil = follow the theme), align = "Left"|"Center"|"Right", wrap, name }
function Util.text(opts)
	opts = opts or {}
	local label = Instance.new(opts.class or "TextLabel")
	label.Name = opts.name or "Text"
	label.BackgroundTransparency = 1
	label.BorderSizePixel = 0
	label.FontFace = Tokens.font(opts.role or "body")
	label.TextSize = Tokens.textSize(opts.size or "body")
	label.TextColor3 = Tokens.color(opts.color or "color.text")
	label.Text = opts.text or ""
	label.TextXAlignment = Enum.TextXAlignment[opts.align or "Center"]
	label.TextYAlignment = Enum.TextYAlignment[opts.valign or "Center"]
	label.TextWrapped = opts.wrap or false
	if opts.truncate then
		label.TextTruncate = Enum.TextTruncate.AtEnd
	end
	label.Size = opts.frameSize or UDim2.fromScale(1, 1)
	if opts.auto then
		label.AutomaticSize = Enum.AutomaticSize[opts.auto]
		label.Size = opts.frameSize or UDim2.new()
	end
	local strokePx = Tokens.number("typography.stroke.thickness", 0)
	local wantStroke = opts.stroke
	if wantStroke == nil then
		wantStroke = strokePx > 0
	end
	-- An outline only helps when it contrasts with the text it surrounds: dark
	-- text with a dark outline just looks smudged.
	if wantStroke and opts.stroke == nil then
		local textColor = label.TextColor3
		local strokeColor = Tokens.color(opts.strokeColor or "typography.stroke.color")
		local function luma(c)
			return 0.2126 * c.R + 0.7152 * c.G + 0.0722 * c.B
		end
		if math.abs(luma(textColor) - luma(strokeColor)) < 0.35 then
			wantStroke = false
		end
	end
	if wantStroke then
		local stroke = Instance.new("UIStroke")
		stroke.Name = "TextStroke"
		stroke.ApplyStrokeMode = Enum.ApplyStrokeMode.Contextual
		stroke.Thickness = math.max(1, if strokePx > 0 then strokePx else 2)
		stroke.Color = Tokens.color(opts.strokeColor or "typography.stroke.color")
		stroke.Transparency = Tokens.number("typography.stroke.transparency", 0)
		stroke.LineJoinMode = Enum.LineJoinMode.Round
		stroke.Parent = label
	end
	return label
end

-- A token-styled surface. With button.style = "dimensional" (or opts.depth) it
-- gets a darker bottom edge, a top highlight gradient and an outline; flat
-- themes get a plain rounded fill. Returns { Root, Face, setColor(color) }.
-- opts = { color = Color3, radius = "md", depth = px|nil, parent, name, size, position, anchor, outline = bool }
function Util.surface(opts)
	opts = opts or {}
	local dimensional = Tokens.get("button.style", "flat") == "dimensional"
	local depth = opts.depth
	if depth == nil then
		depth = if dimensional then Tokens.number("button.depth", 4) else 0
	end
	local color = opts.color or Tokens.color("color.surface")
	local root = Util.create("Frame", {
		Name = opts.name or "Surface",
		BackgroundTransparency = 1,
		BorderSizePixel = 0,
		Size = opts.size or UDim2.fromScale(1, 1),
		Position = opts.position or UDim2.new(),
		AnchorPoint = opts.anchor or Vector2.zero,
	})
	local edge = nil
	if depth > 0 then
		edge = Util.create("Frame", {
			Name = "Edge",
			BackgroundColor3 = Tokens.shade(color, -0.35),
			BorderSizePixel = 0,
			Size = UDim2.fromScale(1, 1),
			Parent = root,
		})
		Util.corner(edge, opts.radius)
	end
	local face = Util.create("Frame", {
		Name = "Face",
		BackgroundColor3 = color,
		BorderSizePixel = 0,
		Size = UDim2.new(1, 0, 1, -depth),
		Parent = root,
	})
	Util.corner(face, opts.radius)
	local highlight = Tokens.number("button.highlight", 0)
	local gradient = nil
	if highlight > 0 and opts.gradient ~= false then
		gradient = Util.create("UIGradient", {
			Rotation = 90,
			Color = ColorSequence.new({
				ColorSequenceKeypoint.new(0, Color3.new(1, 1, 1):Lerp(Color3.new(1, 1, 1), 1)),
				ColorSequenceKeypoint.new(1, Color3.new(1 - highlight, 1 - highlight, 1 - highlight)),
			}),
			Parent = face,
		})
	end
	local outline = nil
	if opts.outline ~= false then
		outline = Util.outline(face)
		if edge and outline then
			Util.outline(edge)
		end
	end
	local surface = { Root = root, Face = face, Edge = edge, Depth = depth, Outline = outline, Gradient = gradient }
	function surface.setColor(newColor)
		face.BackgroundColor3 = newColor
		if edge then
			edge.BackgroundColor3 = Tokens.shade(newColor, -0.35)
		end
	end
	-- pressed = true sinks the face onto its edge
	function surface.setPressed(pressed)
		if depth > 0 then
			Motion.tween(face, if pressed then "press" else "release", { Position = UDim2.fromOffset(0, if pressed then depth - 1 else 0) })
		end
	end
	if opts.parent then
		root.Parent = opts.parent
	end
	return surface
end

-- ---------------------------------------------------------------- interaction

-- Unified pointer / touch / gamepad state for any GuiButton.
-- handlers = { onActivated(), onState(state) }  state: "idle" | "hover" | "press" | "focus"
-- Returns a controller { setEnabled(bool), destroy() }.
-- Uses Activated (cross-platform), debounces double fires, and plays the click sound.
function Util.bindButton(button, handlers)
	local maid = Util.maid()
	local enabled = true
	local hovered, pressed, focused = false, false, false
	local lastActivated = 0
	button:SetAttribute("NRUIComponent", true)

	local function emit()
		if handlers.onState then
			local state = if not enabled then "disabled" elseif pressed then "press" elseif hovered then "hover" elseif focused then "focus" else "idle"
			handlers.onState(state)
		end
	end

	maid.give(button.MouseEnter:Connect(function()
		if Util.inputKind() ~= "touch" then
			hovered = true
			if enabled then
				Sound.play("hover")
			end
			emit()
		end
	end))
	maid.give(button.MouseLeave:Connect(function()
		hovered, pressed = false, false
		emit()
	end))
	maid.give(button.InputBegan:Connect(function(input)
		local t = input.UserInputType
		if t == Enum.UserInputType.MouseButton1 or t == Enum.UserInputType.Touch or input.KeyCode == Enum.KeyCode.ButtonA then
			pressed = true
			emit()
		end
	end))
	maid.give(button.InputEnded:Connect(function(input)
		local t = input.UserInputType
		if t == Enum.UserInputType.MouseButton1 or t == Enum.UserInputType.Touch or input.KeyCode == Enum.KeyCode.ButtonA then
			pressed = false
			emit()
		end
	end))
	maid.give(button.SelectionGained:Connect(function()
		focused = true
		emit()
	end))
	maid.give(button.SelectionLost:Connect(function()
		focused = false
		emit()
	end))
	maid.give(button.Activated:Connect(function()
		if not enabled then
			return
		end
		-- rapid repeated input: ignore activations closer than the debounce window
		local now = os.clock()
		if now - lastActivated < (handlers.debounce or 0.12) then
			return
		end
		lastActivated = now
		Sound.play(handlers.sound or "click")
		if handlers.onActivated then
			handlers.onActivated()
		end
	end))

	local controller = {}
	function controller.setEnabled(value)
		enabled = value
		button.Interactable = value
		button.Selectable = value
		if not value then
			hovered, pressed = false, false
		end
		emit()
	end
	function controller.destroy()
		maid.clean()
	end
	return controller
end

-- Move gamepad focus to the first selectable control under `root` (when a
-- gamepad is in use), and return a function that restores the previous focus.
function Util.focus(root)
	local previous = GuiService.SelectedObject
	if Util.inputKind() == "gamepad" then
		pcall(function()
			GuiService:Select(root)
		end)
	end
	return function()
		if Util.inputKind() == "gamepad" then
			GuiService.SelectedObject = if previous and previous:IsDescendantOf(game) then previous else nil
		end
	end
end

-- A ScreenGui on the right layer. layerToken: "hud" | "panel" | "modal" | "toast" | "transition"
function Util.screenGui(name, layerToken, parent)
	return Util.create("ScreenGui", {
		Name = name,
		DisplayOrder = Tokens.number("layer." .. (layerToken or "hud"), 10),
		ZIndexBehavior = Enum.ZIndexBehavior.Sibling,
		ResetOnSpawn = false,
		ScreenInsets = Enum.ScreenInsets.CoreUISafeInsets,
		Parent = parent,
	})
end

return Util
