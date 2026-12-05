-- "Before": a simulator HUD with the problems this skill exists to catch.
-- Built from raw instances with hard-coded values, the way a first draft often is.
-- It is the input for examples/reports/simulator-before-audit.md.
--
--   local build = loadstring(source)()
--   local gui = build(game.StarterGui)      -- returns the ScreenGui
--
-- Planted problems (each is found by the audits):
--   everything in one grey panel top-left, under Roblox's top bar ` tiny, low-contrast text `
--   a plain box behind every stat ` 9 text sizes and near-duplicate greys ` a 24px close button `
--   buttons on the thumbstick and over the jump button ` a fixed 700px bar that overflows phones `
--   a quest window parked in the middle of the play area ` a stretched icon ` a long paragraph on the HUD.

return function(parent)
	local gui = Instance.new("ScreenGui")
	gui.Name = "FlawedSimulatorHud"
	gui.ScreenInsets = Enum.ScreenInsets.None -- "so it reaches the corner"
	gui.ResetOnSpawn = false

	local function frame(name, x, y, w, h, color, transparency, p)
		local f = Instance.new("Frame")
		f.Name = name
		f.Position = UDim2.fromOffset(x, y)
		f.Size = UDim2.fromOffset(w, h)
		f.BackgroundColor3 = color
		f.BackgroundTransparency = transparency or 0
		f.BorderSizePixel = 0
		f.Parent = p or gui
		return f
	end
	local function text(name, x, y, w, h, str, size, color, p)
		local t = Instance.new("TextLabel")
		t.Name = name
		t.Position = UDim2.fromOffset(x, y)
		t.Size = UDim2.fromOffset(w, h)
		t.BackgroundTransparency = 1
		t.Text = str
		t.TextSize = size
		t.Font = Enum.Font.SourceSans
		t.TextColor3 = color
		t.TextXAlignment = Enum.TextXAlignment.Left
		t.Parent = p or gui
		return t
	end
	local function button(name, x, y, w, h, str, color, p)
		local b = Instance.new("TextButton")
		b.Name = name
		b.Position = UDim2.fromOffset(x, y)
		b.Size = UDim2.fromOffset(w, h)
		b.BackgroundColor3 = color
		b.BorderSizePixel = 0
		b.Text = str
		b.TextSize = 13
		b.Font = Enum.Font.SourceSans
		b.TextColor3 = Color3.fromRGB(235, 235, 235)
		b.AutoButtonColor = false
		b.Parent = p or gui
		return b
	end

	local GREY = Color3.fromRGB(70, 70, 74)
	local GREY2 = Color3.fromRGB(74, 73, 78) -- "the same grey", typed again
	local LIGHT = Color3.fromRGB(150, 150, 155)

	-- one dashboard panel holding every stat, in the top-left corner
	local stats = frame("StatsPanel", 6, 6, 250, 150, GREY, 0.35)
	local rows = { { "Coins", "12400" }, { "Gems", "310" }, { "Rebirths", "3" }, { "Multiplier", "x1.5" }, { "Pets", "13/50" } }
	for i, row in ipairs(rows) do
		local box = frame(row[1] .. "Box", 8, 8 + (i - 1) * 28, 234, 24, GREY2, 0.2, stats)
		text("Label", 6, 2, 100, 20, row[1], 10 + i, LIGHT, box) -- 11, 12, 13, 14, 15 px
		text("Value", 150, 2, 80, 20, row[2], 12, LIGHT, box)
	end

	-- menu buttons: small, cramped, in the movement zone
	local names = { "Shop", "Pets", "Index", "Trade" }
	for i, name in ipairs(names) do
		local b = button(name, 0, 0, 62, 30, name, Color3.fromRGB(60, 110, 160))
		b.AnchorPoint = Vector2.new(0, 1)
		b.Position = UDim2.new(0, 60 + (i - 1) * 65, 1, -(40 + ((i % 2) * 3)))
	end

	-- the main action, sitting on the jump button
	local hatch = button("Hatch", 0, 0, 110, 44, "HATCH", Color3.fromRGB(80, 160, 90))
	hatch.AnchorPoint = Vector2.new(1, 1)
	hatch.Position = UDim2.new(1, -60, 1, -30)

	-- quest window parked over the play area
	local quest = frame("QuestWindow", 0, 0, 300, 150, GREY, 0.3)
	quest.AnchorPoint = Vector2.new(0.5, 0.5)
	quest.Position = UDim2.fromScale(0.5, 0.45)
	text("Title", 10, 6, 200, 20, "Quest", 18, Color3.fromRGB(230, 230, 230), quest)
	local body = text(
		"Body",
		10,
		30,
		280,
		80,
		"Welcome to the game! To get started you should walk over to the egg area, hatch three eggs, then come back here and open the shop to buy your first upgrade.",
		12,
		LIGHT,
		quest
	)
	body.TextWrapped = true
	body.TextYAlignment = Enum.TextYAlignment.Top
	button("Close", 272, 4, 24, 24, "X", Color3.fromRGB(160, 60, 60), quest)

	-- a fixed-width XP bar, positioned from the centre without a centred anchor
	local xp = frame("XpBar", 0, 0, 700, 14, Color3.fromRGB(40, 40, 44), 0)
	xp.Position = UDim2.new(0.5, 0, 1, -16)
	frame("Fill", 0, 0, 420, 14, Color3.fromRGB(90, 140, 200), 0, xp)
	text("XpText", 300, -1, 120, 14, "Level 6  -  60%", 9, LIGHT, xp)

	-- stretched event icon
	local icon = Instance.new("ImageLabel")
	icon.Name = "EventIcon"
	icon.Position = UDim2.fromScale(0.86, 0.02)
	icon.Size = UDim2.fromScale(0.12, 0.2)
	icon.BackgroundTransparency = 1
	icon.Image = "rbxasset://textures/ui/GuiImagePlaceholder.png"
	icon.Parent = gui

	gui.Parent = parent
	return gui
end
