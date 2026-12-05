--[[
	economy_inspector.luau - read-only economy discovery inside Roblox Studio.

	Run it through the Studio MCP server's Luau execution tool (Edit mode) or paste it
	into the Studio command bar. It only reads: no instance, script, DataStore or
	product is created or changed. It returns (and prints) one JSON string.

	Set CONFIG.mode before running:
	  "summary"  where the economy lives: scripts with economy keywords (matching lines
	             only), remotes, value objects, leaderstats, DataStore names, product ids.
	  "values"   every Int/Number/String/Bool value and attribute under config-like
	             containers, for games that keep prices in instances instead of code.
	  "sources"  full source of the economy-related scripts, chunked. Feed the saved
	             JSON to exploit_analyzer.py --code <file> and economy_inspector.py.
	             If "nextIndex" is not null, run again with CONFIG.startIndex = nextIndex.

	Displayed prices are not authoritative. Use the output to find the server code
	that actually charges and grants, then read that code.
]]

local CONFIG = {
	mode = "summary",
	startIndex = 1, -- sources mode: first script index of this chunk
	maxChars = 180000, -- sources mode: source characters per chunk
	maxMatchesPerScript = 14,
	maxScripts = 600,
	pathFilter = nil, -- e.g. "ServerScriptService.Economy" to limit the scan
	listDeveloperProducts = false, -- true = one MarketplaceService web call (published places only)
}

local HttpService = game:GetService("HttpService")

local ROOTS = {
	"ServerScriptService", "ServerStorage", "ReplicatedStorage", "ReplicatedFirst",
	"StarterPlayer", "StarterGui", "StarterPack", "Workspace",
}

local KEYWORDS = {
	"marketplaceservice", "processreceipt", "bindreceipthandler", "promptproductpurchase", "promptgamepasspurchase",
	"promptbulkpurchase", "promptsubscriptionpurchase", "userownsgamepassasync", "getpassownershipasync",
	"getusersubscriptionstatusasync", "getproductinfo", "policyservice", "arepaidrandomitemsrestricted",
	"getdatastore", "getordereddatastore", "updateasync", "setasync", "incrementasync", "profileservice", "profilestore",
	"leaderstats", "onserverevent", "onserverinvoke", "logeconomyevent",
	"price", "cost", "reward", "multiplier", "boost", "rebirth", "prestige", "currency", "coins", "cash", "money", "gems",
	"offline", "chance", "rarity", "weight", "luck", "daily", "quest", "trade", "sell", "upgrade", "unlock",
}

local STRONG = {
	marketplaceservice = true, processreceipt = true, bindreceipthandler = true, promptproductpurchase = true,
	promptgamepasspurchase = true, userownsgamepassasync = true, getdatastore = true, updateasync = true, setasync = true,
	leaderstats = true, onserverevent = true, onserverinvoke = true, logeconomyevent = true, policyservice = true,
	profileservice = true, profilestore = true, getordereddatastore = true, incrementasync = true,
	promptbulkpurchase = true, promptsubscriptionpurchase = true, getpassownershipasync = true,
	getusersubscriptionstatusasync = true, arepaidrandomitemsrestricted = true,
}

local VALUE_NAMES = {
	"price", "cost", "reward", "multiplier", "coins", "cash", "money", "gems", "rebirth", "chance", "rarity", "weight",
	"boost", "rate", "income", "level", "xp", "exp", "luck", "cooldown", "amount", "value",
}

local function fullName(inst: Instance): string
	local ok, name = pcall(function()
		return inst:GetFullName()
	end)
	return ok and name or inst.Name
end

local function passesFilter(path: string): boolean
	return CONFIG.pathFilter == nil or string.find(path, CONFIG.pathFilter, 1, true) ~= nil
end

local function trim(s: string): string
	local t = string.gsub(s, "^%s+", "")
	t = string.gsub(t, "%s+$", "")
	if #t > 180 then
		t = string.sub(t, 1, 180) .. "..."
	end
	return t
end

local function readSource(scr: Instance): string?
	local ok, src = pcall(function()
		return (scr :: any).Source
	end)
	if ok and type(src) == "string" then
		return src
	end
	return nil
end

local function scanSource(src: string)
	local matches, strong, hits = {}, 0, 0
	local lineNo = 0
	for line in string.gmatch(src .. "\n", "(.-)\r?\n") do
		lineNo += 1
		local low = string.lower(line)
		local found = nil
		for _, kw in KEYWORDS do
			if string.find(low, kw, 1, true) then
				found = kw
				if STRONG[kw] then
					strong += 1
					break
				end
			end
		end
		if found then
			hits += 1
			if #matches < CONFIG.maxMatchesPerScript or STRONG[found] and #matches < CONFIG.maxMatchesPerScript * 2 then
				table.insert(matches, { line = lineNo, keyword = found, text = trim(line) })
			end
		end
	end
	return matches, strong, hits, lineNo
end

local function collectScripts()
	local list = {}
	for _, rootName in ROOTS do
		local ok, root = pcall(function()
			return game:GetService(rootName)
		end)
		if ok and root then
			for _, inst in root:GetDescendants() do
				if inst:IsA("LuaSourceContainer") then
					local path = fullName(inst)
					if passesFilter(path) then
						table.insert(list, inst)
					end
				end
			end
		end
	end
	table.sort(list, function(a, b)
		return fullName(a) < fullName(b)
	end)
	return list
end

local function runContext(scr: Instance): string
	local ok, rc = pcall(function()
		return tostring((scr :: any).RunContext)
	end)
	return ok and rc or ""
end

local result: { [string]: any } = {
	tool = "roblox-economy/economy_inspector.luau",
	mode = CONFIG.mode,
	place = { placeId = game.PlaceId, gameId = game.GameId, name = game.Name },
	readOnly = true,
}

local scripts = collectScripts()
result.scriptsTotal = #scripts

if CONFIG.mode == "sources" then
	local out, chars, nextIndex = {}, 0, nil
	local relevantIndex = 0
	for _, scr in scripts do
		local src = readSource(scr)
		if src then
			local _, strong, hits = scanSource(src)
			if strong > 0 or hits >= 3 then
				relevantIndex += 1
				if relevantIndex >= CONFIG.startIndex then
					if chars > 0 and chars + #src > CONFIG.maxChars then
						nextIndex = relevantIndex
						break
					end
					chars += #src
					table.insert(out, { path = fullName(scr), class = scr.ClassName, runContext = runContext(scr), source = src })
				end
			end
		end
	end
	result.scripts = out
	result.nextIndex = nextIndex
	result.chars = chars
elseif CONFIG.mode == "values" then
	local values = {}
	for _, rootName in { "ReplicatedStorage", "ServerStorage", "ServerScriptService", "StarterPlayer", "Workspace" } do
		local root = game:GetService(rootName)
		for _, inst in root:GetDescendants() do
			if #values >= 3000 then
				result.truncated = true
				break
			end
			local path = fullName(inst)
			if passesFilter(path) then
				if inst:IsA("ValueBase") and not inst:IsA("ObjectValue") and not inst:IsA("CFrameValue") then
					local ok, v = pcall(function()
						return (inst :: any).Value
					end)
					if ok and (type(v) == "number" or type(v) == "string" or type(v) == "boolean") then
						table.insert(values, { path = path, class = inst.ClassName, value = v })
					end
				end
				local attrs = inst:GetAttributes()
				for key, v in attrs do
					if type(v) == "number" or type(v) == "boolean" or (type(v) == "string" and #v < 120) then
						local low = string.lower(key)
						for _, name in VALUE_NAMES do
							if string.find(low, name, 1, true) then
								table.insert(values, { path = path, attribute = key, value = v })
								break
							end
						end
					end
				end
			end
		end
	end
	result.values = values
else
	local found, remotes, valueObjects, leaderstats = {}, {}, {}, {}
	local dataStores, productIds, passIds = {}, {}, {}
	local unreadable = 0
	for i, scr in scripts do
		if i > CONFIG.maxScripts then
			result.truncated = true
			break
		end
		local src = readSource(scr)
		if not src then
			unreadable += 1
		else
			local matches, strong, hits, lines = scanSource(src)
			if strong > 0 or hits >= 3 then
				table.insert(found, {
					path = fullName(scr), class = scr.ClassName, runContext = runContext(scr), lines = lines,
					strongHits = strong, keywordHits = hits, matches = matches,
				})
			end
			for name in string.gmatch(src, "GetDataStore%(%s*[\"']([^\"']+)[\"']") do
				dataStores[name] = fullName(scr)
			end
			for name in string.gmatch(src, "GetOrderedDataStore%(%s*[\"']([^\"']+)[\"']") do
				dataStores[name] = fullName(scr)
			end
			if string.find(src, "ProcessReceipt", 1, true) or string.find(src, "PromptProductPurchase", 1, true) then
				for id in string.gmatch(src, "%f[%d](%d%d%d%d%d%d%d+)%f[%D]") do
					productIds[id] = fullName(scr)
				end
			end
			if string.find(src, "GamePass", 1, true) then
				for id in string.gmatch(src, "%f[%d](%d%d%d%d%d%d%d+)%f[%D]") do
					passIds[id] = fullName(scr)
				end
			end
		end
	end
	for _, rootName in ROOTS do
		local root = game:GetService(rootName)
		for _, inst in root:GetDescendants() do
			if inst:IsA("RemoteEvent") or inst:IsA("RemoteFunction") or inst:IsA("UnreliableRemoteEvent") then
				table.insert(remotes, { path = fullName(inst), class = inst.ClassName })
			elseif inst.Name == "leaderstats" then
				local children = {}
				for _, c in inst:GetChildren() do
					table.insert(children, { name = c.Name, class = c.ClassName })
				end
				table.insert(leaderstats, { path = fullName(inst), children = children })
			elseif inst:IsA("ValueBase") and #valueObjects < 400 then
				local low = string.lower(inst.Name)
				for _, name in VALUE_NAMES do
					if string.find(low, name, 1, true) then
						local ok, v = pcall(function()
							return (inst :: any).Value
						end)
						if ok and (type(v) == "number" or type(v) == "string" or type(v) == "boolean") then
							table.insert(valueObjects, { path = fullName(inst), class = inst.ClassName, value = v })
						end
						break
					end
				end
			end
		end
	end
	table.sort(found, function(a, b)
		return a.strongHits > b.strongHits
	end)
	result.economyScripts = found
	result.unreadableScripts = unreadable
	result.remotes = remotes
	result.valueObjects = valueObjects
	result.leaderstats = leaderstats
	result.dataStores = dataStores
	result.candidateProductIds = productIds
	result.candidatePassIds = passIds
	result.notes = {
		"leaderstats are usually created at runtime; an empty list here does not mean the game has no currencies.",
		"candidate ids are every 7+ digit number in scripts that mention purchases; confirm each against the code.",
	}
	if CONFIG.listDeveloperProducts then
		local ok, err = pcall(function()
			local pages = game:GetService("MarketplaceService"):GetDeveloperProductsAsync()
			local items = {}
			while true do
				for _, item in pages:GetCurrentPage() do
					table.insert(items, {
						name = item.Name, productId = item.ProductId or item.DeveloperProductId, priceInRobux = item.PriceInRobux,
					})
				end
				if pages.IsFinished then
					break
				end
				pages:AdvanceToNextPageAsync()
			end
			result.developerProducts = items
		end)
		if not ok then
			result.developerProductsError = tostring(err)
		end
	end
end

local okEncode, json = pcall(function()
	return HttpService:JSONEncode(result)
end)
if not okEncode then
	json = HttpService:JSONEncode({ error = "could not encode result: " .. tostring(json) })
end
print(json)
return json
