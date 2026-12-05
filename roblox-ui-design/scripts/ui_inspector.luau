-- ui_inspector: walks the live GUI hierarchy and produces a machine-readable
-- snapshot (schema roblox.ui_snapshot/1) that every audit consumes.
--
-- Run it where the UI actually exists:
--   * Play mode, Client datamodel -> PlayerGui (runtime-created UI, real insets,
--     real Roblox top bar and touch controls). This is the source of truth.
--   * Edit mode -> StarterGui (fast, works with the device simulator, but the
--     top-bar inset and anything built by scripts are missing).
--
--   local snap = Inspector.inspect({ root = nil, includeHidden = true })
--
-- All rects are in screen pixels (screenshot space): AbsolutePosition plus the
-- GUI inset, because AbsolutePosition is measured from below the top bar.

local function use(name)
	local bundle = rawget(_G, "NRUI")
	if bundle and bundle[name] then
		return bundle[name]
	end
	return require(script.Parent:FindFirstChild(name))
end
local Core = use("nrui_core")

local GuiService = game:GetService("GuiService")
local Players = game:GetService("Players")
local RunService = game:GetService("RunService")
local UserInputService = game:GetService("UserInputService")

local Inspector = {}

local FLAG_ATTRIBUTES = {
	NRUIIgnore = "ignore", -- skip this subtree entirely
	NRUIAllowOverlap = "allowOverlap", -- overlap with other controls is intended
	NRUIModal = "modal", -- this is a modal surface
	NRUIDecorative = "decorative", -- purely decorative; skip contrast/text checks
	NRUIPrimary = "primary", -- a primary gameplay control (reach matters)
	NRUIComponent = "component", -- built by an NRUI component (has press feedback)
}

local function rgb(c)
	return { math.floor(c.R * 255 + 0.5), math.floor(c.G * 255 + 0.5), math.floor(c.B * 255 + 0.5) }
end

local function udim2(u)
	return { u.X.Scale, u.X.Offset, u.Y.Scale, u.Y.Offset }
end

local function try(inst, prop)
	local ok, v = pcall(function()
		return inst[prop]
	end)
	if ok then
		return v
	end
	return nil
end

local function enumName(v)
	return if v ~= nil then v.Name else nil
end

local function fontInfo(inst)
	local face = try(inst, "FontFace")
	if face then
		local family = string.match(face.Family, "([^/]+)%.json$") or face.Family
		return { family = family, weight = face.Weight.Name, style = face.Style.Name, bold = face.Weight.Value >= 600 }
	end
	return nil
end

local function gradientInfo(g)
	local keys = {}
	for _, kp in ipairs(g.Color.Keypoints) do
		table.insert(keys, rgb(kp.Value))
	end
	return { colors = keys, rotation = g.Rotation }
end

-- Modifiers (UICorner, UIStroke, layouts, constraints...) are folded into the
-- node they modify instead of becoming nodes themselves.
local function readModifiers(inst)
	local mods = nil
	for _, child in ipairs(inst:GetChildren()) do
		local class = child.ClassName
		local entry = nil
		if class == "UICorner" then
			entry = { "corner", { scale = child.CornerRadius.Scale, offset = child.CornerRadius.Offset } }
		elseif class == "UIStroke" then
			if child.Enabled then
				entry = {
					"stroke",
					{
						thickness = child.Thickness,
						color = rgb(child.Color),
						transparency = child.Transparency,
						mode = child.ApplyStrokeMode.Name,
						gradient = child:FindFirstChildOfClass("UIGradient") ~= nil,
					},
				}
			end
		elseif class == "UIGradient" then
			if child.Enabled then
				entry = { "gradient", gradientInfo(child) }
			end
		elseif class == "UIPadding" then
			entry = {
				"padding",
				{
					top = udim2(UDim2.new(child.PaddingTop, UDim.new())),
					bottom = udim2(UDim2.new(child.PaddingBottom, UDim.new())),
					left = udim2(UDim2.new(child.PaddingLeft, UDim.new())),
					right = udim2(UDim2.new(child.PaddingRight, UDim.new())),
				},
			}
		elseif class == "UIListLayout" then
			entry = {
				"layout",
				{
					class = class,
					fill = child.FillDirection.Name,
					padding = { child.Padding.Scale, child.Padding.Offset },
					wraps = try(child, "Wraps"),
					sort = child.SortOrder.Name,
					hAlign = child.HorizontalAlignment.Name,
					vAlign = child.VerticalAlignment.Name,
					content = { child.AbsoluteContentSize.X, child.AbsoluteContentSize.Y },
				},
			}
		elseif class == "UIGridLayout" then
			entry = {
				"layout",
				{
					class = class,
					fill = child.FillDirection.Name,
					cell = udim2(child.CellSize),
					cellPadding = udim2(child.CellPadding),
					content = { child.AbsoluteContentSize.X, child.AbsoluteContentSize.Y },
				},
			}
		elseif class == "UITableLayout" or class == "UIPageLayout" then
			entry = { "layout", { class = class } }
		elseif class == "UIAspectRatioConstraint" then
			entry = { "aspect", { ratio = child.AspectRatio, type = child.AspectType.Name, axis = child.DominantAxis.Name } }
		elseif class == "UISizeConstraint" then
			entry = {
				"sizeConstraint",
				{ min = { child.MinSize.X, child.MinSize.Y }, max = { child.MaxSize.X, child.MaxSize.Y } },
			}
		elseif class == "UITextSizeConstraint" then
			entry = { "textSizeConstraint", { min = child.MinTextSize, max = child.MaxTextSize } }
		elseif class == "UIScale" then
			entry = { "scale", child.Scale }
		elseif class == "UIFlexItem" then
			entry = { "flex", enumName(try(child, "FlexMode")) }
		elseif class == "UIDragDetector" then
			entry = { "drag", true }
		end
		if entry then
			mods = mods or {}
			mods[entry[1]] = entry[2]
		end
	end
	return mods
end

local function readFlags(inst)
	local flags = nil
	for attr, key in pairs(FLAG_ATTRIBUTES) do
		if inst:GetAttribute(attr) then
			flags = flags or {}
			flags[key] = true
		end
	end
	return flags
end

local function pathOf(inst, root)
	local parts = {}
	local cur = inst
	while cur and cur ~= root.Parent and cur ~= game do
		table.insert(parts, 1, cur.Name)
		cur = cur.Parent
	end
	return table.concat(parts, ".")
end

-- ---------------------------------------------------------------- environment

local function rectFromRoblox(r, ox, oy)
	return { x = r.Min.X + ox, y = r.Min.Y + oy, w = r.Width, h = r.Height }
end

local function readInsets(viewport)
	-- GetInsetArea returns rects relative to the CoreUISafeInsets origin. The
	-- `None` rect is the whole screen, so its Min gives the offset to screen space.
	local info = { basis = "unavailable" }
	local ok, none = pcall(function()
		return GuiService:GetInsetArea(Enum.ScreenInsets.None)
	end)
	if ok and typeof(none) == "Rect" and none.Width > 0 then
		local ox, oy = -none.Min.X, -none.Min.Y
		info.basis = "measured"
		info.origin = { x = ox, y = oy }
		-- Camera.ViewportSize can be the safe-area size on notched devices; the
		-- `None` rect is the real screen.
		info.screen = { w = none.Width, h = none.Height }
		for _, mode in ipairs({ "DeviceSafeInsets", "CoreUISafeInsets", "TopbarSafeInsets" }) do
			local ok2, r = pcall(function()
				return GuiService:GetInsetArea(Enum.ScreenInsets[mode])
			end)
			if ok2 and typeof(r) == "Rect" then
				info[mode] = Core.roundRect(rectFromRoblox(r, ox, oy))
			end
		end
	end
	local topLeft, bottomRight = GuiService:GetGuiInset()
	info.guiInset = { left = topLeft.X, top = topLeft.Y, right = bottomRight.X, bottom = bottomRight.Y }
	if not info.origin then
		info.origin = { x = topLeft.X, y = topLeft.Y }
	end
	if not info.DeviceSafeInsets then
		info.DeviceSafeInsets = { x = 0, y = 0, w = viewport.w, h = viewport.h }
	end
	return info
end

local function measureNative(playerGui, origin)
	-- Roblox's own controls, measured from the live CoreGui / TouchGui when possible.
	local native = {}
	local okCore, coreGui = pcall(function()
		return game:GetService("CoreGui")
	end)
	if okCore and coreGui and RunService:IsRunning() then
		local okTop, top = pcall(function()
			return coreGui:FindFirstChild("TopBarApp")
		end)
		if okTop and top then
			pcall(function()
				for _, d in ipairs(top:GetDescendants()) do
					if d:IsA("GuiButton") and d.AbsoluteSize.X > 0 and d.AbsoluteSize.Y > 0 then
						local visible, cur = true, d
						while cur and cur:IsA("GuiObject") do
							if not cur.Visible then
								visible = false
								break
							end
							cur = cur.Parent
						end
						if visible then
							table.insert(native, {
								kind = "topbar",
								name = d.Name,
								basis = "measured",
								rect = Core.roundRect({
									x = d.AbsolutePosition.X + origin.x,
									y = d.AbsolutePosition.Y + origin.y,
									w = d.AbsoluteSize.X,
									h = d.AbsoluteSize.Y,
								}),
							})
						end
					end
				end
			end)
		end
	end
	local touchGui = playerGui and playerGui:FindFirstChild("TouchGui")
	if touchGui then
		for _, d in ipairs(touchGui:GetDescendants()) do
			if d:IsA("GuiObject") and d.AbsoluteSize.X > 0 then
				local kind = nil
				if d.Name == "JumpButton" then
					kind = "jump"
				elseif d.Name == "DynamicThumbstickFrame" or d.Name == "ThumbstickFrame" then
					kind = "thumbstick"
				end
				if kind and d.Visible then
					table.insert(native, {
						kind = kind,
						name = d.Name,
						basis = "measured",
						rect = Core.roundRect({
							x = d.AbsolutePosition.X + origin.x,
							y = d.AbsolutePosition.Y + origin.y,
							w = d.AbsoluteSize.X,
							h = d.AbsoluteSize.Y,
						}),
					})
				end
			end
		end
	end
	return native
end

local function deviceInfo()
	local ok, info = pcall(function()
		local svc = game:GetService("StudioDeviceSimulatorService")
		local id = svc:GetDeviceAsync()
		if id == "default" then
			return { id = "default" }
		end
		local d = svc:GetDeviceInfoAsync(id)
		return {
			id = id,
			name = d.Name,
			width = d.Width,
			height = d.Height,
			pixelDensity = d.PixelDensity,
			resolutionScale = d.ResolutionScale,
			form = d.DeviceForm.Name,
			orientation = svc:GetOrientationAsync().Name,
		}
	end)
	return if ok then info else nil
end

-- ---------------------------------------------------------------- node reading

local function readGuiObject(inst, node, origin)
	local pos, size = inst.AbsolutePosition, inst.AbsoluteSize
	node.rect = { x = pos.X + origin.x, y = pos.Y + origin.y, w = size.X, h = size.Y }
	node.isGuiObject = true
	node.visible = inst.Visible
	node.anchor = { inst.AnchorPoint.X, inst.AnchorPoint.Y }
	node.pos = udim2(inst.Position)
	node.size = udim2(inst.Size)
	node.z = inst.ZIndex
	node.layoutOrder = inst.LayoutOrder
	node.rot = if inst.Rotation ~= 0 then inst.Rotation else nil
	node.clips = inst.ClipsDescendants
	node.bg = rgb(inst.BackgroundColor3)
	node.bgT = inst.BackgroundTransparency
	node.active = inst.Active
	node.interactable = try(inst, "Interactable")
	node.selectable = inst.Selectable
	node.autoSize = if inst.AutomaticSize ~= Enum.AutomaticSize.None then inst.AutomaticSize.Name else nil
	node.sizeConstraint = if inst.SizeConstraint ~= Enum.SizeConstraint.RelativeXY then inst.SizeConstraint.Name else nil
	node.nextSel = (inst.NextSelectionUp or inst.NextSelectionDown or inst.NextSelectionLeft or inst.NextSelectionRight) ~= nil
		or nil

	local isText = inst:IsA("TextLabel") or inst:IsA("TextButton") or inst:IsA("TextBox")
	if isText then
		local text = inst.Text
		node.text = if #text > 160 then string.sub(text, 1, 160) .. "…" else text
		node.textLen = #text
		node.contentText = try(inst, "ContentText")
		node.textSize = inst.TextSize
		node.textBounds = { inst.TextBounds.X, inst.TextBounds.Y }
		node.textFits = inst.TextFits
		node.textScaled = inst.TextScaled
		node.textWrapped = inst.TextWrapped
		node.textTruncate = if inst.TextTruncate ~= Enum.TextTruncate.None then inst.TextTruncate.Name else nil
		node.textColor = rgb(inst.TextColor3)
		node.textT = inst.TextTransparency
		node.textStrokeT = inst.TextStrokeTransparency
		node.textStroke = rgb(inst.TextStrokeColor3)
		node.xAlign = inst.TextXAlignment.Name
		node.yAlign = inst.TextYAlignment.Name
		node.richText = inst.RichText or nil
		node.lineHeight = inst.LineHeight
		node.font = fontInfo(inst)
		if inst:IsA("TextBox") then
			node.placeholder = inst.PlaceholderText
		end
	end
	if inst:IsA("ImageLabel") or inst:IsA("ImageButton") then
		node.image = inst.Image
		node.imageT = inst.ImageTransparency
		node.imageColor = rgb(inst.ImageColor3)
		node.scaleType = inst.ScaleType.Name
		if inst:IsA("ImageButton") then
			node.hoverImage = if inst.HoverImage ~= "" then true else nil
			node.pressedImage = if inst.PressedImage ~= "" then true else nil
		end
	end
	if inst:IsA("GuiButton") then
		node.isButton = true
		node.autoButtonColor = inst.AutoButtonColor
		node.modal = inst.Modal or nil
	end
	if inst:IsA("ScrollingFrame") then
		node.scroll = {
			canvas = udim2(inst.CanvasSize),
			absCanvas = { inst.AbsoluteCanvasSize.X, inst.AbsoluteCanvasSize.Y },
			window = { inst.AbsoluteWindowSize.X, inst.AbsoluteWindowSize.Y },
			pos = { inst.CanvasPosition.X, inst.CanvasPosition.Y },
			enabled = inst.ScrollingEnabled,
			direction = inst.ScrollingDirection.Name,
			auto = inst.AutomaticCanvasSize.Name,
			bar = inst.ScrollBarThickness,
		}
	end
	if inst:IsA("ViewportFrame") then
		node.viewportFrame = true
	end
	if inst:IsA("CanvasGroup") then
		node.groupT = inst.GroupTransparency
	end
	node.interactive = (inst:IsA("GuiButton") or inst:IsA("TextBox")) and (node.interactable ~= false)
	node.paints = node.bgT < 1
		or (isText and node.textLen > 0 and node.textT < 1)
		or (node.image ~= nil and node.image ~= "" and node.imageT < 1)
		or inst:IsA("ViewportFrame")
		or inst:IsA("VideoFrame")
end

-- ---------------------------------------------------------------- inspect

function Inspector.resolveRoot(root)
	if typeof(root) == "Instance" then
		return root
	end
	if type(root) == "string" then
		local cur = game
		for part in string.gmatch(root, "[^%.]+") do
			if part ~= "game" then
				if cur == game then
					local ok, svc = pcall(function()
						return game:GetService(part)
					end)
					cur = if ok and svc then svc else game:FindFirstChild(part)
				elseif part == "LocalPlayer" and cur == Players then
					cur = Players.LocalPlayer
				else
					cur = cur:FindFirstChild(part)
				end
				if not cur then
					error("ui_inspector: cannot resolve root '" .. root .. "' at '" .. part .. "'")
				end
			end
		end
		return cur
	end
	local player = Players.LocalPlayer
	if player and RunService:IsRunning() then
		return player:FindFirstChildOfClass("PlayerGui")
	end
	return game:GetService("StarterGui")
end

function Inspector.inspect(opts)
	opts = opts or {}
	local cfg = Core.config(opts.config)
	local root = Inspector.resolveRoot(opts.root)
	local camera = workspace.CurrentCamera
	local viewport = { w = camera.ViewportSize.X, h = camera.ViewportSize.Y }
	local insets = readInsets(viewport)
	local origin = insets.origin
	local cameraViewport = viewport
	if insets.screen then
		viewport = { w = insets.screen.w, h = insets.screen.h }
	end
	local running = RunService:IsRunning()
	local player = Players.LocalPlayer
	local playerGui = player and player:FindFirstChildOfClass("PlayerGui")

	local starterGui = game:GetService("StarterGui")
	local meta = {
		schema = Core.SNAPSHOT_SCHEMA,
		toolVersion = Core.VERSION,
		place = game.Name,
		placeId = game.PlaceId,
		mode = if running then (if player then "play-client" else "play-server") else "edit",
		root = root:GetFullName(),
		label = opts.label,
		viewport = viewport, -- the full screen, in the same pixel space as every rect
		cameraViewport = cameraViewport,
		insets = insets,
		device = deviceInfo(),
		native = measureNative(playerGui, origin),
		touchEnabled = UserInputService.TouchEnabled,
		gamepadEnabled = UserInputService.GamepadEnabled,
		preferredInput = enumName(try(UserInputService, "PreferredInput")),
		displaySize = enumName(try(GuiService, "ViewportDisplaySize")),
		reducedMotion = try(GuiService, "ReducedMotionEnabled"),
		preferredTransparency = try(GuiService, "PreferredTransparency"),
		preferredTextSize = enumName(try(GuiService, "PreferredTextSize")),
		screenOrientation = enumName(try(starterGui, "ScreenOrientation")),
		time = os.time(),
		counts = {},
	}

	local nodes = {}
	local nextId = 0
	local counts = { instances = 0, guiObjects = 0, shown = 0, layers = 0, worldGuis = 0, byClass = {} }
	local instOf = {} -- id -> Instance (not serialised)

	local layers = {}
	local function collectLayers(container)
		for _, child in ipairs(container:GetChildren()) do
			if child:IsA("ScreenGui") then
				if not Core.matchesAny(child.Name, cfg.ignoreNames) or opts.includeIgnored then
					table.insert(layers, child)
				end
			elseif child:IsA("BillboardGui") or child:IsA("SurfaceGui") then
				counts.worldGuis += 1
			elseif child:IsA("Folder") then
				collectLayers(child)
			end
		end
	end
	if root:IsA("ScreenGui") then
		table.insert(layers, root)
	elseif root:IsA("GuiObject") then
		local layer = root:FindFirstAncestorWhichIsA("ScreenGui")
		if layer then
			table.insert(layers, layer)
		end
	else
		collectLayers(root)
	end

	local function walk(inst, parentNode, depth, shown, clip)
		counts.instances += 1
		counts.byClass[inst.ClassName] = (counts.byClass[inst.ClassName] or 0) + 1
		if not inst:IsA("GuiObject") then
			return nil
		end
		nextId += 1
		local node = {
			id = nextId,
			parent = parentNode and parentNode.id or nil,
			name = inst.Name,
			class = inst.ClassName,
			depth = depth,
			path = pathOf(inst, root),
		}
		readGuiObject(inst, node, origin)
		node.shown = shown and node.visible
		node.mods = readModifiers(inst)
		node.flags = readFlags(inst)
		node.vis = if clip then Core.intersect(node.rect, clip) else node.rect
		if node.shown and not node.vis then
			node.fullyClipped = true
		end
		node.children = 0
		table.insert(nodes, node)
		instOf[node.id] = inst
		counts.guiObjects += 1
		if node.shown then
			counts.shown += 1
		end
		local childClip = clip
		if node.clips or node.class == "ScrollingFrame" or node.class == "CanvasGroup" then
			childClip = node.vis or { x = 0, y = 0, w = 0, h = 0 }
		end
		for _, child in ipairs(inst:GetChildren()) do
			if child:IsA("GuiObject") then
				node.children += 1
				walk(child, node, depth + 1, node.shown, childClip)
			else
				counts.instances += 1
				counts.byClass[child.ClassName] = (counts.byClass[child.ClassName] or 0) + 1
			end
		end
		return node
	end

	for layerIndex, layer in ipairs(layers) do
		counts.layers += 1
		counts.instances += 1
		nextId += 1
		local pos, size = layer.AbsolutePosition, layer.AbsoluteSize
		local layerNode = {
			id = nextId,
			name = layer.Name,
			class = layer.ClassName,
			depth = 0,
			path = pathOf(layer, root),
			isLayer = true,
			layerIndex = layerIndex,
			enabled = layer.Enabled,
			displayOrder = layer.DisplayOrder,
			zBehavior = layer.ZIndexBehavior.Name,
			screenInsets = enumName(try(layer, "ScreenInsets")),
			ignoreGuiInset = layer.IgnoreGuiInset,
			clipToSafeArea = try(layer, "ClipToDeviceSafeArea"),
			safeAreaCompat = enumName(try(layer, "SafeAreaCompatibility")),
			resetOnSpawn = layer.ResetOnSpawn,
			rect = { x = pos.X + origin.x, y = pos.Y + origin.y, w = size.X, h = size.Y },
			flags = readFlags(layer),
			mods = readModifiers(layer),
			styled = layer:FindFirstChildOfClass("StyleLink") ~= nil or nil,
			children = 0,
		}
		table.insert(nodes, layerNode)
		instOf[layerNode.id] = layer
		for _, child in ipairs(layer:GetChildren()) do
			if child:IsA("GuiObject") then
				layerNode.children += 1
				walk(child, layerNode, 1, layer.Enabled, nil)
			else
				counts.instances += 1
			end
		end
	end

	-- Paint order: a larger `order` draws on top. Layers sort by DisplayOrder.
	local byId = {}
	local kids = {}
	for _, n in ipairs(nodes) do
		byId[n.id] = n
		if n.parent then
			kids[n.parent] = kids[n.parent] or {}
			table.insert(kids[n.parent], n)
		end
	end
	local layerNodes = {}
	for _, n in ipairs(nodes) do
		if n.isLayer then
			table.insert(layerNodes, n)
		end
	end
	table.sort(layerNodes, function(a, b)
		if a.displayOrder ~= b.displayOrder then
			return a.displayOrder < b.displayOrder
		end
		return a.layerIndex < b.layerIndex
	end)
	local order = 0
	local function paintSibling(n)
		order += 1
		n.order = order
		local list = kids[n.id]
		if list then
			local sorted = table.clone(list)
			table.sort(sorted, function(a, b)
				if a.z ~= b.z then
					return a.z < b.z
				end
				return a.id < b.id
			end)
			for _, c in ipairs(sorted) do
				paintSibling(c)
			end
		end
	end
	for _, layer in ipairs(layerNodes) do
		order += 1
		layer.order = order
		if layer.zBehavior == "Global" then
			local all = {}
			local function gather(n)
				for _, c in ipairs(kids[n.id] or {}) do
					table.insert(all, c)
					gather(c)
				end
			end
			gather(layer)
			table.sort(all, function(a, b)
				if a.z ~= b.z then
					return a.z < b.z
				end
				return a.id < b.id
			end)
			for _, n in ipairs(all) do
				order += 1
				n.order = order
			end
		else
			local sorted = table.clone(kids[layer.id] or {})
			table.sort(sorted, function(a, b)
				if a.z ~= b.z then
					return a.z < b.z
				end
				return a.id < b.id
			end)
			for _, c in ipairs(sorted) do
				paintSibling(c)
			end
		end
	end

	meta.counts = counts
	local snapshot = { meta = meta, nodes = nodes }
	-- runtime-only handles; stripped by Inspector.serializable
	snapshot._instances = instOf
	return snapshot
end

-- A copy without private fields, safe for HttpService:JSONEncode.
function Inspector.serializable(snapshot)
	local out = { meta = snapshot.meta, nodes = {} }
	for _, n in ipairs(snapshot.nodes) do
		local copy = {}
		for k, v in pairs(n) do
			if string.sub(k, 1, 1) ~= "_" then
				copy[k] = v
			end
		end
		table.insert(out.nodes, copy)
	end
	return out
end

-- Compact text outline for an agent to read: one line per rendered node.
function Inspector.outline(snapshot, maxLines)
	local lines = {}
	local v = snapshot.meta.viewport
	table.insert(lines, string.format("VIEWPORT %dx%d mode=%s root=%s", v.w, v.h, snapshot.meta.mode, snapshot.meta.root))
	for _, n in ipairs(snapshot.nodes) do
		if #lines >= (maxLines or 200) then
			table.insert(lines, "… truncated")
			break
		end
		if n.isLayer then
			table.insert(
				lines,
				string.format("%s [ScreenGui] enabled=%s order=%d insets=%s", n.path, tostring(n.enabled), n.displayOrder, tostring(n.screenInsets))
			)
		elseif n.shown then
			local r = n.rect
			local extra = ""
			if n.text and n.textLen > 0 then
				extra = string.format(' "%s" %dpx', string.sub(n.text, 1, 24), n.textSize)
			end
			table.insert(
				lines,
				string.format(
					"%s%s [%s]%s %d,%d %dx%d%s",
					string.rep("  ", n.depth),
					n.name,
					n.class,
					if n.interactive then "*" else "",
					r.x,
					r.y,
					r.w,
					r.h,
					extra
				)
			)
		end
	end
	return table.concat(lines, "\n")
end

return Inspector
