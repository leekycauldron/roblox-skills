-- purchase_tests: developer product fulfilment with mocked receipts. No purchase prompt is
-- opened and no Robux is spent: receipts are tables built by the mock and handed to the game's
-- own receipt handler. Needs the place instrumented so the handler can be captured.
return function(import)
	local U = import("util")
	local Monitor = import("runtime_monitor")
	local Probe = import("state_probe")
	local M = {}

	local function products(ctx)
		local list = {}
		for _, p in ctx.confirmed.products or {} do
			table.insert(list, type(p) == "table" and p or { id = p })
		end
		if #list == 0 then
			local m = ctx.profile.monetization
			for _, id in (m and m.productIdCandidates) or {} do
				table.insert(list, { id = id, unconfirmed = true })
			end
		end
		return list
	end

	local function need(t, ctx)
		if not ctx.market then
			t.blocked("MarketplaceService mock is not installed; rerun with QA.install{ instrument = true } on a local copy of the place")
		end
		if not ctx.market.handler() and ctx.market.info().boundHandlers == 0 then
			t.blocked("no receipt handler was captured: the game never assigned ProcessReceipt through instrumented server code")
		end
		local list = products(ctx)
		if #list == 0 then
			t.blocked("no developer product ids known; add `products` to the game profile")
		end
		return ctx.market, list
	end

	function M.register(R)
		R.suite("purchases", function(s)
			s.test("single_receipt_callback", "ProcessReceipt is assigned exactly once", function(t, ctx)
				if not ctx.market then
					t.blocked("MarketplaceService mock is not installed")
				end
				local info = ctx.market.info()
				local n = #info.processReceiptAssignments
				if n == 0 and info.boundHandlers == 0 then
					t.skip("the game does not handle receipts")
				end
				if n > 1 then
					t.finding({ title = "ProcessReceipt is assigned " .. n .. " times; only the last handler runs", severityHint = "P0",
						confidence = "confirmed", system = "monetization", evidence = info.processReceiptAssignments,
						recommendation = "Use one receipt handler that dispatches by ProductId." })
				end
			end)

			s.test("receipt_grants", "A valid receipt is granted and acknowledged", { timeout = 120 }, function(t, ctx)
				local market, list = need(t, ctx)
				local p = ctx.player(1)
				for _, product in list do
					local before = Probe.snapshot(p)
					local res = market.process(market.makeReceipt(p, product.id))
					ctx.settle(0.5)
					local changes = Probe.diff(before, Probe.snapshot(p))
					t.note(string.format("product %s -> %s, %d state changes", tostring(product.id), tostring(res.decision), #changes))
					if not res.ok then
						t.finding({ title = "Receipt handler throws for product " .. tostring(product.id), severityHint = "P0", confidence = "confirmed",
							system = "monetization", evidence = res,
							recommendation = "An error is treated as not processed and the receipt is redelivered; fix the error so the purchase can complete." })
					elseif res.granted and #changes == 0 and not product.noVisibleState then
						t.finding({ title = "Purchase acknowledged but nothing was granted (product " .. tostring(product.id) .. ")", severityHint = "P0",
							confidence = product.unconfirmed and "suspected" or "confirmed", system = "monetization", evidence = { result = res },
							recommendation = "Return PurchaseGranted only after the reward has been applied and saved." })
					elseif not res.granted and not product.unconfirmed then
						t.finding({ title = "Valid receipt is not acknowledged (product " .. tostring(product.id) .. ")", severityHint = "P1", confidence = "suspected",
							system = "monetization", evidence = { result = res, changes = changes },
							recommendation = "The player is charged again on rejoin or refunded after the retry window; check why the handler declined." })
					end
					for key, want in product.expect or {} do
						local got
						for _, c in changes do
							if c.key == key then
								got = c.delta or c.after
							end
						end
						if got ~= want then
							t.finding({ title = "Product " .. tostring(product.id) .. " grants the wrong amount of " .. key, severityHint = "P1",
								confidence = "confirmed", system = "monetization", evidence = { key = key, expected = want, actual = got or 0 } })
						end
					end
				end
			end)

			s.test("duplicate_receipt", "Delivering the same receipt twice grants once", { timeout = 120 }, function(t, ctx)
				local market, list = need(t, ctx)
				local p = ctx.player(1)
				for _, product in list do
					local receipt = market.makeReceipt(p, product.id)
					local s0 = Probe.snapshot(p)
					local first = market.process(receipt)
					ctx.settle(0.5)
					local s1 = Probe.snapshot(p)
					local second = market.process(receipt)
					ctx.settle(0.5)
					local s2 = Probe.snapshot(p)
					local grant1, grant2 = Probe.diff(s0, s1), Probe.diff(s1, s2)
					if #grant1 == 0 then
						t.note("product " .. tostring(product.id) .. ": first delivery changed nothing; duplicate handling not assessed")
					elseif #grant2 > 0 then
						t.finding({ title = "Duplicate developer product fulfilment (product " .. tostring(product.id) .. ")", severityHint = "P0",
							confidence = "confirmed", system = "monetization",
							evidence = { purchaseId = receipt.PurchaseId, firstDelivery = { decision = first.decision, changes = grant1 },
								secondDelivery = { decision = second.decision, changes = grant2 } },
							recommendation = "Record receipt.PurchaseId with the player's data (in the same UpdateAsync as the grant) and skip the grant when it is already recorded." })
					end
				end
			end)

			s.test("concurrent_duplicate_receipt", "The same receipt delivered twice at once grants once", { timeout = 120 }, function(t, ctx)
				local market, list = need(t, ctx)
				local p = ctx.player(1)
				local product = list[1]
				local single0 = Probe.snapshot(p)
				market.process(market.makeReceipt(p, product.id))
				ctx.settle(0.5)
				local single = Probe.diff(single0, Probe.snapshot(p))
				local receipt = market.makeReceipt(p, product.id)
				local before = Probe.snapshot(p)
				local pending = 2
				for _ = 1, 2 do
					task.spawn(function()
						market.process(receipt)
						pending -= 1
					end)
				end
				U.waitFor(function()
					return pending == 0
				end, 15)
				ctx.settle(0.5)
				local both = Probe.diff(before, Probe.snapshot(p))
				for _, c in single do
					if c.delta and c.delta ~= 0 then
						for _, d in both do
							if d.key == c.key and d.delta and math.abs(d.delta) > math.abs(c.delta) * 1.5 then
								t.finding({ title = "Race in receipt idempotency: concurrent delivery grants twice", severityHint = "P0", confidence = "confirmed",
									system = "monetization", evidence = { key = c.key, oneGrant = c.delta, concurrentDelivery = d.delta },
									recommendation = "Mark the PurchaseId as in progress before any yield, or do the check and the grant inside one UpdateAsync." })
							end
						end
					end
				end
			end)

			s.test("unknown_product", "A receipt for an unknown product is not acknowledged", function(t, ctx)
				local market = need(t, ctx)
				local p = ctx.player(1)
				local before = Probe.snapshot(p)
				local res = market.process(market.makeReceipt(p, 999999999001))
				ctx.settle(0.4)
				local changes = Probe.diff(before, Probe.snapshot(p))
				if res.granted then
					t.finding({ title = "Receipt for an unknown product is acknowledged with nothing granted", severityHint = "P1", confidence = "confirmed",
						system = "monetization", evidence = { result = res, changes = changes },
						recommendation = "Return NotProcessedYet for products the handler does not recognise, so a product added later is not silently consumed." })
				end
				if not res.ok then
					t.note("handler threw on an unknown product: " .. tostring(res.error))
				end
			end)

			s.test("buyer_not_in_server", "A receipt for an absent player is not acknowledged", function(t, ctx)
				local market, list = need(t, ctx)
				local mark = ctx.datastore and ctx.datastore.mark() or nil
				local absentId = 1999999999
				local res = market.process(market.makeReceipt(absentId, list[1].id))
				local persisted = false
				if ctx.datastore then
					for _, op in ctx.datastore.opsSince(mark) do
						if op.ok and op.op ~= "GetAsync" and op.key:find(tostring(absentId), 1, true) then
							persisted = true
						end
					end
				end
				if res.granted and not persisted then
					t.finding({ title = "Purchase acknowledged for a player who is not in the server", severityHint = "P0", confidence = "confirmed",
						system = "monetization", evidence = { result = res, grantPersistedToDataStore = persisted },
						recommendation = "Return NotProcessedYet when the buyer is absent or their data is not loaded. Products sold outside the game deliver receipts at join, before data may be ready." })
				end
			end)

			s.test("failed_grant_not_acknowledged", "A purchase is not acknowledged when its grant cannot be saved", { timeout = 120 }, function(t, ctx)
				local market, list = need(t, ctx)
				if not ctx.datastore then
					t.blocked("needs the DataStore mock to simulate a failed save")
				end
				local p = ctx.player(1)
				local mark = ctx.datastore.mark()
				ctx.datastore.configure({ failWrites = true, failReads = true })
				local res = market.process(market.makeReceipt(p, list[1].id), 20)
				ctx.datastore.configure({ failWrites = false, failReads = false })
				local attempted = false
				for _, op in ctx.datastore.opsSince(mark) do
					attempted = true
				end
				if not attempted then
					t.note("the receipt handler made no DataStore call; the grant is held in memory only until the next save")
					if res.granted then
						t.finding({ title = "Purchase is acknowledged before the grant is saved", severityHint = "P1", confidence = "suspected",
							system = "monetization", evidence = { result = res, dataStoreCallsDuringReceipt = 0 },
							recommendation = "If the server stops before the next save, the player has paid and the reward is lost. Save (or record the PurchaseId) before returning PurchaseGranted." })
					end
				elseif res.granted then
					t.finding({ title = "Purchase acknowledged although saving the grant failed", severityHint = "P0", confidence = "confirmed",
						system = "monetization", evidence = { result = res },
						recommendation = "Return NotProcessedYet when the save fails; Roblox will deliver the receipt again." })
				end
			end)
		end)
	end

	return M
end
