-- Cooldown: ability cooldown indicator (icon, key hint, sweep, seconds left).
--
--   local cd = Cooldown.new({ icon = "rbxassetid://…", keyLabel = "Q", size = 64, parent = slot })
--   cd.start(8)        -- dims, shows "8", a shade drains away as it recovers
--   cd.setReady()      -- pop + ring
--   cd.setCharges(2)   -- small counter badge
--
-- Cost: one Heartbeat connection that exists only while cooling; it resizes one
-- frame and rewrites the number at most 10 times a second. Cooling is shown by
-- dimming + a number + the shade, never by colour alone.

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

local RunService = game:GetService("RunService")

local Cooldown = {}

function Cooldown.new(props)
	props = props or {}
	local maid = Util.maid()
	local size = props.size or Tokens.number("button.height.lg", 60)
	local radius = props.radius or "md"

	local root = Util.create("Frame", {
		Name = props.name or "Cooldown",
		BackgroundColor3 = Tokens.color("color.surfaceRaised"),
		BorderSizePixel = 0,
		Size = props.frameSize or UDim2.fromOffset(size, size),
		LayoutOrder = props.layoutOrder or 0,
		AnchorPoint = props.anchor or Vector2.zero,
		Position = props.position or UDim2.new(),
		ClipsDescendants = true,
	})
	Util.corner(root, radius)
	Util.outline(root)
	local ring = Util.create("UIStroke", {
		Name = "ReadyRing",
		ApplyStrokeMode = Enum.ApplyStrokeMode.Border,
		Color = Tokens.color("color.accent"),
		Thickness = 3,
		Enabled = false,
		Parent = root,
	})

	local icon
	if props.icon then
		icon = Util.create("ImageLabel", {
			Name = "Icon",
			BackgroundTransparency = 1,
			Image = props.icon,
			AnchorPoint = Vector2.new(0.5, 0.5),
			Position = UDim2.fromScale(0.5, 0.5),
			Size = UDim2.fromScale(0.7, 0.7),
			ScaleType = Enum.ScaleType.Fit,
			Parent = root,
		})
	else
		-- no art supplied: fall back to the ability's short label
		icon = Util.text({ name = "Icon", text = props.label or "", role = "display", size = "caption", wrap = true })
		icon.Parent = root
	end

	-- the shade covers the slot and drains downward as the ability recovers
	local shade = Util.create("Frame", {
		Name = "Shade",
		AnchorPoint = Vector2.new(0, 1),
		Position = UDim2.fromScale(0, 1),
		Size = UDim2.fromScale(1, 0),
		BackgroundColor3 = Tokens.color("color.scrim"),
		BackgroundTransparency = 0.35,
		BorderSizePixel = 0,
		ZIndex = 2,
		Parent = root,
	})
	local seconds = Util.text({ name = "Seconds", text = "", role = "display", size = "title", stroke = true })
	seconds.ZIndex = 3
	seconds.Parent = root

	local pad = Tokens.number("space.xxs", 2)
	local key = nil
	if props.keyLabel then
		key = Util.text({ name = "Key", text = props.keyLabel, role = "strong", size = "caption", stroke = true, auto = "XY" })
		key.AnchorPoint = Vector2.new(0, 0)
		key.Position = UDim2.fromOffset(pad * 2, pad)
		key.ZIndex = 4
		key.Parent = root
	end
	local charges = Util.text({ name = "Charges", text = "", role = "strong", size = "caption", stroke = true, auto = "XY" })
	charges.AnchorPoint = Vector2.new(1, 1)
	charges.Position = UDim2.new(1, -pad * 2, 1, -pad)
	charges.ZIndex = 4
	charges.Visible = false
	charges.Parent = root

	local connection = nil
	local endsAt, total = 0, 0
	local ready = true
	local self = { Instance = root }

	local function stop()
		if connection then
			connection:Disconnect()
			connection = nil
		end
	end
	local function dim(on)
		local t = if on then 0.45 else 0
		if icon:IsA("ImageLabel") then
			icon.ImageTransparency = t
		else
			icon.TextTransparency = t
		end
	end

	function self.setReady(silent)
		stop()
		ready = true
		shade.Size = UDim2.fromScale(1, 0)
		seconds.Text = ""
		dim(false)
		ring.Enabled = true
		if not silent then
			Motion.pop(root, 1.12)
			task.delay(Motion.duration("slow"), function()
				if ready and ring.Parent then
					ring.Enabled = false
				end
			end)
		else
			ring.Enabled = false
		end
		if props.onReady then
			props.onReady()
		end
	end

	function self.start(duration)
		duration = duration or props.duration or 1
		if duration <= 0 then
			self.setReady(true)
			return
		end
		stop()
		ready = false
		total, endsAt = duration, os.clock() + duration
		ring.Enabled = false
		dim(true)
		shade.Size = UDim2.fromScale(1, 1)
		local lastText = 0
		connection = RunService.Heartbeat:Connect(function()
			local now = os.clock()
			local left = endsAt - now
			if left <= 0 then
				self.setReady()
				return
			end
			shade.Size = UDim2.fromScale(1, left / total)
			if now - lastText >= 0.1 then
				lastText = now
				seconds.Text = if left >= 10 then string.format("%d", math.ceil(left)) else string.format("%.1f", left)
			end
		end)
	end

	function self.isReady()
		return ready
	end
	function self.remaining()
		return if ready then 0 else math.max(0, endsAt - os.clock())
	end
	function self.setCharges(n)
		charges.Visible = n ~= nil
		charges.Text = if n then "x" .. tostring(n) else ""
		if n == 0 then
			dim(true)
		elseif ready then
			dim(false)
		end
	end
	function self.destroy()
		stop()
		maid.clean()
		root:Destroy()
	end
	maid.give(Tokens.onChanged(function()
		root.BackgroundColor3 = Tokens.color("color.surfaceRaised")
		ring.Color = Tokens.color("color.accent")
	end))
	if props.parent then
		root.Parent = props.parent
	end
	return self
end

return Cooldown
