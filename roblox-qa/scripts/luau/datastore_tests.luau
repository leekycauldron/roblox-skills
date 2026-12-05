-- datastore_tests: persistence under failure, using the mock DataStore only. These tests need
-- the place to be instrumented (QA.install{ instrument = true }); otherwise they report
-- "blocked" rather than touching a real store.
return function(import)
	local U = import("util")
	local Monitor = import("runtime_monitor")
	local Players = game:GetService("Players")
	local M = {}

	M.SENTINEL = { __qaSentinel = true, Coins = 987654, Level = 42, Inventory = { "QA_Item_A", "QA_Item_B" } }

	local function requireMock(t, ctx)
		if not ctx.datastore then
			t.blocked("DataStore mock is not installed; rerun with QA.install{ instrument = true } on a local copy of the place")
		end
		return ctx.datastore
	end

	-- Only errors caused by the injected failure: its message carries the mock's marker.
	-- Other errors in the same window belong to other tests.
	local function storeErrors(mark)
		local out = {}
		for _, e in Monitor.errorsSince(mark) do
			local text = e.message .. " " .. tostring(e.trace)
			if text:find("roblox-qa simulated", 1, true) or text:find("Cannot store value", 1, true) then
				table.insert(out, e)
			end
		end
		return out
	end

	local function restore(ds)
		ds.configure({ failReads = false, failWrites = false, failFirstReads = 0, latency = 0, seedAnyKey = false })
	end

	-- Adds one player, lets the game load it, has it leave, and returns its name and user id.
	local function joinAndLeave(t, ctx, stay)
		local before = ctx.players()
		local ok, why = ctx.ensurePlayers(#before + 1)
		if not ok then
			t.blocked(why)
		end
		local newcomer
		for _, p in ctx.players() do
			if not table.find(before, p) then
				newcomer = p
			end
		end
		t.truthy(newcomer, "no new player joined")
		local info = { name = newcomer.Name, userId = newcomer.UserId, kicked = false }
		task.wait(stay or 3)
		if newcomer.Parent then
			local left = ctx.client(newcomer):leave()
			if not left then
				t.note("client could not leave cleanly")
			end
		else
			info.kicked = true
		end
		task.wait(3)
		return info
	end

	function M.register(R)
		R.suite("datastore", function(s)
			s.teardown(function(ctx)
				if ctx.datastore then
					restore(ctx.datastore)
				end
			end)

			s.test("load_failure_no_overwrite", "A failed load never replaces stored data with defaults", { timeout = 120 }, function(t, ctx)
				local ds = requireMock(t, ctx)
				ds.configure({ failReads = true, seedAnyKey = M.SENTINEL })
				local mark = ds.mark()
				local logMark = Monitor.mark()
				local info = joinAndLeave(t, ctx)
				ds.configure({ failReads = false })
				local analysis = ds.analyze(mark)
				if analysis.totalOps == 0 then
					t.skip("the game made no DataStore calls for a joining player")
				end
				if info.kicked then
					t.note("the game removed the player when its data failed to load (a safe response)")
				end
				for _, f in analysis.findings do
					if f.kind == "write-after-failed-read" then
						t.finding({
							title = "Failed DataStore load is followed by a save that overwrites the player's data", severityHint = "P0",
							confidence = "confirmed", system = "persistence",
							evidence = { player = info.name, key = f.key, storedDataReplaced = f.existingDataOverwritten, operations = f.ops,
								storedBefore = M.SENTINEL },
							recommendation = "Track whether the load succeeded. If it did not, never save for that session (and retry the load or remove the player).",
						})
					end
				end
				local errs = storeErrors(logMark)
				if #errs > 0 then
					t.finding({ title = "Unhandled error when a DataStore read fails: " .. errs[1].message:sub(1, 100), severityHint = "P1",
						confidence = "confirmed", system = "persistence", evidence = errs[1],
						recommendation = "Wrap the call in pcall and decide explicitly what a failed load means for the session." })
				end
			end)

			s.test("save_failure_handling", "A failed save is retried or reported, never thrown", { timeout = 120 }, function(t, ctx)
				local ds = requireMock(t, ctx)
				ds.configure({ failWrites = true })
				local mark = ds.mark()
				local logMark = Monitor.mark()
				local info = joinAndLeave(t, ctx)
				ds.configure({ failWrites = false })
				local analysis = ds.analyze(mark)
				local attempts, anyKey = 0, false
				for _, k in analysis.keys do
					anyKey = true
					attempts = math.max(attempts, k.writesFailed)
				end
				if not anyKey then
					t.skip("the game made no DataStore calls for this player")
				end
				local errs = storeErrors(logMark)
				if #errs > 0 then
					t.finding({ title = "Unhandled error when a DataStore write fails: " .. errs[1].message:sub(1, 100), severityHint = "P1",
						confidence = "confirmed", system = "persistence", evidence = errs[1] })
				end
				if attempts == 0 then
					t.note("no write was attempted when " .. info.name .. " left; see save_on_leave")
				elseif attempts == 1 then
					t.finding({ title = "A failed save is not retried", severityHint = "P1", confidence = "suspected", system = "persistence",
						evidence = { player = info.name, failedWriteAttempts = attempts },
						recommendation = "Retry with backoff, and keep the session's data until the write succeeds or the server closes." })
				else
					t.note("failed write was retried " .. attempts .. " times")
				end
			end)

			s.test("save_on_leave", "Leaving the server writes the player's data", { timeout = 120 }, function(t, ctx)
				local ds = requireMock(t, ctx)
				restore(ds)
				local mark = ds.mark()
				local info = joinAndLeave(t, ctx)
				local reads, writes = 0, 0
				for _, op in ds.opsSince(mark) do
					if op.key:find(tostring(info.userId), 1, true) then
						if op.op == "GetAsync" then
							reads += 1
						elseif op.ok and (op.op == "SetAsync" or op.op == "UpdateAsync") then
							writes += 1
						end
					end
				end
				if reads == 0 and writes == 0 then
					t.skip("no DataStore key contains this player's UserId; the game may key data differently (add a project test)")
				end
				if writes == 0 then
					t.finding({ title = "No save when a player leaves", severityHint = "P1", confidence = "suspected", system = "persistence",
						evidence = { player = info.name, reads = reads, writes = writes },
						recommendation = "Confirm whether saving is skipped for unchanged data. If not, save in PlayerRemoving and in BindToClose." })
				end
			end)

			s.test("stored_values_are_valid", "Nothing unsaveable is written (NaN, mixed tables, instances)", function(t, ctx)
				local ds = requireMock(t, ctx)
				for _, f in ds.analyze(0).findings do
					if f.kind == "invalid-data" then
						t.finding({ title = "The game tries to save a value DataStores reject", severityHint = "P1", confidence = "confirmed",
							system = "persistence", evidence = f,
							recommendation = "A rejected write means the whole save fails. Sanitize the value before saving." })
					end
				end
			end)

			s.test("historical_saves", "Old save formats load without errors (profile: saveFixtures)", { timeout = 240 }, function(t, ctx)
				local ds = requireMock(t, ctx)
				local fixtures = ctx.confirmed.saveFixtures
				if not fixtures or #fixtures == 0 then
					t.skip("no saveFixtures in the game profile")
				end
				for _, fx in fixtures do
					ds.configure({ seedAnyKey = fx.value })
					local logMark = Monitor.mark()
					local before = ctx.players()
					local ok, why = ctx.ensurePlayers(#before + 1)
					if not ok then
						t.blocked(why)
					end
					local newcomer
					for _, p in ctx.players() do
						if not table.find(before, p) then
							newcomer = p
						end
					end
					task.wait(fx.settle or 3)
					local errs = Monitor.errorsSince(logMark)
					if #errs > 0 then
						t.finding({ title = "Loading save fixture \"" .. tostring(fx.name) .. "\" raises an error", severityHint = "P0",
							confidence = "confirmed", system = "persistence", evidence = { fixture = fx.name, error = errs[1] },
							recommendation = "Add a migration step for this version of the save schema." })
					end
					if newcomer and newcomer.Parent then
						local snap = ctx.probe.snapshot(newcomer)
						for key, want in fx.expect or {} do
							if snap[key] ~= want then
								t.finding({ title = "Save fixture \"" .. tostring(fx.name) .. "\" loads with wrong " .. key, severityHint = "P1",
									confidence = "confirmed", system = "persistence", evidence = { key = key, expected = want, actual = snap[key] } })
							end
						end
						ctx.client(newcomer):leave()
					end
					task.wait(2)
				end
			end)
		end)
	end

	return M
end
