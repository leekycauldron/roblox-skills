-- LoadingScreen: a full-screen loading cover with honest progress.
--
--   local loading = LoadingScreen.new({ title = "My Game", tips = { "Tip one", "Tip two" }, parent = playerGui })
--   loading.setProgress(0.4, "Loading map…")   -- determinate
--   loading.setIndeterminate("Joining server…") -- when progress is unknown
--   loading.finish()                            -- fade out, then destroy itself
--
-- Progress is only what the caller reports: there is no fake fill. The
-- background layer uses ScreenInsets.None so it reaches the screen edges; all
-- text sits in a second layer inside the safe area. Nothing here is Active
-- after finish() starts, so the game underneath is usable immediately.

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

local LoadingScreen = {}
LoadingScreen.TIP_SECONDS = 5

function LoadingScreen.new(props)
	props = props or {}
	local maid = Util.maid()
	local alive = true
	local pad = Tokens.number("space.xl", 24)
	local barH = Tokens.number("space.md", 12)
	local order = Tokens.number("layer.transition", 50)

	-- layer 1: full-bleed background, no content
	local backdrop = Util.create("ScreenGui", {
		Name = (props.name or "Loading") .. "_Backdrop",
		DisplayOrder = order,
		ResetOnSpawn = false,
		ScreenInsets = Enum.ScreenInsets.None,
		ZIndexBehavior = Enum.ZIndexBehavior.Sibling,
	})
	local fill = Util.create("Frame", {
		Name = "Fill",
		Size = UDim2.fromScale(1, 1),
		BackgroundColor3 = Tokens.color("color.surfaceSunken"),
		BorderSizePixel = 0,
		Active = true, -- block input to the unloaded game
		Parent = backdrop,
	})
	if props.image then
		Util.create("ImageLabel", {
			Name = "Art",
			Size = UDim2.fromScale(1, 1),
			BackgroundTransparency = 1,
			Image = props.image,
			ScaleType = Enum.ScaleType.Crop,
			Attributes = { NRUIDecorative = true },
			Parent = fill,
		})
	end

	-- layer 2: content, inside the safe area
	local gui = Util.create("ScreenGui", {
		Name = props.name or "Loading",
		DisplayOrder = order + 1,
		ResetOnSpawn = false,
		ScreenInsets = Enum.ScreenInsets.CoreUISafeInsets,
		ZIndexBehavior = Enum.ZIndexBehavior.Sibling,
	})
	local group = Util.create("CanvasGroup", { Name = "Content", Size = UDim2.fromScale(1, 1), BackgroundTransparency = 1, Parent = gui })
	local titleText = props.title or "Loading"
	if Tokens.get("typography.upperCaseTitles", false) then
		titleText = string.upper(titleText)
	end
	local title = Util.text({ name = "Title", text = titleText, role = "display", size = "display" })
	title.AnchorPoint = Vector2.new(0.5, 1)
	title.Position = UDim2.new(0.5, 0, 0.45, 0)
	title.Size = UDim2.new(1, -pad * 2, 0, Tokens.textSize("display") + pad)
	title.Parent = group

	local barBack = Util.create("Frame", {
		Name = "Progress",
		AnchorPoint = Vector2.new(0.5, 0),
		Position = UDim2.new(0.5, 0, 0.45, pad),
		Size = UDim2.new(0.5, 0, 0, barH),
		BackgroundColor3 = Tokens.color("color.surface"),
		BorderSizePixel = 0,
		ClipsDescendants = true,
		Parent = group,
	})
	Util.create("UISizeConstraint", { MinSize = Vector2.new(200, barH), MaxSize = Vector2.new(520, barH), Parent = barBack })
	Util.corner(barBack, "pill")
	Util.outline(barBack)
	local bar = Util.create("Frame", { Name = "Bar", Size = UDim2.fromScale(0, 1), BackgroundColor3 = Tokens.color("color.primary"), BorderSizePixel = 0, Parent = barBack })
	Util.corner(bar, "pill")

	local status = Util.text({ name = "Status", text = props.status or "", size = "label", color = "color.textMuted" })
	status.AnchorPoint = Vector2.new(0.5, 0)
	status.Position = UDim2.new(0.5, 0, 0.45, pad * 2 + barH)
	status.Size = UDim2.new(1, -pad * 2, 0, Tokens.textSize("label") + 8)
	status.Parent = group

	local tip = Util.text({ name = "Tip", text = "", size = "body", color = "color.textMuted", wrap = true, valign = "Bottom" })
	tip.AnchorPoint = Vector2.new(0.5, 1)
	tip.Position = UDim2.new(0.5, 0, 1, -pad)
	tip.Size = UDim2.new(0.8, 0, 0, Tokens.textSize("body") * 3)
	tip.Parent = group

	-- tips: rotate on a slow timer (not per frame), stopped on destroy
	local tips = props.tips or (if props.tip then { props.tip } else {})
	if #tips > 0 then
		tip.Text = tips[1]
	end
	if #tips > 1 then
		task.spawn(function()
			local index = 1
			while alive do
				task.wait(LoadingScreen.TIP_SECONDS)
				if not alive then
					break
				end
				index = index % #tips + 1
				tip.Text = tips[index]
			end
		end)
	end

	-- indeterminate: a segment sweeping the bar. One looping tween, cancelled when replaced.
	local sweep = nil
	local function stopSweep()
		if sweep then
			sweep:Cancel()
			sweep = nil
		end
	end
	maid.give(stopSweep)

	local self = { Instance = gui, Backdrop = backdrop }

	-- alpha 0..1; label is optional status text
	function self.setProgress(alpha, label)
		stopSweep()
		alpha = math.clamp(alpha or 0, 0, 1)
		bar.Position = UDim2.new()
		Motion.tween(bar, "progress", { Size = UDim2.fromScale(alpha, 1) })
		if label then
			status.Text = label
		end
		gui:SetAttribute("Progress", alpha)
	end

	function self.setIndeterminate(label)
		stopSweep()
		if label then
			status.Text = label
		end
		gui:SetAttribute("Progress", -1)
		bar.Size = UDim2.fromScale(0.3, 1)
		if Motion.reduced() then
			bar.Position = UDim2.fromScale(0.35, 0) -- a still segment: "working", no movement
			return
		end
		bar.Position = UDim2.fromScale(-0.3, 0)
		sweep = game:GetService("TweenService"):Create(
			bar,
			TweenInfo.new(Motion.duration("reveal") * 2, Enum.EasingStyle.Sine, Enum.EasingDirection.InOut, -1),
			{ Position = UDim2.fromScale(1, 0) }
		)
		sweep:Play()
	end

	function self.setStatus(label)
		status.Text = label
	end

	function self.destroy()
		if not alive then
			return
		end
		alive = false
		maid.clean()
		gui:Destroy()
		backdrop:Destroy()
	end

	-- Fade out, then destroy. Input is released at once.
	function self.finish(done)
		if not alive then
			return
		end
		stopSweep()
		fill.Active = false
		local fade = Motion.tween(group, "fade", { GroupTransparency = 1 }, Motion.duration("slow"))
		Motion.tween(fill, "fade", { BackgroundTransparency = 1 }, Motion.duration("slow"))
		for _, child in ipairs(fill:GetChildren()) do
			if child:IsA("ImageLabel") then
				Motion.tween(child, "fade", { ImageTransparency = 1 }, Motion.duration("slow"))
			end
		end
		local function finishNow()
			self.destroy()
			if done then
				done()
			end
		end
		if fade then
			fade.Completed:Once(finishNow)
		else
			finishNow()
		end
	end

	if props.progress then
		self.setProgress(props.progress)
	else
		self.setIndeterminate()
	end
	if props.parent then
		backdrop.Parent = props.parent
		gui.Parent = props.parent
	end
	return self
end

return LoadingScreen
