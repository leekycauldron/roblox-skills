-- RPG HUD + inventory screen, "rpg" theme.
--
--   local ui = build(playerGui, N)   ui.openInventory()   ui.destroy()
--
-- Layout decisions (references/rpg-ui.md):
--   HUD    health / energy bars top-left (status), quest tracker under them, nothing in the centre
--   Menu   one Panel: tabs across the top, a virtualised grid, and Close in the same corner as
--          every other panel. Rarity = border colour + the rarity word; locked = dim + reason.
-- Put status above the thumbstick region on phones.

return function(parent, N)
	local Tokens, Util = N.Tokens, N.Util
	Tokens.register("rpg", N.Rpg)
	Tokens.use("rpg")
	local maid = Util.maid()
	local gui = Util.screenGui("RpgHud", "hud", parent)

	local status = Util.create("Frame", {
		Name = "Status",
		BackgroundTransparency = 1,
		Position = UDim2.fromOffset(Tokens.number("space.md", 12), Tokens.number("space.sm", 8)),
		Size = UDim2.fromOffset(220, 52),
		Parent = gui,
	})
	Util.list(status, "vertical", "xs")
	local health = N.ProgressBar.health({ current = 125, max = 125, parent = status })
	health.Instance.Size = UDim2.new(1, 0, 0, 22)
	local energy = N.ProgressBar.new({ value = 0.8, color = "color.stat.energy", label = "Energy", parent = status })
	energy.Instance.Size = UDim2.new(1, 0, 0, 16)

	local quest = N.QuestTracker.new({
		title = "Bandit Trouble",
		objectives = { { id = "bandits", text = "Defeat bandits", current = 0, goal = 5 } },
		reward = "350 coins, 300 XP",
		parent = gui,
	})
	quest.Instance.Position = UDim2.fromOffset(Tokens.number("space.md", 12), 72)

	local items = {}
	local catalog = {
		{ name = "Iron Cutlass", rarity = "common", level = 3 },
		{ name = "Marine Coat", rarity = "uncommon", equipped = true },
		{ name = "Storm Flintlock", rarity = "rare", quantity = 1 },
		{ name = "Tide Charm", rarity = "epic", isNew = true },
		{ name = "Leviathan Fang", rarity = "legendary", locked = true, lockReason = "Level 20" },
	}
	for i = 1, 60 do
		local base = catalog[(i - 1) % #catalog + 1]
		local item = table.clone(base)
		item.name = if i <= #catalog then base.name else base.name .. " " .. math.ceil(i / #catalog)
		table.insert(items, item)
	end

	local panel = N.Panel.new({ title = "Inventory", size = Vector2.new(620, 330), layer = "panel", parent = parent })
	local tabs = N.Tabs.new({
		tabs = { { id = "items", text = "Items" }, { id = "gear", text = "Equipment" }, { id = "quests", text = "Quests", badge = 1 } },
		selected = "items",
		parent = panel.Body,
	})
	local holder = Util.create("Frame", {
		Name = "GridHolder",
		BackgroundTransparency = 1,
		Position = UDim2.new(0, 0, 0, 60),
		Size = UDim2.new(1, 0, 1, -60),
		Parent = panel.Body,
	})
	local grid = N.InventoryGrid.new({
		items = items,
		cellSize = Vector2.new(96, 116),
		gap = "sm",
		emptyText = "Your bag is empty. Defeat enemies or open chests to find items.",
		parent = holder,
	})
	grid.setCapacity(#items, 80)

	local bag = N.Button.new({
		text = "Bag",
		variant = "primary",
		size = "md",
		width = 96,
		anchor = Vector2.new(1, 0),
		position = UDim2.new(1, -Tokens.number("space.md", 12), 0, Tokens.number("space.sm", 8)),
		parent = gui,
		onActivated = function()
			panel.open()
		end,
	})

	for _, c in ipairs({ health, energy, quest, tabs, grid, panel, bag }) do
		maid.give(c.destroy)
	end
	return {
		Instance = gui,
		panel = panel,
		grid = grid,
		tabs = tabs,
		openInventory = panel.open,
		closeInventory = panel.close,
		showEmpty = function()
			grid.setItems({})
		end,
		destroy = function()
			maid.clean()
			gui:Destroy()
		end,
	}
end
