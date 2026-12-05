-- RewardPopup: reward / item-acquired reveal.
--
--   RewardPopup.show({
--       title = "Daily Reward",
--       items = { { name = "Coins", amount = 500, icon = "rbxassetid://…" },
--                 { name = "Storm Egg", rarity = "legendary" } },
--       onClaim = function() … end,
--       parent = playerGui,          -- optional; a modal-layer ScreenGui is created otherwise
--   })
--
-- The card pops in and items appear one by one, but the reveal never holds the
-- player hostage: Claim works from the first frame, and tapping anywhere skips
-- the stagger. A second popup requested while one is open waits its turn.
-- No screen shake and no flashing; under reduced motion everything is shown at once.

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

local RewardPopup = {}

local queue = {}
local current = nil

local function build(props)
	local maid = Util.maid()
	local gui = props.parent
	local ownsGui = false
	if not gui or not gui:IsA("LayerCollector") then
		gui = Util.screenGui("RewardPopup", "modal", props.parent)
		ownsGui = true
	end
	local pad = Tokens.number("space.lg", 16)
	local iconPx = Tokens.number("icon.size.lg", 40)

	local root = Util.create("Frame", { Name = "RewardPopup", BackgroundTransparency = 1, Size = UDim2.fromScale(1, 1), Parent = gui })
	-- the scrim is the "tap anywhere to skip" target; it also blocks the HUD underneath
	local scrim = Util.create("TextButton", {
		Name = "Scrim",
		Text = "",
		AutoButtonColor = false,
		BackgroundColor3 = Tokens.color("color.scrim"),
		BackgroundTransparency = 1,
		BorderSizePixel = 0,
		Size = UDim2.fromScale(1, 1),
		Selectable = false,
		Parent = root,
	})
	Motion.tween(scrim, "fade", { BackgroundTransparency = Tokens.number("panel.backdropTransparency", 0.45) })

	local card = Util.create("Frame", {
		Name = "Card",
		BackgroundColor3 = Tokens.color("color.surface"),
		BorderSizePixel = 0,
		AnchorPoint = Vector2.new(0.5, 0.5),
		Position = UDim2.fromScale(0.5, 0.5),
		Size = UDim2.fromOffset(340, 0),
		AutomaticSize = Enum.AutomaticSize.Y,
		Active = true,
		Attributes = { NRUIModal = true },
		Parent = root,
	})
	Util.create("UISizeConstraint", { MaxSize = Vector2.new(420, math.huge), Parent = card })
	Util.corner(card, "lg")
	Util.outline(card)
	Util.padding(card, pad)
	Util.list(card, "vertical", "md", { HorizontalAlignment = Enum.HorizontalAlignment.Center })

	local titleText = props.title or "Reward"
	if Tokens.get("typography.upperCaseTitles", false) then
		titleText = string.upper(titleText)
	end
	local title = Util.text({ name = "Title", text = titleText, role = "display", size = "heading", color = "color.accent", auto = "Y", frameSize = UDim2.new(1, 0, 0, 0), wrap = true })
	title.LayoutOrder = 1
	title.Parent = card

	local list = Util.create("Frame", { Name = "Items", BackgroundTransparency = 1, AutomaticSize = Enum.AutomaticSize.Y, Size = UDim2.new(1, 0, 0, 0), LayoutOrder = 2, Parent = card })
	Util.list(list, "vertical", "sm")
	local rows = {}
	for i, item in ipairs(props.items or {}) do
		local known = item.rarity ~= nil and Tokens.get("color.rarity." .. item.rarity) ~= nil
		local rarityPath = if known then "color.rarity." .. item.rarity else "color.outline"
		local row = Util.create("Frame", { Name = "Item" .. i, BackgroundColor3 = Tokens.color("color.surfaceRaised"), BorderSizePixel = 0, Size = UDim2.new(1, 0, 0, iconPx + pad), LayoutOrder = i, Parent = list })
		Util.corner(row, "md")
		Util.create("UIStroke", { ApplyStrokeMode = Enum.ApplyStrokeMode.Border, Thickness = 2, Color = Tokens.color(rarityPath), Parent = row })
		if item.icon then
			Util.create("ImageLabel", { Name = "Icon", BackgroundTransparency = 1, Image = item.icon, AnchorPoint = Vector2.new(0, 0.5), Position = UDim2.new(0, pad / 2, 0.5, 0), Size = UDim2.fromOffset(iconPx, iconPx), ScaleType = Enum.ScaleType.Fit, Parent = row })
		end
		local name = (if item.amount then Util.abbreviate(item.amount) .. " " else "") .. (item.name or "")
		local label = Util.text({ name = "Name", text = name, role = "strong", size = "label", align = "Left", truncate = true })
		label.Position = UDim2.fromOffset(iconPx + pad, 0)
		label.Size = UDim2.new(1, -(iconPx + pad * 1.5), if item.rarity then 0.6 else 1, 0)
		label.Parent = row
		if item.rarity then
			-- the rarity is written out, not only coloured
			local rarity = Util.text({ name = "Rarity", text = string.upper(item.rarity), role = "strong", size = "caption", color = rarityPath, align = "Left" })
			rarity.Position = UDim2.new(0, iconPx + pad, 0.6, 0)
			rarity.Size = UDim2.new(1, -(iconPx + pad * 1.5), 0.4, 0)
			rarity.Parent = row
		end
		table.insert(rows, row)
	end

	local closed = false
	local self = { Instance = root }
	local function close(claimed)
		if closed then
			return
		end
		closed = true
		if claimed and props.onClaim then
			props.onClaim()
		end
		maid.clean()
		root:Destroy()
		if ownsGui then
			gui:Destroy()
		end
		current = nil
		local nextProps = table.remove(queue, 1)
		if nextProps then
			RewardPopup.show(nextProps)
		end
	end
	self.close = close
	-- same shape as every other component: destroy() dismisses without claiming
	function self.destroy()
		close(false)
	end

	local claim = Button.new({
		name = "Claim",
		text = props.claimText or "Claim",
		variant = "primary",
		size = "lg",
		frameSize = UDim2.new(1, 0, 0, Tokens.number("button.height.lg", 60)),
		layoutOrder = 3,
		sound = "success",
		onActivated = function()
			close(true)
		end,
		parent = card,
	})
	maid.give(claim.destroy)

	-- reveal: card pops, items stagger; skippable
	local revealed = false
	local function revealAll()
		revealed = true
		for _, row in ipairs(rows) do
			row.Visible = true
			Motion.scaleOf(row).Scale = 1
		end
	end
	if Motion.reduced() or not Motion.enabled then
		revealAll()
	else
		local scale = Motion.scaleOf(card)
		scale.Scale = 0.8
		Motion.tween(scale, "panelIn", { Scale = 1 })
		for _, row in ipairs(rows) do
			row.Visible = false
		end
		task.spawn(function()
			task.wait(Motion.duration("base"))
			for _, row in ipairs(rows) do
				if revealed or closed then
					return
				end
				row.Visible = true
				local s = Motion.scaleOf(row)
				s.Scale = 0.6
				Motion.tween(s, "reveal", { Scale = 1 }, Motion.duration("base"))
				Sound.play("reward")
				task.wait(Motion.duration("fast") * 1.5)
			end
			revealed = true
		end)
	end
	maid.give(scrim.Activated:Connect(function()
		if not revealed then
			revealAll()
		end
	end))
	maid.give(Util.focus(card))
	if props.autoClose then
		task.delay(props.autoClose, function()
			close(true)
		end)
	end
	return self
end

-- Show a reward popup, or queue it if one is already open. Returns the popup
-- handle ({ Instance, close(claimed), destroy() }) or nil when queued.
function RewardPopup.show(props)
	if current then
		table.insert(queue, props)
		return nil
	end
	current = build(props or {})
	return current
end

-- Drop everything that is waiting and dismiss the open popup without claiming.
function RewardPopup.clear()
	table.clear(queue)
	if current then
		current.close(false)
	end
end

function RewardPopup.pending()
	return #queue, current ~= nil
end

return RewardPopup
