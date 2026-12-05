-- util: shared helpers for every roblox-qa module (Edit, Server and Client datamodels).
return function(_import)
	local HttpService = game:GetService("HttpService")
	local RunService = game:GetService("RunService")

	local U = {}
	U.VERSION = "1.0.0"
	U.KIT = "__RobloxQA" -- name of every container the kit creates
	U.NET = "__RobloxQA_Net"

	-- JSON --------------------------------------------------------------------------------
	function U.sanitize(v, depth, seen)
		depth = depth or 0
		local tv = typeof(v)
		if tv == "number" then
			if v ~= v then
				return "NaN"
			elseif v == math.huge then
				return "Infinity"
			elseif v == -math.huge then
				return "-Infinity"
			end
			return v
		elseif tv == "string" then
			if not utf8.len(v) then
				return "<binary " .. #v .. " bytes>"
			elseif #v > 4000 then
				return v:sub(1, 4000) .. "...(" .. #v .. " chars)"
			end
			return v
		elseif tv == "boolean" or tv == "nil" then
			return v
		elseif tv == "table" then
			if depth > 10 then
				return "<max depth>"
			end
			seen = seen or {}
			if seen[v] then
				return "<cycle>"
			end
			seen[v] = true
			local n = #v
			local isArray = n > 0
			if isArray then
				for k in v do
					if type(k) ~= "number" then
						isArray = false
						break
					end
				end
			end
			local out = {}
			if isArray then
				for i = 1, n do
					out[i] = U.sanitize(v[i], depth + 1, seen)
				end
			else
				for k, x in v do
					out[tostring(k)] = U.sanitize(x, depth + 1, seen)
				end
			end
			seen[v] = nil
			return out
		elseif tv == "Instance" then
			return "<" .. v.ClassName .. " " .. v:GetFullName() .. ">"
		end
		return "<" .. tv .. " " .. tostring(v) .. ">"
	end

	function U.json(v)
		return HttpService:JSONEncode(U.sanitize(v))
	end

	function U.unjson(s)
		local ok, v = pcall(HttpService.JSONDecode, HttpService, s)
		return ok and v or nil
	end

	function U.deepCopy(v)
		if type(v) ~= "table" then
			return v
		end
		local out = {}
		for k, x in v do
			out[k] = U.deepCopy(x)
		end
		return out
	end

	-- Instances ---------------------------------------------------------------------------
	function U.resolve(path)
		if typeof(path) == "Instance" then
			return path
		end
		if type(path) ~= "string" or path == "" then
			return nil
		end
		local cur = game
		for seg in path:gmatch("[^%.]+") do
			if cur == game and (seg == "game" or seg == game.Name) then
				continue
			end
			local nxt = cur:FindFirstChild(seg)
			if not nxt and cur == game then
				local ok, svc = pcall(game.GetService, game, seg)
				nxt = ok and svc or nil
				if not nxt and seg == "Workspace" then
					nxt = workspace
				end
			end
			if not nxt then
				return nil
			end
			cur = nxt
		end
		return cur ~= game and cur or nil
	end

	-- Tooling that is not part of the game: this kit, plus name prefixes listed in
	-- shared.__RobloxQA_ignore (set with QA.ignore{...}) such as other skills' test kits.
	U.IGNORE = { U.KIT, "__PerfKit", "_NRUI" }
	function U.isKit(inst)
		local extra = shared.__RobloxQA_ignore
		local cur = inst
		while cur and cur ~= game do
			local name = cur.Name
			for _, prefix in U.IGNORE do
				if name:sub(1, #prefix) == prefix then
					return true
				end
			end
			if extra then
				for _, prefix in extra do
					if name:sub(1, #prefix) == prefix then
						return true
					end
				end
			end
			cur = cur.Parent
		end
		return false
	end

	U.SCRIPT_ROOTS = {
		"Workspace", "ReplicatedFirst", "ReplicatedStorage", "ServerScriptService", "ServerStorage",
		"StarterGui", "StarterPack", "StarterPlayer", "Lighting", "SoundService", "Teams",
	}

	local SERVER_ROOTS = { ServerScriptService = true, ServerStorage = true }
	local CLIENT_ROOTS = { StarterGui = true, StarterPack = true, StarterPlayer = true, ReplicatedFirst = true }

	function U.readSource(inst)
		local ok, src = pcall(function()
			return game:GetService("ScriptEditorService"):GetEditorSource(inst)
		end)
		if ok and type(src) == "string" then
			return src
		end
		ok, src = pcall(function()
			return inst.Source
		end)
		return ok and src or ""
	end

	-- Every game script (kit scripts excluded). Edit datamodel only (needs Source access).
	function U.scripts()
		local list = {}
		for _, rootName in U.SCRIPT_ROOTS do
			local okRoot, root = pcall(game.GetService, game, rootName)
			if not okRoot or not root then
				continue
			end
			for _, d in root:GetDescendants() do
				if d:IsA("LuaSourceContainer") and not U.isKit(d) then
					local side
					if d:IsA("LocalScript") then
						side = "client"
					elseif d:IsA("Script") then
						side = d.RunContext == Enum.RunContext.Client and "client" or "server"
					elseif SERVER_ROOTS[rootName] then
						side = "server"
					elseif CLIENT_ROOTS[rootName] then
						side = "client"
					else
						side = "shared"
					end
					local path = d:GetFullName()
					table.insert(list, {
						inst = d,
						path = path,
						class = d.ClassName,
						side = side,
						root = rootName,
						disabled = d:IsA("BaseScript") and d.Disabled or false,
						thirdParty = path:find("%.Packages%.") ~= nil or path:find("%._Index%.") ~= nil
							or path:find("node_modules") ~= nil,
						source = U.readSource(d),
					})
				end
			end
		end
		return list
	end

	-- Source lexing -----------------------------------------------------------------------
	-- Returns `code` (comments blanked, strings kept) and `bare` (comments and string
	-- contents blanked). Both keep the original length and line breaks so positions match.
	local function blank(s)
		return (s:gsub("[^\n]", " "))
	end

	function U.lex(src)
		local code, bare = {}, {}
		local i, n = 1, #src
		while i <= n do
			local s = src:find("[%-\"'`%[]", i)
			if not s then
				local rest = src:sub(i)
				table.insert(code, rest)
				table.insert(bare, rest)
				break
			end
			local pre = src:sub(i, s - 1)
			table.insert(code, pre)
			table.insert(bare, pre)
			local c = src:sub(s, s)
			if c == "-" then
				if src:sub(s, s + 1) == "--" then
					local eq = src:match("^%-%-%[(=*)%[", s)
					local e
					if eq then
						local _, close = src:find("]" .. eq .. "]", s, true)
						e = close or n
					else
						local nl = src:find("\n", s, true)
						e = nl and nl - 1 or n
					end
					local b = blank(src:sub(s, e))
					table.insert(code, b)
					table.insert(bare, b)
					i = e + 1
				else
					table.insert(code, "-")
					table.insert(bare, "-")
					i = s + 1
				end
			elseif c == "[" then
				local eq = src:match("^%[(=*)%[", s)
				if eq then
					local _, close = src:find("]" .. eq .. "]", s, true)
					local e = close or n
					table.insert(code, src:sub(s, e))
					table.insert(bare, blank(src:sub(s, e)))
					i = e + 1
				else
					table.insert(code, "[")
					table.insert(bare, "[")
					i = s + 1
				end
			else
				local j = s + 1
				while j <= n do
					local ch = src:sub(j, j)
					if ch == "\\" then
						j += 2
					elseif ch == c or (ch == "\n" and c ~= "`") then
						break
					else
						j += 1
					end
				end
				j = math.min(j, n)
				table.insert(code, src:sub(s, j))
				table.insert(bare, c .. blank(src:sub(s + 1, j - 1)) .. (j > s and src:sub(j, j) or ""))
				i = j + 1
			end
		end
		return table.concat(code), table.concat(bare)
	end

	function U.lineStarts(src)
		local starts = { 1 }
		for pos in src:gmatch("()\n") do
			table.insert(starts, pos + 1)
		end
		return starts
	end

	function U.lineOf(starts, pos)
		local lo, hi = 1, #starts
		while lo < hi do
			local mid = (lo + hi + 1) // 2
			if starts[mid] <= pos then
				lo = mid
			else
				hi = mid - 1
			end
		end
		return lo
	end

	function U.lineText(src, starts, line)
		local s = starts[line]
		local e = (starts[line + 1] or (#src + 2)) - 2
		return (src:sub(s, e):gsub("^%s+", ""):gsub("%s+$", ""))
	end

	-- Position of the `end` closing the block opened just before `from` (e.g. right after a
	-- `function(...)`). Keyword counting on `bare`; if-expressions are detected heuristically.
	function U.blockEnd(bare, from)
		local depth = 1
		local pos = from
		while true do
			local s, e, word = bare:find("([%a_][%w_]*)", pos)
			if not s then
				return #bare
			end
			local prevChar = s > 1 and bare:sub(s - 1, s - 1) or ""
			if prevChar ~= "." and prevChar ~= ":" then
				if word == "function" or word == "do" or word == "repeat" then
					depth += 1
				elseif word == "if" then
					local before = bare:sub(math.max(1, s - 40), s - 1):gsub("%s+$", "")
					local last = before:sub(-1)
					local isExpr = last == "=" or last == "(" or last == "," or last == "{" or last == "+"
						or last == "-" or last == "*" or last == "/" or before:match("return$") ~= nil
						or before:match("[%s%(]and$") ~= nil or before:match("[%s%(]or$") ~= nil
						or before:match("then$") ~= nil and false
					if not isExpr then
						depth += 1
					end
				elseif word == "end" or word == "until" then
					depth -= 1
					if depth == 0 then
						return s
					end
				end
			end
			pos = e + 1
		end
	end

	-- Remote argument encoding ---------------------------------------------------------------
	-- Test payloads travel server -> client agent as plain tables; special values use markers.
	function U.special(kind, extra)
		return { __qa = kind, v = extra }
	end

	function U.decodeArg(v, localPlayer)
		if type(v) ~= "table" then
			return v
		end
		local kind = v.__qa
		if kind == nil then
			local out = {}
			for k, x in v do
				out[k] = U.decodeArg(x, localPlayer)
			end
			return out
		elseif kind == "nan" then
			return 0 / 0
		elseif kind == "inf" then
			return math.huge
		elseif kind == "ninf" then
			return -math.huge
		elseif kind == "nil" then
			return nil
		elseif kind == "player" then
			return localPlayer
		elseif kind == "character" then
			return localPlayer and localPlayer.Character
		elseif kind == "otherPlayer" then
			for _, p in game:GetService("Players"):GetPlayers() do
				if p ~= localPlayer then
					return p
				end
			end
			return nil
		elseif kind == "instance" then
			return U.resolve(v.v)
		elseif kind == "longString" then
			return string.rep("A", v.v or 10000)
		elseif kind == "deep" then
			local root = {}
			local cur = root
			for _ = 1, v.v or 50 do
				local nxt = {}
				cur[1] = nxt
				cur = nxt
			end
			return root
		elseif kind == "bigTable" then
			local t = table.create(v.v or 5000, 1)
			return t
		end
		return nil
	end

	function U.decodeArgs(list, localPlayer)
		local out = {}
		local n = #list
		for i = 1, n do
			out[i] = U.decodeArg(list[i], localPlayer)
		end
		return out, n
	end

	function U.describeArg(v)
		if type(v) == "table" then
			if v.__qa then
				return "<" .. v.__qa .. (v.v ~= nil and (":" .. tostring(v.v)) or "") .. ">"
			end
			local ok, s = pcall(U.json, v)
			return ok and s or "<table>"
		elseif type(v) == "string" then
			return string.format("%q", v)
		end
		return tostring(v)
	end

	function U.describeArgs(list)
		local parts = {}
		for i = 1, #list do
			parts[i] = U.describeArg(list[i])
		end
		return "(" .. table.concat(parts, ", ") .. ")"
	end

	-- Run configuration: test args from StudioTestService, or a manual attribute for sessions
	-- started with the normal Play button. nil means the kit must stay inert.
	local cachedConfig, configResolved = nil, false
	function U.config()
		if configResolved then
			return cachedConfig
		end
		configResolved = true
		if not RunService:IsStudio() or not RunService:IsRunning() then
			return nil
		end
		local ok, args = pcall(function()
			return game:GetService("StudioTestService"):GetTestArgs()
		end)
		if ok and type(args) == "table" and type(args.robloxQA) == "string" then
			-- Test args can outlive the session they were meant for. The Edit-side kit stamps
			-- the place with the run id only while its own launch is in flight, so a session
			-- started any other way sees no matching token and the kit stays inert.
			local cfg = U.unjson(args.robloxQA)
			local kit = RunService:IsServer() and game:GetService("ServerStorage"):FindFirstChild(U.KIT)
			if cfg and kit and kit:GetAttribute("RunToken") == cfg.runId then
				cachedConfig = cfg
			end
		end
		if not cachedConfig and RunService:IsServer() then
			local folder = game:GetService("ServerStorage"):FindFirstChild(U.KIT)
			local manual = folder and folder:GetAttribute("ManualConfig")
			if type(manual) == "string" and manual ~= "" then
				cachedConfig = U.unjson(manual)
			end
		end
		return cachedConfig
	end

	function U.waitFor(fn, timeout, step)
		local t0 = os.clock()
		timeout = timeout or 5
		while true do
			local v = fn()
			if v then
				return v
			end
			if os.clock() - t0 >= timeout then
				return nil
			end
			task.wait(step or 0.05)
		end
	end

	return U
end
