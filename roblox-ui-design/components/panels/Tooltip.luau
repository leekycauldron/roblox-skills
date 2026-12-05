-- Tooltip: detail on demand for any GuiObject.
--
--   local detach = Tooltip.attach(itemCard.Instance, {
--       title = "Dragon Egg", text = "Hatches in 10 minutes.",
--       rows = { { label = "Rarity", value = "Legendary" }, { label = "Sell", value = "1.2K" } },
--   })
--   detach()            -- remove the behaviour
--   Tooltip.hide()      -- hide whatever is showing
--
-- Triggers: hover after a short delay (mouse), long-press (touch), selection
-- (gamepad). One tooltip frame is shared per ScreenGui. It is never Active, so
-- it cannot eat input, and it is clamped inside the screen. `content` may be a
-- function returning the table, for values that change.

local function use(name)
	local bundle = rawget(_G, "NRUI")
	if bundle and bundle[name] then
		return bundle[name]
	end
	return require(script.Parent.Parent:FindFirstChild(name, true))
end
local Tokens = use("Tokens")
local Motion = use("Motion")
local Util = use("Util")

local Tooltip = {}
Tooltip.LONG_PRESS = 0.4
Tooltip.MAX_WIDTH = 260

local shared = {} -- ScreenGui -> { frame, owner }
local TIP_Z = 90

local function frameFor(gui)
	local entry = shared[gui]
	if entry and entry.frame.Parent then
		return entry
	end
	local frame = Util.create("Frame", {
		Name = "NRUI_Tooltip",
		BackgroundColor3 = Tokens.color("color.surfaceSunken"),
		BorderSizePixel = 0,
		AutomaticSize = Enum.AutomaticSize.XY,
		Visible = false,
		Active = false,
		Interactable = false,
		ZIndex = TIP_Z,
		Attributes = { NRUIAllowOverlap = true },
		Parent = gui,
	})
	Util.corner(frame, "sm")
	Util.outline(frame, math.max(1, Tokens.number("border.thickness", 0)), "color.outline")
	Util.padding(frame, "sm", "md")
	Util.list(frame, "vertical", "xs")
	Util.create("UISizeConstraint", { MaxSize = Vector2.new(Tooltip.MAX_WIDTH, math.huge), Parent = frame })
	entry = { frame = frame, owner = nil }
	shared[gui] = entry
	gui.Destroying:Once(function()
		shared[gui] = nil
	end)
	return entry
end

local function fill(frame, content)
	for _, child in ipairs(frame:GetChildren()) do
		if child:IsA("GuiObject") then
			child:Destroy()
		end
	end
	local order = 0
	local function add(inst)
		order += 1
		inst.LayoutOrder = order
		inst.ZIndex = TIP_Z + 1
		inst.Parent = frame
	end
	if content.title then
		add(Util.text({ name = "Title", text = content.title, role = "display", size = "label", align = "Left", auto = "XY", stroke = false }))
	end
	if content.text then
		local body = Util.text({ name = "Body", text = content.text, size = "body", color = "color.textMuted", align = "Left", wrap = true, auto = "XY", stroke = false })
		Util.create("UISizeConstraint", { MaxSize = Vector2.new(Tooltip.MAX_WIDTH - Tokens.number("space.md", 12) * 2, math.huge), Parent = body })
		add(body)
	end
	for _, row in ipairs(content.rows or {}) do
		add(Util.text({
			name = "Row",
			text = tostring(row.label) .. ":  " .. tostring(row.value),
			size = "body",
			align = "Left",
			auto = "XY",
			stroke = false,
		}))
	end
end

local function place(frame, target, gui)
	local gap = Tokens.number("space.sm", 8)
	local area = gui.AbsoluteSize
	local origin = gui.AbsolutePosition
	local size = frame.AbsoluteSize
	local tPos, tSize = target.AbsolutePosition - origin, target.AbsoluteSize
	local x = tPos.X + tSize.X / 2 - size.X / 2
	local y = tPos.Y - size.Y - gap
	if y < gap then
		y = tPos.Y + tSize.Y + gap -- no room above: go below
	end
	x = math.clamp(x, gap, math.max(gap, area.X - size.X - gap))
	y = math.clamp(y, gap, math.max(gap, area.Y - size.Y - gap))
	frame.Position = UDim2.fromOffset(x, y)
end

function Tooltip.hide(gui)
	for g, entry in pairs(shared) do
		if gui == nil or g == gui then
			entry.owner = nil
			entry.frame.Visible = false
		end
	end
end

function Tooltip.attach(target, content)
	local maid = Util.maid()
	local token = 0

	local function show()
		local gui = target:FindFirstAncestorWhichIsA("ScreenGui")
		if not gui then
			return
		end
		local entry = frameFor(gui)
		entry.owner = target
		fill(entry.frame, if type(content) == "function" then content() else content)
		entry.frame.BackgroundColor3 = Tokens.color("color.surfaceSunken")
		entry.frame.Visible = true
		place(entry.frame, target, gui)
		-- AutomaticSize settles a frame later; place again once it has
		task.defer(function()
			if entry.owner == target then
				place(entry.frame, target, gui)
			end
		end)
		if not Motion.reduced() then
			entry.frame.BackgroundTransparency = 1
			Motion.tween(entry.frame, "fade", { BackgroundTransparency = 0 })
		else
			entry.frame.BackgroundTransparency = 0
		end
	end

	local function hide()
		token += 1
		-- look through every shared frame: the target may already be unparented
		for _, entry in pairs(shared) do
			if entry.owner == target then
				entry.owner = nil
				entry.frame.Visible = false
			end
		end
	end

	local function showAfter(delay)
		token += 1
		local mine = token
		task.delay(delay, function()
			if mine == token and target.Parent then
				show()
			end
		end)
	end

	maid.give(target.MouseEnter:Connect(function()
		if Util.inputKind() == "mouse" then
			showAfter(Motion.duration("base"))
		end
	end))
	maid.give(target.MouseLeave:Connect(hide))
	maid.give(target.InputBegan:Connect(function(input)
		if input.UserInputType == Enum.UserInputType.Touch then
			showAfter(Tooltip.LONG_PRESS)
		elseif input.UserInputType == Enum.UserInputType.MouseButton1 then
			hide()
		end
	end))
	maid.give(target.InputEnded:Connect(function(input)
		if input.UserInputType == Enum.UserInputType.Touch then
			hide()
		end
	end))
	maid.give(target.SelectionGained:Connect(function()
		showAfter(Motion.duration("base"))
	end))
	maid.give(target.SelectionLost:Connect(hide))
	maid.give(target.AncestryChanged:Connect(function()
		if not target:IsDescendantOf(game) then
			hide()
		end
	end))
	maid.give(hide)

	return maid.clean
end

return Tooltip
