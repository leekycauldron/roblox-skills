-- mock_marketplace: a proxy over MarketplaceService for instrumented server scripts. It captures
-- the receipt callback so tests can deliver mocked receipts, answers ownership checks from the
-- run configuration, and records prompts instead of opening purchase dialogs. No Robux moves.
-- Outside an active QA run `M.service` IS the real service.
return function(import)
	local U = import("util")
	local HttpService = game:GetService("HttpService")
	local Real = game:GetService("MarketplaceService")
	local M = {}

	local active = false
	local cfg = { ownedGamePasses = nil, productInfo = nil }
	local receiptHandler = nil
	local boundHandlers = {}
	local assignments = {} -- every ProcessReceipt assignment observed, in order
	local prompts = {}
	local ownershipChecks = {}

	local PROMPTS = { PromptProductPurchase = true, PromptGamePassPurchase = true, PromptPurchase = true,
		PromptBulkPurchase = true, PromptPremiumPurchase = true, PromptSubscriptionPurchase = true }

	local service = {}
	setmetatable(service, {
		__index = function(_, k)
			if PROMPTS[k] then
				return function(_, player, id, ...)
					table.insert(prompts, { method = k, player = typeof(player) == "Instance" and player.Name or tostring(player), id = id })
				end
			elseif k == "UserOwnsGamePassAsync" then
				return function(_, userId, passId)
					table.insert(ownershipChecks, { userId = userId, passId = passId })
					if cfg.ownedGamePasses then
						local list = cfg.ownedGamePasses[tostring(userId)] or cfg.ownedGamePasses["*"] or {}
						return table.find(list, passId) ~= nil
					end
					return Real:UserOwnsGamePassAsync(userId, passId)
				end
			elseif k == "GetProductInfo" or k == "GetProductInfoAsync" then
				return function(_, id, infoType)
					local info = cfg.productInfo and cfg.productInfo[tostring(id)]
					if info then
						return info
					end
					return (Real :: any)[k](Real, id, infoType)
				end
			elseif k == "BindReceiptHandler" then
				return function(_, transactionType, handler, filter)
					table.insert(boundHandlers, { transactionType = tostring(transactionType), handler = handler })
					return pcall(function()
						return (Real :: any):BindReceiptHandler(transactionType, handler, filter)
					end)
				end
			end
			local v = (Real :: any)[k]
			if type(v) == "function" then
				return function(_, ...)
					return v(Real, ...)
				end
			end
			return v
		end,
		__newindex = function(_, k, v)
			if k == "ProcessReceipt" then
				receiptHandler = v
				table.insert(assignments, (debug.traceback("", 2):gsub("^%s+", "")))
			end
			(Real :: any)[k] = v
		end,
	})

	function M.isActive()
		return active
	end

	function M.handler()
		return receiptHandler
	end

	function M.info()
		return { processReceiptAssignments = assignments, boundHandlers = #boundHandlers, prompts = prompts,
			ownershipChecks = #ownershipChecks }
	end

	function M.makeReceipt(player, productId, overrides)
		local r = {
			PurchaseId = "qa-" .. HttpService:GenerateGUID(false),
			PlayerId = typeof(player) == "Instance" and player.UserId or player,
			ProductId = productId,
			PlaceIdWherePurchased = game.PlaceId,
			CurrencySpent = 0,
			CurrencyType = Enum.CurrencyType.Robux,
		}
		for k, v in overrides or {} do
			r[k] = v
		end
		return r
	end

	-- Deliver a receipt to the game's handler. Returns { called, ok, decision, granted, error, seconds }.
	function M.process(receipt, timeout)
		local handler = receiptHandler
		local viaBind = false
		if not handler and #boundHandlers > 0 then
			handler = boundHandlers[#boundHandlers].handler
			viaBind = true
		end
		if not handler then
			return { called = false, error = "no receipt handler was captured (ProcessReceipt never assigned by instrumented code)" }
		end
		local done, ok, decision = false, false, nil
		local t0 = os.clock()
		local thread = task.spawn(function()
			ok, decision = pcall(handler, table.clone(receipt))
			done = true
		end)
		while not done and os.clock() - t0 < (timeout or 10) do
			task.wait()
		end
		if not done then
			task.cancel(thread)
			return { called = true, ok = false, error = "handler did not return within " .. (timeout or 10) .. "s", seconds = os.clock() - t0 }
		end
		local granted = decision == Enum.ProductPurchaseDecision.PurchaseGranted
		if viaBind then
			granted = tostring(decision):find("Processed", 1, true) ~= nil and tostring(decision):find("Not", 1, true) == nil
		end
		return { called = true, ok = ok, decision = tostring(decision), granted = ok and granted, error = not ok and tostring(decision) or nil,
			seconds = os.clock() - t0 }
	end

	local config = U.config()
	local opt = config and config.options and config.options.marketplace
	if config and opt ~= false then
		active = true
		if type(opt) == "table" then
			for k, v in opt do
				cfg[k] = v
			end
		end
	end
	M.service = active and service or Real

	return M
end
