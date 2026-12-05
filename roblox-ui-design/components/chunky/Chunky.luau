--!strict
--[[ Chunky: the house "bold outline simulator" UI kit. ONE self-contained ModuleScript, no dependencies.
Style spec: references/house-style-chunky.md. Use flat bright
fills, a thick dark outline in the fill's own dark shade, a thin light inner line, small corners, white heavy
Montserrat text with a thick black stroke, big italic outlined numbers, red notification dots. No gloss, no lip.

Copy this file into the project (e.g. ReplicatedStorage/UI/Chunky) and build screens from it. Change the look
only through Chunky.configure({...}) (deep-merged into Chunky.Style); never hand-tune colours inside screens.

  local C = require(path.Chunky)
  local gui, root = C.screen({ name = "Shop" })                 -- ScreenGui + root scaled from a 667x375 canvas
  local win = C.window({ parent = root, title = "PRO SHOP", size = Vector2.new(520, 330), currency = 100,
                         onClose = function() gui.Enabled = false end })
  local tabs = C.tabs({ parent = win.Body, items = {"Skates","Trails"}, onChanged = function(i, name) end })
  local grid = C.grid({ parent = win.Body, columns = 3, cellHeight = 190, top = 52 })
  C.itemCard({ parent = grid, name = "Frost Gliders", rarity = "common", glyph = "⛸", state = "equipped" })
  C.cta({ parent = root, text = "PLAY!", size = Vector2.new(230, 72), onActivated = play })

Every builder takes a props table and returns an object { Instance = <top GuiObject>, ... }. Common props:
parent, position (UDim2), anchor (Vector2), size (Vector2 in canvas px or UDim2), layoutOrder, zIndex, name.

Builders: screen, text, button, cta, iconButton, closeButton, coin, currencyPill, stat, badge, toggle, header,
          window, tabs, rarityChip, checkBadge, itemCard, grid, banner, progressBar, levelBadge, viewport.
Shop items show the REAL thing: itemCard({ model = <Model> }) renders it in a ViewportFrame (auto-framed, slow
spin). Emoji/glyphs are mockup placeholders only and never ship on anything the player buys.
Helpers:  configure, color(name), corner, stroke, gradient, innerLine, gloss, pad, list, tween, fade, reducedMotion.
Fading stroked text: use C.fade(label, t, 1), never a bare TextTransparency tween (the stroke stays behind).
]]

local GuiService = game:GetService("GuiService")
local RunService = game:GetService("RunService")
local Players = game:GetService("Players")
local StarterGui = game:GetService("StarterGui")
local TweenService = game:GetService("TweenService")
local Workspace = game:GetService("Workspace")

local Chunky = {}

----------------------------------------------------------------------------------------------------------------
-- STYLE TOKENS. All sizes are canvas px on a 667x375 landscape phone canvas (Chunky.screen scales the root).
----------------------------------------------------------------------------------------------------------------
Chunky.Style = {
	canvas = Vector2.new(667, 375),
	scaleMin = 0.85,
	scaleMax = 2.2,

	font = {
		display = Font.fromEnum(Enum.Font.MontserratBlack), -- buttons, titles, names, labels
		hero = Font.new("rbxasset://fonts/families/Montserrat.json", Enum.FontWeight.Heavy, Enum.FontStyle.Italic), -- big numbers / CTA
		body = Font.new("rbxasset://fonts/families/Montserrat.json", Enum.FontWeight.Bold), -- small print, chips
	},
	textSize = { caption = 14, body = 16, label = 18, button = 22, title = 26, hero = 38 },
	-- UIStroke on text. Thick and black: white heavy text inside a fat black outline is the signature of this style.
	textStroke = { caption = 1.5, body = 2, label = 2.5, button = 3, title = 3.5, hero = 4 },

	color = {
		ink = "#0E0E14", -- text strokes, neutral outlines
		white = "#FFFFFF",
		panel = "#2B3361", -- window body
		panelDeep = "#1B2045", -- sunken wells: tab bar, grid background
		panelRim = "#0B0D22", -- dark outline around panels
		panelInner = "#4A57A0", -- light inner line on panels
		card = "#343E78", -- inside of an item card
		cardRim = "#0B0D22",
		gold = "#FFD21F",
		coinTop = "#FFE66B",
		coinBottom = "#FFB300",
		coinRim = "#5A3A00",
		scroll = "#7B8BE0",
		shadow = "#000000",
		track = "#000000", -- toggle / progress track (drawn at trackAlpha)
		badge = "#F0141E", -- notification dot
		badgeRim = "#4A0306",
	},
	trackAlpha = 0.55,

	-- Flat fills: top -> bottom is only a slight shift (no glossy look). rim = the dark outline, a very dark shade of
	-- the fill (never plain black on coloured buttons); inner = the thin light line just inside the rim; text = label
	-- colour; stroke = true -> label gets the black text stroke (all saturated fills: white text + black stroke).
	variant = {
		green = { top = "#7DF23A", bottom = "#55D916", rim = "#1C4A0C", inner = "#B8FF7A", lip = "#2F8A0E", text = "#FFFFFF", stroke = true },
		cyan = { top = "#4CE6FF", bottom = "#14C3F5", rim = "#15185A", inner = "#A6F4FF", lip = "#0E7FB0", text = "#FFFFFF", stroke = true },
		orange = { top = "#FFB347", bottom = "#FF8A1A", rim = "#4A1F04", inner = "#FFDBA6", lip = "#C25503", text = "#FFFFFF", stroke = true },
		gold = { top = "#FFE14D", bottom = "#FFC01A", rim = "#4A3200", inner = "#FFF3A8", lip = "#B5730A", text = "#FFFFFF", stroke = true },
		blue = { top = "#4F8DFF", bottom = "#2B63F0", rim = "#0C1A55", inner = "#AAC6FF", lip = "#1B3C98", text = "#FFFFFF", stroke = true },
		red = { top = "#FF5C5C", bottom = "#EE2A2A", rim = "#4A0707", inner = "#FFA3A3", lip = "#9E1F1F", text = "#FFFFFF", stroke = true },
		pink = { top = "#FF7DC6", bottom = "#F04298", rim = "#4E0A2C", inner = "#FFC2E3", lip = "#A02462", text = "#FFFFFF", stroke = true },
		purple = { top = "#A877FF", bottom = "#7B42F2", rim = "#220E52", inner = "#D7BFFF", lip = "#4B2AA3", text = "#FFFFFF", stroke = true },
		teal = { top = "#3FF0C4", bottom = "#12C99C", rim = "#06402F", inner = "#A3FFE6", lip = "#0B6F5C", text = "#FFFFFF", stroke = true },
		slate = { top = "#6878C2", bottom = "#4A5AA6", rim = "#141A45", inner = "#A9B5EE", lip = "#212A5B", text = "#FFFFFF", stroke = true },
		navy = { top = "#3F55A8", bottom = "#2F438F", rim = "#0E1438", inner = "#6F84D6", lip = "#18275E", text = "#FFFFFF", stroke = true }, -- idle tab
		white = { top = "#FFFFFF", bottom = "#E4E8F2", rim = "#1A1C2C", inner = "#FFFFFF", lip = "#7E88A3", text = "#0E0E14" },
		disabled = { top = "#8A90A6", bottom = "#6E7590", rim = "#24283A", inner = "#B4B9CC", lip = "#2C3150", text = "#E6E8F0", stroke = true },
	},

	-- Header bar: flat variant colour, outline + inner line like a button. stripes = faint diagonal stripes (off).
	header = { variant = "orange", height = 46, stripes = false, stripeWidth = 12, stripeGap = 16, stripeAngle = 28, stripeAlpha = 0.85 },

	rarity = {
		common = { top = "#F2F5FA", bottom = "#AEB6C8", rim = "#1A1C2C", chip = "#E4E8F0", chipText = "#0E0E14" },
		uncommon = { top = "#9CF56A", bottom = "#4FCB3A", rim = "#1C4A0C", chip = "#5BD46A", chipText = "#FFFFFF" },
		rare = { top = "#6CCBFF", bottom = "#2C7BEF", rim = "#0C1A55", chip = "#3B8CFF", chipText = "#FFFFFF" },
		epic = { top = "#C79BFF", bottom = "#8442EA", rim = "#220E52", chip = "#9D5CFF", chipText = "#FFFFFF" },
		legendary = { top = "#FFE070", bottom = "#FFA514", rim = "#4A3200", chip = "#FFB21E", chipText = "#FFFFFF" },
		mythic = { top = "#FF8CA6", bottom = "#EE2E5A", rim = "#4A0718", chip = "#FF3F6C", chipText = "#FFFFFF" },
	},

	radius = { sm = 3, md = 4, lg = 5, xl = 7, pill = 999 }, -- small, crisp corners
	rim = { button = 3, panel = 3, card = 3, chip = 2, socket = 3 }, -- dark outline thicknesses
	inner = 2, -- light inner line thickness (0 = none)
	lip = { sm = 0, md = 0, lg = 0 }, -- bevel depth under buttons; 0 = flat (this style)
	gloss = 0, -- top-highlight opacity; 0 = none (this style). Old glossy style used 0.6.
	pressScale = 0.93, -- buttons squash on press when there is no lip to sink onto
	-- 3D item views (Chunky.viewport / itemCard model): bright, slightly from above, slow turn
	viewport = { fov = 30, fill = 0.92, yaw = 35, pitch = 18, spin = 40, ambient = "#C8C8D2", light = "#FFFFFF", lightDirection = Vector3.new(-0.4, -1, -0.6) },
	space = { xs = 4, sm = 6, md = 8, lg = 12, xl = 16 },
	size = { minTouch = 44, button = 44, tab = 34, iconButton = 58, close = 34, chip = 20, pill = 32, badge = 22 },
	motion = { press = 0.07, release = 0.12, pop = 0.18, tab = 0.15 },
}

local S = Chunky.Style

local function deepMerge(dst: any, src: any)
	for k, v in pairs(src) do
		if type(v) == "table" and type(dst[k]) == "table" then
			deepMerge(dst[k], v)
		else
			dst[k] = v
		end
	end
end

-- Override tokens, e.g. Chunky.configure({ header = { variant = "blue" }, color = { panel = "#20183F" } })
function Chunky.configure(overrides: { [string]: any })
	deepMerge(S, overrides)
end

local function hex(c: any): Color3
	if typeof(c) == "Color3" then
		return c
	end
	return Color3.fromHex(c)
end

function Chunky.color(name: string): Color3
	return hex(S.color[name] or name)
end

local function darker(c: Color3, f: number): Color3
	return Color3.new(c.R * f, c.G * f, c.B * f)
end

----------------------------------------------------------------------------------------------------------------
-- Primitive helpers
----------------------------------------------------------------------------------------------------------------
function Chunky.reducedMotion(): boolean
	local ok, v = pcall(function()
		return (GuiService :: any).ReducedMotionEnabled
	end)
	return ok and v == true
end

function Chunky.tween(inst: Instance, t: number, props: { [string]: any }, style: Enum.EasingStyle?)
	if Chunky.reducedMotion() then
		t = 0
	end
	local tw = TweenService:Create(inst, TweenInfo.new(t, style or Enum.EasingStyle.Quad, Enum.EasingDirection.Out), props)
	tw:Play()
	return tw
end

-- Fade text / an image in or out (to = 0 visible, 1 hidden) together with its UIStrokes. A UIStroke has its own
-- Transparency: tweening only TextTransparency leaves an outline-only ghost of every stroked label.
-- Use this instead of tweening TextTransparency by hand; t = 0
-- sets it at once (e.g. to reset before replaying a burst). Returns the text/image tween.
function Chunky.fade(inst: GuiObject, t: number, to: number, style: Enum.EasingStyle?): Tween?
	for _, child in ipairs(inst:GetChildren()) do
		if child:IsA("UIStroke") then
			Chunky.tween(child, t, { Transparency = to }, style)
		end
	end
	if inst:IsA("TextLabel") or inst:IsA("TextButton") or inst:IsA("TextBox") then
		return Chunky.tween(inst, t, { TextTransparency = to }, style)
	elseif inst:IsA("ImageLabel") or inst:IsA("ImageButton") then
		return Chunky.tween(inst, t, { ImageTransparency = to }, style)
	end
	return nil
end

function Chunky.corner(parent: Instance, r: number?): UICorner
	local c = Instance.new("UICorner")
	c.CornerRadius = UDim.new(0, r or S.radius.md)
	c.Parent = parent
	return c
end

-- border=true strokes the box edge; false strokes text (Contextual).
function Chunky.stroke(parent: Instance, thickness: number, color: any?, border: boolean?): UIStroke
	local s = Instance.new("UIStroke")
	s.Thickness = thickness
	s.Color = hex(color or S.color.ink)
	s.LineJoinMode = Enum.LineJoinMode.Round
	s.ApplyStrokeMode = if border then Enum.ApplyStrokeMode.Border else Enum.ApplyStrokeMode.Contextual
	s.Parent = parent
	return s
end

function Chunky.gradient(parent: Instance, top: any, bottom: any): UIGradient
	local g = Instance.new("UIGradient")
	g.Color = ColorSequence.new(hex(top), hex(bottom))
	g.Rotation = 90
	g.Parent = parent
	return g
end

function Chunky.pad(parent: Instance, t: number, r: number?, b: number?, l: number?): UIPadding
	local p = Instance.new("UIPadding")
	p.PaddingTop = UDim.new(0, t)
	p.PaddingRight = UDim.new(0, r or t)
	p.PaddingBottom = UDim.new(0, b or t)
	p.PaddingLeft = UDim.new(0, l or r or t)
	p.Parent = parent
	return p
end

function Chunky.list(parent: Instance, gap: number, horizontal: boolean?, align: Enum.HorizontalAlignment?): UIListLayout
	local l = Instance.new("UIListLayout")
	l.Padding = UDim.new(0, gap)
	l.FillDirection = if horizontal then Enum.FillDirection.Horizontal else Enum.FillDirection.Vertical
	l.SortOrder = Enum.SortOrder.LayoutOrder
	l.HorizontalAlignment = align or Enum.HorizontalAlignment.Left
	l.VerticalAlignment = Enum.VerticalAlignment.Center
	l.Parent = parent
	return l
end

local function toUDim2(v: any, default: UDim2?): UDim2
	if typeof(v) == "Vector2" then
		return UDim2.fromOffset(v.X, v.Y)
	end
	return v or default or UDim2.fromOffset(100, 44)
end

local function frame(props: { [string]: any }): Frame
	local f = Instance.new("Frame")
	f.BorderSizePixel = 0
	f.BackgroundTransparency = 1
	f.Name = props.name or "Frame"
	f.Size = toUDim2(props.size, UDim2.fromScale(1, 1))
	f.Position = props.position or UDim2.new()
	f.AnchorPoint = props.anchor or Vector2.zero
	f.LayoutOrder = props.layoutOrder or 0
	if props.zIndex then
		f.ZIndex = props.zIndex
	end
	if props.color then
		f.BackgroundTransparency = 0
		f.BackgroundColor3 = hex(props.color)
	end
	f.Parent = props.parent
	return f
end
Chunky.frame = frame

-- innerLine: the thin light line just inside a box's dark outline (the second half of this style's border).
-- Drawn as an outer stroke on a frame inset by its own thickness, so it sits on the box's inner edge.
function Chunky.innerLine(parent: GuiObject, radius: number, color: any, thickness: number?): Frame
	local t = thickness or S.inner
	local f = frame({ name = "Inner", parent = parent, size = UDim2.new(1, -2 * t, 1, -2 * t), position = UDim2.fromOffset(t, t) })
	f.ZIndex = parent.ZIndex
	Chunky.corner(f, math.max(radius - t, 0))
	local st = Chunky.stroke(f, t, color, true)
	st.Enabled = t > 0
	return f
end

-- Optional white top highlight (Style.gloss; 0 in this style, so it returns an invisible frame and callers that
-- position it still work).
function Chunky.gloss(parent: GuiObject, radius: number, heightScale: number?, inset: number?)
	local i = inset or 3
	local g = frame({
		name = "Gloss",
		parent = parent,
		size = UDim2.new(1, -2 * i, heightScale or 0.46, -i),
		position = UDim2.fromOffset(i, i),
		color = "#FFFFFF",
	})
	g.ZIndex = parent.ZIndex + 1
	Chunky.corner(g, math.max(radius - i, 2))
	local tg = Instance.new("UIGradient")
	tg.Rotation = 90
	tg.Transparency = NumberSequence.new({
		NumberSequenceKeypoint.new(0, 1 - S.gloss),
		NumberSequenceKeypoint.new(1, 1 - S.gloss * 0.35),
	})
	tg.Parent = g
	g.Visible = S.gloss > 0
	return g
end

----------------------------------------------------------------------------------------------------------------
-- screen: ScreenGui + root frame. Lay out the root in 667x375 canvas px; UIScale fits it to the safe area.
-- props: name, displayOrder, parent (default PlayerGui, or StarterGui in Edit mode for previews)
----------------------------------------------------------------------------------------------------------------
function Chunky.screen(props: { [string]: any }): (ScreenGui, Frame)
	local parent = props.parent
	if not parent then
		local lp = Players.LocalPlayer
		parent = if lp then lp:WaitForChild("PlayerGui") else StarterGui
	end
	local old = parent:FindFirstChild(props.name or "ChunkyScreen")
	if old then
		old:Destroy()
	end
	local sg = Instance.new("ScreenGui")
	sg.Name = props.name or "ChunkyScreen"
	sg.ResetOnSpawn = false
	sg.ZIndexBehavior = Enum.ZIndexBehavior.Sibling
	sg.ScreenInsets = Enum.ScreenInsets.CoreUISafeInsets
	sg.DisplayOrder = props.displayOrder or 0

	local root = frame({ name = "Root", parent = sg })
	local scale = Instance.new("UIScale")
	scale.Parent = root
	local function fit()
		local cam = Workspace.CurrentCamera
		local v = if cam then cam.ViewportSize else S.canvas
		local s = math.clamp(math.min(v.X / S.canvas.X, v.Y / S.canvas.Y), S.scaleMin, S.scaleMax)
		scale.Scale = s
		root.Size = UDim2.fromScale(1 / s, 1 / s)
	end
	fit()
	local camConn: RBXScriptConnection? = nil
	local function hook()
		if camConn then
			camConn:Disconnect()
		end
		local cam = Workspace.CurrentCamera
		if cam then
			camConn = cam:GetPropertyChangedSignal("ViewportSize"):Connect(fit)
		end
		fit()
	end
	hook()
	Workspace:GetPropertyChangedSignal("CurrentCamera"):Connect(hook)
	sg.Parent = parent
	return sg, root
end

----------------------------------------------------------------------------------------------------------------
-- text: stroked label. props: text, role ("caption"|"body"|"label"|"button"|"title"|"hero"), font
-- ("display"|"hero"|"body"), color, stroke (false = none; number = thickness), strokeColor, xAlign, size,
-- position, anchor, autoWidth (bool), wrap
----------------------------------------------------------------------------------------------------------------
function Chunky.text(props: { [string]: any }): TextLabel
	local role = props.role or "label"
	local l = Instance.new("TextLabel")
	l.Name = props.name or "Text"
	l.BackgroundTransparency = 1
	l.BorderSizePixel = 0
	l.Size = toUDim2(props.size, UDim2.fromScale(1, 1))
	l.Position = props.position or UDim2.new()
	l.AnchorPoint = props.anchor or Vector2.zero
	l.FontFace = S.font[props.font or (if role == "hero" then "hero" else "display")]
	l.TextSize = props.textSize or S.textSize[role]
	l.TextColor3 = hex(props.color or S.color.white)
	l.Text = props.text or ""
	l.RichText = props.richText == true
	l.TextWrapped = props.wrap == true
	l.TextScaled = false
	l.TextXAlignment = props.xAlign or Enum.TextXAlignment.Center
	l.TextYAlignment = Enum.TextYAlignment.Center
	l.LayoutOrder = props.layoutOrder or 0
	if props.autoWidth then
		l.AutomaticSize = Enum.AutomaticSize.X
	end
	if props.zIndex then
		l.ZIndex = props.zIndex
	end
	if props.stroke ~= false then
		local t = if type(props.stroke) == "number" then props.stroke else S.textStroke[role]
		Chunky.stroke(l, t, props.strokeColor or S.color.ink)
	end
	l.Parent = props.parent
	return l
end

----------------------------------------------------------------------------------------------------------------
-- button: flat fill + dark outline (variant rim) + light inner line + white stroked label. Squashes on press
-- (or sinks onto a lip when Style.lip > 0).
-- props: text, variant (Style.variant key), size, position, anchor, parent, icon (glyph string, left of text),
--        iconImage (rbxassetid), font, textSize, role, radius, onActivated, disabled, layoutOrder, zIndex
-- returns { Instance, Face, Label, Icon, Activated (fn connect), setText, setVariant, setDisabled, pop }
----------------------------------------------------------------------------------------------------------------
function Chunky.button(props: { [string]: any })
	local size = toUDim2(props.size, UDim2.new(1, 0, 0, S.size.button))
	local holder = frame({
		name = props.name or "Button",
		parent = props.parent,
		size = size,
		position = props.position,
		anchor = props.anchor,
		layoutOrder = props.layoutOrder,
	})
	local h = if size.Y.Scale == 0 then size.Y.Offset else S.size.button
	local lipPx = props.lip or (if h >= 60 then S.lip.lg elseif h >= 40 then S.lip.md else S.lip.sm)
	local radius = props.radius or (if h >= 60 then S.radius.xl elseif h >= 40 then S.radius.lg else S.radius.md)
	local z = props.zIndex or 1

	-- lip sits under the face, shifted down; the face is shortened by the lip so the total box = size
	local lip = frame({ name = "Lip", parent = holder, size = UDim2.new(1, 0, 1, -lipPx), position = UDim2.fromOffset(0, lipPx), color = "#000000" })
	lip.ZIndex = z
	lip.Visible = lipPx > 0
	Chunky.corner(lip, radius)
	local lipStroke = Chunky.stroke(lip, S.rim.button, S.color.ink, true)

	local face = Instance.new("TextButton")
	face.Name = "Face"
	face.Text = ""
	face.AutoButtonColor = false
	face.BorderSizePixel = 0
	face.BackgroundColor3 = Color3.new(1, 1, 1)
	face.Size = UDim2.new(1, 0, 1, -lipPx)
	face.ZIndex = z + 1
	face.Parent = holder
	Chunky.corner(face, radius)
	local grad = Chunky.gradient(face, "#FFFFFF", "#FFFFFF")
	local rimStroke = Chunky.stroke(face, S.rim.button, S.color.ink, true)
	local innerStroke = Chunky.innerLine(face, radius, "#FFFFFF"):FindFirstChildOfClass("UIStroke") :: UIStroke
	local gl = Chunky.gloss(face, radius, 0.46, 3)
	gl.ZIndex = z + 2

	local content = frame({ name = "Content", parent = face, size = UDim2.new(1, -12, 1, 0), position = UDim2.fromOffset(6, 0) })
	content.ZIndex = z + 3
	local lay = Chunky.list(content, 6, true, Enum.HorizontalAlignment.Center)
	lay.VerticalAlignment = Enum.VerticalAlignment.Center

	local icon: GuiObject? = nil
	if props.iconImage then
		local img = Instance.new("ImageLabel")
		img.Name = "Icon"
		img.BackgroundTransparency = 1
		img.Image = props.iconImage
		img.Size = UDim2.fromOffset(props.iconSize or math.floor((h - lipPx) * 0.62), props.iconSize or math.floor((h - lipPx) * 0.62))
		img.ZIndex = z + 3
		img.LayoutOrder = 1
		img.Parent = content
		icon = img
	elseif props.icon then
		icon = Chunky.text({
			name = "Icon",
			parent = content,
			text = props.icon,
			font = "body",
			textSize = props.iconSize or math.floor((h - lipPx) * 0.62),
			size = UDim2.new(0, 0, 1, 0),
			autoWidth = true,
			stroke = props.iconStroke or false,
			layoutOrder = 1,
			zIndex = z + 3,
		})
	end
	local role = props.role or (if h >= 60 then "title" else "button")
	local label = Chunky.text({
		name = "Label",
		parent = content,
		text = props.text or "",
		role = role,
		font = props.font,
		textSize = props.textSize,
		size = UDim2.new(0, 0, 1, 0),
		autoWidth = true,
		layoutOrder = 2,
		zIndex = z + 3,
	})
	if (props.text or "") == "" then
		label.Visible = false
	end
	local labelStroke = label:FindFirstChildOfClass("UIStroke") :: UIStroke

	local scale = Instance.new("UIScale")
	scale.Parent = holder

	local obj: { [string]: any } = { Instance = holder, Face = face, Label = label, Icon = icon, _disabled = false }
	local variantName = props.variant or "green"

	local function paint()
		local v = S.variant[if obj._disabled then "disabled" else variantName] or S.variant.green
		grad.Color = ColorSequence.new(hex(v.top), hex(v.bottom))
		lip.BackgroundColor3 = hex(v.lip)
		rimStroke.Color = hex(v.rim or S.color.ink)
		lipStroke.Color = hex(v.rim or S.color.ink)
		innerStroke.Color = hex(v.inner or v.top)
		label.TextColor3 = hex(v.text)
		if labelStroke then
			-- saturated fills: white text + ink stroke; light fills: dark text, no stroke (or a light halo)
			labelStroke.Enabled = v.stroke == true or props.halo ~= nil
			labelStroke.Color = hex(if v.stroke then (props.strokeColor or S.color.ink) else (props.halo or S.color.ink))
		end
		if icon and icon:IsA("TextLabel") then
			(icon :: TextLabel).TextColor3 = hex(props.iconColor or v.text)
		end
	end
	paint()

	function obj.setText(t: string)
		label.Text = t
		label.Visible = t ~= ""
	end
	function obj.setVariant(name: string)
		variantName = name
		paint()
	end
	function obj.setDisabled(d: boolean)
		obj._disabled = d
		face.Active = not d
		face.Selectable = not d
		paint()
	end
	function obj.pop(amount: number?)
		if Chunky.reducedMotion() then
			return
		end
		scale.Scale = amount or 1.12
		Chunky.tween(scale, S.motion.pop, { Scale = 1 }, Enum.EasingStyle.Back)
	end

	-- press: face sinks onto the lip (visual only, never blocks input)
	local down = false
	face.MouseButton1Down:Connect(function()
		if obj._disabled then
			return
		end
		down = true
		if lipPx > 0 then
			Chunky.tween(face, S.motion.press, { Position = UDim2.fromOffset(0, lipPx - 1) })
		end
		Chunky.tween(scale, S.motion.press, { Scale = if lipPx > 0 then 0.97 else S.pressScale })
	end)
	local function release()
		if not down then
			return
		end
		down = false
		Chunky.tween(face, S.motion.release, { Position = UDim2.fromOffset(0, 0) }, Enum.EasingStyle.Back)
		Chunky.tween(scale, S.motion.release, { Scale = 1 }, Enum.EasingStyle.Back)
	end
	face.MouseButton1Up:Connect(release)
	face.MouseLeave:Connect(release)

	local last = 0
	local handlers = {}
	function obj.Activated(fn: () -> ())
		table.insert(handlers, fn)
	end
	if props.onActivated then
		table.insert(handlers, props.onActivated)
	end
	face.Activated:Connect(function()
		if obj._disabled then
			return
		end
		local now = os.clock()
		if now - last < 0.15 then
			return
		end
		last = now
		for _, fn in ipairs(handlers) do
			task.spawn(fn)
		end
	end)

	if props.disabled then
		obj.setDisabled(true)
	end
	return obj
end

-- cta: the one big call-to-action (PLAY!, LAUNCH!). Hero font, big lip, orange by default.
function Chunky.cta(props: { [string]: any })
	local p = table.clone(props)
	p.variant = p.variant or "orange"
	p.size = p.size or Vector2.new(220, 72)
	p.font = p.font or "hero"
	p.role = p.role or "hero"
	p.lip = p.lip or S.lip.lg
	return Chunky.button(p)
end

-- iconButton: square side-rail tile (shop, pets, eggs): variant fill, dark outline, inner line, one big outlined
-- icon filling most of the tile. props: icon (glyph) or iconImage, variant, size (number, default
-- Style.size.iconButton), badge (string? -> red notification dot top-right)
function Chunky.iconButton(props: { [string]: any })
	local s = props.size or S.size.iconButton
	local socket = frame({
		name = props.name or "IconButton",
		parent = props.parent,
		size = UDim2.fromOffset(s, s),
		position = props.position,
		anchor = props.anchor,
		layoutOrder = props.layoutOrder,
	})
	local p = table.clone(props)
	p.parent = socket
	p.position = UDim2.new()
	p.anchor = nil
	p.layoutOrder = nil
	p.size = UDim2.fromOffset(s, s)
	p.radius = S.radius.lg
	p.iconSize = p.iconSize or math.floor(s * 0.66)
	p.iconStroke = p.iconStroke or 2.5
	p.iconColor = p.iconColor or S.color.white
	p.text = p.text or ""
	p.lip = S.lip.lg
	p.name = "Button"
	local b = Chunky.button(p)
	b.Socket = socket
	b.Instance = socket
	if props.badge then
		b.Badge = Chunky.badge({ parent = socket, text = props.badge, position = UDim2.new(1, -2, 0, 2), zIndex = 20 })
	end
	return b
end

-- badge: red notification dot ("!", "1") that overhangs a corner. props: text, variant (Style.variant key; default
-- the red Style.color.badge), size, position (centre), parent, zIndex. returns { Instance, Label, set(text) }
-- Hide it with .Instance.Visible = false; set("") hides it too.
function Chunky.badge(props: { [string]: any })
	local s = props.size or S.size.badge
	local v = props.variant and S.variant[props.variant]
	local dot = frame({ name = props.name or "Badge", parent = props.parent, size = UDim2.fromOffset(s, s), position = props.position or UDim2.new(1, 0, 0, 0), anchor = Vector2.new(0.5, 0.5), color = "#FFFFFF" })
	dot.ZIndex = props.zIndex or 20
	Chunky.corner(dot, s)
	Chunky.gradient(dot, if v then v.top else hex(S.color.badge):Lerp(Color3.new(1, 1, 1), 0.12), if v then v.bottom else S.color.badge)
	Chunky.stroke(dot, 2, if v then v.rim else S.color.badgeRim, true)
	local label = Chunky.text({ parent = dot, text = props.text or "!", role = "caption", textSize = props.textSize or math.floor(s * 0.66), stroke = 2, zIndex = dot.ZIndex + 1 })
	local obj = { Instance = dot, Label = label }
	function obj.set(t: string)
		label.Text = t
		dot.Visible = t ~= ""
	end
	obj.set(props.text or "!")
	return obj
end

-- closeButton: white square with a dark X.
function Chunky.closeButton(props: { [string]: any })
	local p = table.clone(props)
	local s = p.size or S.size.close
	p.size = UDim2.fromOffset(s, s + S.lip.sm)
	p.variant = p.variant or "red"
	p.text = "X" -- plain X in the display font: many fonts have no "✕" glyph (renders as a box)
	p.textSize = math.floor(s * 0.62)
	p.radius = S.radius.md
	p.lip = S.lip.sm
	p.name = p.name or "Close"
	return Chunky.button(p)
end

-- coin: gold coin with a diamond face (procedural, no image asset). props: size (number)
function Chunky.coin(props: { [string]: any }): Frame
	local s = props.size or 28
	local c = frame({ name = "Coin", parent = props.parent, size = UDim2.fromOffset(s, s), position = props.position, anchor = props.anchor, layoutOrder = props.layoutOrder, color = "#FFFFFF" })
	if props.zIndex then
		c.ZIndex = props.zIndex
	end
	Chunky.corner(c, s)
	Chunky.gradient(c, S.color.coinTop, S.color.coinBottom)
	Chunky.stroke(c, math.max(2, s * 0.08), S.color.coinRim, true)
	local d = frame({ name = "Diamond", parent = c, size = UDim2.fromScale(0.42, 0.42), position = UDim2.fromScale(0.5, 0.5), anchor = Vector2.new(0.5, 0.5), color = "#FFF4BF" })
	d.Rotation = 45
	d.ZIndex = c.ZIndex + 1
	Chunky.corner(d, math.floor(s * 0.06))
	Chunky.stroke(d, math.max(1.5, s * 0.06), "#D98A00", true)
	return c
end

-- currencyPill: icon + big italic outlined number, no background (Style.currencyBox = true restores a dark pill).
-- props: amount, width, height, color (number fill), icon (fn(parent,size) -> GuiObject)
-- returns { Instance, Amount (TextLabel), set(n) }
function Chunky.currencyPill(props: { [string]: any })
	local h = props.height or S.size.pill
	local w = props.width or 120
	local pill = frame({ name = props.name or "Currency", parent = props.parent, size = UDim2.fromOffset(w, h), position = props.position, anchor = props.anchor, layoutOrder = props.layoutOrder, color = if S.currencyBox then S.color.panelDeep else nil })
	if props.zIndex then
		pill.ZIndex = props.zIndex
	end
	if S.currencyBox then
		Chunky.corner(pill, h)
		Chunky.stroke(pill, 2, props.rim or S.color.ink, true)
	end
	local iconSize = math.floor(h * 1.12)
	if props.icon then
		props.icon(pill, iconSize)
	else
		Chunky.coin({ parent = pill, size = iconSize, position = UDim2.new(0, -4, 0.5, 0), anchor = Vector2.new(0, 0.5), zIndex = pill.ZIndex + 1 })
	end
	local amount = Chunky.text({ name = "Amount", parent = pill, text = tostring(props.amount or 0), role = "hero", textSize = math.floor(h * 0.86), stroke = math.max(2.5, h * 0.11), xAlign = if S.currencyBox then Enum.TextXAlignment.Center else Enum.TextXAlignment.Left, color = props.color or S.color.gold, size = UDim2.new(1, -iconSize - 4, 1, 0), position = UDim2.fromOffset(iconSize + 4, 0), zIndex = pill.ZIndex + 1 })
	local obj = { Instance = pill, Amount = amount }
	function obj.set(n: number | string)
		amount.Text = if type(n) == "number" then Chunky.fmt(n) else n
	end
	obj.set(props.amount or 0)
	return obj
end

function Chunky.fmt(n: number): string
	n = math.floor(n + 0.5)
	local s = tostring(math.abs(n))
	local out = s:reverse():gsub("(%d%d%d)", "%1,"):reverse()
	if out:sub(1, 1) == "," then
		out = out:sub(2)
	end
	return (if n < 0 then "-" else "") .. out
end

-- stat: a big HUD number with an icon (money, speed): heavy italic text in a bright colour, thick black outline,
-- no background. props: text, color, size (Vector2; height sets the text size), icon (glyph) | iconImage, parent,
-- position, anchor. returns { Instance, Value (TextLabel), set(text) }
function Chunky.stat(props: { [string]: any })
	local sz = toUDim2(props.size, UDim2.fromOffset(200, 44))
	local h = sz.Y.Offset
	local holder = frame({ name = props.name or "Stat", parent = props.parent, size = sz, position = props.position, anchor = props.anchor, layoutOrder = props.layoutOrder })
	local iconW = 0
	if props.iconImage then
		local img = Instance.new("ImageLabel")
		img.Name = "Icon"
		img.BackgroundTransparency = 1
		img.Image = props.iconImage
		img.Size = UDim2.fromOffset(h, h)
		img.Parent = holder
		iconW = h + 4
	elseif props.icon then
		Chunky.text({ name = "Icon", parent = holder, text = props.icon, font = "body", textSize = math.floor(h * 0.85), stroke = 2.5, size = UDim2.fromOffset(h, h) })
		iconW = h + 4
	end
	local value = Chunky.text({ name = "Value", parent = holder, text = props.text or "", role = "hero", textSize = math.floor(h * 0.9), stroke = math.max(3, h * 0.1), color = props.color or S.color.gold, xAlign = Enum.TextXAlignment.Left, size = UDim2.new(1, -iconW, 1, 0), position = UDim2.fromOffset(iconW, 0) })
	local obj = { Instance = holder, Value = value }
	function obj.set(t: any)
		value.Text = if type(t) == "number" then Chunky.fmt(t) else tostring(t)
	end
	return obj
end

-- toggle: dark see-through track with a dark outline; the knob is a square tile that slides right and turns
-- green when on (grey when off). props: value (bool), size (Vector2, default 80x36), onChanged(on), parent,
-- position, label (text drawn to the right, white + black stroke). returns { Instance, set(on, fire?), get() }
function Chunky.toggle(props: { [string]: any })
	local sz = toUDim2(props.size, UDim2.fromOffset(80, 36))
	local h = sz.Y.Offset
	local track = Instance.new("TextButton")
	track.Name = props.name or "Toggle"
	track.Text = ""
	track.AutoButtonColor = false
	track.BorderSizePixel = 0
	track.BackgroundColor3 = hex(S.color.track)
	track.BackgroundTransparency = S.trackAlpha
	track.Size = sz
	track.Position = props.position or UDim2.new()
	track.AnchorPoint = props.anchor or Vector2.zero
	track.LayoutOrder = props.layoutOrder or 0
	track.Parent = props.parent
	Chunky.corner(track, S.radius.lg)
	Chunky.stroke(track, S.rim.button, S.color.ink, true)
	local pad = 3
	local knob = frame({ name = "Knob", parent = track, size = UDim2.fromOffset(h - 2 * pad, h - 2 * pad), position = UDim2.fromOffset(pad, pad), color = "#FFFFFF" })
	knob.ZIndex = track.ZIndex + 1
	Chunky.corner(knob, S.radius.md)
	local kg = Chunky.gradient(knob, "#FFFFFF", "#FFFFFF")
	local ks = Chunky.stroke(knob, 2, S.color.ink, true)
	if props.label then
		Chunky.text({ name = "Label", parent = track, text = props.label, role = "label", xAlign = Enum.TextXAlignment.Left, size = UDim2.new(0, 200, 1, 0), position = UDim2.new(1, 10, 0, 0) })
	end
	local on = props.value == true
	local obj = { Instance = track }
	local function paint(animate: boolean)
		local v = S.variant[if on then "green" else "disabled"]
		kg.Color = ColorSequence.new(hex(v.top), hex(v.bottom))
		ks.Color = hex(v.rim)
		local pos = if on then UDim2.new(1, -(h - pad), 0, pad) else UDim2.fromOffset(pad, pad)
		if animate then
			Chunky.tween(knob, S.motion.tab, { Position = pos })
		else
			knob.Position = pos
		end
	end
	function obj.set(v: boolean, fire: boolean?)
		on = v
		paint(true)
		if fire and props.onChanged then
			task.spawn(props.onChanged, on)
		end
	end
	function obj.get(): boolean
		return on
	end
	track.Activated:Connect(function()
		obj.set(not on, true)
	end)
	paint(false)
	return obj
end

----------------------------------------------------------------------------------------------------------------
-- header: flat coloured bar (dark outline + inner line, optional stripes) with title on the left and a right-hand
-- slot (currency + close).
-- props: title, variant, height, currency (number?) , onClose (fn?), parent, size/position
-- returns { Instance, Title, Right (Frame with horizontal list), Currency (pill obj?), Close (button obj?) }
----------------------------------------------------------------------------------------------------------------
function Chunky.header(props: { [string]: any })
	local hs = S.header
	local h = props.height or hs.height
	local v = S.variant[props.variant or hs.variant]
	local holder = frame({ name = props.name or "Header", parent = props.parent, size = props.size or UDim2.new(1, 0, 0, h), position = props.position, anchor = props.anchor })
	local r = S.radius.lg

	-- lip under the bar
	local lip = frame({ name = "Lip", parent = holder, size = UDim2.new(1, 0, 1, -S.lip.md), position = UDim2.fromOffset(0, S.lip.md), color = v.lip })
	lip.Visible = S.lip.md > 0
	Chunky.corner(lip, r)
	Chunky.stroke(lip, S.rim.button, v.rim or S.color.ink, true)

	-- CanvasGroup clips the rotated stripes to the rounded bar
	local bar = Instance.new("CanvasGroup")
	bar.Name = "Bar"
	bar.BorderSizePixel = 0
	bar.BackgroundColor3 = Color3.new(1, 1, 1)
	bar.Size = UDim2.new(1, 0, 1, -S.lip.md)
	bar.ZIndex = 2
	bar.Parent = holder
	Chunky.corner(bar, r)
	Chunky.gradient(bar, v.top, v.bottom)
	local stripes = frame({ name = "Stripes", parent = bar })
	stripes.ZIndex = 3
	stripes.Visible = hs.stripes ~= false
	local step = hs.stripeWidth + hs.stripeGap
	for i = 0, 70 do
		local st = frame({ parent = stripes, size = UDim2.new(0, hs.stripeWidth, 3, 0), position = UDim2.new(0, i * step - 20, 0.5, 0), anchor = Vector2.new(0.5, 0.5), color = "#FFFFFF" })
		st.BackgroundTransparency = hs.stripeAlpha
		st.Rotation = hs.stripeAngle
		st.ZIndex = 3
	end
	-- Shade: kept (hidden) so screens that re-tint bar.Shade by name still work
	local shade = frame({ name = "Shade", parent = bar, size = UDim2.new(1, 0, 0.22, 0), position = UDim2.fromScale(0, 0.78), color = v.lip })
	shade.BackgroundTransparency = 1
	shade.ZIndex = 4
	-- rim + inner line drawn on a transparent frame above the CanvasGroup (strokes inside a CanvasGroup get clipped)
	local rim = frame({ name = "Rim", parent = holder, size = bar.Size })
	rim.ZIndex = 5
	Chunky.corner(rim, r)
	Chunky.stroke(rim, S.rim.button, v.rim or S.color.ink, true)
	Chunky.innerLine(rim, r, v.inner or v.top).ZIndex = 5

	local title = Chunky.text({ name = "Title", parent = holder, text = props.title or "", role = "title", xAlign = Enum.TextXAlignment.Left, size = UDim2.new(0.6, 0, 1, -S.lip.md), position = UDim2.fromOffset(14, 0), zIndex = 6 })
	title.Text = string.upper(title.Text)

	local right = frame({ name = "Right", parent = holder, size = UDim2.new(0.5, 0, 1, -S.lip.md), position = UDim2.new(1, -6, 0, 0), anchor = Vector2.new(1, 0) })
	right.ZIndex = 6
	Chunky.list(right, 8, true, Enum.HorizontalAlignment.Right)

	local obj: { [string]: any } = { Instance = holder, Title = title, Right = right }
	if props.currency ~= nil then
		obj.Currency = Chunky.currencyPill({ parent = right, amount = props.currency, width = props.currencyWidth or 118, height = h - S.lip.md - 12, layoutOrder = 1, zIndex = 6 })
	end
	if props.onClose then
		obj.Close = Chunky.closeButton({ parent = right, size = h - S.lip.md - 10, layoutOrder = 2, onActivated = props.onClose, zIndex = 6 })
	end
	return obj
end

----------------------------------------------------------------------------------------------------------------
-- window: dark-navy rounded panel with light rim, drop shadow, header on top and a Body frame below.
-- props: title, size (Vector2), position, anchor, currency, onClose, headerVariant, parent
-- returns { Instance, Header (header obj), Body (Frame) }
----------------------------------------------------------------------------------------------------------------
function Chunky.window(props: { [string]: any })
	local size = toUDim2(props.size, UDim2.fromOffset(520, 330))
	local outer = frame({ name = props.name or "Window", parent = props.parent, size = size, position = props.position or UDim2.fromScale(0.5, 0.5), anchor = props.anchor or Vector2.new(0.5, 0.5) })
	local shadow = frame({ name = "Shadow", parent = outer, size = UDim2.new(1, 0, 1, 0), position = UDim2.fromOffset(0, 5), color = S.color.shadow })
	shadow.BackgroundTransparency = 0.6
	Chunky.corner(shadow, S.radius.xl + 2)
	-- white base: UIGradient multiplies BackgroundColor3, so a navy base under a navy gradient renders near-black
	local panel = frame({ name = "Panel", parent = outer, color = "#FFFFFF" })
	panel.ZIndex = 1
	Chunky.corner(panel, S.radius.xl + 2)
	Chunky.stroke(panel, S.rim.panel, S.color.panelRim, true)
	Chunky.innerLine(panel, S.radius.xl + 2, S.color.panelInner)
	Chunky.gradient(panel, hex(S.color.panel):Lerp(Color3.new(1, 1, 1), 0.04), S.color.panel)
	local inset = 6
	local header = Chunky.header({ parent = panel, title = props.title, variant = props.headerVariant, currency = props.currency, onClose = props.onClose, size = UDim2.new(1, -2 * inset, 0, props.headerHeight or S.header.height), position = UDim2.fromOffset(inset, inset) })
	local top = inset + (props.headerHeight or S.header.height) + S.space.sm
	local body = frame({ name = "Body", parent = panel, size = UDim2.new(1, -2 * inset, 1, -top - inset), position = UDim2.fromOffset(inset, top) })
	return { Instance = outer, Panel = panel, Header = header, Body = body }
end

----------------------------------------------------------------------------------------------------------------
-- tabs: row of pill tabs in a sunken well; active = gold with a diamond pointer notch underneath.
-- props: items ({string}), active (index, default 1), onChanged(index, name), height, parent, position
-- returns { Instance, Buttons, set(index) }
----------------------------------------------------------------------------------------------------------------
function Chunky.tabs(props: { [string]: any })
	local h = props.height or S.size.tab
	local well = frame({ name = props.name or "Tabs", parent = props.parent, size = props.size or UDim2.new(1, 0, 0, h + 8), position = props.position, color = S.color.panelDeep })
	Chunky.corner(well, S.radius.lg)
	Chunky.stroke(well, 2, S.color.panelRim, true)
	local row = frame({ name = "Row", parent = well, size = UDim2.new(1, -8, 1, -8), position = UDim2.fromOffset(4, 4) })
	local n = #props.items
	local gap = 4
	local lay = Instance.new("UIListLayout")
	lay.FillDirection = Enum.FillDirection.Horizontal
	lay.Padding = UDim.new(0, gap)
	lay.SortOrder = Enum.SortOrder.LayoutOrder
	lay.Parent = row
	local obj: { [string]: any } = { Instance = well, Buttons = {}, Notches = {}, active = 0 }
	for i, name in ipairs(props.items) do
		local b = Chunky.button({ parent = row, text = name, variant = "navy", role = "label", size = UDim2.new(1 / n, -gap * (n - 1) / n, 1, 0), layoutOrder = i, radius = S.radius.md, lip = S.lip.sm })
		local notch = frame({ name = "Notch", parent = b.Instance, size = UDim2.fromOffset(12, 12), position = UDim2.new(0.5, 0, 1, 0), anchor = Vector2.new(0.5, 0.5), color = S.variant.gold.top })
		notch.Rotation = 45
		notch.ZIndex = 8
		notch.Visible = false
		Chunky.corner(notch, 2)
		Chunky.stroke(notch, 2, S.color.ink, true)
		obj.Buttons[i] = b
		obj.Notches[i] = notch
		b.Activated(function()
			obj.set(i, true)
		end)
	end
	function obj.set(i: number, fire: boolean?)
		if obj.active == i then
			return
		end
		obj.active = i
		for j, b in ipairs(obj.Buttons) do
			b.setVariant(if j == i then "gold" else "navy")
			obj.Notches[j].Visible = j == i
		end
		obj.Buttons[i].pop(1.06)
		if fire and props.onChanged then
			props.onChanged(i, props.items[i])
		end
	end
	obj.set(props.active or 1)
	return obj
end

-- rarityChip: small outlined pill "COMMON" / "RARE". props: rarity, parent, position
function Chunky.rarityChip(props: { [string]: any }): Frame
	local r = S.rarity[props.rarity or "common"] or S.rarity.common
	local h = props.height or S.size.chip
	local chip = frame({ name = "Rarity", parent = props.parent, size = UDim2.fromOffset(0, h), position = props.position or UDim2.fromOffset(6, 6), anchor = props.anchor, color = r.chip })
	chip.AutomaticSize = Enum.AutomaticSize.X
	chip.ZIndex = props.zIndex or 10
	Chunky.corner(chip, h)
	Chunky.stroke(chip, S.rim.chip, r.rim or S.color.ink, true)
	Chunky.pad(chip, 0, 8)
	local dark = r.chipText ~= "#FFFFFF"
	Chunky.text({ parent = chip, text = string.upper(props.text or props.rarity or "common"), font = "body", role = "caption", textSize = 12, color = r.chipText, stroke = if dark then false else 1.5, size = UDim2.new(0, 0, 1, 0), autoWidth = true, zIndex = chip.ZIndex + 1 })
	return chip
end

-- checkBadge: green circle with a tick (equipped/owned marker).
function Chunky.checkBadge(props: { [string]: any }): Frame
	local s = props.size or 24
	local b = frame({ name = "Check", parent = props.parent, size = UDim2.fromOffset(s, s), position = props.position, anchor = props.anchor, color = "#FFFFFF" })
	b.ZIndex = props.zIndex or 10
	Chunky.corner(b, s)
	Chunky.gradient(b, S.variant.green.top, S.variant.green.bottom)
	Chunky.stroke(b, 2, S.variant.green.rim, true)
	Chunky.text({ parent = b, text = "✓", font = "body", textSize = math.floor(s * 0.72), color = S.color.white, stroke = 2, zIndex = b.ZIndex + 1 })
	return b
end

----------------------------------------------------------------------------------------------------------------
-- viewport: a 3D model shown in a ViewportFrame, framed to fit and (optionally) turning slowly. Use it for every
-- shop item, reward and inventory slot so players see what they get.
-- props: model (Model or BasePart; cloned, never moved), parent, size, position, anchor, zIndex, spin (deg/s,
--        default Style.viewport.spin; 0 = still), yaw / pitch (deg, view angle), fill (0..1 share of the frame the
--        model fills, default Style.viewport.fill)
-- returns { Instance = ViewportFrame, setModel(model?) }
----------------------------------------------------------------------------------------------------------------
local spinners: { [ViewportFrame]: { model: Model?, speed: number, angle: number, base: CFrame } } = setmetatable({}, { __mode = "k" }) :: any
local spinConn: RBXScriptConnection? = nil

local function onScreen(g: GuiObject): boolean
	local cur: Instance? = g
	while cur and cur:IsA("GuiObject") do
		if not (cur :: GuiObject).Visible then
			return false
		end
		cur = cur.Parent
	end
	if cur and cur:IsA("LayerCollector") then
		return (cur :: any).Enabled ~= false and cur:IsDescendantOf(game)
	end
	return cur ~= nil and cur:IsDescendantOf(game)
end

local function ensureSpinLoop()
	if spinConn then
		return
	end
	spinConn = RunService.Heartbeat:Connect(function(dt)
		if Chunky.reducedMotion() then
			return
		end
		for vp, st in pairs(spinners) do
			if st.model and st.speed ~= 0 and vp.Parent and onScreen(vp) then
				st.angle = (st.angle + st.speed * dt) % 360
				st.model:PivotTo(CFrame.Angles(0, math.rad(st.angle), 0) * st.base)
			end
		end
	end)
end

function Chunky.viewport(props: { [string]: any })
	local V = S.viewport
	local vp = Instance.new("ViewportFrame")
	vp.Name = props.name or "Viewport"
	vp.BackgroundTransparency = 1
	vp.BorderSizePixel = 0
	vp.Size = toUDim2(props.size, UDim2.fromScale(1, 1))
	vp.Position = props.position or UDim2.new()
	vp.AnchorPoint = props.anchor or Vector2.zero
	vp.ZIndex = props.zIndex or 3
	vp.Ambient = hex(V.ambient)
	vp.LightColor = hex(V.light)
	vp.LightDirection = V.lightDirection
	local cam = Instance.new("Camera")
	cam.FieldOfView = V.fov
	cam.Parent = vp
	vp.CurrentCamera = cam
	vp.Parent = props.parent

	local st = { model = nil :: Model?, speed = props.spin or V.spin, angle = 0, base = CFrame.identity }
	spinners[vp] = st
	local obj = { Instance = vp }
	function obj.setModel(src: Instance?)
		if st.model then
			st.model:Destroy()
			st.model = nil
		end
		if not src then
			return
		end
		local m: Model
		if src:IsA("Model") then
			m = src:Clone()
		else
			m = Instance.new("Model")
			src:Clone().Parent = m
		end
		for _, d in ipairs(m:GetDescendants()) do
			if d:IsA("BasePart") then
				d.Anchored = true
			elseif d:IsA("Script") or d:IsA("LocalScript") or d:IsA("Sound") or d:IsA("ParticleEmitter") then
				d:Destroy()
			end
		end
		-- centre the bounding box on the origin, then frame it from (yaw, pitch)
		local box, size = m:GetBoundingBox()
		st.base = box:Inverse() * m:GetPivot()
		m:PivotTo(st.base)
		m.Parent = vp
		st.model = m
		local radius = size.Magnitude / 2
		local fill = props.fill or V.fill
		local dist = radius / math.tan(math.rad(V.fov / 2)) / fill
		local yaw, pitch = math.rad(props.yaw or V.yaw), math.rad(props.pitch or V.pitch)
		local dir = Vector3.new(math.sin(yaw) * math.cos(pitch), math.sin(pitch), math.cos(yaw) * math.cos(pitch))
		cam.CFrame = CFrame.lookAt(dir * dist, Vector3.zero)
		if st.speed ~= 0 then
			ensureSpinLoop()
		end
	end
	obj.setModel(props.model)
	return obj
end

----------------------------------------------------------------------------------------------------------------
-- itemCard: rim -> navy card -> rarity-gradient render well (chip, check, floor shadow, item) -> stroked name
-- -> full-width action button.
-- props: name, rarity, state ("equipped"|"owned"|"buy"|"locked"), price, currencyGlyph, onAction, size, and what
--        to show in the well: model (Model/BasePart -> spinning 3D view; the default for anything sold) | image
--        (rbxassetid) | render (fn(well) -> any) | glyph (emoji/text: mockups only, never ship it)
-- returns { Instance, Well, Name, Action (button obj), View (viewport obj when model given), setState(state, price?),
--           setModel(model) }
----------------------------------------------------------------------------------------------------------------
function Chunky.itemCard(props: { [string]: any })
	local rar = S.rarity[props.rarity or "common"] or S.rarity.common
	local card = frame({ name = props.name or "ItemCard", parent = props.parent, size = toUDim2(props.size, UDim2.fromScale(1, 1)), layoutOrder = props.layoutOrder, color = S.color.card })
	Chunky.corner(card, S.radius.lg)
	Chunky.stroke(card, S.rim.card, rar.rim, true)
	Chunky.innerLine(card, S.radius.lg, rar.top)
	local pad = 6
	local btnH = props.buttonHeight or 40
	local nameH = 22
	local well = frame({ name = "Well", parent = card, size = UDim2.new(1, -2 * pad, 1, -(btnH + nameH + 3 * pad)), position = UDim2.fromOffset(pad, pad), color = "#FFFFFF" })
	well.ClipsDescendants = false
	Chunky.corner(well, S.radius.md)
	Chunky.gradient(well, rar.top, rar.bottom)
	Chunky.stroke(well, 2, rar.rim, true)
	-- floor shadow
	local floor = frame({ name = "Floor", parent = well, size = UDim2.new(0.62, 0, 0, 8), position = UDim2.new(0.5, 0, 1, -10), anchor = Vector2.new(0.5, 0.5), color = "#000000" })
	floor.BackgroundTransparency = 0.72
	floor.ZIndex = 2
	Chunky.corner(floor, 8)
	-- item
	local view = nil
	if props.model then
		view = Chunky.viewport({ parent = well, model = props.model, size = UDim2.fromScale(1, 0.86), position = UDim2.fromScale(0, 0.02), zIndex = 3, spin = props.spin })
	elseif props.render then
		props.render(well)
	elseif props.image then
		local img = Instance.new("ImageLabel")
		img.BackgroundTransparency = 1
		img.Image = props.image
		img.ScaleType = Enum.ScaleType.Fit
		img.Size = UDim2.fromScale(0.8, 0.8)
		img.Position = UDim2.fromScale(0.5, 0.48)
		img.AnchorPoint = Vector2.new(0.5, 0.5)
		img.ZIndex = 3
		img.Parent = well
	else
		Chunky.text({ name = "Glyph", parent = well, text = props.glyph or "?", font = "body", textSize = props.glyphSize or 54, stroke = false, size = UDim2.fromScale(1, 0.9), zIndex = 3 })
	end
	Chunky.rarityChip({ parent = well, rarity = props.rarity, position = UDim2.fromOffset(4, 4), zIndex = 6 })
	local check = Chunky.checkBadge({ parent = well, size = 24, position = UDim2.new(1, -4, 0, 4), anchor = Vector2.new(1, 0), zIndex = 6 })

	local name = Chunky.text({ name = "Name", parent = card, text = props.name or "", role = "label", xAlign = Enum.TextXAlignment.Left, size = UDim2.new(1, -2 * pad - 2, 0, nameH), position = UDim2.new(0, pad + 2, 1, -(btnH + nameH + pad + 2)) })
	name.TextTruncate = Enum.TextTruncate.AtEnd

	local action = Chunky.button({ parent = card, size = UDim2.new(1, -2 * pad, 0, btnH), position = UDim2.new(0, pad, 1, -pad), anchor = Vector2.new(0, 1), role = "label", onActivated = props.onAction })

	local obj: { [string]: any } = { Instance = card, Well = well, Name = name, Action = action, View = view }
	function obj.setModel(m: Instance?)
		if not obj.View then
			obj.View = Chunky.viewport({ parent = well, size = UDim2.fromScale(1, 0.86), position = UDim2.fromScale(0, 0.02), zIndex = 3, spin = props.spin })
			local glyph = well:FindFirstChild("Glyph")
			if glyph then
				glyph:Destroy()
			end
		end
		obj.View.setModel(m)
	end
	function obj.setState(state: string, price: any?)
		check.Visible = state == "equipped"
		if state == "equipped" then
			action.setText("✓ Equipped")
			action.setVariant("green")
			action.setDisabled(false)
		elseif state == "owned" then
			action.setText("Equip")
			action.setVariant("cyan")
			action.setDisabled(false)
		elseif state == "locked" then
			action.setText(props.lockedText or "Locked")
			action.setDisabled(true)
		else -- buy
			action.setText((props.currencyGlyph or "") .. tostring(price or props.price or ""))
			action.setVariant(props.buyVariant or "gold")
			action.setDisabled(props.affordable == false)
		end
	end
	obj.setState(props.state or "buy", props.price)
	return obj
end

-- grid: scrolling card grid inside a sunken well. props: parent, columns, cellHeight, gap, top (offset), size
-- returns the ScrollingFrame (parent cards to it).
function Chunky.grid(props: { [string]: any }): ScrollingFrame
	local top = props.top or 0
	local well = frame({ name = "GridWell", parent = props.parent, size = props.size or UDim2.new(1, 0, 1, -top), position = UDim2.fromOffset(0, top), color = S.color.panelDeep })
	Chunky.corner(well, S.radius.lg)
	local sf = Instance.new("ScrollingFrame")
	sf.Name = "Grid"
	sf.BackgroundTransparency = 1
	sf.BorderSizePixel = 0
	sf.Size = UDim2.new(1, -8, 1, -8)
	sf.Position = UDim2.fromOffset(4, 4)
	sf.ScrollBarThickness = 6
	sf.ScrollBarImageColor3 = hex(S.color.scroll)
	sf.ScrollingDirection = Enum.ScrollingDirection.Y
	sf.AutomaticCanvasSize = Enum.AutomaticSize.Y
	sf.CanvasSize = UDim2.new()
	sf.Parent = well
	local cols = props.columns or 3
	local gap = props.gap or 8
	Chunky.pad(sf, 4, 12, 8, 4)
	local g = Instance.new("UIGridLayout")
	g.CellPadding = UDim2.fromOffset(gap, gap)
	-- +1 px slack per cell: exact fractional widths round up and wrap the last column onto the next row
	g.CellSize = UDim2.new(1 / cols, -math.ceil((gap * (cols - 1)) / cols) - 1, 0, props.cellHeight or 190)
	g.SortOrder = Enum.SortOrder.LayoutOrder
	g.Parent = sf
	return sf
end

-- banner: wide gradient button with an icon, a stroked headline and a sub line ("Daily reward ready!").
function Chunky.banner(props: { [string]: any })
	local p = table.clone(props)
	p.text = ""
	local b = Chunky.button(p)
	local face = b.Face
	local z = face.ZIndex + 3
	if props.icon then
		Chunky.text({ parent = face, text = props.icon, font = "body", textSize = props.iconSize or 34, stroke = false, size = UDim2.new(0, 48, 1, 0), position = UDim2.fromOffset(8, 0), zIndex = z })
	end
	Chunky.text({ name = "Headline", parent = face, text = props.headline or "", role = "label", textSize = props.headlineSize or 20, xAlign = Enum.TextXAlignment.Left, size = UDim2.new(1, -64, 0.55, 0), position = UDim2.new(0, 60, 0, 2), zIndex = z })
	Chunky.text({ name = "Sub", parent = face, text = props.sub or "", role = "body", font = "body", color = "#FFFFFF", stroke = 1.5, xAlign = Enum.TextXAlignment.Left, size = UDim2.new(1, -64, 0.4, 0), position = UDim2.new(0, 60, 0.55, -2), zIndex = z })
	return b
end

-- progressBar: sunken pill track with a gradient fill. props: value 0..1, variant, size. returns { Instance, set(v) }
function Chunky.progressBar(props: { [string]: any })
	local track = frame({ name = props.name or "Progress", parent = props.parent, size = toUDim2(props.size, UDim2.fromOffset(200, 14)), position = props.position, anchor = props.anchor, color = S.color.track })
	track.BackgroundTransparency = S.trackAlpha
	Chunky.corner(track, S.radius.md)
	Chunky.stroke(track, 2, S.color.ink, true)
	local v = S.variant[props.variant or "cyan"]
	local fill = frame({ name = "Fill", parent = track, size = UDim2.fromScale(0, 1), color = "#FFFFFF" })
	Chunky.corner(fill, S.radius.md)
	Chunky.gradient(fill, v.top, v.bottom)
	Chunky.stroke(fill, 2, v.rim, true)
	local obj = { Instance = track, Fill = fill }
	function obj.set(x: number)
		Chunky.tween(fill, 0.25, { Size = UDim2.fromScale(math.clamp(x, 0, 1), 1) })
	end
	fill.Size = UDim2.fromScale(math.clamp(props.value or 0, 0, 1), 1)
	return obj
end

-- levelBadge: round gradient badge with a big number. props: level, size, variant
function Chunky.levelBadge(props: { [string]: any }): Frame
	local s = props.size or 44
	local v = S.variant[props.variant or "cyan"]
	local b = frame({ name = "Level", parent = props.parent, size = UDim2.fromOffset(s, s), position = props.position, anchor = props.anchor, color = "#FFFFFF" })
	Chunky.corner(b, s)
	Chunky.gradient(b, v.top, v.bottom)
	Chunky.stroke(b, 3, v.rim or S.color.ink, true)
	Chunky.text({ parent = b, text = tostring(props.level or 1), role = "title", textSize = math.floor(s * 0.6), color = S.color.white, stroke = 3 })
	return b
end

-- exposed for screens that need raw values (and for live patching in Studio previews)
Chunky.hex = hex
Chunky.toUDim2 = toUDim2

return Chunky
