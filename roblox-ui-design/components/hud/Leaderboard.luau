-- Leaderboard: a ranked table for match scores or all-time boards.
--
--   local board = Leaderboard.new({
--       title = "Top Players",
--       columns = { { id = "rank", title = "#", width = 36, align = "Center" },
--                   { id = "name", title = "Player", width = 0, align = "Left" },   -- width 0 = takes the remaining space
--                   { id = "score", title = "Score", width = 80, align = "Right" } },
--       rows = { { key = userId, values = { rank = 1, name = "Ada", score = "12.4K" }, highlight = true } },
--       maxVisible = 6, parent = hudGui,
--   })
--   board.setRows(newRows)   -- cheap: row instances are pooled and rebound
--   board.destroy()
--
-- The local player's row (highlight = true) gets a fill and a ">" marker, not
-- just a colour. With no rows an empty-state line is shown. Longer lists
-- scroll inside maxVisible rows.

local function use(name)
	local bundle = rawget(_G, "NRUI")
	if bundle and bundle[name] then
		return bundle[name]
	end
	return require(script.Parent.Parent:FindFirstChild(name, true))
end
local Tokens = use("Tokens")
local Util = use("Util")

local Leaderboard = {}

function Leaderboard.new(props)
	props = props or {}
	local maid = Util.maid()
	local columns = props.columns or { { id = "rank", title = "#", width = 36, align = "Center" }, { id = "name", title = "Player", width = 0, align = "Left" }, { id = "score", title = "Score", width = 72, align = "Right" } }
	local maxVisible = props.maxVisible or 6
	local pad = Tokens.number("space.sm", 8)
	local gap = Tokens.number("space.xxs", 2)
	local rowH = props.rowHeight or (Tokens.textSize("body") + pad * 2)
	local headH = Tokens.textSize("caption") + pad
	local titleH = if props.title then Tokens.textSize("label") + pad * 1.5 else 0
	local markerW = Tokens.textSize("body")
	local listH = maxVisible * rowH + (maxVisible - 1) * gap

	local fixed = markerW
	for _, column in ipairs(columns) do
		fixed += column.width or 0
	end

	local root = Util.create("Frame", {
		Name = props.name or "Leaderboard",
		AnchorPoint = props.anchor or Vector2.zero,
		Position = props.position or UDim2.new(),
		Size = props.frameSize or UDim2.fromOffset(props.width or 260, titleH + headH + listH + pad * 2),
		BackgroundColor3 = Tokens.color("color.surface"),
		BackgroundTransparency = props.backgroundTransparency or 0,
		BorderSizePixel = 0,
	})
	Util.corner(root, "md")
	Util.outline(root)

	if props.title then
		local title = Util.text({ name = "Title", text = props.title, role = "display", size = "label", align = "Left", truncate = true })
		title.Position = UDim2.fromOffset(pad * 1.5, pad / 2)
		title.Size = UDim2.new(1, -pad * 3, 0, titleH)
		title.Parent = root
	end

	-- lay cells out left to right; a width of 0 takes whatever is left
	local function buildCells(parent, isHeader)
		local cells = {}
		local x = markerW
		for _, column in ipairs(columns) do
			local cell = Util.text({
				name = "Cell_" .. column.id,
				text = if isHeader then (column.title or "") else "",
				role = if isHeader then "strong" else "body",
				size = if isHeader then "caption" else "body",
				color = if isHeader then "color.textMuted" else "color.text",
				align = column.align or "Left",
				truncate = true,
				stroke = false,
			})
			local flexible = (column.width or 0) == 0
			cell.Position = UDim2.fromOffset(x or 0, 0)
			cell.Size = if flexible then UDim2.new(1, -fixed, 1, 0) else UDim2.new(0, column.width, 1, 0)
			if flexible then
				-- later fixed columns sit to the right of the flexible one
				x = nil
			elseif x == nil then
				cell.AnchorPoint = Vector2.new(1, 0)
			else
				x += column.width
			end
			cell.Parent = parent
			cells[column.id] = cell
		end
		-- right-anchored columns: place them from the right edge inwards
		local right = 0
		for i = #columns, 1, -1 do
			local cell = cells[columns[i].id]
			if (columns[i].width or 0) == 0 then
				break
			end
			if cell.AnchorPoint.X == 1 then
				cell.Position = UDim2.new(1, -right, 0, 0)
				right += columns[i].width
			end
		end
		return cells
	end

	local header = Util.create("Frame", { Name = "Header", Position = UDim2.fromOffset(pad, titleH + pad / 2), Size = UDim2.new(1, -pad * 2, 0, headH), BackgroundTransparency = 1, Parent = root })
	buildCells(header, true)

	local list = Util.create("ScrollingFrame", {
		Name = "Rows",
		Position = UDim2.fromOffset(pad, titleH + headH + pad),
		Size = UDim2.new(1, -pad * 2, 0, listH),
		BackgroundTransparency = 1,
		BorderSizePixel = 0,
		CanvasSize = UDim2.new(),
		AutomaticCanvasSize = Enum.AutomaticSize.Y,
		ScrollingDirection = Enum.ScrollingDirection.Y,
		ScrollBarThickness = 4,
		Parent = root,
	})
	Util.list(list, "vertical", gap)

	local empty = Util.text({ name = "Empty", text = props.emptyText or "No scores yet.", size = "body", color = "color.textMuted", wrap = true })
	empty.Position = list.Position
	empty.Size = UDim2.new(1, -pad * 2, 0, rowH * 2)
	empty.Visible = false
	empty.Parent = root

	local pool = {} -- row instances, reused across setRows calls

	local function acquire(index)
		local entry = pool[index]
		if entry then
			return entry
		end
		local frame = Util.create("Frame", { Name = "Row" .. index, Size = UDim2.new(1, 0, 0, rowH), BorderSizePixel = 0, LayoutOrder = index, Parent = list })
		Util.corner(frame, "sm")
		local marker = Util.text({ name = "Marker", text = ">", role = "strong", size = "body", color = "color.accent", stroke = false })
		marker.Size = UDim2.new(0, markerW, 1, 0)
		marker.Parent = frame
		entry = { frame = frame, marker = marker, cells = buildCells(frame, false) }
		pool[index] = entry
		return entry
	end

	local self = { Instance = root }

	function self.setRows(rows)
		rows = rows or {}
		for index, row in ipairs(rows) do
			local entry = acquire(index)
			local highlight = row.highlight == true
			entry.frame.Visible = true
			entry.frame.BackgroundColor3 = if highlight then Tokens.color("color.surfaceRaised") else Tokens.color("color.surfaceSunken")
			entry.frame.BackgroundTransparency = if highlight then 0 else (if index % 2 == 0 then 0.4 else 1)
			entry.marker.Visible = highlight
			entry.frame:SetAttribute("Key", if row.key ~= nil then tostring(row.key) else nil)
			for _, column in ipairs(columns) do
				local value = row.values and row.values[column.id]
				local cell = entry.cells[column.id]
				local text = if value == nil then "" else tostring(value)
				if cell.Text ~= text then
					cell.Text = text
				end
				cell.FontFace = Tokens.font(if highlight then "strong" else "body")
			end
		end
		for index = #rows + 1, #pool do
			pool[index].frame.Visible = false
		end
		empty.Visible = #rows == 0
		list.ScrollBarThickness = if #rows > maxVisible then 4 else 0
	end

	maid.give(Tokens.onChanged(function()
		root.BackgroundColor3 = Tokens.color("color.surface")
	end))

	function self.destroy()
		maid.clean()
		root:Destroy()
	end

	self.setRows(props.rows)
	if props.parent then
		root.Parent = props.parent
	end
	return self
end

return Leaderboard
