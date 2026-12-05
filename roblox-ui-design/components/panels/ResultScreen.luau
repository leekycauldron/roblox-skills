-- ResultScreen: victory / defeat / draw summary.
--
--   local result = ResultScreen.new({
--       outcome = "victory",                       -- "victory" | "defeat" | "draw"
--       stats = { { label = "Eliminations", value = 12 }, { label = "Time", value = "3:41" } },
--       rewards = { { icon = "rbxassetid://…", text = "+250 Coins" }, { text = "+120 XP" } },
--       actions = { { text = "Play again", variant = "primary", onActivated = replay },
--                   { text = "Lobby", variant = "secondary", onActivated = lobby } },
--       parent = playerGui,
--   })
--   result.close()  result.destroy()
--
-- The outcome is carried by the title text as well as its colour. Numbers
-- count up and the title pops, but the action buttons work from the first
-- frame: animation never makes the player wait.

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

local ResultScreen = {}

ResultScreen.OUTCOMES = {
	victory = { title = "Victory", color = "color.semantic.success", sound = "success" },
	defeat = { title = "Defeat", color = "color.semantic.danger", sound = "error" },
	draw = { title = "Draw", color = "color.accent", sound = "tick" },
}

function ResultScreen.new(props)
	props = props or {}
	local maid = Util.maid()
	local outcome = ResultScreen.OUTCOMES[props.outcome or "victory"] or ResultScreen.OUTCOMES.victory
	local pad = Tokens.number("space.lg", 16)
	local gap = Tokens.number("space.sm", 8)
	local rowH = Tokens.textSize("label") + gap * 2
	local actionH = Tokens.number("button.height.lg", 60)

	local host = props.parent
	if host and not host:IsA("ScreenGui") then
		host = Util.screenGui(props.name or "Result", "modal", host)
		maid.give(host)
	end

	local root = Util.create("Frame", { Name = props.name or "ResultScreen", Size = UDim2.fromScale(1, 1), BackgroundTransparency = 1 })
	local scrim = Util.create("Frame", {
		Name = "Scrim",
		AnchorPoint = Vector2.new(0.5, 0.5),
		Position = UDim2.fromScale(0.5, 0.5),
		Size = UDim2.new(1, 400, 1, 400),
		BackgroundColor3 = Tokens.color("color.scrim"),
		BackgroundTransparency = 1,
		BorderSizePixel = 0,
		Active = true,
		Attributes = { NRUIDecorative = true },
		Parent = root,
	})
	local column = Util.create("Frame", {
		Name = "Column",
		AnchorPoint = Vector2.new(0.5, 0.5),
		Position = UDim2.fromScale(0.5, 0.5),
		Size = UDim2.new(0, 460, 1, -pad * 2),
		BackgroundTransparency = 1,
		Attributes = { NRUIModal = true },
		Parent = root,
	})
	-- shrink to fit narrow or short screens instead of overflowing
	local fit = Util.create("UIScale", { Name = "FitScale", Parent = column })
	Util.list(column, "vertical", "md", { HorizontalAlignment = Enum.HorizontalAlignment.Center, VerticalAlignment = Enum.VerticalAlignment.Center })

	local titleText = props.title or outcome.title
	if Tokens.get("typography.upperCaseTitles", false) then
		titleText = string.upper(titleText)
	end
	local title = Util.text({ name = "Title", text = titleText, role = "display", size = "display", color = outcome.color, stroke = true })
	title.Size = UDim2.new(1, 0, 0, Tokens.textSize("display") + gap * 2)
	title.LayoutOrder = 1
	title.Parent = column
	if props.subtitle then
		local subtitle = Util.text({ name = "Subtitle", text = props.subtitle, size = "label", color = "color.textMuted" })
		subtitle.Size = UDim2.new(1, 0, 0, rowH)
		subtitle.LayoutOrder = 2
		subtitle.Parent = column
	end

	local contentHeight = Tokens.textSize("display") + gap * 2 + actionH + pad * 3
	local stats = props.stats or {}
	local counters = {}
	if #stats > 0 then
		local card = Util.create("Frame", {
			Name = "Stats",
			Size = UDim2.new(1, 0, 0, #stats * rowH + (#stats - 1) * gap + pad * 2),
			BackgroundColor3 = Tokens.color("color.surface"),
			BorderSizePixel = 0,
			LayoutOrder = 3,
			Parent = column,
		})
		contentHeight += card.Size.Y.Offset + pad
		Util.corner(card, "md")
		Util.outline(card)
		Util.padding(card, "lg", "lg")
		Util.list(card, "vertical", gap)
		for index, stat in ipairs(stats) do
			local row = Util.create("Frame", { Name = "Stat" .. index, Size = UDim2.new(1, 0, 0, rowH), BackgroundTransparency = 1, LayoutOrder = index, Parent = card })
			local label = Util.text({ name = "Label", text = tostring(stat.label), size = "label", color = "color.textMuted", align = "Left" })
			label.Size = UDim2.fromScale(0.6, 1)
			label.Parent = row
			local value = Util.text({ name = "Value", text = "", role = "strong", size = "label", align = "Right" })
			value.AnchorPoint = Vector2.new(1, 0)
			value.Position = UDim2.fromScale(1, 0)
			value.Size = UDim2.fromScale(0.4, 1)
			value.Parent = row
			if type(stat.value) == "number" then
				value.Text = "0"
				table.insert(counters, { label = value, to = stat.value, format = stat.format })
			else
				value.Text = tostring(stat.value)
			end
		end
	end

	local rewards = props.rewards or {}
	if #rewards > 0 then
		local chipH = Tokens.number("button.height.sm", 36)
		local strip = Util.create("Frame", { Name = "Rewards", Size = UDim2.new(1, 0, 0, chipH), BackgroundTransparency = 1, LayoutOrder = 4, Parent = column })
		contentHeight += chipH + pad
		Util.list(strip, "horizontal", "sm", { HorizontalAlignment = Enum.HorizontalAlignment.Center, VerticalAlignment = Enum.VerticalAlignment.Center })
		for index, reward in ipairs(rewards) do
			local chip = Util.create("Frame", {
				Name = "Reward" .. index,
				AutomaticSize = Enum.AutomaticSize.X,
				Size = UDim2.fromOffset(0, chipH),
				BackgroundColor3 = Tokens.color("color.surfaceRaised"),
				BorderSizePixel = 0,
				LayoutOrder = index,
				Parent = strip,
			})
			Util.corner(chip, "pill")
			Util.outline(chip)
			Util.padding(chip, 0, "md")
			Util.list(chip, "horizontal", "xs", { VerticalAlignment = Enum.VerticalAlignment.Center })
			if reward.icon then
				local px = Tokens.number("icon.size.sm", 20)
				Util.create("ImageLabel", { Name = "Icon", BackgroundTransparency = 1, Image = reward.icon, Size = UDim2.fromOffset(px, px), ScaleType = Enum.ScaleType.Fit, LayoutOrder = 1, Parent = chip })
			end
			local text = Util.text({ name = "Text", text = tostring(reward.text), role = "strong", size = "label", auto = "X", frameSize = UDim2.new(0, 0, 1, 0) })
			text.LayoutOrder = 2
			text.Parent = chip
			if not Motion.reduced() then
				task.delay(Motion.duration("base") + index * Motion.duration("fast"), function()
					if chip.Parent then
						Motion.pop(chip)
					end
				end)
			end
		end
	end

	local actionRow = Util.create("Frame", { Name = "Actions", Size = UDim2.new(1, 0, 0, actionH), BackgroundTransparency = 1, LayoutOrder = 5, Parent = column })
	Util.list(actionRow, "horizontal", "md", { HorizontalAlignment = Enum.HorizontalAlignment.Center, VerticalAlignment = Enum.VerticalAlignment.Center })
	local firstAction = nil
	for index, action in ipairs(props.actions or {}) do
		local button = Button.new({
			name = "Action" .. index,
			text = action.text,
			variant = action.variant or (if index == 1 then "primary" else "secondary"),
			size = "lg",
			layoutOrder = index,
			onActivated = action.onActivated,
			parent = actionRow,
		})
		maid.give(button.destroy)
		firstAction = firstAction or button.Instance
	end

	local function refit()
		local area = root.AbsoluteSize
		if area.X > 0 and area.Y > 0 then
			fit.Scale = math.min(1, (area.X - pad * 2) / 460, (area.Y - pad * 2) / contentHeight)
		end
	end
	maid.give(root:GetPropertyChangedSignal("AbsoluteSize"):Connect(refit))

	local self = { Instance = root }
	local restoreFocus = nil

	function self.play()
		refit()
		Sound.play(outcome.sound)
		Motion.tween(scrim, "fade", { BackgroundTransparency = Tokens.number("panel.backdropTransparency", 0.45) })
		Motion.pop(title, 1.5)
		for _, counter in ipairs(counters) do
			Motion.countTo(counter.label, 0, counter.to, counter.format or Util.commas, Motion.duration("reveal"))
		end
		restoreFocus = Util.focus(firstAction or actionRow)
	end

	function self.close()
		scrim.Active = false
		if restoreFocus then
			restoreFocus()
			restoreFocus = nil
		end
		self.destroy()
	end

	function self.destroy()
		maid.clean()
		root:Destroy()
	end

	if host then
		root.Parent = host
		self.play()
	end
	return self
end

return ResultScreen
