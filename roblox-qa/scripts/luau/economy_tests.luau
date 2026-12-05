-- economy_tests: transaction correctness. Checks implementation invariants only (a purchase
-- takes exactly its price and grants exactly its item); balance and pricing design belong to
-- the roblox-economy skill.
return function(import)
	local U = import("util")
	local Monitor = import("runtime_monitor")
	local Probe = import("state_probe")
	local Players = game:GetService("Players")
	local M = {}

	-- given: { ["leaderstats.Coins"] = 100, ["attr:Level"] = 3 } applied on the server before a case.
	function M.apply(player, given)
		for path, value in given or {} do
			local attr = path:match("^attr:(.+)$")
			if attr then
				player:SetAttribute(attr, value)
			else
				local cur = player
				for seg in path:gmatch("[^%.]+") do
					cur = cur and cur:FindFirstChild(seg)
				end
				if cur and cur:IsA("ValueBase") then
					(cur :: any).Value = value
				else
					return false, "cannot set " .. path .. " (no such Value under the player)"
				end
			end
		end
		return true
	end

	local function compare(expect, changes)
		local got = {}
		for _, c in changes do
			got[c.key] = c
		end
		local wrong, unexpected, matched = {}, {}, 0
		for key, want in expect do
			local c = got[key]
			local delta = c and (c.delta or (c.after ~= c.before and c.after)) or 0
			if delta == want then
				matched += 1
			else
				table.insert(wrong, { key = key, expectedDelta = want, actualDelta = delta })
			end
			got[key] = nil
		end
		for key, c in got do
			table.insert(unexpected, { key = key, before = c.before, after = c.after })
		end
		return wrong, unexpected, matched
	end

	function M.register(R)
		R.suite("economy", function(s)
			s.test("state_invariants", "No player holds NaN, infinite or negative balances", function(t, ctx)
				local currencies = ctx.currencies()
				for _, p in ctx.players() do
					for _, v in Probe.violations(Probe.snapshot(p), currencies) do
						t.finding({ title = "Impossible value in player state: " .. v.key .. " = " .. tostring(v.value), severityHint = "P1",
							confidence = "confirmed", system = "economy", evidence = { player = p.Name, key = v.key, value = v.value, rule = v.rule } })
					end
				end
			end)

			s.test("transactions", "Each transaction changes exactly what it should (profile: transactions)", { timeout = 240 }, function(t, ctx)
				local list = ctx.confirmed.transactions
				if not list or #list == 0 then
					t.skip("no transactions in the game profile")
				end
				local p = ctx.player(1)
				local client = ctx.client(p)
				for _, tx in list do
					local ok, why = M.apply(p, tx.given)
					if not ok then
						t.note(tx.name .. ": " .. why)
						continue
					end
					ctx.settle(0.3)
					local before = Probe.snapshot(p)
					local mark = Monitor.mark()
					if tx.class == "RemoteFunction" then
						client:invoke(tx.remote, tx.args, 1, 5)
					else
						client:fire(tx.remote, tx.args, 1)
					end
					ctx.settle(tx.settle or 0.6)
					local changes = Probe.diff(before, Probe.snapshot(p))
					local wrong, unexpected, matched = compare(tx.expect or {}, changes)
					if #wrong > 0 then
						local title = "Transaction \"" .. tx.name .. "\" does not change state as specified"
						local paid, granted = false, false
						for key, want in tx.expect do
							local hit = true
							for _, w in wrong do
								if w.key == key then
									hit = false
								end
							end
							if hit and want < 0 then
								paid = true
							elseif hit and want > 0 then
								granted = true
							end
						end
						if matched > 0 and paid and not granted then
							title = "Transaction \"" .. tx.name .. "\" takes payment without granting the item"
						elseif matched > 0 and granted and not paid then
							title = "Transaction \"" .. tx.name .. "\" grants the item without taking payment"
						end
						t.finding({ title = title, severityHint = "P1", confidence = "confirmed", system = tx.system or "economy",
							evidence = { args = U.describeArgs(tx.args or {}), given = tx.given, mismatches = wrong, allChanges = changes } })
					end
					if #unexpected > 0 and tx.strict ~= false then
						t.finding({ title = "Transaction \"" .. tx.name .. "\" has side effects not listed in the profile", severityHint = "P3",
							confidence = "info", system = tx.system or "economy", evidence = unexpected })
					end
					for _, e in Monitor.errorsSince(mark) do
						t.finding({ title = "Server error during transaction \"" .. tx.name .. "\": " .. e.message:sub(1, 100), severityHint = "P1",
							confidence = "confirmed", system = tx.system or "economy", evidence = e })
					end
				end
			end)

			s.test("concurrent_spend", "Simultaneous purchases cannot overspend (profile: transactions with a cost)", { timeout = 240 }, function(t, ctx)
				local list = {}
				for _, tx in ctx.confirmed.transactions or {} do
					local hasCost = false
					for _, want in tx.expect or {} do
						if want < 0 then
							hasCost = true
						end
					end
					if hasCost and tx.given and tx.class ~= "RemoteFunction" then
						table.insert(list, tx)
					end
				end
				if #list == 0 then
					t.skip("no transactions with a cost and a `given` balance in the game profile")
				end
				local p = ctx.player(1)
				local client = ctx.client(p)
				local currencies = ctx.currencies()
				for _, tx in list do
					-- `given` funds exactly one purchase, so at most one of the burst may succeed
					M.apply(p, tx.given)
					ctx.settle(0.3)
					local before = Probe.snapshot(p)
					local burst = tx.burst or 6
					client:fire(tx.remote, tx.args, burst)
					ctx.settle((tx.settle or 0.6) + 1)
					local after = Probe.snapshot(p)
					local changes = Probe.diff(before, after)
					local successes
					for key, want in tx.expect do
						for _, c in changes do
							if c.key == key and c.delta then
								successes = math.max(successes or 0, c.delta / want)
							end
						end
					end
					local negatives = Probe.violations(after, currencies)
					if (successes and successes > (tx.affordable or 1) + 0.01) or #negatives > 0 then
						t.finding({ title = "Race condition: " .. burst .. " simultaneous \"" .. tx.name .. "\" requests succeed "
							.. string.format("%.0f", successes or 0) .. " times on a balance that covers " .. (tx.affordable or 1), severityHint = "P0",
							confidence = "confirmed", system = tx.system or "economy",
							evidence = { given = tx.given, changes = changes, impossibleValues = negatives },
							recommendation = "The balance check and the deduction are separated by a yield. Deduct first (or hold a per-player lock), then do the yielding work, and refund on failure." })
					end
				end
			end)
		end)
	end

	return M
end
