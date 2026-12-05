-- Component gallery / smoke test. Builds every component into one ScreenGui per
-- page so they can be rendered, screenshotted and audited.
--
--   local Gallery = loadstring(HttpService:GetAsync("http://127.0.0.1:8765/file/tests/studio/component_gallery.luau", true))()
--   return Gallery.build(game.StarterGui, "simulator", "controls")   -- page: controls | hud | cards | overlays
--   return Gallery.smoke("simulator")                                -- construct + exercise + destroy everything, unparented
--   Gallery.destroy(game.StarterGui)
--
-- Requires the full bundle (components included) on _G.NRUI.

local Gallery = {}
local NAME = "_NRUI_Gallery"

local function nrui()
	local NRUI = rawget(_G, "NRUI")
	assert(NRUI and NRUI.Button, "load the full NRUI bundle (without ?only=audits) first")
	return NRUI
end

local function useTheme(NRUI, theme)
	NRUI.Tokens.register("simulator", NRUI.Simulator)
	NRUI.Tokens.register("competitive", NRUI.Competitive)
	NRUI.Tokens.register("rpg", NRUI.Rpg)
	NRUI.Tokens.use(theme or "simulator")
end

local ITEMS = {
	{ name = "Twig Sword", rarity = "common", quantity = 3 },
	{ name = "Moss Shield", rarity = "uncommon", level = 4 },
	{ name = "Frost Wand", rarity = "rare", equipped = true },
	{ name = "Void Cape", rarity = "epic", new = true },
	{ name = "Sun Crown", rarity = "legendary", locked = true, lockReason = "Reach level 20" },
	{ name = "Star Egg", rarity = "mythic", quantity = 1 },
}

-- name -> function(NRUI, parent) returning the component (or a list of them)
Gallery.cases = {
	Button = function(N, p)
		local out = {}
		for i, v in ipairs({ "primary", "secondary", "danger", "accent", "ghost" }) do
			table.insert(out, N.Button.new({ text = string.upper(v), variant = v, parent = p, layoutOrder = i }))
		end
		local off = N.Button.new({ text = "OFF", parent = p, layoutOrder = 6 })
		off.setDisabled(true)
		local busy = N.Button.new({ text = "BUSY", parent = p, layoutOrder = 7 })
		busy.setLoading(true)
		local sel = N.Button.new({ text = "PICKED", variant = "secondary", parent = p, layoutOrder = 8 })
		sel.setSelected(true)
		return out
	end,
	Toggle = function(N, p)
		return { N.Toggle.new({ value = true, label = "Music", parent = p }), N.Toggle.new({ value = false, label = "Hints", parent = p, disabled = true }) }
	end,
	Slider = function(N, p)
		return N.Slider.new({ min = 0, max = 100, step = 5, value = 60, parent = p })
	end,
	Tabs = function(N, p)
		local t = N.Tabs.new({ tabs = { { id = "a", text = "Featured" }, { id = "b", text = "Pets", badge = 2 }, { id = "c", text = "Boosts" } }, selected = "a", parent = p })
		return t
	end,
	Dropdown = function(N, p)
		return N.Dropdown.new({ options = { { id = "low", text = "Low" }, { id = "med", text = "Medium" }, { id = "high", text = "High" } }, value = "med", parent = p })
	end,
	ProgressBar = function(N, p)
		local bar = N.ProgressBar.new({ value = 0.65, label = "XP", showValue = true, parent = p })
		local hp = N.ProgressBar.health({ current = 22, max = 100, parent = p })
		return { bar, hp }
	end,
	Cooldown = function(N, p)
		local c = N.Cooldown.new({ keyLabel = "Q", size = 64, parent = p })
		c.start(8)
		local ready = N.Cooldown.new({ keyLabel = "E", size = 64, parent = p })
		return { c, ready }
	end,
	CurrencyDisplay = function(N, p)
		local coins = N.CurrencyDisplay.new({ currency = "coins", amount = 12400, chip = true, parent = p })
		local gems = N.CurrencyDisplay.new({ currency = "gems", amount = 310, parent = p, onAdd = function() end })
		coins.set(15900, { animate = false })
		return { coins, gems }
	end,
	QuestTracker = function(N, p)
		local q = N.QuestTracker.new({
			title = "Getting started",
			objectives = { { id = "a", text = "Hatch 3 eggs", current = 1, goal = 3 }, { id = "b", text = "Open the shop", current = 1, goal = 1, done = true } },
			reward = "250 coins",
			parent = p,
		})
		q.setProgress("a", 2)
		return q
	end,
	Leaderboard = function(N, p)
		local lb = N.Leaderboard.new({
			title = "Top players",
			columns = { { id = "rank", title = "#", width = 40 }, { id = "name", title = "Player" }, { id = "score", title = "Coins", width = 90, align = "Right" } },
			rows = { { key = "1", values = { rank = "1", name = "Nova", score = "9.2M" } }, { key = "2", values = { rank = "2", name = "You", score = "4.1M" }, highlight = true } },
			maxVisible = 5,
			parent = p,
		})
		return lb
	end,
	VotePanel = function(N, p)
		local v = N.VotePanel.new({ options = { { id = "a", title = "Harbor", votes = 3 }, { id = "b", title = "Canyon", votes = 5 } }, duration = 20, onVote = function() end, parent = p })
		return v
	end,
	ItemCard = function(N, p)
		local out = {}
		for i, item in ipairs(ITEMS) do
			local props = table.clone(item)
			props.parent = p
			props.layoutOrder = i
			table.insert(out, N.ItemCard.new(props))
		end
		table.insert(out, N.ItemCard.character({ name = "Ranger", role = "Long range", owned = true, rarity = "rare", parent = p, layoutOrder = 20 }))
		return out
	end,
	InventoryGrid = function(N, p)
		local many = {}
		for i = 1, 240 do
			local base = ITEMS[(i - 1) % #ITEMS + 1]
			table.insert(many, { name = base.name .. " " .. i, rarity = base.rarity })
		end
		local grid = N.InventoryGrid.new({ items = many, cellSize = Vector2.new(96, 112), parent = p, emptyText = "Nothing here yet" })
		local empty = N.InventoryGrid.new({ items = {}, cellSize = Vector2.new(96, 112), parent = p, emptyText = "No pets yet. Hatch an egg to get one!", emptyActionText = "Go to eggs", onEmptyAction = function() end })
		return { grid, empty }
	end,
	ShopCard = function(N, p)
		local pass = N.ShopCard.new({ title = "2x Coins", description = "Doubles every coin you earn.", contents = { "2x coins, forever" }, kind = "permanent", price = 199, currency = "robux", parent = p, onBuy = function() end })
		local owned = N.ShopCard.new({ title = "VIP", contents = { "VIP chat tag", "Daily gem bonus" }, kind = "permanent", price = 399, currency = "robux", owned = true, parent = p })
		local pack = N.ShopCard.new({ title = "Coin Pack", contents = { "5,000 coins" }, kind = "consumable", price = nil, currency = "robux", parent = p, onBuy = function() end })
		local egg = N.ShopCard.new({
			title = "Royal Egg",
			contents = { "1 random pet" },
			kind = "random",
			price = 90,
			currency = "robux",
			odds = { { name = "Fox", percent = 60, rarity = "common" }, { name = "Owl", percent = 30, rarity = "rare" }, { name = "Dragon", percent = 9.5, rarity = "epic" }, { name = "Phoenix", percent = 0.5, rarity = "mythic" } },
			parent = p,
			onBuy = function() end,
		})
		local bad = N.ShopCard.new({ title = "Mystery Box", contents = { "???" }, kind = "random", price = 50, currency = "robux", parent = p })
		return { pass, owned, pack, egg, bad }
	end,
}

-- Overlays and logic modules: constructed by Gallery.smoke (not laid out on a page).
Gallery.cases.Toasts = function(N, p)
	local t = N.Toasts.new({ parent = p, maxVisible = 2 })
	t.push({ text = "Saved", kind = "success" })
	t.push({ text = "Saved", kind = "success" })
	t.push({ text = "Not enough coins", kind = "error" })
	t.push("Queued message")
	return t
end
Gallery.cases.Panel = function(N, p)
	local panel = N.Panel.new({ title = "Shop", size = Vector2.new(520, 320), parent = p })
	panel.open()
	panel.close()
	return panel
end
Gallery.cases.Dialog = function(N, p)
	local d = N.Dialog.new({ title = "Buy 2x Coins?", message = "This is permanent.", confirmText = "Buy", cancelText = "Cancel", details = { { label = "Price", value = "199" } }, parent = p })
	d.open()
	d.setBusy(true)
	d.close()
	return d
end
Gallery.cases.Tooltip = function(N, p)
	local target = Instance.new("TextButton")
	target.Parent = p
	local detach = N.Tooltip.attach(target, { title = "Frost Wand", text = "Slows enemies." })
	return { destroy = detach }
end
Gallery.cases.SettingsMenu = function(N, p)
	local menu = N.SettingsMenu.new({ sections = { N.SettingsMenu.accessibilityDefaults() }, onChanged = function() end, parent = p })
	return menu
end
Gallery.cases.LoadingScreen = function(N, p)
	local s = N.LoadingScreen.new({ title = "Loading", tip = "Tip: pets follow you.", parent = p })
	s.setProgress(0.4, "Loading map")
	return s
end
Gallery.cases.ResultScreen = function(N, p)
	return N.ResultScreen.new({ outcome = "victory", stats = { { label = "Eliminations", value = 7 } }, rewards = { { text = "250 coins" } }, actions = { { text = "Play again", variant = "primary", onActivated = function() end } }, parent = p })
end
Gallery.cases.RewardPopup = function(N, p)
	local handle = N.RewardPopup.show({ title = "Daily Reward", items = { { name = "Coins", amount = 500 }, { name = "Storm Egg", rarity = "legendary" } }, parent = p })
	assert(handle and handle.destroy, "the first popup must return a handle")
	local queued = N.RewardPopup.show({ title = "Second", items = { { name = "Gems", amount = 5 } }, parent = p })
	assert(queued == nil, "a second popup must queue, not stack")
	return { destroy = N.RewardPopup.clear }
end
Gallery.cases.AbilityControls = function(N, p)
	local gui = Instance.new("ScreenGui")
	gui.Parent = p
	local c = N.AbilityControls.new({ abilities = { { id = "dash", label = "Dash", key = "Q", primary = true }, { id = "heal", label = "Heal", key = "E" } }, onActivated = function() end, parent = gui })
	c.startCooldown("dash", 3)
	return c
end
Gallery.cases.Feedback = function(N, p)
	local target = Instance.new("Frame")
	target.Parent = p
	N.Feedback.error(target, "Not enough coins")
	N.Feedback.success(target)
	N.Feedback.floatText(p, "+250", Vector2.new(10, 10), "color.currency.coins")
	return { destroy = function() end }
end
Gallery.cases.PurchaseFlow = function(N, p)
	-- logic only; marketplace calls need real ids and are not exercised here
	local result = N.PurchaseFlow.softCurrency({ price = 250, balance = 100 })
	assert(result == "insufficient", "softCurrency should refuse when the balance is too low, got " .. tostring(result))
	return { destroy = function() end }
end

-- which page each case renders on
Gallery.pages = {
	controls = { "Button", "Toggle", "Slider", "Tabs", "Dropdown" },
	hud = { "CurrencyDisplay", "ProgressBar", "Cooldown", "QuestTracker", "Leaderboard", "VotePanel" },
	cards = { "ItemCard", "ShopCard" },
	grid = { "InventoryGrid" },
}

function Gallery.destroy(parent)
	local n = 0
	for _, child in ipairs(parent:GetChildren()) do
		if child.Name == NAME then
			child:Destroy()
			n += 1
		end
	end
	return n
end

function Gallery.build(parent, theme, page)
	local N = nrui()
	useTheme(N, theme)
	Gallery.destroy(parent)
	local gui = Instance.new("ScreenGui")
	gui.Name = NAME
	gui.ZIndexBehavior = Enum.ZIndexBehavior.Sibling
	gui.DisplayOrder = 10
	local scroll = Instance.new("ScrollingFrame")
	scroll.Name = "Page"
	scroll.Size = UDim2.fromScale(1, 1)
	scroll.BackgroundColor3 = N.Tokens.color("color.surfaceSunken")
	scroll.BorderSizePixel = 0
	scroll.CanvasSize = UDim2.new()
	scroll.AutomaticCanvasSize = Enum.AutomaticSize.Y
	scroll.ScrollBarThickness = 6
	scroll.Parent = gui
	local list = Instance.new("UIListLayout")
	list.Padding = UDim.new(0, 12)
	list.SortOrder = Enum.SortOrder.LayoutOrder
	list.Parent = scroll
	local pad = Instance.new("UIPadding")
	pad.PaddingTop = UDim.new(0, 12)
	pad.PaddingLeft = UDim.new(0, 60)
	pad.PaddingRight = UDim.new(0, 60)
	pad.PaddingBottom = UDim.new(0, 12)
	pad.Parent = scroll

	local errors = {}
	for order, name in ipairs(Gallery.pages[page or "controls"]) do
		local row = Instance.new("Frame")
		row.Name = name
		row.BackgroundTransparency = 1
		row.Size = UDim2.new(1, 0, 0, 0)
		row.AutomaticSize = Enum.AutomaticSize.Y
		row.LayoutOrder = order
		row.Parent = scroll
		local flow = Instance.new("UIListLayout")
		flow.FillDirection = Enum.FillDirection.Horizontal
		flow.Wraps = true
		flow.Padding = UDim.new(0, 12)
		flow.SortOrder = Enum.SortOrder.LayoutOrder
		flow.VerticalAlignment = Enum.VerticalAlignment.Center
		flow.Parent = row
		local ok, err = pcall(Gallery.cases[name], N, row)
		if not ok then
			errors[name] = tostring(err)
		end
	end
	gui.Parent = parent
	return { page = page or "controls", theme = theme or "simulator", errors = errors }
end

-- Construct every case unparented, then destroy it. Returns name -> "ok" | error.
function Gallery.smoke(theme)
	local N = nrui()
	useTheme(N, theme)
	local results, failed = {}, 0
	for name, case in pairs(Gallery.cases) do
		local holder = Instance.new("Frame")
		local ok, out = pcall(case, N, holder)
		if ok then
			-- a case returns one component (has destroy) or an array of them
			local list = if type(out) == "table" and out.destroy == nil then out else { out }
			for _, c in ipairs(list) do
				local okd, errd = pcall(function()
					c.destroy()
				end)
				if not okd then
					ok, out = false, "destroy: " .. tostring(errd)
				end
			end
		end
		results[name] = if ok then "ok" else tostring(out)
		if not ok then
			failed += 1
		end
		holder:Destroy()
	end
	return { theme = theme or "simulator", failed = failed, results = results }
end

return Gallery
