-- InventoryGrid: a virtualised, scrolling grid of ItemCards.
--
--   local grid = InventoryGrid.new({
--       items = inventory,                       -- array of item tables (see ItemCard props)
--       cellSize = Vector2.new(88, 104), gap = "sm",
--       emptyText = "No pets yet", emptyActionText = "Open the egg shop", onEmptyAction = openShop,
--       onItemActivated = function(item, index) … end,
--       parent = panelBody,
--   })
--   grid.setItems(newInventory)   grid.refresh()   grid.setCapacity(48, 50)
--
-- This is the fix for the audit finding perf.unvirtualized_list: no matter how
-- many items there are, only (visible rows + 2) x columns cards exist. They are
-- repositioned and rebound when the scroll position crosses a row boundary, and
-- the canvas height is set from the item count, so the scrollbar stays honest.
-- An empty inventory shows an explicit empty state instead of a blank box.

local function use(name)
	local bundle = rawget(_G, "NRUI")
	if bundle and bundle[name] then
		return bundle[name]
	end
	return require(script.Parent.Parent:FindFirstChild(name, true))
end
local Tokens = use("Tokens")
local Util = use("Util")
local ItemCard = use("ItemCard")

local InventoryGrid = {}

function InventoryGrid.new(props)
	props = props or {}
	local maid = Util.maid()
	local cell = props.cellSize or Vector2.new(88, 104)
	local gap = if type(props.gap) == "number" then props.gap else Tokens.number("space." .. (props.gap or "sm"), 8)
	local pad = Tokens.number("space.sm", 8)
	local items = props.items or {}

	local root = Util.create("Frame", {
		Name = props.name or "InventoryGrid",
		BackgroundTransparency = 1,
		Size = props.frameSize or UDim2.fromScale(1, 1),
		LayoutOrder = props.layoutOrder or 0,
	})
	local scroll = Util.create("ScrollingFrame", {
		Name = "Scroll",
		BackgroundColor3 = Tokens.color("color.surfaceSunken"),
		BorderSizePixel = 0,
		Size = UDim2.fromScale(1, 1),
		CanvasSize = UDim2.new(),
		ScrollingDirection = Enum.ScrollingDirection.Y,
		ScrollBarThickness = 6,
		ScrollBarImageColor3 = Tokens.color("color.textMuted"),
		Parent = root,
	})
	Util.corner(scroll, "md")

	-- empty state
	local empty = Util.create("Frame", { Name = "EmptyState", BackgroundTransparency = 1, Size = UDim2.fromScale(1, 1), Visible = false, Parent = root })
	Util.list(empty, "vertical", "md", { HorizontalAlignment = Enum.HorizontalAlignment.Center, VerticalAlignment = Enum.VerticalAlignment.Center })
	Util.padding(empty, "lg")
	local emptyLabel = Util.text({ name = "Message", text = props.emptyText or "Nothing here yet", size = "label", color = "color.textMuted", wrap = true, auto = "Y", frameSize = UDim2.new(1, 0, 0, 0) })
	emptyLabel.LayoutOrder = 1
	emptyLabel.Parent = empty
	if props.emptyActionText and props.onEmptyAction then
		local Button = use("Button")
		local action = Button.new({ text = props.emptyActionText, variant = "primary", layoutOrder = 2, onActivated = props.onEmptyAction, parent = empty })
		maid.give(action.destroy)
	end

	local capacity = Util.text({ name = "Capacity", text = "", role = "strong", size = "caption", stroke = true, auto = "XY" })
	capacity.AnchorPoint = Vector2.new(1, 1)
	capacity.Position = UDim2.new(1, -pad, 1, -pad)
	capacity.ZIndex = 5
	capacity.Visible = false
	capacity.Parent = root

	local pool = {} -- array of { card, index }
	local columns, firstRow = 1, -1
	local self = { Instance = root, Scroll = scroll }

	local function columnsFor(width)
		if props.columns then
			return props.columns
		end
		return math.max(1, math.floor((width - pad * 2 + gap) / (cell.X + gap)))
	end

	local function bind(entry, index)
		local item = items[index]
		entry.index = index
		local card = entry.card
		if not item then
			card.Instance.Visible = false
			return
		end
		local col = (index - 1) % columns
		local row = math.floor((index - 1) / columns)
		card.Instance.Position = UDim2.fromOffset(pad + col * (cell.X + gap), pad + row * (cell.Y + gap))
		card.Instance.Visible = true
		if props.renderItem then
			props.renderItem(item, card, index)
		else
			card.update(item)
		end
	end

	local function layout(force)
		local width, height = scroll.AbsoluteSize.X, scroll.AbsoluteSize.Y
		if width <= 0 or height <= 0 then
			return
		end
		local newColumns = columnsFor(width - scroll.ScrollBarThickness)
		local rows = math.ceil(#items / newColumns)
		scroll.CanvasSize = UDim2.fromOffset(0, pad * 2 + rows * cell.Y + math.max(0, rows - 1) * gap)
		local visibleRows = math.ceil(height / (cell.Y + gap)) + 2
		local needed = math.min(#items, visibleRows * newColumns)
		while #pool < needed do
			local entry = { index = 0 }
			entry.card = ItemCard.new({
				frameSize = UDim2.fromOffset(cell.X, cell.Y),
				parent = scroll,
				onActivated = function()
					if props.onItemActivated and items[entry.index] then
						props.onItemActivated(items[entry.index], entry.index)
					end
				end,
			})
			table.insert(pool, entry)
		end
		while #pool > math.max(needed, 0) do
			table.remove(pool).card.destroy()
		end
		local row = math.max(0, math.floor((scroll.CanvasPosition.Y - pad) / (cell.Y + gap)))
		if not force and row == firstRow and newColumns == columns then
			return -- still inside the same row: nothing to rebind
		end
		columns, firstRow = newColumns, row
		local start = row * columns + 1
		for i, entry in ipairs(pool) do
			bind(entry, start + i - 1)
		end
	end

	local function refreshEmpty()
		local isEmpty = #items == 0
		empty.Visible = isEmpty
		scroll.Visible = not isEmpty
	end

	function self.setItems(newItems)
		items = newItems or {}
		refreshEmpty()
		layout(true)
	end
	-- Re-read the current items (after quantities / equipped flags changed).
	function self.refresh()
		refreshEmpty()
		layout(true)
	end
	function self.setCapacity(used, max)
		capacity.Visible = used ~= nil and max ~= nil
		if capacity.Visible then
			local full = used >= max
			capacity.Text = string.format("%d / %d%s", used, max, if full then "  FULL" else "")
			capacity.TextColor3 = Tokens.color(if full then "color.semantic.danger" else "color.text")
		end
	end
	function self.scrollTo(index)
		local row = math.floor((index - 1) / columns)
		scroll.CanvasPosition = Vector2.new(0, row * (cell.Y + gap))
	end
	function self.poolSize()
		return #pool
	end
	function self.destroy()
		for _, entry in ipairs(pool) do
			entry.card.destroy()
		end
		table.clear(pool)
		maid.clean()
		root:Destroy()
	end

	maid.give(scroll:GetPropertyChangedSignal("CanvasPosition"):Connect(function()
		layout(false)
	end))
	maid.give(scroll:GetPropertyChangedSignal("AbsoluteSize"):Connect(function()
		layout(true)
	end))
	maid.give(Tokens.onChanged(function()
		scroll.BackgroundColor3 = Tokens.color("color.surfaceSunken")
	end))
	if props.parent then
		root.Parent = props.parent
	end
	refreshEmpty()
	layout(true)
	if props.capacity then
		self.setCapacity(#items, props.capacity)
	end
	return self
end

return InventoryGrid
