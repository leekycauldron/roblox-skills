-- Simulator / collection HUD, mobile-first, built from the components and the
-- "simulator" theme. The redesign of examples/flawed_simulator_hud.luau.
--
--   local build = loadstring(source)()
--   local hud = build(playerGui, N)     -- N = the component table (the bundle's _G.NRUI, or your own requires)
--   hud.destroy()
--
-- Layout decisions (see references/game-hud-design.md and simulator-ui.md):
--   tier 1  currencies            top-left of the safe area, outlined numbers, no dashboard panel
--   tier 1  the loop's one action bottom-centre, between the thumbstick and the jump button
--   tier 2  menus                 a right-hand rail in the upper half, clear of the jump button
--   tier 3  quest                 small tracker on the left, above the movement zone; hides when empty
--   tier 4  toasts                top-centre, transient, never block taps
-- Nothing sits in the centre of the screen, under the top bar, or in a native control zone.

return function(parent, N)
	local Tokens, Util = N.Tokens, N.Util
	Tokens.register("simulator", N.Simulator)
	Tokens.use("simulator")
	local maid = Util.maid()
	local space = function(name)
		return Tokens.number("space." .. name, 8)
	end

	local gui = Util.screenGui("SimulatorHud", "hud", parent)

	-- currencies -------------------------------------------------------------
	local wallet = Util.create("Frame", {
		Name = "Wallet",
		BackgroundTransparency = 1,
		Position = UDim2.fromOffset(space("md"), space("sm")),
		Size = UDim2.fromOffset(320, 48),
		Parent = gui,
	})
	Util.list(wallet, "horizontal", "md", { VerticalAlignment = Enum.VerticalAlignment.Center })
	local coins = N.CurrencyDisplay.new({ currency = "coins", amount = 12400, chip = true, parent = wallet })
	local gems = N.CurrencyDisplay.new({ currency = "gems", amount = 310, chip = true, parent = wallet })

	-- menu rail --------------------------------------------------------------
	local rail = Util.create("Frame", {
		Name = "MenuRail",
		BackgroundTransparency = 1,
		AnchorPoint = Vector2.new(1, 0),
		Position = UDim2.new(1, -space("md"), 0, space("sm")),
		Size = UDim2.fromOffset(96, 200),
		Parent = gui,
	})
	Util.list(rail, "vertical", "sm", { HorizontalAlignment = Enum.HorizontalAlignment.Right })
	local buttons = {}
	for i, spec in ipairs({ { "SHOP", "primary" }, { "PETS", "secondary" }, { "INDEX", "secondary" } }) do
		buttons[spec[1]] = N.Button.new({ text = spec[1], variant = spec[2], size = "md", width = 96, layoutOrder = i, parent = rail })
	end

	-- quest tracker ----------------------------------------------------------
	local quest = N.QuestTracker.new({
		title = "Getting started",
		objectives = { { id = "hatch", text = "Hatch eggs", current = 1, goal = 3 } },
		reward = "250 coins",
		parent = gui,
	})
	quest.Instance.Position = UDim2.fromOffset(space("md"), 64)

	-- the main action + level progress ----------------------------------------
	local action = Util.create("Frame", {
		Name = "Action",
		BackgroundTransparency = 1,
		AnchorPoint = Vector2.new(0.5, 1),
		Position = UDim2.new(0.5, 0, 1, -space("md")),
		Size = UDim2.fromOffset(220, 92),
		Parent = gui,
	})
	Util.list(action, "vertical", "sm", { HorizontalAlignment = Enum.HorizontalAlignment.Center, VerticalAlignment = Enum.VerticalAlignment.Bottom })
	local level = N.ProgressBar.new({ value = 0.6, color = "color.stat.xp", label = "LEVEL 6", showValue = true, parent = action })
	level.Instance.Size = UDim2.new(1, 0, 0, 22)
	level.Instance.LayoutOrder = 1
	local toasts = N.Toasts.new({ parent = parent, maxVisible = 3 })
	local hatch
	hatch = N.Button.new({
		text = "HATCH  250",
		variant = "accent",
		size = "lg",
		width = 220,
		layoutOrder = 2,
		primary = true,
		parent = action,
		onActivated = function()
			-- demo wiring: a real game asks the server, then reacts to its answer
			local balance = coins.get and coins.get() or 12400
			if balance < 250 then
				N.Feedback.error(hatch.Instance, "Not enough coins")
				toasts.push({ text = "Not enough coins!", kind = "error" })
				return
			end
			coins.set(balance - 250)
			quest.setProgress("hatch", 2)
			toasts.push({ text = "Hatched a Moss Fox!", kind = "success" })
		end,
	})

	maid.give(coins.destroy)
	maid.give(gems.destroy)
	maid.give(quest.destroy)
	maid.give(level.destroy)
	maid.give(hatch.destroy)
	maid.give(toasts.destroy)
	for _, b in pairs(buttons) do
		maid.give(b.destroy)
	end

	return {
		Instance = gui,
		coins = coins,
		gems = gems,
		quest = quest,
		toasts = toasts,
		buttons = buttons,
		destroy = function()
			maid.clean()
			gui:Destroy()
		end,
	}
end
