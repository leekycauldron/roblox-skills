-- Competitive (shooter / battlegrounds) HUD, mobile-first, "competitive" theme.
--
--   local hud = build(playerGui, N)   hud.setHealth(40)   hud.setAmmo(7, 90)   hud.destroy()
--
-- Layout decisions (references/competitive-ui.md, game-hud-design.md):
--   the centre stays empty apart from the crosshair; nothing here has a backing panel
--   tier 1  health + ammo     bottom-centre, where the eye returns between fights
--   tier 1  abilities         arc around the jump button (touch) or a key-hint hotbar (keyboard)
--   tier 2  match state       top-centre, one line: score - clock - score, team colours + labels
--   tier 4  eliminations      top-right toasts, transient, never Active
-- Flat on purpose: decoration that competes with targets costs fights.
-- NOTE: the vault has no shooter coverage; this layout follows widely used
-- genre conventions and must be checked against the game's own references.

return function(parent, N)
	local Tokens, Util = N.Tokens, N.Util
	Tokens.register("competitive", N.Competitive)
	Tokens.use("competitive")
	local maid = Util.maid()
	local gui = Util.screenGui("CompetitiveHud", "hud", parent)

	-- crosshair: decorative, tiny, exempt from text/composition checks
	local cross = Util.create("Frame", {
		Name = "Crosshair",
		AnchorPoint = Vector2.new(0.5, 0.5),
		Position = UDim2.fromScale(0.5, 0.5),
		Size = UDim2.fromOffset(6, 6),
		BackgroundColor3 = Tokens.color("color.text"),
		BorderSizePixel = 0,
		Attributes = { NRUIDecorative = true },
		Parent = gui,
	})
	Util.corner(cross, "pill")
	Util.create("UIStroke", { Color = Tokens.color("color.outline"), Thickness = 1, Parent = cross })

	-- match state --------------------------------------------------------------
	local match = Util.create("Frame", {
		Name = "MatchState",
		BackgroundTransparency = 1,
		AnchorPoint = Vector2.new(0.5, 0),
		Position = UDim2.new(0.5, 0, 0, Tokens.number("space.xs", 4)),
		Size = UDim2.fromOffset(260, 32),
		Parent = gui,
	})
	Util.list(match, "horizontal", "lg", { HorizontalAlignment = Enum.HorizontalAlignment.Center, VerticalAlignment = Enum.VerticalAlignment.Center })
	local function matchText(name, str, color, order, size)
		local t = Util.text({ name = name, text = str, role = "display", size = size or "title", color = color, stroke = true, auto = "X", frameSize = UDim2.new(0, 0, 1, 0) })
		t.LayoutOrder = order
		t.Parent = match
		return t
	end
	-- team is shown by colour AND a letter, so it survives colour-blindness
	local allyScore = matchText("Ally", "A 3", "color.team.ally", 1)
	local clock = matchText("Clock", "1:42", "color.text", 2, "heading")
	local enemyScore = matchText("Enemy", "2 E", "color.team.enemy", 3)

	-- vitals ---------------------------------------------------------------------
	local vitals = Util.create("Frame", {
		Name = "Vitals",
		BackgroundTransparency = 1,
		AnchorPoint = Vector2.new(0.5, 1),
		Position = UDim2.new(0.5, 0, 1, -Tokens.number("space.md", 12)),
		Size = UDim2.fromOffset(240, 52),
		Parent = gui,
	})
	Util.list(vitals, "vertical", "xs", { HorizontalAlignment = Enum.HorizontalAlignment.Center, VerticalAlignment = Enum.VerticalAlignment.Bottom })
	local ammo = Util.text({ name = "Ammo", text = "24 / 90", role = "display", size = "title", stroke = true, frameSize = UDim2.new(1, 0, 0, 24) })
	ammo.LayoutOrder = 1
	ammo.Parent = vitals
	local health = N.ProgressBar.health({ current = 100, max = 100, parent = vitals })
	health.Instance.Size = UDim2.new(1, 0, 0, 20)
	health.Instance.LayoutOrder = 2

	-- Device-specific layout, not a scaled copy: on touch the vitals sit bottom-centre
	-- between the thumbs; with a keyboard that spot belongs to the ability hotbar,
	-- so the vitals move to the bottom-left. (Found by the device matrix: the two
	-- overlapped on desktop.)
	maid.give(Util.onLayoutChanged(function(_, input)
		local margin = Tokens.number("space.md", 12)
		if input == "touch" then
			vitals.AnchorPoint = Vector2.new(0.5, 1)
			vitals.Position = UDim2.new(0.5, 0, 1, -margin)
		else
			vitals.AnchorPoint = Vector2.new(0, 1)
			vitals.Position = UDim2.new(0, margin * 2, 1, -margin)
		end
	end))

	-- abilities ------------------------------------------------------------------
	local abilities = N.AbilityControls.new({
		abilities = { { id = "fire", label = "Fire", key = "LMB", primary = true }, { id = "dash", label = "Dash", key = "Q" }, { id = "reload", label = "Reload", key = "R" } },
		onActivated = function(id)
			if id == "dash" then
				-- demo wiring; a real game starts the cooldown from the server's answer
				return
			end
		end,
		parent = gui,
	})

	local feed = N.Toasts.new({ parent = parent, maxVisible = 3, align = "right" })

	maid.give(health.destroy)
	maid.give(abilities.destroy)
	maid.give(feed.destroy)
	return {
		Instance = gui,
		abilities = abilities,
		feed = feed,
		setHealth = function(current, max)
			health.setHealth(current, max or 100)
		end,
		setAmmo = function(clip, reserve)
			ammo.Text = string.format("%d / %d", clip, reserve)
		end,
		setScore = function(ally, enemy, seconds)
			allyScore.Text = "A " .. ally
			enemyScore.Text = enemy .. " E"
			clock.Text = Util.clock(seconds)
		end,
		destroy = function()
			maid.clean()
			gui:Destroy()
		end,
	}
end
