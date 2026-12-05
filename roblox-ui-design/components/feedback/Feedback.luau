-- Feedback: small, pooled effects that confirm something happened.
--
--   Feedback.flyTo("rbxassetid://…", chestButton, coins.Icon, { count = 6 })   -- then coins pops
--   Feedback.damageFlash(hudScreenGui, 0.6)
--   Feedback.error(buyButton.Instance, "Not enough coins")
--   Feedback.success(equipButton.Instance)
--   Feedback.floatText(hudScreenGui, "+250", Vector2.new(400, 300), "color.currency.coins")
--
-- Every effect is short (<= reveal duration), reuses instances from a pool, and
-- has a reduced-motion form. Nothing here shakes the camera or flashes more
-- than three times a second.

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

local TweenService = game:GetService("TweenService")

local Feedback = {}

local MAX_FLY = 8
local flyPool, textPool = {}, {}
local flashTimes = {}
local vignettes = setmetatable({}, { __mode = "k" }) -- ScreenGui -> Frame

local function layerOf(guiObject)
	return guiObject:FindFirstAncestorWhichIsA("LayerCollector")
end

-- position of a GuiObject's centre in the coordinates of `layer`
local function centerIn(guiObject, layer)
	local p = guiObject.AbsolutePosition + guiObject.AbsoluteSize / 2 - layer.AbsolutePosition
	return Vector2.new(p.X, p.Y)
end

-- Currency icons arc from `from` to `to` (both GuiObjects), then `to` pops.
-- opts = { count = 5, size = px, onArrive = fn }
function Feedback.flyTo(icon, from, to, opts)
	opts = opts or {}
	local layer = layerOf(to) or layerOf(from)
	if not layer then
		return
	end
	local function arrive()
		Motion.pop(to, 1.25)
		Sound.play("tick")
		if opts.onArrive then
			opts.onArrive()
		end
	end
	if Motion.reduced() or not Motion.enabled then
		arrive()
		return
	end
	local count = math.clamp(opts.count or 5, 1, MAX_FLY)
	local size = opts.size or Tokens.number("icon.size.md", 28)
	local start, finish = centerIn(from, layer), centerIn(to, layer)
	local duration = Motion.duration("slow")
	for i = 1, count do
		local image = table.remove(flyPool)
		if not image then
			image = Util.create("ImageLabel", { Name = "FlyIcon", BackgroundTransparency = 1, AnchorPoint = Vector2.new(0.5, 0.5), ScaleType = Enum.ScaleType.Fit, ZIndex = 50, Attributes = { NRUIDecorative = true } })
		end
		image.Image = icon or ""
		image.BackgroundTransparency = if icon then 1 else 0
		image.BackgroundColor3 = Tokens.color("color.accent")
		image.Size = UDim2.fromOffset(size, size)
		-- burst outwards a little, then home in: two tweens, no per-frame code
		local angle = (i / count) * math.pi * 2
		local burst = start + Vector2.new(math.cos(angle), math.sin(angle)) * size * 1.5
		image.Position = UDim2.fromOffset(start.X, start.Y)
		image.Parent = layer
		local out = TweenService:Create(image, TweenInfo.new(duration * 0.35, Enum.EasingStyle.Quad, Enum.EasingDirection.Out), { Position = UDim2.fromOffset(burst.X, burst.Y) })
		local home = TweenService:Create(image, TweenInfo.new(duration * 0.65, Enum.EasingStyle.Quad, Enum.EasingDirection.In), { Position = UDim2.fromOffset(finish.X, finish.Y) })
		out.Completed:Once(function()
			task.delay((i - 1) * 0.03, function()
				home:Play()
			end)
		end)
		home.Completed:Once(function()
			image.Parent = nil
			table.insert(flyPool, image)
			if i == 1 then
				arrive()
			elseif i % 2 == 0 then
				Motion.pop(to, 1.12)
			end
		end)
		out:Play()
	end
end

-- Edge tint for taking damage. intensity 0..1 (capped). At most 3 per second.
function Feedback.damageFlash(screenGui, intensity)
	local now = os.clock()
	for i = #flashTimes, 1, -1 do
		if now - flashTimes[i] > 1 then
			table.remove(flashTimes, i)
		end
	end
	if #flashTimes >= 3 then
		return false
	end
	table.insert(flashTimes, now)
	local frame = vignettes[screenGui]
	if not frame or not frame.Parent then
		frame = Util.create("Frame", {
			Name = "DamageVignette",
			BackgroundTransparency = 1,
			BorderSizePixel = 0,
			Size = UDim2.fromScale(1, 1),
			Active = false,
			ZIndex = 100,
			Attributes = { NRUIDecorative = true, NRUIAllowOverlap = true },
			Parent = screenGui,
		})
		-- a thick inner border reads as an edge vignette without an image asset
		Util.create("UIStroke", { Name = "Edge", ApplyStrokeMode = Enum.ApplyStrokeMode.Border, Thickness = 28, Transparency = 1, Parent = frame })
		vignettes[screenGui] = frame
	end
	local edge = frame.Edge
	edge.Color = Tokens.color("color.semantic.danger")
	-- never fully opaque: gameplay stays visible through it
	local peak = 1 - math.clamp(intensity or 0.5, 0.1, 1) * 0.55
	edge.Transparency = peak
	if Motion.reduced() or not Motion.enabled then
		-- a brief static tint instead of an animated flash
		task.delay(0.2, function()
			if edge.Parent then
				edge.Transparency = 1
			end
		end)
	else
		TweenService:Create(edge, TweenInfo.new(0.25, Enum.EasingStyle.Quad, Enum.EasingDirection.Out), { Transparency = 1 }):Play()
	end
	return true
end

-- Rejected action: shake + brief danger tint + sound, and an optional message.
function Feedback.error(guiObject, message)
	Sound.play("error")
	Motion.shake(guiObject)
	local stroke = guiObject:FindFirstChild("ErrorRing")
	if not stroke then
		stroke = Util.create("UIStroke", { Name = "ErrorRing", ApplyStrokeMode = Enum.ApplyStrokeMode.Border, Thickness = 3, Parent = guiObject })
	end
	stroke.Color = Tokens.color("color.semantic.danger")
	stroke.Transparency = 0
	task.delay(Motion.duration("slow"), function()
		if stroke.Parent then
			Motion.tween(stroke, "fade", { Transparency = 1 })
		end
	end)
	if message then
		local layer = layerOf(guiObject)
		if layer then
			local c = centerIn(guiObject, layer)
			Feedback.floatText(layer, message, c - Vector2.new(0, guiObject.AbsoluteSize.Y / 2 + 4), "color.semantic.danger")
		end
	end
end

function Feedback.success(guiObject)
	Sound.play("success")
	Motion.pop(guiObject, 1.15)
end

-- Floating text that rises and fades. `position` is in `parent` pixel space.
function Feedback.floatText(parent, text, position, colorPath)
	local label = table.remove(textPool)
	if not label then
		label = Util.text({ name = "FloatText", role = "display", size = "label", stroke = true, auto = "XY" })
		label.AnchorPoint = Vector2.new(0.5, 1)
		label.ZIndex = 60
		label:SetAttribute("NRUIDecorative", true)
		label:SetAttribute("NRUIAllowOverlap", true)
	end
	local stroke = label:FindFirstChildOfClass("UIStroke")
	label.Text = text
	label.TextColor3 = Tokens.color(colorPath or "color.text")
	label.TextTransparency = 0
	if stroke then
		stroke.Transparency = 0
	end
	label.Position = UDim2.fromOffset(position.X, position.Y)
	label.Parent = parent
	local rise = Tokens.number("space.xl", 24)
	local hold = if Motion.reduced() then Motion.duration("reveal") else Motion.duration("slow")
	Motion.tween(label, "slow", { Position = UDim2.fromOffset(position.X, position.Y - rise) })
	task.delay(hold, function()
		if not label.Parent then
			return
		end
		local fade = Motion.tween(label, "fade", { TextTransparency = 1 })
		if stroke then
			Motion.tween(stroke, "fade", { Transparency = 1 })
		end
		local function release()
			label.Parent = nil
			if #textPool < 12 then
				table.insert(textPool, label)
			else
				label:Destroy()
			end
		end
		if fade then
			fade.Completed:Once(release)
		else
			release()
		end
	end)
	return label
end

return Feedback
