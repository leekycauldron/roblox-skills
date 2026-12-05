-- SettingsMenu: a tabbed settings window built from Panel, Tabs, Toggle,
-- Slider, Dropdown and Button. It holds no game-specific settings; describe
-- them as data.
--
--   local menu = SettingsMenu.new({
--       title = "Settings", parent = playerGui,
--       sections = {
--           SettingsMenu.accessibilityDefaults(),
--           { id = "game", title = "Game", items = {
--               { kind = "toggle", id = "autoSprint", label = "Auto sprint", value = true },
--               { kind = "slider", id = "sensitivity", label = "Camera sensitivity", min = 0.2, max = 3, step = 0.1, value = 1 },
--               { kind = "dropdown", id = "quality", label = "Graphics", value = "auto",
--                 options = { { id = "auto", text = "Auto" }, { id = "low", text = "Low" } } },
--               { kind = "button", id = "reset", label = "Reset tutorial", text = "Reset", variant = "secondary" },
--           } },
--       },
--       onChanged = function(id, value) … save it … end,
--   })
--   menu.open()  menu.setValue("sensitivity", 1.5)  menu.getValue("autoSprint")  menu.destroy()
--
-- Rows are at least 48px tall with the label on the left and the control on
-- the right. Each section scrolls on its own.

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

local SettingsMenu = {}

-- A ready-made accessibility section. Reduced motion and volume are applied
-- here (Motion.forceReduced, Sound.volume); "uiScale" and "musicVolume" are
-- reported through onChanged for the game to apply.
function SettingsMenu.accessibilityDefaults()
	return {
		id = "accessibility",
		title = "Accessibility",
		items = {
			{ kind = "toggle", id = "reducedMotion", label = "Reduce motion", value = Motion.reduced() },
			{
				kind = "slider",
				id = "uiScale",
				label = "Interface size",
				min = 0.8,
				max = 1.4,
				step = 0.05,
				value = 1,
				formatValue = function(v)
					return string.format("%d%%", math.floor(v * 100 + 0.5))
				end,
			},
			{ kind = "slider", id = "musicVolume", label = "Music volume", min = 0, max = 1, step = 0.05, value = 0.5, percent = true },
			{ kind = "slider", id = "sfxVolume", label = "Sound effects volume", min = 0, max = 1, step = 0.05, value = Sound.volume, percent = true },
		},
	}
end

local function percent(v)
	return string.format("%d%%", math.floor(v * 100 + 0.5))
end

function SettingsMenu.new(props)
	props = props or {}
	-- resolved here, not at load: in the bundle these modules load after this one
	local Button, Toggle, Slider = use("Button"), use("Toggle"), use("Slider")
	local Dropdown, Tabs, Panel = use("Dropdown"), use("Tabs"), use("Panel")
	local maid = Util.maid()
	local sections = props.sections or { SettingsMenu.accessibilityDefaults() }
	local minTouch = Tokens.number("button.minTouch", 44)
	local rowH = math.max(48, minTouch + Tokens.number("space.xs", 4))
	local gap = Tokens.number("space.sm", 8)
	local tabH = math.max(minTouch, Tokens.number("button.height.md", 48))
	local controls = {} -- id -> component
	local pages = {} -- section id -> ScrollingFrame

	local panel = Panel.new({
		name = props.name or "Settings",
		title = props.title or "Settings",
		size = props.size or Vector2.new(560, 400),
		layer = props.layer or "panel",
		parent = props.parent,
		onClose = props.onClose,
	})
	maid.give(panel.destroy)

	local function changed(id, value)
		if id == "reducedMotion" then
			Motion.forceReduced = value
		elseif id == "sfxVolume" then
			Sound.volume = value
		end
		if props.onChanged then
			props.onChanged(id, value)
		end
	end

	local function showPage(id)
		for sectionId, page in pairs(pages) do
			page.Visible = sectionId == id
		end
	end

	local tabList = {}
	for _, section in ipairs(sections) do
		table.insert(tabList, { id = section.id, text = section.title or tostring(section.id) })
	end
	local multi = #sections > 1
	if multi then
		local tabs = Tabs.new({ tabs = tabList, selected = sections[1].id, onSelected = showPage, parent = panel.Body })
		maid.give(tabs.destroy)
	end
	local top = if multi then tabH + gap else 0

	for sectionIndex, section in ipairs(sections) do
		local page = Util.create("ScrollingFrame", {
			Name = "Page_" .. tostring(section.id),
			Position = UDim2.fromOffset(0, top),
			Size = UDim2.new(1, 0, 1, -top),
			BackgroundTransparency = 1,
			BorderSizePixel = 0,
			CanvasSize = UDim2.new(),
			AutomaticCanvasSize = Enum.AutomaticSize.Y,
			ScrollingDirection = Enum.ScrollingDirection.Y,
			ScrollBarThickness = 6,
			Visible = sectionIndex == 1,
			Parent = panel.Body,
		})
		Util.list(page, "vertical", gap)
		Util.create("UIPadding", { PaddingRight = UDim.new(0, Tokens.number("space.md", 12)), Parent = page })
		pages[section.id] = page

		if #(section.items or {}) == 0 then
			local empty = Util.text({ name = "Empty", text = "Nothing to change here yet.", size = "body", color = "color.textMuted" })
			empty.Size = UDim2.new(1, 0, 0, rowH)
			empty.Parent = page
		end
		for index, item in ipairs(section.items or {}) do
			local row = Util.create("Frame", {
				Name = "Row_" .. tostring(item.id),
				Size = UDim2.new(1, 0, 0, rowH),
				BackgroundColor3 = Tokens.color("color.surfaceRaised"),
				BorderSizePixel = 0,
				LayoutOrder = index,
				Parent = page,
			})
			Util.corner(row, "sm")
			Util.padding(row, 0, "md")
			local label = Util.text({ name = "Label", text = item.label or tostring(item.id), size = "label", align = "Left", truncate = true })
			label.Size = UDim2.fromScale(0.5, 1)
			label.Parent = row
			local common = { anchor = Vector2.new(1, 0.5), position = UDim2.fromScale(1, 0.5), disabled = item.disabled, parent = row }
			local control = nil
			if item.kind == "toggle" then
				common.value = item.value
				common.onChanged = function(value)
					changed(item.id, value)
				end
				control = Toggle.new(common)
			elseif item.kind == "slider" then
				common.min, common.max, common.step, common.value = item.min, item.max, item.step, item.value
				common.formatValue = item.formatValue or (if item.percent then percent else nil)
				common.frameSize = UDim2.new(0.5, 0, 0, minTouch)
				-- apply live for feel, persist on release
				common.onChanged = function(value)
					if item.live ~= false then
						changed(item.id, value)
					end
				end
				common.onCommit = function(value)
					changed(item.id, value)
				end
				control = Slider.new(common)
			elseif item.kind == "dropdown" then
				common.options, common.value, common.placeholder = item.options, item.value, item.placeholder
				common.frameSize = UDim2.new(0.45, 0, 0, minTouch)
				common.onChanged = function(value)
					changed(item.id, value)
				end
				control = Dropdown.new(common)
				-- an open list must draw over the rows below it
				row.ZIndex = 100 - index
			elseif item.kind == "button" then
				control = Button.new({
					text = item.text or "Go",
					variant = item.variant or "secondary",
					size = "sm",
					anchor = common.anchor,
					position = common.position,
					disabled = item.disabled,
					parent = row,
					onActivated = function()
						if item.onActivated then
							item.onActivated()
						end
						changed(item.id, true)
					end,
				})
			end
			if control then
				controls[item.id] = control
				maid.give(control.destroy)
			end
		end
	end

	local self = { Instance = panel.Instance, Panel = panel, Controls = controls }
	function self.open()
		panel.open()
	end
	function self.close()
		panel.close()
	end
	function self.isOpen()
		return panel.isOpen()
	end
	function self.getValue(id)
		local control = controls[id]
		return if control and control.getValue then control.getValue() else nil
	end
	-- Reflect a value loaded from saved data (does not fire onChanged).
	function self.setValue(id, value)
		local control = controls[id]
		if control and control.setValue then
			control.setValue(value)
		end
	end
	function self.destroy()
		maid.clean()
	end
	return self
end

return SettingsMenu
