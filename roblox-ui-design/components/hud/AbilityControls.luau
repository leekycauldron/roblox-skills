-- AbilityControls: action buttons that fit the device.
--
--   local controls = AbilityControls.new({
--       abilities = { { id = "dash", label = "Dash", icon = "rbxassetid://…", key = "Q", primary = true },
--                     { id = "heal", label = "Heal", key = "E" } },
--       onActivated = function(id) … end,
--       parent = hudScreenGui,          -- a ScreenGui (CoreUISafeInsets)
--   })
--   controls.startCooldown("dash", 6)   controls.setEnabled("heal", false)
--
-- Touch: buttons sit in an arc around Roblox's jump button (read from the live
-- PlayerGui.TouchGui when it exists, otherwise from PlayerModule's layout rules),
-- never on top of it and never in the left thumbstick zone.
-- Keyboard / gamepad: the same abilities become a bottom-centre hotbar with key hints.
-- The layout is rebuilt when the device class, input type or orientation changes.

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
local Cooldown = use("Cooldown")

local Players = game:GetService("Players")

local AbilityControls = {}

-- Jump button rect in the coordinates of `container` (falls back to PlayerModule's rules).
local function jumpRect(container)
	local origin, area = container.AbsolutePosition, container.AbsoluteSize
	local player = Players.LocalPlayer
	local touchGui = player and player:FindFirstChildOfClass("PlayerGui") and player.PlayerGui:FindFirstChild("TouchGui")
	local jump = touchGui and touchGui:FindFirstChild("JumpButton", true)
	if jump and jump.AbsoluteSize.X > 0 then
		local p = jump.AbsolutePosition - origin
		return p.X, p.Y, jump.AbsoluteSize.X, true
	end
	local small = math.min(area.X, area.Y) <= Tokens.number("responsive.phoneMaxMinAxis", 500)
	local size = if small then 70 else 120
	local x = area.X - (size * 1.5 - 10)
	local y = if small then area.Y - size - 20 else area.Y - size * 1.75
	return x, y, size, false
end

function AbilityControls.new(props)
	props = props or {}
	local maid = Util.maid()
	local abilities = props.abilities or {}
	-- +4 so rounding on the arc never drops neighbours under the 8 px minimum
	local gap = math.max(8, Tokens.number("space.sm", 8)) + 4

	local root = Util.create("Frame", {
		Name = props.name or "AbilityControls",
		BackgroundTransparency = 1,
		Size = UDim2.fromScale(1, 1),
	})
	local slots = {} -- id -> { button, cooldown, controller, enabled }
	local layoutMaid = Util.maid()
	local self = { Instance = root, mode = "none" }

	local function makeSlot(ability, size, showKey)
		local button = Util.create("TextButton", {
			Name = "Ability_" .. tostring(ability.id),
			Text = "",
			AutoButtonColor = false,
			BackgroundTransparency = 1,
			Size = UDim2.fromOffset(size, size),
			Attributes = { NRUIComponent = true, NRUIPrimary = true },
			Parent = root,
		})
		local cooldown = Cooldown.new({
			icon = ability.icon,
			label = ability.label,
			keyLabel = if showKey then ability.key else nil,
			frameSize = UDim2.fromScale(1, 1),
			radius = if showKey then "md" else "pill",
			parent = button,
		})
		local slot = { button = button, cooldown = cooldown, enabled = true }
		slot.controller = Util.bindButton(button, {
			debounce = 0.05,
			onState = function(state)
				if state == "press" then
					Motion.press(button)
				else
					Motion.release(button, false)
				end
			end,
			onActivated = function()
				-- still cooling: give "not yet" feedback instead of silently ignoring the tap
				if not cooldown.isReady() then
					Motion.shake(button, 3)
					return
				end
				if props.onActivated then
					props.onActivated(ability.id)
				end
			end,
		})
		layoutMaid.give(slot.controller.destroy)
		layoutMaid.give(cooldown.destroy)
		layoutMaid.give(button)
		return slot
	end

	local function build(screenClass, input)
		-- carry cooldowns across a rebuild
		local remaining = {}
		for id, slot in pairs(slots) do
			remaining[id] = { left = slot.cooldown.remaining(), enabled = slot.enabled }
		end
		layoutMaid.clean()
		table.clear(slots)

		if input == "touch" then
			self.mode = "touch"
			local phone = screenClass == "phone"
			local size = props.buttonSize or (if phone then 60 else 84)
			size = math.max(size, 56)
			local jx, jy, jsize = jumpRect(root)
			local cx, cy = jx + jsize / 2, jy + jsize / 2
			local area = root.AbsoluteSize
			-- arc from "left of jump" sweeping up to "above jump"; a second ring if needed
			local perRing = 3
			for i, ability in ipairs(abilities) do
				local ring = math.floor((i - 1) / perRing)
				local index = (i - 1) % perRing
				local count = math.min(perRing, #abilities - ring * perRing)
				local radius = jsize / 2 + gap + size / 2 + ring * (size + gap)
				if count > 1 then
					-- wide enough that neighbours on a 90 degree arc keep `gap` between them
					local step = math.rad(90 / (count - 1))
					radius = math.max(radius, (size + 8 + gap) / (2 * math.sin(step / 2)))
				end
				local t = if count == 1 then 0.5 else index / (count - 1)
				local angle = math.rad(180 + t * 90) -- 180 = left, 270 = up
				local x = cx + math.cos(angle) * radius
				local y = cy + math.sin(angle) * radius
				-- keep inside the container and out of the left 45% (thumbstick side)
				x = math.clamp(x, math.max(area.X * 0.45, size / 2), area.X - size / 2 - gap)
				y = math.clamp(y, size / 2 + gap, area.Y - size / 2 - gap)
				local slot = makeSlot(ability, if ability.primary then size + 8 else size, false)
				slot.button.AnchorPoint = Vector2.new(0.5, 0.5)
				slot.button.Position = UDim2.fromOffset(x, y)
				slots[ability.id] = slot
			end
		else
			self.mode = "hotbar"
			local size = props.buttonSize or Tokens.number("button.height.lg", 60)
			local total = #abilities * size + math.max(0, #abilities - 1) * gap
			for i, ability in ipairs(abilities) do
				local slot = makeSlot(ability, size, true)
				slot.button.AnchorPoint = Vector2.new(0, 1)
				slot.button.Position = UDim2.new(0.5, -total / 2 + (i - 1) * (size + gap), 1, -Tokens.number("space.md", 12))
				slots[ability.id] = slot
			end
		end
		for id, state in pairs(remaining) do
			local slot = slots[id]
			if slot then
				if state.left > 0 then
					slot.cooldown.start(state.left)
				end
				if not state.enabled then
					self.setEnabled(id, false)
				end
			end
		end
	end

	function self.startCooldown(id, seconds)
		if slots[id] then
			slots[id].cooldown.start(seconds)
		end
	end
	function self.setReady(id)
		if slots[id] then
			slots[id].cooldown.setReady()
		end
	end
	function self.setCharges(id, n)
		if slots[id] then
			slots[id].cooldown.setCharges(n)
		end
	end
	function self.setEnabled(id, enabled)
		local slot = slots[id]
		if slot then
			slot.enabled = enabled
			slot.controller.setEnabled(enabled)
			slot.button.Visible = true
			slot.cooldown.Instance.BackgroundTransparency = if enabled then 0 else 0.5
		end
	end
	function self.setAbilities(list)
		abilities = list
		build(Util.screenClass(), Util.inputKind())
	end
	function self.destroy()
		layoutMaid.clean()
		maid.clean()
		root:Destroy()
	end

	if props.parent then
		root.Parent = props.parent
	end
	-- rebuild on device / input / orientation change, and once the container has a size
	maid.give(Util.onLayoutChanged(function(screenClass, input)
		build(screenClass, input)
	end))
	maid.give(root:GetPropertyChangedSignal("AbsoluteSize"):Connect(function()
		if self.mode == "touch" then
			build(Util.screenClass(), Util.inputKind())
		end
	end))
	return self
end

return AbilityControls
