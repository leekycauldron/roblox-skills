-- PurchaseFlow: the honest plumbing behind a shop card. Client-side helper.
--
--   PurchaseFlow.bind(card, { kind = "gamepass", id = 123456 })          -- price, ownership, prompt
--   PurchaseFlow.bind(card, { kind = "product", id = 987654, random = true,
--       awaitGrant = function() return grantedSignal:Wait() end })
--   PurchaseFlow.softCurrency({ price = 500, balance = coins, confirmAbove = 1000,
--       itemName = "Speed Potion", onConfirm = function() remote:FireServer("buy", id) end })
--
-- What is deliberately true here:
--   * Prices are FETCHED (GetProductInfoAsync). Roblox prices vary by region, so a
--     hard-coded number is wrong for some players.
--   * Developer products are granted ONLY by the server's MarketplaceService.ProcessReceipt.
--     PromptProductPurchaseFinished does not mean the purchase succeeded, so the client
--     waits for the server's own confirmation (spec.awaitGrant) before showing success.
--   * PolicyService is asked whether paid random items are restricted for this player.
--
-- What this module refuses to do, and so offers no API for:
--   * countdown timers that reset or are not tied to a real end time;
--   * "was" prices / discounts that were never the real price;
--   * pre-selected upsells or add-ons;
--   * purchase buttons styled or placed as close / dismiss buttons;
--   * prompting a purchase the player did not ask for (on join, on death, on close).

local function use(name)
	local bundle = rawget(_G, "NRUI")
	if bundle and bundle[name] then
		return bundle[name]
	end
	return require(script.Parent.Parent:FindFirstChild(name, true))
end
local Sound = use("Sound")
local Util = use("Util")

local MarketplaceService = game:GetService("MarketplaceService")
local Players = game:GetService("Players")
local PolicyService = game:GetService("PolicyService")

local PurchaseFlow = {}

local INFO_TYPE = { gamepass = Enum.InfoType.GamePass, product = Enum.InfoType.Product, asset = Enum.InfoType.Asset }

-- kind: "gamepass" | "product" | "asset". Returns price (number) or nil, err. Yields.
function PurchaseFlow.fetchPrice(kind, id)
	local infoType = INFO_TYPE[kind]
	if not infoType then
		return nil, "unknown kind '" .. tostring(kind) .. "'"
	end
	local ok, info = pcall(function()
		if MarketplaceService.GetProductInfoAsync then
			return MarketplaceService:GetProductInfoAsync(id, infoType)
		end
		return MarketplaceService:GetProductInfo(id, infoType)
	end)
	if not ok then
		-- older engines: GetProductInfoAsync missing -> pcall error; try the legacy name once
		ok, info = pcall(function()
			return MarketplaceService:GetProductInfo(id, infoType)
		end)
	end
	if not ok or type(info) ~= "table" then
		return nil, tostring(info)
	end
	if info.PriceInRobux == nil then
		return nil, "not for sale"
	end
	return info.PriceInRobux, info
end

-- Returns true/false, or nil, err when the check itself failed (do not assume "not owned"). Yields.
function PurchaseFlow.ownsGamePass(player, id)
	local ok, owns = pcall(function()
		return MarketplaceService:UserOwnsGamePassAsync(player.UserId, id)
	end)
	if not ok then
		return nil, tostring(owns)
	end
	return owns
end

-- Returns { paidRandomItemsRestricted, paidItemTradingAllowed, adsAllowed, ok }. Yields.
-- When the lookup fails, random items are treated as restricted (the safe default).
function PurchaseFlow.policy(player)
	local ok, info = pcall(function()
		return PolicyService:GetPolicyInfoForPlayerAsync(player)
	end)
	if not ok or type(info) ~= "table" then
		return { ok = false, paidRandomItemsRestricted = true, paidItemTradingAllowed = false, adsAllowed = false, error = tostring(info) }
	end
	return {
		ok = true,
		paidRandomItemsRestricted = info.ArePaidRandomItemsRestricted == true,
		paidItemTradingAllowed = info.IsPaidItemTradingAllowed == true,
		adsAllowed = info.AreAdsAllowed == true,
		subscriptionEligible = info.IsEligibleToPurchaseSubscription == true,
	}
end

-- Opens Roblox's own purchase prompt. Only call from a button the player pressed.
function PurchaseFlow.prompt(kind, id)
	local player = Players.LocalPlayer
	if kind == "gamepass" then
		MarketplaceService:PromptGamePassPurchase(player, id)
	elseif kind == "product" then
		MarketplaceService:PromptProductPurchase(player, id)
	elseif kind == "asset" then
		MarketplaceService:PromptPurchase(player, id)
	else
		error("PurchaseFlow.prompt: unknown kind '" .. tostring(kind) .. "'", 2)
	end
end

-- Spend in-game currency. Returns "ok", "insufficient" or "confirming".
-- opts = { price, balance, onConfirm, onInsufficient?, confirmAbove?, itemName?, currencyName?, parent? }
-- The server must still validate the balance; this only decides what the UI shows.
function PurchaseFlow.softCurrency(opts)
	if opts.balance < opts.price then
		Sound.play("error")
		if opts.onInsufficient then
			opts.onInsufficient(opts.price - opts.balance)
		end
		return "insufficient"
	end
	if opts.confirmAbove and opts.price >= opts.confirmAbove then
		local Dialog = use("Dialog")
		local dialog
		dialog = Dialog.new({
			title = "Confirm purchase",
			message = string.format("Buy %s for %s %s?", opts.itemName or "this item", Util.commas(opts.price), opts.currencyName or "coins"),
			details = string.format("You have %s. You will have %s left.", Util.commas(opts.balance), Util.commas(opts.balance - opts.price)),
			confirmText = "Buy",
			cancelText = "Cancel",
			onConfirm = function()
				opts.onConfirm()
				dialog.destroy()
			end,
			onCancel = function()
				dialog.destroy()
			end,
			parent = opts.parent,
		})
		dialog.open()
		return "confirming"
	end
	opts.onConfirm()
	return "ok"
end

-- Wire a ShopCard to the real marketplace state.
-- spec = { kind = "gamepass"|"product", id, random = bool, awaitGrant = function() -> bool (yields) }
-- Returns a cleanup function.
function PurchaseFlow.bind(card, spec)
	local maid = Util.maid()
	local player = Players.LocalPlayer
	local alive = true
	maid.give(function()
		alive = false
	end)

	task.spawn(function()
		if spec.random or card.kind == "random" then
			local policy = PurchaseFlow.policy(player)
			if not alive then
				return
			end
			if policy.paidRandomItemsRestricted then
				card.setRestricted("Random items are not available for purchase in your region.")
				return
			end
		end
		if spec.kind == "gamepass" then
			local owns = PurchaseFlow.ownsGamePass(player, spec.id)
			if alive and owns then
				card.setOwned(true)
			end
		end
		local price, err = PurchaseFlow.fetchPrice(spec.kind, spec.id)
		if not alive then
			return
		end
		if price then
			card.setPrice(price)
		else
			card.setPriceError("Could not load the price (" .. tostring(err) .. ").")
		end
	end)

	maid.give(card.BuyButton.Instance.Activated:Connect(function()
		if not card.BuyButton.Instance.Interactable then
			return
		end
		card.setBusy(true)
		PurchaseFlow.prompt(spec.kind, spec.id)
	end))

	if spec.kind == "gamepass" then
		maid.give(MarketplaceService.PromptGamePassPurchaseFinished:Connect(function(who, passId, purchased)
			if who == player and passId == spec.id then
				card.setBusy(false)
				if purchased then
					card.setOwned(true)
					Sound.play("purchase")
				end
			end
		end))
	else
		-- The prompt closing only ends the busy state. Success is announced when
		-- the SERVER confirms the grant (ProcessReceipt ran), via spec.awaitGrant.
		maid.give(MarketplaceService.PromptProductPurchaseFinished:Connect(function(userId, productId)
			if userId == player.UserId and productId == spec.id then
				card.setBusy(false)
			end
		end))
		if spec.awaitGrant then
			task.spawn(function()
				while alive do
					local granted = spec.awaitGrant()
					if alive and granted then
						Sound.play("purchase")
						if spec.onGranted then
							spec.onGranted()
						end
					elseif not granted then
						break
					end
				end
			end)
		end
	end
	return maid.clean
end

return PurchaseFlow
