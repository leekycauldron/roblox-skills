-- ItemCard: one inventory / collection cell, and a larger character-select card.
--
--   local card = ItemCard.new({ name = "Fire Sword", icon = "rbxassetid://…", rarity = "epic",
--       quantity = 3, level = 12, onActivated = function() … end, parent = grid })
--   card.setSelected(true)  card.setEquipped(true)  card.setLocked(true, "Reach level 10")
--   card.setQuantity(4)     card.update({ name = …, rarity = … })   -- rebind (used by InventoryGrid)
--
--   local hero = ItemCard.character({ name = "Ranger", role = "Ranged • 120 HP", owned = false,
--       priceText = "2,500", onActivated = select, parent = row })
--
-- Rarity is carried by the border colour AND a text label, locked by dimming
-- AND a lock glyph with the reason, selected by a ring AND a slight scale.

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

local ItemCard = {}

local LOCK = "🔒"

local function build(props, portrait)
	props = props or {}
	local maid = Util.maid()
	local minTouch = Tokens.number("button.minTouch", 44)
	local size = props.size or (if portrait then Vector2.new(150, 210) else Vector2.new(88, 104))
	if typeof(size) == "number" then
		size = Vector2.new(size, size)
	end
	size = Vector2.new(math.max(size.X, minTouch), math.max(size.Y, minTouch))
	local pad = Tokens.number("space.xs", 4)
	local state = {
		name = props.name or "",
		rarity = props.rarity,
		quantity = props.quantity,
		level = props.level,
		equipped = props.equipped or false,
		locked = props.locked or false,
		lockReason = props.lockReason,
		selected = props.selected or false,
		isNew = props.new or false,
		icon = props.icon,
		footer = props.footer,
	}

	local root = Util.create("TextButton", {
		Name = props.name_ or (if portrait then "CharacterCard" else "ItemCard"),
		Text = "",
		AutoButtonColor = false,
		BackgroundColor3 = Tokens.color("color.surfaceRaised"),
		BorderSizePixel = 0,
		Size = props.frameSize or UDim2.fromOffset(size.X, size.Y),
		LayoutOrder = props.layoutOrder or 0,
		Attributes = { NRUIComponent = true },
	})
	Util.corner(root, "md")
	local border = Util.create("UIStroke", { Name = "RarityBorder", ApplyStrokeMode = Enum.ApplyStrokeMode.Border, Thickness = 3, Parent = root })

	local captionPx = Tokens.textSize("caption")
	local footerHeight = if portrait then captionPx * 2 + pad * 3 else 0
	local plateHeight = captionPx + pad * 2
	local art = Util.create("Frame", {
		Name = "Art",
		BackgroundTransparency = 1,
		Position = UDim2.fromOffset(pad, pad),
		Size = UDim2.new(1, -pad * 2, 1, -(plateHeight * 2 + footerHeight + pad * 2)),
		Parent = root,
	})
	local image = Util.create("ImageLabel", { Name = "Icon", BackgroundTransparency = 1, Size = UDim2.fromScale(1, 1), ScaleType = Enum.ScaleType.Fit, Parent = art })
	local initial = Util.text({ name = "Initial", role = "display", size = "heading", color = "color.textMuted" })
	initial.Parent = art

	-- The rarity word must never truncate ("LEGENDA…"): shrink it to fit instead.
	local rarityLabel = Util.text({ name = "Rarity", role = "strong", size = "caption" })
	rarityLabel.TextScaled = true
	Util.create("UITextSizeConstraint", { MinTextSize = 10, MaxTextSize = Tokens.textSize("caption"), Parent = rarityLabel })
	rarityLabel.AnchorPoint = Vector2.new(0, 1)
	rarityLabel.Position = UDim2.new(0, pad, 1, -(plateHeight + footerHeight + pad))
	rarityLabel.Size = UDim2.new(1, -pad * 2, 0, plateHeight)
	rarityLabel.Parent = root
	local nameLabel = Util.text({ name = "Name", role = if portrait then "display" else "body", size = if portrait then "label" else "caption", truncate = true })
	nameLabel.AnchorPoint = Vector2.new(0, 1)
	nameLabel.Position = UDim2.new(0, pad, 1, -(footerHeight + pad))
	nameLabel.Size = UDim2.new(1, -pad * 2, 0, plateHeight)
	nameLabel.Parent = root
	local footer = nil
	if portrait then
		footer = Util.text({ name = "Footer", size = "caption", color = "color.textMuted", wrap = true })
		footer.AnchorPoint = Vector2.new(0, 1)
		footer.Position = UDim2.new(0, pad, 1, -pad)
		footer.Size = UDim2.new(1, -pad * 2, 0, footerHeight - pad)
		footer.Parent = root
	end

	local function badge(name, anchor, colorPath, textColor)
		local b = Util.text({ name = name, role = "strong", size = "caption", color = textColor or "color.textInverse", stroke = false, auto = "XY" })
		b.BackgroundTransparency = 0
		b.BackgroundColor3 = Tokens.color(colorPath)
		b.AnchorPoint = anchor
		b.Position = UDim2.new(anchor.X, if anchor.X == 0 then pad else -pad, anchor.Y, if anchor.Y == 0 then pad else -pad)
		b.ZIndex = 3
		b.Visible = false
		Util.corner(b, "sm")
		Util.create("UIPadding", { PaddingLeft = UDim.new(0, pad), PaddingRight = UDim.new(0, pad), Parent = b })
		b.Parent = root
		return b
	end
	local quantity = badge("Quantity", Vector2.new(1, 0), "color.surfaceSunken", "color.text")
	local level = badge("Level", Vector2.new(0, 0), "color.surfaceSunken", "color.text")
	local equipped = badge("Equipped", Vector2.new(0, 0), "color.semantic.success")
	equipped.Text = "✓ EQUIPPED"
	local newBadge = badge("New", Vector2.new(1, 0), "color.accent")
	newBadge.Text = "NEW"

	-- covers the art and rarity rows; the item name stays readable underneath
	local lockOverlay = Util.create("Frame", { Name = "Locked", BackgroundColor3 = Tokens.color("color.surfaceSunken"), BackgroundTransparency = 0.15, BorderSizePixel = 0, Size = UDim2.new(1, 0, 1, -(plateHeight + footerHeight + pad)), ZIndex = 4, Visible = false, Parent = root })
	Util.corner(lockOverlay, "md")
	local lockText = Util.text({ name = "Reason", size = "caption", wrap = true, stroke = true })
	lockText.ZIndex = 5
	lockText.Parent = lockOverlay
	Util.padding(lockOverlay, "xs")

	local ring = Util.create("Frame", { Name = "SelectionRing", BackgroundTransparency = 1, Size = UDim2.fromScale(1, 1), ZIndex = 6, Visible = false, Parent = root })
	Util.corner(ring, "md")
	Util.create("UIStroke", { ApplyStrokeMode = Enum.ApplyStrokeMode.Border, Thickness = 4, Color = Tokens.color("color.accent"), Parent = ring })

	local focused = false
	local function paint()
		local known = state.rarity ~= nil and Tokens.get("color.rarity." .. state.rarity) ~= nil
		local rarityColor = if known then Tokens.color("color.rarity." .. state.rarity) else Tokens.color("color.outline")
		border.Color = rarityColor
		rarityLabel.Text = if state.rarity then string.upper(state.rarity) else ""
		rarityLabel.TextColor3 = rarityColor
		nameLabel.Text = state.name
		image.Image = state.icon or ""
		image.ImageTransparency = if state.locked then 0.5 else 0
		initial.Visible = (state.icon == nil or state.icon == "") and not state.locked
		rarityLabel.Visible = not state.locked
		initial.Text = string.upper(string.sub(state.name, 1, 1))
		quantity.Visible = state.quantity ~= nil and state.quantity > 1 and not state.isNew
		quantity.Text = "x" .. Util.abbreviate(state.quantity or 0)
		level.Visible = state.level ~= nil and not state.equipped
		level.Text = "Lv " .. tostring(state.level or 0)
		equipped.Visible = state.equipped
		newBadge.Visible = state.isNew
		lockOverlay.Visible = state.locked
		lockText.Text = LOCK .. (if state.lockReason then "\n" .. state.lockReason else " Locked")
		ring.Visible = state.selected or focused
		if footer then
			footer.Text = state.footer or ""
		end
	end
	paint()

	local controller = Util.bindButton(root, {
		onState = function(interaction)
			focused = interaction == "focus"
			ring.Visible = state.selected or focused
			if interaction == "press" then
				Motion.press(root)
			elseif interaction == "hover" then
				Motion.hover(root, true)
			else
				Motion.release(root, false)
			end
		end,
		onActivated = function()
			if props.onActivated then
				props.onActivated(state)
			end
		end,
	})
	maid.give(controller.destroy)
	maid.give(Tokens.onChanged(function()
		root.BackgroundColor3 = Tokens.color("color.surfaceRaised")
		paint()
	end))

	local self = { Instance = root, state = state }
	function self.setSelected(v)
		state.selected = v
		paint()
		if v then
			state.isNew = false
			newBadge.Visible = false
		end
	end
	function self.setEquipped(v)
		state.equipped = v
		paint()
	end
	function self.setLocked(v, reason)
		state.locked = v
		state.lockReason = reason or state.lockReason
		paint()
	end
	function self.setQuantity(n)
		local grew = n > (state.quantity or 0)
		state.quantity = n
		paint()
		if grew then
			Motion.pop(quantity, 1.3)
		end
	end
	-- Rebind this card to another item without recreating instances.
	function self.update(item)
		for key in pairs({ name = 1, rarity = 1, quantity = 1, level = 1, icon = 1, footer = 1, lockReason = 1 }) do
			state[key] = item[key]
		end
		state.equipped = item.equipped or false
		state.locked = item.locked or false
		state.selected = item.selected or false
		state.isNew = item.new or false
		props.onActivated = item.onActivated or props.onActivated
		paint()
	end
	function self.destroy()
		maid.clean()
		root:Destroy()
	end
	if props.parent then
		root.Parent = props.parent
	end
	return self
end

function ItemCard.new(props)
	return build(props, false)
end

-- Character selection card. Extra props: role (stat line), owned, priceText.
function ItemCard.character(props)
	props = table.clone(props or {})
	local line = props.role or ""
	local status = if props.owned then "Owned" else (if props.priceText then "Price: " .. props.priceText else "")
	props.footer = line .. (if line ~= "" and status ~= "" then "\n" else "") .. status
	return build(props, true)
end

return ItemCard
