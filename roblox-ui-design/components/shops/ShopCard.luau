-- ShopCard: one purchasable thing, stated plainly.
--
--   local card = ShopCard.new({
--       title = "Starter Pack", description = "A head start for new players.",
--       contents = { "500 coins", "1 rare egg" }, kind = "consumable",   -- permanent | consumable | subscription | random
--       price = nil, currency = "robux",          -- nil price = still loading; never show a guess
--       limit = "One per account", badge = "Starter pack",
--       odds = nil,                                -- REQUIRED for kind = "random": { { name, percent, rarity? }, … }
--       onBuy = function() … end, parent = list,
--   })
--   card.setPrice(199)   card.setOwned(true)   card.setBusy(true)
--
-- The card always shows what you get, what it costs, and whether it is permanent
-- or used up. Owned items say "Owned" instead of offering a second purchase.
-- Random items show every outcome and its percentage before the buy button can
-- be used; a random item with no odds renders an error instead of a buy button.

local function use(name)
	local bundle = rawget(_G, "NRUI")
	if bundle and bundle[name] then
		return bundle[name]
	end
	return require(script.Parent.Parent:FindFirstChild(name, true))
end
local Tokens = use("Tokens")
local Util = use("Util")
local Button = use("Button")

local ShopCard = {}

ShopCard.KIND_TEXT = {
	permanent = "Permanent • yours forever",
	consumable = "Consumable • used up, can be bought again",
	subscription = "Subscription • renews until cancelled",
	random = "Random item • see Details for the odds",
}

-- Enough decimals that small chances are not rounded to 0%.
local function percentText(p)
	if p >= 10 then
		return string.format("%.1f%%", p)
	elseif p >= 1 then
		return string.format("%.2f%%", p)
	end
	return string.format("%.4g%%", p)
end
ShopCard.percentText = percentText

function ShopCard.new(props)
	props = props or {}
	local maid = Util.maid()
	local kind = props.kind or "permanent"
	local width = props.width or 260
	local state = { price = props.price, owned = props.owned or false, busy = false, restricted = nil, oddsOpen = false }
	local oddsMissing = kind == "random" and (props.odds == nil or #props.odds == 0)

	local root = Util.create("Frame", {
		Name = props.name or "ShopCard",
		BackgroundColor3 = Tokens.color("color.surfaceRaised"),
		BorderSizePixel = 0,
		AutomaticSize = Enum.AutomaticSize.Y,
		Size = props.frameSize or UDim2.fromOffset(width, 0),
		LayoutOrder = props.layoutOrder or 0,
	})
	Util.corner(root, "lg")
	Util.outline(root)
	Util.padding(root, "md")
	Util.list(root, "vertical", "sm", { HorizontalAlignment = Enum.HorizontalAlignment.Center })

	local order = 0
	local function line(opts)
		order += 1
		opts.align = opts.align or "Left"
		opts.wrap = true
		opts.auto = "Y"
		opts.frameSize = UDim2.new(1, 0, 0, 0)
		local label = Util.text(opts)
		label.LayoutOrder = order
		label.Parent = root
		return label
	end

	if props.badge then
		line({ name = "Badge", text = string.upper(props.badge), role = "strong", size = "caption", color = "color.accent" })
	end
	if props.icon then
		order += 1
		Util.create("ImageLabel", { Name = "Icon", BackgroundTransparency = 1, Image = props.icon, Size = UDim2.fromOffset(Tokens.number("icon.size.lg", 40) * 2, Tokens.number("icon.size.lg", 40) * 2), ScaleType = Enum.ScaleType.Fit, LayoutOrder = order, Parent = root })
	end
	line({ name = "Title", text = props.title or "", role = "display", size = "title" })
	if props.description then
		line({ name = "Description", text = props.description, size = "body", color = "color.textMuted" })
	end
	if props.contents and #props.contents > 0 then
		local rows = {}
		for _, item in ipairs(props.contents) do
			table.insert(rows, "• " .. item)
		end
		line({ name = "Contents", text = "You get:\n" .. table.concat(rows, "\n"), size = "body" })
	end
	line({ name = "Kind", text = ShopCard.KIND_TEXT[kind] or kind, size = "caption", color = "color.textMuted" })
	if props.limit then
		line({ name = "Limit", text = props.limit, size = "caption", color = "color.textMuted" })
	end

	-- odds table (random items)
	local oddsTable, detailsButton, notice = nil, nil, nil
	if kind == "random" and not oddsMissing then
		order += 1
		detailsButton = Button.new({ name = "Details", text = "Details", variant = "secondary", size = "sm", layoutOrder = order, parent = root })
		maid.give(detailsButton.destroy)
		local total, rows = 0, {}
		for _, o in ipairs(props.odds) do
			total += o.percent
			table.insert(rows, string.format("%s  —  %s%s", percentText(o.percent), o.name, if o.rarity then " (" .. o.rarity .. ")" else ""))
		end
		table.insert(rows, string.format("Total: %s", percentText(total)))
		oddsTable = line({ name = "Odds", text = "Chances:\n" .. table.concat(rows, "\n"), size = "caption" })
		oddsTable.Visible = false
	end
	-- notices use the normal text colour plus a "!" marker: coloured text on a
	-- coloured card fails contrast, and colour alone should not carry the warning
	notice = line({ name = "Notice", text = "", size = "caption", color = "color.text" })
	notice.Visible = false

	order += 1
	local buy = Button.new({
		name = "Buy",
		text = "…",
		variant = if props.currency == "robux" or props.currency == nil then "premium" else "primary",
		size = "md",
		frameSize = UDim2.new(1, 0, 0, Tokens.number("button.height.md", 48)),
		layoutOrder = order,
		sound = "click",
		onActivated = function()
			if props.onBuy and state.price ~= nil and not state.owned and not state.busy then
				props.onBuy()
			end
		end,
		parent = root,
	})
	maid.give(buy.destroy)

	local function priceText()
		if props.currency == "robux" or props.currency == nil then
			return "R$ " .. Util.commas(state.price)
		end
		return Util.commas(state.price) .. " " .. props.currency
	end

	local function paint()
		if oddsMissing then
			buy.Instance.Visible = false
			notice.Visible = true
			notice.Text = "! Unavailable: the chances for this random item have not been provided."
			return
		end
		if state.restricted then
			buy.Instance.Visible = false
			notice.Visible = true
			notice.Text = "! " .. state.restricted
			return
		end
		notice.Visible = false
		buy.Instance.Visible = true
		if state.owned then
			buy.setText("Owned")
			buy.setLoading(false)
			buy.setDisabled(true)
		elseif state.price == nil then
			buy.setText("Loading price…")
			buy.setDisabled(true)
		else
			buy.setText(priceText())
			buy.setDisabled(false)
			buy.setLoading(state.busy)
		end
	end

	local self = { Instance = root, BuyButton = buy, kind = kind }
	function self.setPrice(price)
		state.price = price
		paint()
	end
	function self.setOwned(owned)
		state.owned = owned
		paint()
	end
	function self.setBusy(busy)
		state.busy = busy
		paint()
	end
	-- Hide the buy button and explain why (e.g. paid random items restricted for this player).
	function self.setRestricted(message)
		state.restricted = message
		paint()
	end
	function self.setPriceError(message)
		state.price = nil
		notice.Visible = true
		notice.Text = "! " .. (message or "Could not load the price. Try again later.")
		buy.setText("Unavailable")
		buy.setDisabled(true)
	end
	function self.showOdds(open)
		if oddsTable then
			state.oddsOpen = open
			oddsTable.Visible = open
			detailsButton.setText(if open then "Hide details" else "Details")
		end
	end
	function self.destroy()
		maid.clean()
		root:Destroy()
	end
	if detailsButton then
		local toggle = detailsButton.Instance.Activated:Connect(function()
			self.showOdds(not state.oddsOpen)
			if props.onDetails then
				props.onDetails(state.oddsOpen)
			end
		end)
		maid.give(toggle)
	end
	maid.give(Tokens.onChanged(function()
		root.BackgroundColor3 = Tokens.color("color.surfaceRaised")
	end))
	paint()
	if props.parent then
		root.Parent = props.parent
	end
	return self
end

return ShopCard
