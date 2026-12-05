-- remote_audit: static review of every RemoteEvent / RemoteFunction server handler (Edit datamodel).
-- Output is a map of the client-server trust boundary plus risk findings. All findings are
-- "static-only" and intended for source review.
return function(import)
	local U = import("util")
	local M = {}

	local SINKS = {
		{ "%.Value%s*[%+%-%*/]?=", "writes a Value object" },
		{ ":SetAttribute%s*%(", "writes an attribute" },
		{ ":TakeDamage%s*%(", "applies damage" },
		{ "%.Health%s*[%+%-]?=", "writes Health" },
		{ ":SetAsync%s*%(", "writes a DataStore" },
		{ ":UpdateAsync%s*%(", "writes a DataStore" },
		{ ":IncrementAsync%s*%(", "writes a DataStore" },
		{ "%.CFrame%s*=", "moves an instance" },
		{ ":PivotTo%s*%(", "moves an instance" },
		{ ":Destroy%s*%(", "destroys an instance" },
		{ "%.Parent%s*=", "reparents an instance" },
		{ ":Clone%s*%(", "clones an instance" },
		{ "%.WalkSpeed%s*=", "writes WalkSpeed" },
		{ ":LoadCharacter%s*%(", "respawns a character" },
		{ ":Kick%s*%(", "kicks a player" },
		{ "%.Team%s*=", "changes team" },
		{ "Instance%.new%s*%(", "creates an instance" },
	}

	local function findHandlers(remote, scripts)
		local handlers = {}
		local name = remote.Name
		local event = remote:IsA("RemoteFunction") and "OnServerInvoke" or "OnServerEvent"
		for _, s in scripts do
			if s.side == "client" then
				continue
			end
			local code, bare = s.code, s.bare
			if not code:find(name, 1, true) or not bare:find(event, 1, true) then
				continue
			end
			-- variables bound to this remote, plus direct `.Name.OnServerEvent`
			local vars = { [name] = true }
			for var in code:gmatch("([%a_][%w_]*)%s*=%s*[^\n]-[\"']" .. name:gsub("%p", "%%%0") .. "[\"']%s*[,%)]") do
				vars[var] = true
			end
			for var in code:gmatch("([%a_][%w_]*)%s*=%s*[^\n]-%." .. name:gsub("%p", "%%%0") .. "%f[^%w_]%s*\n") do
				vars[var] = true
			end
			for pos, var in bare:gmatch("()([%a_][%w_]*)%." .. event) do
				if vars[var] then
					local after = bare:sub(pos, pos + 400)
					local params, bodyFrom
					local a, b, p = after:find("^[%a_][%w_]*%." .. event .. "%s*:Connect%s*%(%s*function%s*%(([^%)]*)%)")
					if not a then
						a, b, p = after:find("^[%a_][%w_]*%." .. event .. "%s*=%s*function%s*%(([^%)]*)%)")
					end
					if a then
						params, bodyFrom = p, pos + b
					else
						local fnName = after:match("^[%a_][%w_]*%." .. event .. "%s*:Connect%s*%(%s*([%a_][%w_%.:]*)%s*%)")
							or after:match("^[%a_][%w_]*%." .. event .. "%s*=%s*([%a_][%w_%.:]*)")
						if fnName then
							local short = fnName:match("([%a_][%w_]*)$")
							local fa, fb, fp = bare:find("function%s+[%w_%.:]*" .. short .. "%s*%(([^%)]*)%)")
							if not fa then
								fa, fb, fp = bare:find(short .. "%s*=%s*function%s*%(([^%)]*)%)")
							end
							if fa then
								params, bodyFrom = fp, fb + 1
							end
						end
					end
					if bodyFrom then
						local e = U.blockEnd(bare, bodyFrom)
						local list = {}
						for prm in params:gmatch("[^,]+") do
							local clean = prm:gsub("%s", ""):gsub(":.*$", "")
							table.insert(list, clean)
						end
						table.insert(handlers, {
							script = s, line = U.lineOf(s.starts, pos), params = list,
							body = bare:sub(bodyFrom, e), bodyCode = code:sub(bodyFrom, e),
							typed = params:find(":", 1, true) ~= nil,
						})
					end
				end
			end
		end
		return handlers
	end

	local function analyzeHandler(remote, h, out)
		local body = h.body
		local whole = h.script.bare
		local function finding(rule, sev, title, detail)
			table.insert(out, {
				rule = rule, class = "risk", severityHint = sev, title = title, detail = detail,
				remote = remote:GetFullName(), script = h.script.path, line = h.line, verification = "static-only",
			})
		end
		local clientParams = { table.unpack(h.params, 2) }
		if remote:IsA("RemoteFunction") or #h.params >= 1 then
			-- first parameter is always the calling player
		end
		local sinks = {}
		for _, sk in SINKS do
			if body:find(sk[1]) then
				table.insert(sinks, sk[2])
			end
		end
		local unchecked, numericFlow = {}, {}
		for _, p in clientParams do
			if p == "..." or p == "" then
				continue
			end
			local pp = p:gsub("%p", "%%%0")
			local w = "%f[%w_]" .. pp .. "%f[^%w_]"
			local typeChecked = body:find("typeof%s*%(%s*" .. pp .. "%s*%)") or body:find("type%s*%(%s*" .. pp .. "%s*%)")
				or body:find("tonumber%s*%(%s*" .. pp) or body:find("tostring%s*%(%s*" .. pp)
				or body:find(pp .. "%s*:IsA%s*%(") or body:find("%[%s*" .. pp .. "%s*%]") or body:find("assert%s*%([^\n]-" .. w)
				or body:find("t%.[%a]+[^\n]-" .. w) or body:find("IsDescendantOf") and body:find(w)
			local ranged = body:find("math%.clamp%s*%(%s*" .. pp) or body:find(w .. "%s*[<>]=?") or body:find("[<>]=?%s*" .. w)
				or body:find(w .. "%s*~=%s*" .. pp) or body:find("math%.isfinite") or body:find("math%.floor%s*%(%s*" .. pp)
			if not typeChecked then
				table.insert(unchecked, p)
			end
			-- client number flowing straight into state: `X.Value += p`, `X.Value = X.Value + p`, TakeDamage(p)
			local flows = body:find("%.Value%s*[%+%-%*/]?=[^\n]-" .. w) or body:find(":TakeDamage%s*%([^\n]-" .. w)
				or body:find(":SetAttribute%s*%([^\n]-,%s*[^\n]-" .. w) or body:find("%.Health%s*[%+%-]?=[^\n]-" .. w)
				or body:find(":IncrementAsync%s*%([^\n]-" .. w)
			if flows and not ranged and not body:find("%[%s*" .. pp .. "%s*%]") then
				table.insert(numericFlow, p)
			end
		end
		if #numericFlow > 0 then
			finding("R001", "P0", "Client-supplied value written to server state without validation",
				"parameter(s) " .. table.concat(numericFlow, ", ") .. " reach a state write with no range or sanity check; "
				.. "a client can send any number")
		end
		if #unchecked > 0 and #sinks > 0 then
			finding("R002", "P1", "Handler does not validate argument types",
				"parameter(s) " .. table.concat(unchecked, ", ") .. " are used without typeof/type checks while the handler "
				.. table.concat(sinks, ", "))
		end
		local lower = (body .. whole):lower()
		local hasRate = lower:find("cooldown", 1, true) or lower:find("debounce", 1, true) or lower:find("ratelimit", 1, true)
			or lower:find("rate_limit", 1, true) or lower:find("os.clock", 1, true) or lower:find("tick()", 1, true)
			or lower:find("throttle", 1, true) or lower:find("lastrequest", 1, true) or lower:find("time()", 1, true)
		if not hasRate and #sinks > 0 then
			finding("R003", "P2", "No cooldown or rate limit on a state-changing remote",
				"nothing in this script tracks request timing; the engine allows roughly 500 requests per second per client")
		end
		local targetsInstance = body:find(":TakeDamage") or body:find("%.Health%s*[%+%-]?=")
		if targetsInstance and not (body:find("Magnitude", 1, true) or body:find("DistanceFromCharacter", 1, true)
			or body:find("Raycast", 1, true) or body:find("GetPartBoundsIn", 1, true)) then
			finding("R004", "P1", "Damage applied without a distance or line-of-sight check",
				"the handler damages a target chosen by the client and never compares positions")
		end
		if body:find(":Destroy%s*%(") or body:find("%.Parent%s*=") then
			for _, p in clientParams do
				local pp = p:gsub("%p", "%%%0")
				if body:find("%f[%w_]" .. pp .. ":Destroy") or body:find("%f[%w_]" .. pp .. "%.Parent%s*=") then
					finding("R005", "P0", "Client chooses an instance that the server destroys or reparents",
						"parameter " .. p .. " is destroyed or reparented directly")
				end
			end
		end
		local hasOwnership = lower:find("owns", 1, true) or lower:find("owner", 1, true) or lower:find("inventory", 1, true)
			or lower:find("userid", 1, true) or lower:find("isdescendantof", 1, true) or lower:find("backpack", 1, true)
		local rname = remote.Name:lower()
		if not hasOwnership and (rname:find("equip") or rname:find("sell") or rname:find("useitem") or rname:find("trade")
			or rname:find("drop") or rname:find("consume")) then
			finding("R006", "P1", "No ownership check found for an item action",
				"remote name suggests an item action but the handler never references ownership or inventory")
		end
		return sinks
	end

	function M.run(opts)
		opts = opts or {}
		local scripts = U.scripts()
		for _, s in scripts do
			s.starts = U.lineStarts(s.source)
			s.code, s.bare = U.lex(s.source)
		end
		local remotes, findings = {}, {}
		for _, rootName in U.SCRIPT_ROOTS do
			local ok, root = pcall(game.GetService, game, rootName)
			if not ok or not root then
				continue
			end
			for _, d in root:GetDescendants() do
				if (d:IsA("BaseRemoteEvent") or d:IsA("RemoteFunction")) and not U.isKit(d) then
					local handlers = findHandlers(d, scripts)
					local entry = { path = d:GetFullName(), class = d.ClassName, handlers = {} }
					for _, h in handlers do
						local sinks = analyzeHandler(d, h, findings)
						table.insert(entry.handlers, { script = h.script.path, line = h.line, params = h.params, effects = sinks })
					end
					if #handlers == 0 then
						local usedByClient = false
						for _, s in scripts do
							if s.code:find(d.Name, 1, true) and (s.bare:find("FireServer", 1, true) or s.bare:find("InvokeServer", 1, true)) then
								usedByClient = true
								break
							end
						end
						entry.note = usedByClient and "fired by client code but no server handler was located statically"
							or "no server handler located (may be server-to-client only, or bound dynamically)"
					end
					if d:IsDescendantOf(game:GetService("ServerStorage")) or d:IsDescendantOf(game:GetService("ServerScriptService")) then
						entry.note = (entry.note and entry.note .. "; " or "") .. "not replicated to clients from this location"
					end
					table.insert(remotes, entry)
				end
			end
		end
		table.sort(remotes, function(a, b)
			return a.path < b.path
		end)
		return {
			schema = "roblox-qa/remote-audit@1", verification = "static-only", remotes = remotes, findings = findings,
			limitations = {
				"Handlers bound through wrappers (Knit, Zap, ByteNet, custom networking modules) are not resolved; audit those by reading the module.",
				"Validation performed in a helper function called by the handler is not seen; confirm each finding in the source.",
				"Remotes created at runtime with Instance.new are not listed here; the runtime harness enumerates them in a running server.",
			},
		}
	end

	return M
end
