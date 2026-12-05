-- state_probe: a flat snapshot of everything observable about a player from the server, and a
-- diff between two snapshots. Tests use this to assert invariants without knowing the game:
-- "a rejected request changes nothing", "the same receipt changes state only once".
return function(import)
	local U = import("util")
	local M = {}
	local custom = {} -- name -> function(player) -> table of key/value

	-- Project tests can add game-specific state (e.g. a profile table held in a module).
	function M.register(name, fn)
		custom[name] = fn
	end

	local function flatten(prefix, v, out, depth)
		if type(v) == "table" then
			if depth > 6 then
				return
			end
			for k, x in v do
				flatten(prefix .. "." .. tostring(k), x, out, depth + 1)
			end
		elseif type(v) == "number" or type(v) == "string" or type(v) == "boolean" then
			out[prefix] = v
		end
	end

	function M.snapshot(player, opts)
		opts = opts or {}
		local s = {}
		if not player or not player.Parent then
			s["player.inServer"] = false
			return s
		end
		s["player.inServer"] = true
		s["player.Team"] = player.Team and player.Team.Name or "(none)"
		for name, value in player:GetAttributes() do
			flatten("attr." .. name, value, s, 0)
		end
		local playerGui = player:FindFirstChildOfClass("PlayerGui")
		for _, d in player:GetDescendants() do
			if d:IsA("ValueBase") and not (playerGui and d:IsDescendantOf(playerGui)) then
				local ok, v = pcall(function()
					return (d :: any).Value
				end)
				if ok then
					local rel = d:GetFullName():sub(#player:GetFullName() + 2)
					if typeof(v) == "Instance" then
						v = v:GetFullName()
					end
					flatten("value." .. rel, v, s, 0)
				end
			end
		end
		local function tools(container, label)
			if not container then
				return
			end
			local counts = {}
			for _, c in container:GetChildren() do
				if c:IsA("Tool") then
					counts[c.Name] = (counts[c.Name] or 0) + 1
				end
			end
			for name, n in counts do
				s[label .. "." .. name] = n
			end
		end
		tools(player:FindFirstChild("Backpack"), "backpack")
		tools(player:FindFirstChild("StarterGear"), "starterGear")
		local char = player.Character
		if char and char.Parent then
			tools(char, "equipped")
			for name, value in char:GetAttributes() do
				flatten("char.attr." .. name, value, s, 0)
			end
			local hum = char:FindFirstChildOfClass("Humanoid")
			if hum then
				s["char.WalkSpeed"] = hum.WalkSpeed
				s["char.JumpPower"] = hum.JumpPower
				s["char.JumpHeight"] = hum.JumpHeight
				s["char.MaxHealth"] = hum.MaxHealth
				if opts.includeVolatile then
					s["char.Health"] = hum.Health
				end
			end
		else
			s["char.exists"] = false
		end
		-- persisted data as seen by the mock DataStore, if instrumented
		local mock = import("mock_datastore")
		if mock.isActive() then
			for key, value in mock.valuesFor(player.UserId) do
				flatten("datastore." .. key, value, s, 0)
			end
		end
		for name, fn in custom do
			local ok, v = pcall(fn, player)
			if ok then
				flatten("custom." .. name, v, s, 0)
			else
				s["custom." .. name .. ".error"] = tostring(v)
			end
		end
		return s
	end

	function M.diff(before, after)
		local changes = {}
		for k, a in after do
			local b = before[k]
			if b ~= a and not (b ~= b and a ~= a) then
				local c = { key = k, before = b, after = a }
				if type(a) == "number" and type(b) == "number" then
					c.delta = a - b
				end
				table.insert(changes, c)
			end
		end
		for k, b in before do
			if after[k] == nil then
				table.insert(changes, { key = k, before = b, after = nil })
			end
		end
		table.sort(changes, function(x, y)
			return x.key < y.key
		end)
		return changes
	end

	function M.describe(changes)
		local parts = {}
		for _, c in changes do
			table.insert(parts, string.format("%s: %s -> %s", c.key, tostring(c.before), tostring(c.after)))
		end
		return table.concat(parts, "; ")
	end

	-- Values that should never be reachable whatever the request: NaN, infinities, negative
	-- balances in currency-like stats. currencyNames: optional list from the game profile.
	function M.violations(snapshot, currencyNames)
		local out = {}
		for k, v in snapshot do
			if type(v) == "number" then
				if v ~= v then
					table.insert(out, { key = k, value = "NaN", rule = "NaN in state" })
				elseif v == math.huge or v == -math.huge then
					table.insert(out, { key = k, value = tostring(v), rule = "infinite value in state" })
				elseif v < 0 then
					local isCurrency = k:find("leaderstats", 1, true) ~= nil
					if currencyNames then
						for _, name in currencyNames do
							if k:lower():find(name:lower(), 1, true) then
								isCurrency = true
							end
						end
					end
					if isCurrency then
						table.insert(out, { key = k, value = v, rule = "negative balance" })
					end
				end
			end
		end
		return out
	end

	return M
end
