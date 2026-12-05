--[[ Chunky lobby and shop demo. Compose the screen from Chunky components.

Layout recipe (667x375 canvas, scaled by Chunky.screen): left column 170 wide, right rail 52 wide, the window
fills the space between them (so it never collides on 16:9 or 19.5:9 screens).

Preview in Studio Edit mode (nothing saved): install the kit with the paste recipe in references/house-style-chunky.md,
then run this file's function with (C, game:GetService("StarterGui")) and destroy StarterGui.ChunkyDemo afterwards.
In a game: require the vendored Chunky module and call demo(C) from a LocalScript.
]]
return function(C, parent: Instance?)
	local gui, root = C.screen({ name = "ChunkyDemo", parent = parent })
	local LEFT, RAIL, M = 170, 52, 10

	-- left column: logo, level, PLAY!, two menu buttons, daily reward banner
	C.text({ parent = root, text = "SKATE RUSH", role = "hero", color = "#FFC233", textSize = 30, xAlign = Enum.TextXAlignment.Left, size = UDim2.fromOffset(LEFT, 40), position = UDim2.fromOffset(M, 30) })
	C.levelBadge({ parent = root, level = 1, size = 36, position = UDim2.fromOffset(M, 78) })
	C.text({ parent = root, text = "Level 1 ` 0 / 50 XP", role = "caption", xAlign = Enum.TextXAlignment.Left, size = UDim2.fromOffset(124, 18), position = UDim2.fromOffset(M + 44, 78) })
	C.progressBar({ parent = root, value = 0.06, size = UDim2.fromOffset(118, 10), position = UDim2.fromOffset(M + 44, 100) })
	C.cta({ parent = root, text = "PLAY!", size = Vector2.new(LEFT, 64), position = UDim2.fromOffset(M, 130) })
	C.button({ parent = root, text = "LOCKER", icon = "⛸", iconSize = 18, variant = "blue", role = "label", size = Vector2.new(83, 44), position = UDim2.fromOffset(M, 206) })
	C.button({ parent = root, text = "SHOP", icon = "🛒", iconSize = 18, variant = "red", role = "label", size = Vector2.new(83, 44), position = UDim2.fromOffset(M + 87, 206) })
	C.banner({ parent = root, variant = "green", icon = "🎁", iconSize = 28, headline = "Daily reward!", headlineSize = 17, sub = "Tap to claim", size = Vector2.new(LEFT, 54), position = UDim2.fromOffset(M, 262) })

	-- shop window fills the gap between the left column and the right rail
	local win = C.window({
		parent = root,
		title = "Pro Shop",
		currency = 100,
		onClose = function() end,
		size = UDim2.new(1, -(LEFT + RAIL + 4 * M), 1, -2 * M),
		position = UDim2.new(0, LEFT + 2 * M, 0.5, 0),
		anchor = Vector2.new(0, 0.5),
	})
	C.tabs({ parent = win.Body, items = { "Skates", "Trails", "Gliders", "Robux" } })
	local grid = C.grid({ parent = win.Body, columns = 3, cellHeight = 172, top = 50 })
	local items = {
		{ "Frost Gliders", "common", "equipped", "⛸" },
		{ "Comet Blades", "common", "owned", "🔥" },
		{ "Snap Dashers", "common", "owned", "⚡" },
		{ "Edge Carvers", "common", "buy", "🛼", 250 },
		{ "Peppermint Dash", "rare", "buy", "🍬", 1200 },
		{ "Mint Chill", "rare", "buy", "❄", 1500 },
	}
	for i, it in ipairs(items) do
		C.itemCard({ parent = grid, layoutOrder = i, name = it[1], rarity = it[2], state = it[3], glyph = it[4], price = it[5], currencyGlyph = "🪙 " })
	end

	-- right rail: square icon buttons
	local rail = C.frame({ name = "Rail", parent = root, size = UDim2.new(0, RAIL, 1, -2 * M), position = UDim2.new(1, -M, 0.5, 0), anchor = Vector2.new(1, 0.5) })
	C.list(rail, 8, false, Enum.HorizontalAlignment.Right)
	local icons = { { "📋", "orange" }, { "🏆", "purple" }, { "🎟", "pink", "!" }, { "⚙", "slate" }, { "🎓", "teal" } }
	for i, ic in ipairs(icons) do
		C.iconButton({ parent = rail, icon = ic[1], variant = ic[2], badge = ic[3], size = RAIL, layoutOrder = i })
	end

	return gui
end
