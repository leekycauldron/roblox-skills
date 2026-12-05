-- static_analysis: source heuristics over every game script (Edit datamodel).
-- Each finding carries a class: "defect" (wrong as written), "risk" (may misbehave; needs
-- runtime confirmation) or "style" (recommendation only). Nothing here is runtime evidence.
return function(import)
	local U = import("util")
	local M = {}

	M.RULES = {
		S001 = { class = "defect", sev = "P1", title = "Script does not compile" },
		S002 = { class = "style", sev = "P4", title = "Deprecated API" },
		S003 = { class = "risk", sev = "P2", title = "Loop with no yield or exit" },
		S004 = { class = "risk", sev = "P2", title = "Instance path does not exist at edit time" },
		S005 = { class = "risk", sev = "P1", title = "Listener connected inside a spawn/join handler (duplicates on every spawn)" },
		S006 = { class = "risk", sev = "P2", title = "Per-player connection without cleanup" },
		S008 = { class = "risk", sev = "P1", title = "DataStore call not wrapped in pcall" },
		S009 = { class = "risk", sev = "P1", title = "Player data saved with SetAsync" },
		S010 = { class = "risk", sev = "P0", title = "Receipt handler is not idempotent" },
		S011 = { class = "defect", sev = "P0", title = "Receipt callback assigned more than once" },
		S012 = { class = "risk", sev = "P2", title = "Character reference captured once (stale after respawn)" },
		S013 = { class = "risk", sev = "P2", title = "External code dependency" },
		S014 = { class = "risk", sev = "P3", title = "pcall result discarded (errors swallowed)" },
		S015 = { class = "defect", sev = "P1", title = "Circular require" },
		S016 = { class = "risk", sev = "P1", title = "No BindToClose in a project that writes DataStores" },
		S017 = { class = "defect", sev = "P2", title = "Client script writes server-owned state" },
		S020 = { class = "risk", sev = "P2", title = "Character indexed without a nil check" },
		S021 = { class = "risk", sev = "P2", title = "FindFirstChild result indexed without a nil check" },
		S022 = { class = "risk", sev = "P2", title = "InvokeClient can hang the server" },
		S023 = { class = "risk", sev = "P0", title = "Failed load falls back to defaults that can be saved" },
	}

	local DEPRECATED = {
		{ "[^%.:%w_]wait%s*%(", "wait() -> task.wait()" },
		{ "[^%.:%w_]spawn%s*%(", "spawn() -> task.spawn()" },
		{ "[^%.:%w_]delay%s*%(", "delay() -> task.delay()" },
		{ ":connect%s*%(", ":connect() -> :Connect()" },
		{ ":SetPrimaryPartCFrame%s*%(", "SetPrimaryPartCFrame -> PivotTo" },
		{ ":FindPartOnRay", "FindPartOnRay* -> workspace:Raycast" },
		{ ":Remove%s*%(%s*%)", ":Remove() -> :Destroy()" },
		{ "Humanoid:LoadAnimation", "Humanoid:LoadAnimation -> Animator:LoadAnimation" },
		{ "Instance%.new%s*%(%s*[\"'][%w_]+[\"']%s*,", "Instance.new(class, parent): set Parent last" },
		{ "%.PromptProductPurchase%f[^%w_]", "PromptProductPurchase is deprecated (see MarketplaceService docs)" },
	}

	local function add(out, rule, s, line, detail, extra)
		local r = M.RULES[rule]
		local f = {
			rule = rule, class = r.class, severityHint = r.sev, title = r.title, script = s and s.path or nil,
			line = line, detail = detail, verification = "static-only",
			snippet = s and line and U.lineText(s.source, s.starts, line) or nil,
		}
		if extra then
			for k, v in extra do
				f[k] = v
			end
		end
		table.insert(out, f)
	end

	-- Walk a dotted path such as `ReplicatedStorage.Remotes.Buy` against the live tree.
	local function checkChain(root, segs)
		local cur = root
		for i, seg in segs do
			local child = cur:FindFirstChild(seg)
			if not child then
				local ok, err = pcall(function()
					return (cur :: any)[seg]
				end)
				-- any failure other than "not a valid member" means the name is a real member
				-- (write-only callbacks, restricted properties)
				if ok or not tostring(err):find("not a valid member", 1, true) then
					return nil
				end
				return table.concat(segs, ".", 1, i), cur
			end
			cur = child
		end
		return nil
	end

	local function analyzeScript(s, out, project)
		local src = s.source
		s.starts = U.lineStarts(src)
		local code, bare = U.lex(src)
		s.code, s.bare = code, bare
		local function line(pos)
			return U.lineOf(s.starts, pos)
		end

		-- S001 compile check
		local fn, err = loadstring(src, "=" .. s.inst.Name)
		if not fn then
			local ln = tonumber(tostring(err):match(":(%d+):"))
			add(out, "S001", s, ln, tostring(err))
			return
		end

		-- S002 deprecated
		for _, d in DEPRECATED do
			local pos = bare:find(d[1])
			if pos then
				local n = select(2, bare:gsub(d[1], ""))
				add(out, "S002", s, line(pos), d[2] .. (n > 1 and (" (" .. n .. " occurrences)") or ""))
			end
		end

		-- S003 loops without yield
		for pos, cond in bare:gmatch("()%f[%w_]while%s+([^\n]-)%s+do%f[^%w_]") do
			if cond == "true" or cond == "1" or cond == "(true)" then
				local _, doEnd = bare:find("do", pos, true)
				local e = U.blockEnd(bare, doEnd + 1)
				local body = bare:sub(doEnd + 1, e - 1)
				if not (body:find("wait", 1, true) or body:find("Wait", 1, true) or body:find("Async", 1, true)
					or body:find("%f[%w_]break%f[^%w_]") or body:find("%f[%w_]return%f[^%w_]") or body:find("yield", 1, true)
					or body:find("Invoke", 1, true)) then
					add(out, "S003", s, line(pos), "while-true body has no wait, yield, break or return")
				end
			end
		end

		-- Service aliases: local RS = game:GetService("ReplicatedStorage")
		-- Only containers that hold the game's own instances; API services are not path roots.
		local CONTAINERS = { Workspace = true, ReplicatedStorage = true, ReplicatedFirst = true, ServerStorage = true,
			ServerScriptService = true, StarterGui = true, StarterPack = true, StarterPlayer = true, Lighting = true,
			SoundService = true, Teams = true }
		local aliases = { workspace = workspace }
		for name, svc in code:gmatch("local%s+([%a_][%w_]*)%s*=%s*game:GetService%(%s*[\"']([%w_]+)[\"']%s*%)") do
			local ok, inst = pcall(game.GetService, game, svc)
			if ok and inst and CONTAINERS[svc] then
				aliases[name] = inst
			end
		end
		for name, svc in code:gmatch("local%s+([%a_][%w_]*)%s*=%s*game%.([%a_][%w_]*)%f[^%w_%.]") do
			local ok, inst = pcall(game.GetService, game, svc)
			if ok and inst and CONTAINERS[svc] then
				aliases[name] = inst
			end
		end

		-- S004 dotted paths and WaitForChild literals from a known root
		local reported = {}
		local function checkFrom(rootExpr, root, pos, rest)
			local segs = {}
			local cursor = 1
			while true do
				local a, b, seg = rest:find("^%.([%a_][%w_]*)", cursor)
				if a then
					if rest:sub(b + 1, b + 1) == "(" or rest:sub(b + 1, b + 1) == ":" and false then
						break
					end
					table.insert(segs, seg)
					cursor = b + 1
				else
					local a2, b2, seg2 = rest:find("^:WaitForChild%(%s*[\"']([^\"']+)[\"']%s*[,%)]", cursor)
					if not a2 then
						a2, b2, seg2 = rest:find("^:FindFirstChild%(%s*[\"']([^\"']+)[\"']%s*%)", cursor)
						if a2 then
							break -- FindFirstChild is an explicit existence check
						end
					end
					if not a2 then
						break
					end
					table.insert(segs, seg2)
					cursor = rest:find("%)", b2 - 1) and (rest:find("%)", b2 - 1) + 1) or (b2 + 1)
				end
			end
			-- a trailing call such as `.Foo(` or `:Foo(` means the last segment is a member
			if #segs > 0 and rest:sub(cursor, cursor) == "(" then
				table.remove(segs)
			end
			if #segs == 0 then
				return
			end
			local missing = checkChain(root, segs)
			if missing then
				local key = rootExpr .. "." .. missing
				if not reported[key] then
					reported[key] = true
					add(out, "S004", s, line(pos), "`" .. key .. "` was not found in the edit-time tree "
						.. "(it may be created at runtime; confirm before treating as a defect)")
				end
			end
		end
		for pos, name, rest in code:gmatch("()%f[%w_]([%a_][%w_]*)(%.[^\n]*)") do
			local root = aliases[name]
			local prev = pos > 1 and code:sub(pos - 1, pos - 1) or ""
			if root and prev ~= "." and prev ~= ":" then
				checkFrom(name, root, pos, rest)
			end
		end
		for pos, rest in code:gmatch("()%f[%w_]script(%.Parent[^\n]*)") do
			checkFrom("script", s.inst, pos, rest)
		end
		for pos, svc, rest in code:gmatch("()game:GetService%(%s*[\"']([%w_]+)[\"']%s*%)([%.:][^\n]*)") do
			local ok, inst = pcall(game.GetService, game, svc)
			if ok and inst and CONTAINERS[svc] then
				checkFrom(svc, inst, pos, rest)
			end
		end

		-- Handler bodies for join / spawn callbacks
		local function bodies(signalPattern)
			local list = {}
			for pos in bare:gmatch("()" .. signalPattern .. ":Connect%s*%(%s*function%s*%(") do
				local _, open = bare:find("function%s*%([^%)]*%)", pos)
				if open then
					local e = U.blockEnd(bare, open + 1)
					table.insert(list, { from = open + 1, to = e, pos = pos })
				end
			end
			return list
		end
		local charBodies = bodies("CharacterAdded")
		local playerBodies = bodies("PlayerAdded")

		-- S005 listener on a long-lived signal inside CharacterAdded
		for _, b in charBodies do
			local body = bare:sub(b.from, b.to)
			for rel, sig in body:gmatch("()%.(On%a+Event):Connect") do
				add(out, "S005", s, line(b.from + rel - 1), sig .. " is connected inside a CharacterAdded handler; "
					.. "each respawn adds another listener unless the connection is disconnected")
			end
			for rel, sig in body:gmatch("()%f[%w_]RunService%.(%a+):Connect") do
				if not body:find(":Disconnect", 1, true) and not body:find("Died", 1, true) then
					add(out, "S005", s, line(b.from + rel - 1), "RunService." .. sig
						.. " is connected inside a CharacterAdded handler and never disconnected")
				end
			end
			for rel in body:gmatch("()%f[%w_]Players%.PlayerRemoving:Connect") do
				add(out, "S005", s, line(b.from + rel - 1), "PlayerRemoving is connected inside a CharacterAdded handler")
			end
		end

		-- S006 per-player connection without cleanup
		for _, b in playerBodies do
			local body = bare:sub(b.from, b.to)
			for rel, sig in body:gmatch("()%f[%w_]RunService%.(%a+):Connect") do
				if not bare:find(":Disconnect", 1, true) then
					add(out, "S006", s, line(b.from + rel - 1), "RunService." .. sig
						.. " is connected per player and this script never calls :Disconnect()")
				end
			end
			for rel, sig in body:gmatch("()%.(On%a+Event):Connect") do
				local pos = b.from + rel - 1
				local nested = false
				for _, cb in charBodies do
					nested = nested or (pos >= cb.from and pos <= cb.to)
				end
				if not nested then
					add(out, "S005", s, line(pos), sig .. " is connected inside a PlayerAdded handler; every join adds another listener")
				end
			end
		end

		-- S008 / S009 / S023 DataStore usage
		if s.side ~= "client" and (bare:find("DataStore", 1, true)) then
			project.dataStoreScripts += 1
			for pos, method in bare:gmatch("():(%a+Async)%s*%(") do
				if method == "GetAsync" or method == "SetAsync" or method == "UpdateAsync" or method == "RemoveAsync"
					or method == "IncrementAsync" or method == "GetSortedAsync" then
					if method ~= "GetAsync" and method ~= "GetSortedAsync" then
						project.dataStoreWrites += 1
					end
					local ln = line(pos)
					local from = s.starts[math.max(1, ln - 4)]
					local window = bare:sub(from, pos)
					-- a call inside `wrapper(function() ... end)` is treated as protected unless the
					-- wrapper only schedules the function
					local wrapped = false
					for name in window:gmatch("([%w_%.:]+)%s*%(%s*function%s*%(") do
						local short = name:match("([%w_]+)$")
						wrapped = not (short == "spawn" or short == "defer" or short == "delay" or short == "Connect" or short == "Once"
							or short == "BindToClose")
					end
					if not window:find("pcall", 1, true) and not window:find("Promise", 1, true) and not wrapped then
						add(out, "S008", s, ln, method .. " can throw (throttling, outages); an unprotected call "
							.. "stops the calling thread")
					end
					if method == "SetAsync" and (bare:find("UserId", 1, true) or bare:find("userId", 1, true)) then
						add(out, "S009", s, ln, "SetAsync overwrites whatever is stored; UpdateAsync lets the "
							.. "save check the previous value (session id, version) first")
					end
				end
			end
			-- load failure followed by default data that is later written
			for pos in bare:gmatch("()pcall%s*%(") do
				local ln = line(pos)
				local to = s.starts[math.min(#s.starts, ln + 12)] or #bare
				local window = bare:sub(pos, to)
				if window:find("GetAsync", 1, true) then
					local guarded = bare:find("Kick", 1, true) or bare:lower():find("loaded", 1, true)
						or bare:lower():find("failed", 1, true) or bare:lower():find("cansave", 1, true)
						or bare:lower():find("dontsave", 1, true)
					if not guarded and (bare:find("SetAsync", 1, true) or bare:find("UpdateAsync", 1, true)) then
						add(out, "S023", s, ln, "this script reads with pcall(GetAsync) and also writes, but nothing "
							.. "marks a failed load (no kick, no loaded/failed flag); a failed read can be "
							.. "followed by a save of default data")
						break
					end
				end
			end
		end
		if bare:find("BindToClose", 1, true) then
			project.bindToClose = true
		end

		-- S010 / S011 receipts
		for pos in bare:gmatch("()%.ProcessReceipt%s*=") do
			table.insert(project.receiptAssignments, { s = s, line = line(pos) })
			local low = bare:lower()
			if not bare:find("PurchaseId", 1, true) then
				add(out, "S010", s, line(pos), "the script assigning ProcessReceipt never reads receipt.PurchaseId, "
					.. "so a receipt that Roblox delivers twice is granted twice")
			end
			if not bare:find("NotProcessedYet", 1, true) then
				add(out, "S010", s, line(pos), "no path returns NotProcessedYet; a failed grant is still acknowledged "
					.. "and the player loses the purchase", { severityHint = "P0" })
			end
			local _ = low
		end

		-- S012 stale character (client only, top-level capture, no CharacterAdded handling)
		if s.side == "client" and s.root ~= "StarterPack" then
			local inCharacterScripts = s.path:find("StarterCharacterScripts", 1, true) ~= nil
			local resets = false
			local gui = s.inst:FindFirstAncestorWhichIsA("ScreenGui")
			if gui and gui.ResetOnSpawn then
				resets = true
			end
			if not inCharacterScripts and not resets then
				local pos = bare:find("local%s+[%a_][%w_]*%s*=%s*[%a_][%w_%.]*%.Character%s+or%s+")
				if pos and not bare:find("CharacterAdded:Connect", 1, true) then
					add(out, "S012", s, line(pos), "this script survives respawn but reads the character once; "
						.. "after the first death it holds a destroyed character")
				end
			end
		end

		-- S013 external code
		for pos, id in bare:gmatch("()require%(%s*(%d+)%s*%)") do
			add(out, "S013", s, line(pos), "require(" .. id .. ") loads third-party code that can change without review")
		end
		if s.side ~= "client" and bare:find("%f[%w_]loadstring%s*%(") then
			add(out, "S013", s, line(bare:find("%f[%w_]loadstring%s*%(")), "loadstring executes dynamic code on the server")
		end

		-- S014 discarded pcall
		for pos in bare:gmatch("\n()[ \t]*pcall%s*%(") do
			add(out, "S014", s, line(pos), "the success flag of pcall is ignored; failures here are silent")
		end

		-- S017 client writes leaderstats
		if s.side == "client" then
			local pos = bare:find("leaderstats[%.%w_:%(%)\"']-%.Value%s*[%+%-%*/]?=[^=]")
			if pos then
				add(out, "S017", s, line(pos), "a client-side write to leaderstats does not replicate; the server "
					.. "value is unchanged and the display will be wrong")
			end
		end

		-- S020 / S021 nil-prone indexing
		for pos, member in bare:gmatch("()%.Character%.([%a_][%w_]*)") do
			local ln = line(pos)
			local text = bare:sub(s.starts[ln], pos)
			if not text:find("%f[%w_]if%f[^%w_]") and not text:find("%f[%w_]and%f[^%w_]") then
				add(out, "S020", s, ln, "`.Character." .. member .. "` errors when the character has not spawned "
					.. "or has been removed")
			end
		end
		for pos in bare:gmatch("():FindFirstChild%w*%([^%)\n]*%)[%.:][%a_]") do
			local ln = line(pos)
			local text = bare:sub(s.starts[ln], pos)
			if not text:find("%f[%w_]if%f[^%w_]") and not text:find("%f[%w_]and%f[^%w_]") then
				add(out, "S021", s, ln, "FindFirstChild returns nil when the child is missing; the chained access then errors")
			end
		end

		-- S022 InvokeClient
		local ic = bare:find(":InvokeClient%s*%(")
		if ic and s.side ~= "client" then
			add(out, "S022", s, line(ic), "InvokeClient yields until the client answers; a client that never "
				.. "answers stalls this thread, and a client error propagates to the server")
		end

		-- require graph (S015)
		local deps = {}
		for rest in code:gmatch("require%(%s*script(%.[%w_%.]+)%s*%)") do
			local cur = s.inst
			for seg in rest:gmatch("[^%.]+") do
				cur = cur and (seg == "Parent" and cur.Parent or cur:FindFirstChild(seg))
			end
			if cur and cur:IsA("ModuleScript") then
				table.insert(deps, cur)
			end
		end
		for name, rest in code:gmatch("require%(%s*([%a_][%w_]*)(%.[%w_%.]+)%s*%)") do
			local cur = aliases[name]
			if cur then
				for seg in rest:gmatch("[^%.]+") do
					cur = cur and cur:FindFirstChild(seg)
				end
				if cur and cur:IsA("ModuleScript") then
					table.insert(deps, cur)
				end
			end
		end
		project.graph[s.inst] = deps
	end

	function M.run(opts)
		opts = opts or {}
		local out = {}
		local scripts = U.scripts()
		local project = { graph = {}, receiptAssignments = {}, dataStoreScripts = 0, dataStoreWrites = 0, bindToClose = false }
		local analyzed, skipped = 0, 0
		local byInst = {}
		for i, s in scripts do
			byInst[s.inst] = s
			if s.thirdParty and not opts.includeThirdParty then
				skipped += 1
				continue
			end
			local ok, err = pcall(analyzeScript, s, out, project)
			if not ok then
				table.insert(out, { rule = "INTERNAL", class = "style", severityHint = "P4", script = s.path,
					title = "Analyzer error (script skipped)", detail = tostring(err), verification = "not-analyzed" })
			end
			analyzed += 1
			if i % 25 == 0 then
				task.wait()
			end
		end

		if #project.receiptAssignments > 1 then
			local where = {}
			for _, a in project.receiptAssignments do
				table.insert(where, a.s.path .. ":" .. a.line)
			end
			local a = project.receiptAssignments[1]
			add(out, "S011", a.s, a.line, "ProcessReceipt is a single callback; the last assignment wins and the "
				.. "other handlers never run: " .. table.concat(where, ", "))
		end
		if project.dataStoreWrites > 0 and not project.bindToClose then
			add(out, "S016", nil, nil, "DataStores are written but no script calls game:BindToClose; players "
				.. "still in the server at shutdown may lose their last changes")
		end

		-- cycles in the require graph
		local state, stack = {}, {}
		local seenCycles = {}
		local function visit(node)
			state[node] = 1
			table.insert(stack, node)
			for _, dep in project.graph[node] or {} do
				if state[dep] == 1 then
					local names = {}
					local started = false
					for _, n in stack do
						started = started or n == dep
						if started then
							table.insert(names, n:GetFullName())
						end
					end
					table.insert(names, dep:GetFullName())
					local key = table.concat(names, " -> ")
					if not seenCycles[key] then
						seenCycles[key] = true
						local s = byInst[node]
						add(out, "S015", s, nil, key)
					end
				elseif state[dep] == nil then
					visit(dep)
				end
			end
			table.remove(stack)
			state[node] = 2
		end
		for node in project.graph do
			if state[node] == nil then
				visit(node)
			end
		end

		local counts = { defect = 0, risk = 0, style = 0 }
		for _, f in out do
			counts[f.class] = (counts[f.class] or 0) + 1
		end
		return {
			schema = "roblox-qa/static-analysis@1",
			verification = "static-only",
			scriptsAnalyzed = analyzed, thirdPartySkipped = skipped, counts = counts, findings = out,
			limitations = {
				"Pattern heuristics, not a type checker; run selene and luau-lsp analyze on exported sources for type errors.",
				"S004 resolves paths against the edit-time tree only; instances created at runtime are reported as missing.",
				"No data-flow analysis across functions or modules.",
			},
		}
	end

	return M
end
