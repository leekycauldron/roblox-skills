-- Test interfaces with deliberately planted problems, plus healthy controls.
-- Laid out for an 844x390 landscape phone (iPhone 13 in the device simulator).
--
--   local Fixtures = loadstring(source)()
--   local specs = Fixtures.build(game.StarterGui)   -- one ScreenGui per case
--   Fixtures.destroy(game.StarterGui)
--
-- Each spec: { layer = "NRUI_Fx_<case>", expect = { {rule, pathContains} },
--              forbid = { rule, ... }, clean = bool, needs = "edit"|"play"|nil }

local Fixtures = {}
local PREFIX = "NRUI_Fx_"


local function mk(class, props, children)
	local inst = Instance.new(class)
	for k, v in pairs(props or {}) do
		if k == "Attributes" then
			for name, value in pairs(v) do
				inst:SetAttribute(name, value)
			end
		else
			inst[k] = v
		end
	end
	for _, child in ipairs(children or {}) do
		child.Parent = inst
	end
	return inst
end

local DARK = Color3.fromRGB(24, 26, 34)
local PANEL = Color3.fromRGB(36, 40, 54)
local GREEN = Color3.fromRGB(46, 204, 113)
local WHITE = Color3.fromRGB(255, 255, 255)

local function button(name, x, y, w, h, extra)
	local props = {
		Name = name,
		Position = UDim2.fromOffset(x, y),
		Size = UDim2.fromOffset(w, h),
		BackgroundColor3 = GREEN,
		TextColor3 = Color3.fromRGB(10, 30, 16),
		Font = Enum.Font.GothamBold,
		TextSize = 16,
		Text = name,
	}
	for k, v in pairs(extra or {}) do
		props[k] = v
	end
	return mk("TextButton", props, { mk("UICorner", { CornerRadius = UDim.new(0, 8) }) })
end

local function label(name, x, y, w, h, text, extra)
	local props = {
		Name = name,
		Position = UDim2.fromOffset(x, y),
		Size = UDim2.fromOffset(w, h),
		BackgroundTransparency = 1,
		TextColor3 = WHITE,
		Font = Enum.Font.GothamMedium,
		TextSize = 16,
		Text = text,
	}
	for k, v in pairs(extra or {}) do
		props[k] = v
	end
	return mk("TextLabel", props)
end

local function plate(name, x, y, w, h, children, extra)
	local props = { Name = name, Position = UDim2.fromOffset(x, y), Size = UDim2.fromOffset(w, h), BackgroundColor3 = PANEL, BorderSizePixel = 0 }
	for k, v in pairs(extra or {}) do
		props[k] = v
	end
	return mk("Frame", props, children)
end

local CASES = {}
local function case(name, spec, builder)
	spec.name = name
	spec.builder = builder
	table.insert(CASES, spec)
end

-- ------------------------------------------------------------ planted defects

case("overlapping_buttons", { expect = { { "overlap.controls", "Buy" } } }, function()
	return { button("Buy", 300, 150, 140, 52), button("Sell", 400, 170, 140, 52) }
end)

case("offscreen_control", { expect = { { "layout.offscreen", "Settings" }, { "layout.anchor_mismatch", "Settings" } } }, function()
	return { button("Settings", 0, 150, 140, 52, { Position = UDim2.new(1, -30, 0, 150) }) }
end)

case("clipped_text", { expect = { { "layout.text_clipped", "Title" } } }, function()
	return { plate("Card", 300, 150, 200, 60, { label("Title", 10, 10, 70, 20, "Legendary Dragon Egg Bundle", { TextSize = 18 }) }) }
end)

case("truncated_text", { expect = { { "layout.text_truncated", "Name" } } }, function()
	return { plate("Card", 300, 150, 200, 60, { label("Name", 10, 10, 90, 24, "Super Mega Ultra Sword", { TextTruncate = Enum.TextTruncate.AtEnd }) }) }
end)

-- Fits at its design size; a phone growing it 1.4x would drop the second line.
case("no_text_headroom", { expect = { { "layout.text_no_headroom", "Blurb" } }, forbid = { "layout.text_clipped" } }, function()
	return { plate("Card", 300, 150, 170, 60, { label("Blurb", 8, 8, 154, 26, "Bigger boost pads, more rockets", { TextSize = 10, TextWrapped = true }) }) }
end)

-- The same text in a box that follows it: no finding.
case("text_headroom_auto", { forbid = { "layout.text_no_headroom", "layout.text_clipped" } }, function()
	return { plate("Card", 300, 150, 170, 60, { label("Blurb", 8, 8, 154, 0, "Bigger boost pads, more rockets", { TextSize = 10, TextWrapped = true, AutomaticSize = Enum.AutomaticSize.Y }) }) }
end)

case("tiny_touch_target", { expect = { { "touch.target_too_small", "Close" } } }, function()
	return { plate("Panel", 300, 120, 240, 140, { button("Close", 214, 6, 18, 18, { Text = "x", TextSize = 14 }) }) }
end)

case("cramped_targets", { expect = { { "touch.spacing", "" } } }, function()
	return { button("Plus", 380, 170, 44, 44, { Text = "+" }), button("Minus", 426, 170, 44, 44, { Text = "-" }) }
end)

case("low_contrast_text", { expect = { { "contrast.text_low", "Hint" } } }, function()
	return {
		plate("Bar", 300, 160, 240, 50, {
			label("Hint", 10, 10, 220, 30, "Tap to continue", { TextColor3 = Color3.fromRGB(136, 136, 136) }),
		}, { BackgroundColor3 = Color3.fromRGB(119, 119, 119) }),
	}
end)

case("unprotected_text", { expect = { { "contrast.unprotected_text", "Cash" } } }, function()
	return { label("Cash", 300, 160, 200, 30, "$1,250,000", { TextSize = 22 }) }
end)

case("incorrect_anchor", { expect = { { "layout.anchor_mismatch", "Banner" } } }, function()
	return { plate("Banner", 0, 0, 260, 60, { label("Text", 10, 15, 240, 30, "ROUND START") }, { Position = UDim2.fromScale(0.5, 0.5) }) }
end)

case("broken_scrolling", { expect = { { "layout.scroll_content_unreachable", "List" } } }, function()
	local rows = {}
	for i = 1, 8 do
		table.insert(rows, plate("Row" .. i, 6, (i - 1) * 46 + 6, 180, 40, { label("T", 8, 8, 160, 24, "Item " .. i) }, { BackgroundColor3 = Color3.fromRGB(52, 58, 78) }))
	end
	return {
		mk("ScrollingFrame", {
			Name = "List",
			Position = UDim2.fromOffset(320, 110),
			Size = UDim2.fromOffset(200, 170),
			BackgroundColor3 = PANEL,
			BorderSizePixel = 0,
			CanvasSize = UDim2.new(0, 0, 0, 0),
			AutomaticCanvasSize = Enum.AutomaticSize.None,
			ScrollBarThickness = 6,
		}, rows),
	}
end)

case("missing_empty_state", { expect = { { "layout.missing_empty_state", "Inventory" } } }, function()
	return {
		mk("ScrollingFrame", {
			Name = "Inventory",
			Position = UDim2.fromOffset(320, 110),
			Size = UDim2.fromOffset(200, 170),
			BackgroundColor3 = PANEL,
			BorderSizePixel = 0,
			AutomaticCanvasSize = Enum.AutomaticSize.Y,
			CanvasSize = UDim2.new(),
		}, { mk("UIGridLayout", { CellSize = UDim2.fromOffset(56, 56), CellPadding = UDim2.fromOffset(8, 8) }) }),
	}
end)

case("modal_layering", { expect = { { "overlap.modal_layering", "QuestTracker" } } }, function()
	return {
		plate("ShopModal", 222, 75, 400, 240, { label("Title", 20, 14, 200, 30, "SHOP", { TextSize = 24 }), button("BuyNow", 120, 170, 160, 52) }, {
			Attributes = { NRUIModal = true },
			Active = true,
		}),
		plate("QuestTracker", 500, 90, 200, 70, { label("Quest", 10, 10, 180, 24, "Defeat 5 slimes") }, { ZIndex = 5, BackgroundColor3 = Color3.fromRGB(60, 44, 20) }),
	}
end)

case("occluded_control", { expect = { { "overlap.control_occluded", "Claim" } } }, function()
	return { button("Claim", 340, 160, 140, 52), plate("Banner", 320, 150, 220, 72, { label("T", 10, 20, 200, 30, "DOUBLE XP WEEKEND") }) }
end)

case("joystick_obstruction", { needsTouch = true, expect = { { "safe.thumbstick_zone", "Backpack" }, { "safe.jump_button_overlap", "Sprint" } } }, function()
	-- anchored to the corners so the case holds in Edit (no top-bar inset) and in Play
	return {
		button("Backpack", 0, 0, 120, 60, { AnchorPoint = Vector2.new(0, 1), Position = UDim2.new(0, 24, 1, -36) }),
		button("Sprint", 0, 0, 84, 60, { AnchorPoint = Vector2.new(1, 1), Position = UDim2.new(1, -10, 1, -20) }),
	}
end)

case("safe_area_violation", {
	screenInsets = Enum.ScreenInsets.None,
	expect = { { "safe.topbar_overlap", "Menu" }, { "safe.insets_none_interactive", "" } },
}, function()
	return { button("Menu", 4, 4, 150, 48) }
end)

case("edge_clipped_button", { expect = { { "layout.clipped_by_ancestor", "Equip" } } }, function()
	return { plate("Card", 300, 140, 200, 80, { button("Equip", 120, 50, 120, 48) }, { ClipsDescendants = true }) }
end)

case("inconsistent_tokens", {
	expect = { { "consistency.near_duplicate_colors", "" }, { "consistency.too_many_radii", "" }, { "text.too_many_sizes", "" } },
}, function()
	local out = {}
	local greens = { Color3.fromRGB(46, 204, 113), Color3.fromRGB(48, 206, 116), Color3.fromRGB(44, 201, 110) }
	local radii = { 3, 6, 8, 11, 14 }
	local sizes = { 13, 14, 15, 16, 17, 18, 19, 21 }
	for i = 1, 8 do
		local b = button("B" .. i, 60 + ((i - 1) % 4) * 190, 110 + math.floor((i - 1) / 4) * 80, 170, 56, { TextSize = sizes[i], BackgroundColor3 = greens[(i - 1) % 3 + 1] })
		b:FindFirstChildOfClass("UICorner").CornerRadius = UDim.new(0, radii[(i - 1) % 5 + 1])
		table.insert(out, b)
	end
	return out
end)

case("tiny_text", { needsTouch = true, expect = { { "text.too_small", "Fine" } } }, function()
	return { plate("Bar", 300, 160, 240, 50, { label("Fine", 10, 14, 220, 20, "Odds vary by region", { TextSize = 9 }) }) }
end)

case("unbounded_scaled_text", { expect = { { "text.scaled_unbounded", "Big" } } }, function()
	return { plate("Bar", 300, 130, 240, 110, { label("Big", 10, 10, 220, 90, "GO!", { TextScaled = true }) }) }
end)

case("misaligned_siblings", { expect = { { "layout.misaligned_siblings", "" } } }, function()
	return { button("A", 260, 160, 100, 52), button("B", 372, 163, 100, 52), button("C", 484, 160, 100, 52) }
end)

case("stretched_image", { expect = { { "layout.aspect_unconstrained", "Icon" } } }, function()
	return {
		mk("ImageLabel", {
			Name = "Icon",
			Position = UDim2.fromScale(0.4, 0.4),
			Size = UDim2.fromScale(0.2, 0.2),
			BackgroundTransparency = 1,
			Image = "rbxasset://textures/ui/GuiImagePlaceholder.png",
		}),
	}
end)

case("color_only_status", { expect = { { "a11y.color_only", "Dots" } } }, function()
	local dots = {}
	local cols = { Color3.fromRGB(46, 204, 113), Color3.fromRGB(231, 76, 60), Color3.fromRGB(241, 196, 15), Color3.fromRGB(46, 204, 113) }
	for i, c in ipairs(cols) do
		table.insert(dots, mk("Frame", { Name = "Dot" .. i, Position = UDim2.fromOffset(10 + (i - 1) * 30, 10), Size = UDim2.fromOffset(20, 20), BackgroundColor3 = c, BorderSizePixel = 0 }))
	end
	return { plate("Dots", 340, 170, 140, 40, dots) }
end)

case("no_press_feedback", { expect = { { "feedback.none_detected", "Play" } } }, function()
	return { button("Play", 340, 160, 160, 56, { AutoButtonColor = false }) }
end)

-- Runtime defects: only meaningful while the game runs (Client datamodel).
case("excessive_runtime_updates", { needs = "play", expect = { { "perf.per_frame_update", "Fps" }, { "perf.hidden_ui_updating", "Spinner" } } }, function()
	return {
		label("Fps", 300, 140, 200, 30, "0", { Attributes = { NRUIFxPerFrame = true } }),
		plate("HiddenPanel", 300, 190, 200, 80, { plate("Spinner", 80, 20, 40, 40, nil, { Attributes = { NRUIFxPerFrame = true } }) }, { Visible = false }),
	}
end)

-- ------------------------------------------------------------ healthy controls

-- Looks like the defects above but is fine: must produce no errors or warnings.
case("intentional_overlap", { forbid = { "overlap.controls", "overlap.control_occluded", "overlap.text" }, expect = { { "overlap.stacked_controls", "Info" } } }, function()
	local card = button("Card", 320, 130, 200, 130, { Text = "" })
	mk("ImageLabel", { Name = "Icon", Position = UDim2.fromOffset(60, 12), Size = UDim2.fromOffset(80, 80), BackgroundColor3 = Color3.fromRGB(30, 120, 70), BorderSizePixel = 0, Parent = card })
	mk("TextLabel", { Name = "Price", Position = UDim2.fromOffset(10, 96), Size = UDim2.fromOffset(180, 26), BackgroundTransparency = 1, Text = "250", TextSize = 20, Font = Enum.Font.GothamBold, TextColor3 = Color3.fromRGB(10, 30, 16), Parent = card })
	return { card, button("Info", 468, 136, 46, 46, { Text = "i", BackgroundColor3 = Color3.fromRGB(240, 240, 240) }) }
end)

case("healthy_hud", { clean = true, needsTouch = true }, function()
	local function pill(name, x, text, color)
		return plate(name, x, 8, 132, 40, {
			mk("UICorner", { CornerRadius = UDim.new(0, 20) }),
			mk("Frame", { Name = "Icon", Position = UDim2.fromOffset(6, 6), Size = UDim2.fromOffset(28, 28), BackgroundColor3 = color, BorderSizePixel = 0 }, { mk("UICorner", { CornerRadius = UDim.new(1, 0) }) }),
			label("Amount", 40, 6, 84, 28, text, { Font = Enum.Font.GothamBold, TextSize = 18, TextXAlignment = Enum.TextXAlignment.Left }),
		}, { BackgroundColor3 = DARK })
	end
	local rail = mk("Frame", { Name = "Rail", AnchorPoint = Vector2.new(1, 0), Position = UDim2.new(1, -12, 0, 8), Size = UDim2.fromOffset(56, 192), BackgroundTransparency = 1 }, {
		mk("UIListLayout", { Padding = UDim.new(0, 12), SortOrder = Enum.SortOrder.LayoutOrder }),
	})
	for i, name in ipairs({ "Shop", "Pets", "Quests" }) do
		local b = button(name, 0, 0, 56, 56, { LayoutOrder = i, TextSize = 14 })
		b.Parent = rail
	end
	local hotbar = mk("Frame", { Name = "Hotbar", AnchorPoint = Vector2.new(0.5, 1), Position = UDim2.new(0.5, 0, 1, -12), Size = UDim2.fromOffset(248, 56), BackgroundTransparency = 1 }, {
		mk("UIListLayout", { FillDirection = Enum.FillDirection.Horizontal, Padding = UDim.new(0, 8), SortOrder = Enum.SortOrder.LayoutOrder }),
	})
	for i = 1, 4 do
		local b = button("Slot" .. i, 0, 0, 56, 56, { LayoutOrder = i, Text = tostring(i), BackgroundColor3 = DARK, TextColor3 = WHITE })
		b.Parent = hotbar
	end
	return { pill("Coins", 180, "12.4K", Color3.fromRGB(241, 196, 15)), pill("Gems", 322, "310", Color3.fromRGB(96, 165, 250)), rail, hotbar }
end)

case("healthy_modal", { clean = true, needsTouch = true, displayOrder = 30 }, function()
	local list = mk("ScrollingFrame", {
		Name = "Items",
		Position = UDim2.fromOffset(16, 64),
		Size = UDim2.fromOffset(368, 120),
		BackgroundColor3 = DARK,
		BorderSizePixel = 0,
		CanvasSize = UDim2.new(),
		AutomaticCanvasSize = Enum.AutomaticSize.Y,
		ScrollBarThickness = 6,
	}, { mk("UIListLayout", { Padding = UDim.new(0, 8), SortOrder = Enum.SortOrder.LayoutOrder }), mk("UIPadding", { PaddingTop = UDim.new(0, 8), PaddingLeft = UDim.new(0, 8), PaddingRight = UDim.new(0, 14), PaddingBottom = UDim.new(0, 8) }) })
	for i = 1, 6 do
		plate("Row" .. i, 0, 0, 0, 48, {
			label("Name", 12, 10, 200, 28, "Speed Potion x" .. i, { TextXAlignment = Enum.TextXAlignment.Left }),
		}, { Size = UDim2.new(1, 0, 0, 48), LayoutOrder = i, BackgroundColor3 = PANEL }).Parent = list
	end
	local panel = plate("Panel", 0, 0, 400, 270, {
		mk("UICorner", { CornerRadius = UDim.new(0, 8) }),
		label("Title", 16, 12, 260, 36, "SHOP", { Font = Enum.Font.GothamBold, TextSize = 24, TextXAlignment = Enum.TextXAlignment.Left }),
		button("Close", 344, 8, 48, 48, { Text = "X", BackgroundColor3 = Color3.fromRGB(231, 76, 60), TextColor3 = WHITE, TextSize = 20 }),
		list,
		button("Buy", 16, 204, 176, 52),
		button("Cancel", 208, 204, 176, 52, { BackgroundColor3 = Color3.fromRGB(70, 76, 96), TextColor3 = WHITE }),
	}, { AnchorPoint = Vector2.new(0.5, 0.5), Position = UDim2.fromScale(0.5, 0.5), Attributes = { NRUIModal = true }, Active = true })
	return {
		mk("Frame", { Name = "Backdrop", Size = UDim2.fromScale(1, 1), BackgroundColor3 = Color3.new(0, 0, 0), BackgroundTransparency = 0.45, BorderSizePixel = 0, Active = true }),
		panel,
	}
end)

-- ------------------------------------------------------------ build / destroy

function Fixtures.destroy(parent)
	local n = 0
	for _, child in ipairs(parent:GetChildren()) do
		if string.sub(child.Name, 1, #PREFIX) == PREFIX then
			child:Destroy()
			n += 1
		end
	end
	return n
end

-- only = optional array of case names. Returns the specs (without builders).
function Fixtures.build(parent, only)
	Fixtures.destroy(parent)
	local wanted = nil
	if only then
		wanted = {}
		for _, name in ipairs(only) do
			wanted[name] = true
		end
	end
	local specs = {}
	for _, c in ipairs(CASES) do
		if not wanted or wanted[c.name] then
			local gui = Instance.new("ScreenGui")
			gui.Name = PREFIX .. c.name
			gui.ResetOnSpawn = false
			gui.ZIndexBehavior = Enum.ZIndexBehavior.Sibling
			gui.DisplayOrder = c.displayOrder or 10
			if c.screenInsets then
				gui.ScreenInsets = c.screenInsets
			end
			for _, child in ipairs(c.builder()) do
				child.Parent = gui
			end
			gui.Parent = parent
			table.insert(specs, {
				name = c.name,
				layer = gui.Name,
				expect = c.expect or {},
				forbid = c.forbid or {},
				clean = c.clean or false,
				needs = c.needs,
				needsTouch = c.needsTouch or false,
			})
		end
	end
	return specs
end

-- Check one audited case against its spec. Returns a result row.
function Fixtures.check(spec, results)
	local row = { case = spec.name, ok = true, missing = {}, unexpected = {}, error = results.summary.error, warn = results.summary.warn, info = results.summary.info }
	for _, e in ipairs(spec.expect) do
		local rule, needle = e[1], e[2]
		local found = false
		for _, f in ipairs(results.findings) do
			if f.rule == rule and (needle == "" or string.find(f.path or "", needle, 1, true)) then
				found = true
				break
			end
		end
		if not found then
			row.ok = false
			table.insert(row.missing, rule .. (if needle ~= "" then " @" .. needle else ""))
		end
	end
	for _, rule in ipairs(spec.forbid) do
		for _, f in ipairs(results.findings) do
			if f.rule == rule then
				row.ok = false
				table.insert(row.unexpected, rule .. " @" .. tostring(f.path))
			end
		end
	end
	if spec.clean then
		for _, f in ipairs(results.findings) do
			if f.severity ~= "info" then
				row.ok = false
				table.insert(row.unexpected, f.rule .. " @" .. tostring(f.path))
			end
		end
	end
	if #row.missing == 0 then
		row.missing = nil
	end
	if #row.unexpected == 0 then
		row.unexpected = nil
	end
	return row
end

-- Client-side driver for the runtime cases: animates everything tagged NRUIFxPerFrame.
function Fixtures.startRuntimeDefects(playerGui)
	local RunService = game:GetService("RunService")
	local targets = {}
	for _, d in ipairs(playerGui:GetDescendants()) do
		if d:GetAttribute("NRUIFxPerFrame") then
			table.insert(targets, d)
		end
	end
	local t = 0
	local conn = RunService.RenderStepped:Connect(function(dt)
		t += dt
		for _, d in ipairs(targets) do
			if d:IsA("TextLabel") then
				d.Text = string.format("%.3f", t)
			else
				d.Size = UDim2.fromOffset(40 + math.sin(t * 6) * 10, 40)
				d.Rotation = (t * 180) % 360
			end
		end
	end)
	return conn, #targets
end

return Fixtures
