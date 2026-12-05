-- VotePanel: map / mode voting between rounds.
--
--   local vote = VotePanel.new({
--       title = "Vote for the next map",
--       options = { { id = "docks", title = "Docks", image = "rbxassetid://…", votes = 0 },
--                   { id = "tower", title = "Tower", votes = 0 } },
--       duration = 15,
--       onVote = function(id) VoteRemote:FireServer(id) end,
--       parent = hudGui,
--   })
--   vote.setVotes("docks", 4)      -- from server state
--   vote.lock("docks")             -- voting closed, show the winner
--   vote.destroy()
--
-- The player's own pick is marked with a ring and a "Your vote" tag, the
-- winner with a "Winner" tag: neither relies on colour. The countdown text
-- updates once per second. Vote totals come from the server via setVotes; the
-- panel never invents counts.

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

local VotePanel = {}

function VotePanel.new(props)
	props = props or {}
	local maid = Util.maid()
	local options = props.options or {}
	local gap = Tokens.number("space.md", 12)
	local pad = Tokens.number("space.md", 12)
	local titleH = Tokens.textSize("title") + Tokens.number("space.sm", 8)
	local cardW, cardH = props.cardWidth or 150, props.cardHeight or 150
	local barH = Tokens.number("space.sm", 8)
	local state = { choice = nil, locked = false, alive = true }
	local cards = {}

	local width = #options * cardW + math.max(0, #options - 1) * gap + pad * 2
	local root = Util.create("Frame", {
		Name = props.name or "VotePanel",
		AnchorPoint = props.anchor or Vector2.new(0.5, 0),
		Position = props.position or UDim2.new(0.5, 0, 0, pad),
		Size = UDim2.fromOffset(width, titleH + cardH + pad * 3),
		BackgroundColor3 = Tokens.color("color.surface"),
		BorderSizePixel = 0,
	})
	Util.corner(root, "lg")
	Util.outline(root)
	local fit = Util.create("UIScale", { Name = "FitScale", Parent = root })

	local title = Util.text({ name = "Title", text = props.title or "Vote", role = "display", size = "title", align = "Left", truncate = true })
	title.Position = UDim2.fromOffset(pad, pad / 2)
	title.Size = UDim2.new(1, -(pad * 2 + 70), 0, titleH)
	title.Parent = root
	local timer = Util.text({ name = "Timer", text = "", role = "strong", size = "title", align = "Right" })
	timer.AnchorPoint = Vector2.new(1, 0)
	timer.Position = UDim2.new(1, -pad, 0, pad / 2)
	timer.Size = UDim2.fromOffset(70, titleH)
	timer.Parent = root

	local row = Util.create("Frame", {
		Name = "Options",
		Position = UDim2.fromOffset(pad, titleH + pad * 1.5),
		Size = UDim2.new(1, -pad * 2, 0, cardH),
		BackgroundTransparency = 1,
		Parent = root,
	})
	Util.list(row, "horizontal", gap)

	local function total()
		local sum = 0
		for _, card in pairs(cards) do
			sum += card.votes
		end
		return sum
	end

	local function paint(card, interaction)
		local mine = state.choice == card.id
		local won = state.locked and state.winner == card.id
		local fill = Tokens.color("color.surfaceRaised")
		if interaction == "hover" or interaction == "press" then
			fill = Tokens.shade(fill, if interaction == "press" then -0.08 else 0.1)
		end
		card.button.BackgroundColor3 = fill
		card.ring.Enabled = mine or won or interaction == "focus"
		card.ring.Color = if won then Tokens.color("color.semantic.success") else Tokens.color("color.accent")
		card.tag.Visible = mine or won
		card.tag.Text = if won then " Winner " else " Your vote "
		card.tag.BackgroundColor3 = if won then Tokens.color("color.semantic.success") else Tokens.color("color.accent")
		local sum = total()
		card.count.Text = Util.abbreviate(card.votes) .. (if card.votes == 1 then " vote" else " votes")
		Motion.tween(card.fill, "progress", { Size = UDim2.fromScale(if sum > 0 then card.votes / sum else 0, 1) })
		card.button.BackgroundTransparency = if state.locked and not won then 0.5 else 0
	end

	local function paintAll()
		for _, card in pairs(cards) do
			paint(card, "idle")
		end
	end

	local self = { Instance = root }

	for index, option in ipairs(options) do
		local button = Util.create("TextButton", {
			Name = "Option_" .. tostring(option.id),
			Text = "",
			AutoButtonColor = false,
			BorderSizePixel = 0,
			Size = UDim2.fromOffset(cardW, cardH),
			LayoutOrder = index,
			Attributes = { NRUIComponent = true },
			Parent = row,
		})
		Util.corner(button, "md")
		local ring = Util.create("UIStroke", { Name = "Ring", ApplyStrokeMode = Enum.ApplyStrokeMode.Border, Thickness = 3, Enabled = false, Parent = button })
		local textH = Tokens.textSize("label") + 6
		local countH = Tokens.textSize("body") + 4
		local imageH = cardH - textH - countH - barH - pad
		local art = Util.create(if option.image then "ImageLabel" else "Frame", {
			Name = "Art",
			Position = UDim2.fromOffset(pad / 2, pad / 2),
			Size = UDim2.new(1, -pad, 0, imageH - pad / 2),
			BackgroundColor3 = Tokens.color("color.surfaceSunken"),
			BorderSizePixel = 0,
			Parent = button,
		})
		if option.image then
			art.Image = option.image
			art.ScaleType = Enum.ScaleType.Crop
		end
		Util.corner(art, "sm")
		local name = Util.text({ name = "Title", text = option.title or tostring(option.id), role = "display", size = "label", truncate = true })
		name.Position = UDim2.fromOffset(0, imageH)
		name.Size = UDim2.new(1, 0, 0, textH)
		name.Parent = button
		local count = Util.text({ name = "Votes", text = "", size = "body", color = "color.textMuted" })
		count.Position = UDim2.fromOffset(0, imageH + textH)
		count.Size = UDim2.new(1, 0, 0, countH)
		count.Parent = button
		local barBack = Util.create("Frame", {
			Name = "Share",
			AnchorPoint = Vector2.new(0.5, 1),
			Position = UDim2.new(0.5, 0, 1, -pad / 2),
			Size = UDim2.new(1, -pad, 0, barH),
			BackgroundColor3 = Tokens.color("color.surfaceSunken"),
			BorderSizePixel = 0,
			Parent = button,
		})
		Util.corner(barBack, "pill")
		local fill = Util.create("Frame", { Name = "Fill", Size = UDim2.fromScale(0, 1), BackgroundColor3 = Tokens.color("color.primary"), BorderSizePixel = 0, Parent = barBack })
		Util.corner(fill, "pill")
		local tag = Util.text({ name = "Tag", text = "", role = "strong", size = "caption", color = "color.textInverse", stroke = false, auto = "X", frameSize = UDim2.fromOffset(0, Tokens.textSize("caption") + 8) })
		tag.BackgroundTransparency = 0
		tag.AnchorPoint = Vector2.new(0.5, 0)
		tag.Position = UDim2.new(0.5, 0, 0, -6)
		tag.Visible = false
		tag.ZIndex = 3
		tag.Parent = button
		Util.corner(tag, "pill")

		local card = { id = option.id, votes = option.votes or 0, button = button, ring = ring, count = count, fill = fill, tag = tag }
		cards[option.id] = card
		card.controller = Util.bindButton(button, {
			sound = "tick",
			onState = function(s)
				paint(card, s)
			end,
			onActivated = function()
				if state.locked or state.choice == option.id then
					return
				end
				state.choice = option.id
				Motion.pop(button, 1.06)
				paintAll()
				if props.onVote then
					props.onVote(option.id)
				end
			end,
		})
		maid.give(card.controller.destroy)
	end
	if #options == 0 then
		local empty = Util.text({ name = "Empty", text = "No options to vote on.", size = "body", color = "color.textMuted" })
		empty.Parent = row
	end
	paintAll()

	local function refit()
		local parent = root.Parent
		if parent and parent:IsA("GuiBase2d") and parent.AbsoluteSize.X > 0 then
			fit.Scale = math.min(1, (parent.AbsoluteSize.X - pad * 2) / width)
		end
	end
	maid.give(root.AncestryChanged:Connect(refit))

	-- countdown: one update per second
	local function runTimer(seconds)
		local deadline = os.clock() + seconds
		task.spawn(function()
			while state.alive and not state.locked do
				local left = math.max(0, math.ceil(deadline - os.clock()))
				timer.Text = Util.clock(left)
				timer.TextColor3 = if left <= 5 then Tokens.color("color.semantic.warning") else Tokens.color("color.text")
				if left <= 0 then
					break
				end
				if left <= 5 then
					Sound.play("tick")
				end
				task.wait(1)
			end
		end)
	end
	if props.duration then
		runTimer(props.duration)
	end

	function self.setVotes(id, n)
		local card = cards[id]
		if card then
			card.votes = math.max(0, n or 0)
			paintAll()
		end
	end
	function self.getChoice()
		return state.choice
	end
	-- Close voting and mark the winner (decided by the server).
	function self.lock(winnerId)
		state.locked = true
		state.winner = winnerId
		timer.Text = ""
		for _, card in pairs(cards) do
			card.controller.setEnabled(false)
		end
		paintAll()
		if winnerId and cards[winnerId] then
			Sound.play("success")
			Motion.pop(cards[winnerId].button, 1.08)
		end
	end
	function self.destroy()
		state.alive = false
		maid.clean()
		root:Destroy()
	end
	if props.parent then
		root.Parent = props.parent
		refit()
	end
	return self
end

return VotePanel
