--[[
	EventValidator — checks an analytics catalog against Roblox's AnalyticsService limits and this
	skill's naming and privacy rules, and self-tests the Analytics module with a mock service.

	Run in Studio (command bar, a test script, or through Studio MCP execute_luau):

		local Validator = require(ServerScriptService.EventValidator)
		local report = Validator.validate(require(ServerScriptService.AnalyticsCatalog))
		print(Validator.format(report))

		local results = Validator.selfTest(require(ServerScriptService.Analytics))
		print(Validator.formatSelfTest(results))

	Limits below are from create.roblox.com/docs/production/analytics/event-types ("Event tracking
	limitations"). Re-check them there when Roblox updates the service.
]]

local EventValidator = {}

EventValidator.LIMITS = {
	currencies = 10,
	funnels = 10, -- including the onboarding funnel
	stepsPerFunnel = 100,
	customEventNames = 100,
	customFieldsPerEvent = 3,
	fieldValueCombinations = 8000, -- beyond this, values are grouped as "Other"
	transactionTypesShown = 20,
	itemSkusShown = 100,
	sustainableRequestsPerPlayerPerMinute = 20,
}

local FIELD_KEYS = { CustomField01 = true, CustomField02 = true, CustomField03 = true }
local PII_WORDS = { "username", "displayname", "email", "chat", "message", "ipaddress", "phone", "birthday", "realname", "address", "voice" }

local function isPascal(name: any): boolean
	return type(name) == "string" and #name >= 3 and #name <= 50 and string.match(name, "^%u[%a%d]*$") ~= nil
end

local function looksPersonal(name: string): boolean
	local lower = string.lower(name)
	for _, word in PII_WORDS do
		if string.find(lower, word, 1, true) then
			return true
		end
	end
	return false
end

local function checkSteps(label: string, steps: any, errors: { string }, warnings: { string })
	if type(steps) ~= "table" or #steps == 0 then
		table.insert(errors, label .. ": no steps defined")
		return
	end
	if #steps > EventValidator.LIMITS.stepsPerFunnel then
		table.insert(errors, ("%s: %d steps exceeds the limit of %d"):format(label, #steps, EventValidator.LIMITS.stepsPerFunnel))
	end
	local seenKeys, seenNumbers = {}, {}
	for index, step in steps do
		if type(step.key) ~= "string" or seenKeys[step.key] then
			table.insert(errors, ("%s: step %d has a missing or duplicate key"):format(label, index))
		end
		seenKeys[step.key or index] = true
		if type(step.step) ~= "number" or step.step % 1 ~= 0 or step.step < 1 or step.step > 100 or seenNumbers[step.step] then
			table.insert(errors, ("%s: step '%s' needs a unique integer step number between 1 and 100"):format(label, tostring(step.key)))
		end
		seenNumbers[step.step or -index] = true
		if step.step ~= index then
			table.insert(warnings, ("%s: step '%s' is numbered %s but is in position %d; skipped numbers are auto-completed by Roblox")
				:format(label, tostring(step.key), tostring(step.step), index))
		end
		if type(step.name) ~= "string" or #step.name == 0 then
			table.insert(warnings, ("%s: step '%s' has no display name"):format(label, tostring(step.key)))
		end
	end
end

local function fieldCombinations(fields: any, label: string, errors: { string }, warnings: { string }): number
	local combos = 1
	local count = 0
	for fieldKey, def in fields or {} do
		count += 1
		if not FIELD_KEYS[fieldKey] then
			table.insert(errors, ("%s: field key '%s' must be CustomField01, CustomField02 or CustomField03"):format(label, tostring(fieldKey)))
		end
		if type(def.name) == "string" and looksPersonal(def.name) then
			table.insert(errors, ("%s: field '%s' looks like personal data, which must not be collected"):format(label, def.name))
		end
		if type(def.values) == "table" then
			combos *= math.max(1, #def.values + (if def.other then 1 else 0))
			for _, value in def.values do
				if type(value) ~= "string" or #value > 50 then
					table.insert(errors, ("%s: field '%s' has a non-string or over-long allowed value"):format(label, tostring(def.name)))
				end
			end
		elseif type(def.maxCardinality) == "number" then
			combos *= def.maxCardinality
			table.insert(warnings, ("%s: field '%s' is open-ended (maxCardinality %d); prefer an explicit value list")
				:format(label, tostring(def.name), def.maxCardinality))
		else
			table.insert(errors, ("%s: field '%s' needs `values` (list) or `maxCardinality` (number)"):format(label, tostring(def.name)))
			combos *= 100
		end
	end
	if count > EventValidator.LIMITS.customFieldsPerEvent then
		table.insert(errors, ("%s: %d custom fields; Roblox reads only 3"):format(label, count))
	end
	return combos
end

function EventValidator.validate(catalog: { [string]: any })
	local errors, warnings = {}, {}
	local L = EventValidator.LIMITS
	local combos = 0

	local currencies = catalog.currencies or {}
	if #currencies > L.currencies then
		table.insert(errors, ("%d currencies exceeds the limit of %d; fold variants into a custom field"):format(#currencies, L.currencies))
	end
	for _, name in currencies do
		if not isPascal(name) then
			table.insert(errors, ("currency '%s' must be PascalCase letters/digits, 3-50 characters"):format(tostring(name)))
		end
	end
	if catalog.transactionTypes and #catalog.transactionTypes > L.transactionTypesShown then
		table.insert(warnings, ("%d transaction types; only the top %d are shown, the rest become 'Other'"):format(#catalog.transactionTypes, L.transactionTypesShown))
	end
	if catalog.itemSkus and #catalog.itemSkus > L.itemSkusShown then
		table.insert(warnings, ("%d item SKUs; only the top %d are shown, the rest become 'Other'"):format(#catalog.itemSkus, L.itemSkusShown))
	end
	if #currencies > 0 and not catalog.transactionTypes then
		table.insert(warnings, "no transactionTypes list: any string will be accepted, which invites typos and cardinality growth")
	end

	local funnelCount = 0
	if catalog.onboarding then
		funnelCount += 1
		checkSteps("onboarding", catalog.onboarding.steps, errors, warnings)
		combos += fieldCombinations(catalog.onboarding.fields, "onboarding", errors, warnings)
	else
		table.insert(warnings, "no onboarding funnel: first-session drop-off cannot be located")
	end
	for funnelName, funnel in catalog.funnels or {} do
		funnelCount += 1
		if not isPascal(funnelName) then
			table.insert(errors, ("funnel '%s' must be PascalCase"):format(tostring(funnelName)))
		end
		checkSteps("funnel " .. tostring(funnelName), funnel.steps, errors, warnings)
		combos += fieldCombinations(funnel.fields, "funnel " .. tostring(funnelName), errors, warnings)
	end
	if funnelCount > L.funnels then
		table.insert(errors, ("%d funnels exceeds the limit of %d"):format(funnelCount, L.funnels))
	end

	local eventCount, perPlayerRate = 0, 0
	for eventName, def in catalog.customEvents or {} do
		eventCount += 1
		local label = "event " .. tostring(eventName)
		if not isPascal(eventName) then
			table.insert(errors, label .. ": name must be PascalCase ObjectAction, e.g. RoundCompleted")
		end
		if looksPersonal(tostring(eventName)) then
			table.insert(errors, label .. ": looks like it records personal data")
		end
		if def.kind ~= "counter" and def.kind ~= "value" then
			table.insert(errors, label .. ": kind must be 'counter' or 'value'")
		end
		if def.kind == "value" and def.batch then
			table.insert(errors, label .. ": value events cannot be batched (sums would destroy the distribution)")
		end
		if not def.batch and type(def.maxPerMinute) ~= "number" then
			table.insert(warnings, label .. ": no maxPerMinute and not batched; a hot code path could exhaust the rate limit")
		end
		if type(def.description) ~= "string" or #def.description < 8 then
			table.insert(warnings, label .. ": add a description saying which decision this event informs")
		end
		perPlayerRate += if def.batch then 2 else (def.maxPerMinute or 10)
		combos += fieldCombinations(def.fields, label, errors, warnings)
	end
	if eventCount > L.customEventNames then
		table.insert(errors, ("%d custom event names exceeds the limit of %d"):format(eventCount, L.customEventNames))
	elseif eventCount > L.customEventNames * 0.8 then
		table.insert(warnings, ("%d custom event names is close to the limit of %d"):format(eventCount, L.customEventNames))
	end
	if combos > L.fieldValueCombinations then
		table.insert(errors, ("up to %d custom-field value combinations exceeds %d; values beyond that are grouped as 'Other'")
			:format(combos, L.fieldValueCombinations))
	end
	if perPlayerRate > L.sustainableRequestsPerPlayerPerMinute then
		table.insert(warnings, ("worst-case custom events per player per minute is %d; Roblox's limit grows by only %d per player. Batch or lower maxPerMinute.")
			:format(perPlayerRate, L.sustainableRequestsPerPlayerPerMinute))
	end
	for key, def in catalog.milestones or {} do
		if def.onboardingStep then
			local found = false
			for _, step in (catalog.onboarding and catalog.onboarding.steps) or {} do
				found = found or step.key == def.onboardingStep
			end
			if not found then
				table.insert(errors, ("milestone '%s' maps to unknown onboarding step '%s'"):format(key, tostring(def.onboardingStep)))
			end
		end
		if def.timingEvent and not (catalog.customEvents and catalog.customEvents[def.timingEvent]) then
			table.insert(errors, ("milestone '%s' uses unknown timing event '%s'"):format(key, tostring(def.timingEvent)))
		end
	end
	if catalog.errorCodes and not (catalog.customEvents and catalog.customEvents.ErrorOccurred) then
		table.insert(errors, "errorCodes are listed but the custom event 'ErrorOccurred' is not defined")
	end

	return {
		ok = #errors == 0, errors = errors, warnings = warnings,
		usage = {
			currencies = #currencies, funnels = funnelCount, customEventNames = eventCount,
			fieldValueCombinations = combos, worstCasePerPlayerPerMinute = perPlayerRate,
		},
	}
end

function EventValidator.format(report): string
	local lines = { if report.ok then "Catalog OK" else "Catalog has ERRORS" }
	local u = report.usage
	table.insert(lines, ("usage: %d/%d currencies, %d/%d funnels, %d/%d custom events, %d/%d field combinations")
		:format(u.currencies, EventValidator.LIMITS.currencies, u.funnels, EventValidator.LIMITS.funnels, u.customEventNames,
			EventValidator.LIMITS.customEventNames, u.fieldValueCombinations, EventValidator.LIMITS.fieldValueCombinations))
	for _, e in report.errors do
		table.insert(lines, "ERROR  " .. e)
	end
	for _, w in report.warnings do
		table.insert(lines, "warn   " .. w)
	end
	return table.concat(lines, "\n")
end

-- ---------------------------------------------------------------- self-test of the Analytics module

local TEST_CATALOG = {
	currencies = { "Coins" },
	transactionTypes = { "IAP", "Gameplay", "Shop" },
	itemSkus = { "Coins500", "SpeedBoost" },
	onboarding = { steps = { { key = "Joined", step = 1, name = "Joined" }, { key = "FirstAction", step = 2, name = "First action" } } },
	funnels = { ShopCheckout = { steps = { { key = "Opened", step = 1, name = "Opened shop" }, { key = "Bought", step = 2, name = "Bought" } } } },
	customEvents = {
		RoundCompleted = { kind = "counter", maxPerMinute = 2, description = "round finished, by mode",
			fields = { CustomField01 = { name = "Mode", values = { "Race", "Battle" }, other = "Other" } } },
		CoinPickedUp = { kind = "counter", batch = true, description = "coin pickups, batched" },
		TimeToMilestone = { kind = "value", maxPerMinute = 6, description = "seconds from join to a milestone",
			fields = { CustomField01 = { name = "Milestone", values = { "FirstAction" } } } },
		ErrorOccurred = { kind = "counter", maxPerMinute = 3, description = "gameplay-relevant failures",
			fields = { CustomField01 = { name = "Code", values = { "DataLoadFailed" } } } },
	},
	milestones = { FirstAction = { onboardingStep = "FirstAction", timingEvent = "TimeToMilestone" } },
	progressionPaths = { "World1" },
	errorCodes = { "DataLoadFailed" },
}

function EventValidator.selfTest(Analytics)
	local results = {}
	local function check(name: string, condition: boolean, detail: string?)
		table.insert(results, { name = name, passed = condition == true, detail = detail })
	end

	local calls = {}
	local mock = {}
	for _, method in { "LogOnboardingFunnelStepEvent", "LogFunnelStepEvent", "LogEconomyEvent", "LogCustomEvent", "LogProgressionEvent" } do
		mock[method] = function(_, ...)
			table.insert(calls, { method = method, args = table.pack(...) })
		end
	end
	local function count(method: string): number
		local n = 0
		for _, c in calls do
			if c.method == method then
				n += 1
			end
		end
		return n
	end
	local now = 0
	local playerCount = 1
	local function make(overrides)
		local options = {
			analyticsService = mock, dryRun = false, autoFlush = false,
			clock = function() return now end,
			getPlayerCount = function() return playerCount end,
			playerValidator = function(p) return type(p) == "table" and p.UserId ~= nil end,
		}
		for k, v in overrides or {} do
			options[k] = v
		end
		return Analytics.new(TEST_CATALOG, options)
	end
	local alice = { Name = "alice_builder", DisplayName = "Alice", UserId = 1001 }

	local catalogReport = EventValidator.validate(TEST_CATALOG)
	check("built-in test catalog validates", catalogReport.ok, table.concat(catalogReport.errors, "; "))

	local a = make()
	check("onboarding step is sent", a:Onboarding(alice, "Joined") and count("LogOnboardingFunnelStepEvent") == 1)
	check("duplicate onboarding step is not sent again", a:Onboarding(alice, "Joined") == false and count("LogOnboardingFunnelStepEvent") == 1)
	check("unknown onboarding step is rejected", a:Onboarding(alice, "Nope") == false and a:GetStats().dropped.unknown_onboarding_step == 1)

	check("economy source is sent with positive amount", a:Economy(alice, "Source", "Coins", 50, 150, "Gameplay", nil) and count("LogEconomyEvent") == 1)
	local econ = calls[#calls]
	check("economy passes enum flow type and balance", econ.args[2] == Enum.AnalyticsEconomyFlowType.Source and econ.args[4] == 50 and econ.args[5] == 150)
	check("negative amount is rejected", a:Economy(alice, "Sink", "Coins", -5, 10, "Shop", nil) == false)
	check("NaN amount is rejected", a:Economy(alice, "Sink", "Coins", 0 / 0, 10, "Shop", nil) == false)
	check("negative balance is rejected", a:Economy(alice, "Sink", "Coins", 5, -1, "Shop", nil) == false)
	check("unknown currency is rejected", a:Economy(alice, "Source", "Gold", 5, 5, "Gameplay", nil) == false)
	check("unknown transaction type is rejected", a:Economy(alice, "Source", "Coins", 5, 5, "Typo", nil) == false)
	check("only one economy event reached the service", count("LogEconomyEvent") == 1)

	local receipt = { PurchaseId = "abc-1", ProductId = 7, CurrencySpent = 99 }
	local grant = { currency = "Coins", amount = 500, endingBalance = 650, itemSku = "Coins500" }
	check("purchase logs an IAP source", a:Purchase(alice, receipt, grant) and calls[#calls].args[6] == "IAP")
	local before = count("LogEconomyEvent")
	check("repeated receipt is de-duplicated", a:Purchase(alice, receipt, grant) == false and count("LogEconomyEvent") == before)

	check("custom event maps field names to CustomField keys", a:Custom(alice, "RoundCompleted", 1, { Mode = "Race" })
		and calls[#calls].args[4][Enum.AnalyticsCustomFieldKeys.CustomField01.Name] == "Race")
	check("unexpected field value is bucketed to Other", a:Custom(alice, "RoundCompleted", 1, { Mode = "Zombies" })
		and calls[#calls].args[4][Enum.AnalyticsCustomFieldKeys.CustomField01.Name] == "Other")
	check("per-player throttle drops the third call in a minute", a:Custom(alice, "RoundCompleted", 1, { Mode = "Race" }) == false
		and a:GetStats().dropped.per_player_throttle == 1)
	now += 61
	check("throttle resets after a minute", a:Custom(alice, "RoundCompleted", 1, { Mode = "Battle" }) == true)
	check("unknown custom event is rejected", a:Custom(alice, "MadeUpEvent") == false)
	check("non-finite value is rejected", a:Custom(alice, "TimeToMilestone", math.huge, { Milestone = "FirstAction" }) == false)
	check("player name as a field value is refused", a:Custom(alice, "ErrorOccurred", 1, { Code = "alice_builder" }) == false
		and a:GetStats().dropped.personal_data_in_field == 1)

	local customBefore = count("LogCustomEvent")
	for _ = 1, 25 do
		a:Custom(alice, "CoinPickedUp")
	end
	check("batched counter sends nothing until flush", count("LogCustomEvent") == customBefore)
	a:Flush()
	check("flush sends one event with the summed value", count("LogCustomEvent") == customBefore + 1 and calls[#calls].args[3] == 25)

	local session = a:BeginFunnel(alice, "ShopCheckout")
	check("recurring funnel gets a session id and logs step 1", type(session) == "string" and calls[#calls].method == "LogFunnelStepEvent" and calls[#calls].args[4] == 1)
	check("funnel step 2 reuses the session id", a:FunnelStep(alice, "ShopCheckout", "Bought") and calls[#calls].args[3] == session)
	check("repeated funnel step is not sent again", a:FunnelStep(alice, "ShopCheckout", "Bought") == false)

	now += 30
	local obBefore = count("LogOnboardingFunnelStepEvent")
	check("milestone logs its onboarding step and time-to-milestone", a:Milestone(alice, "FirstAction")
		and count("LogOnboardingFunnelStepEvent") == obBefore + 1 and calls[#calls].method == "LogCustomEvent" and calls[#calls].args[3] > 0)
	check("milestone fires once", a:Milestone(alice, "FirstAction") == false)
	check("progression event is sent", a:Progression(alice, "World1", "Complete", 3, "Level 3") and calls[#calls].args[3] == Enum.AnalyticsProgressionType.Complete)
	check("error with unknown code is rejected", a:Error(alice, "SomethingElse") == false)
	check("error with catalog code is sent", a:Error(alice, "DataLoadFailed") == true)
	check("invalid player is rejected", a:Custom({ Name = "x" }, "RoundCompleted") == false)

	-- rate budget: limit is 120 + 20 * CCU per minute; ordinary events may use 80% of it
	local b = make()
	calls = {}
	local accepted = 0
	for i = 1, 400 do
		if b:Progression({ Name = "p", DisplayName = "p", UserId = 5000 + i }, "World1", "Start", 1) then
			accepted += 1
		end
	end
	check("ordinary events stop at the budget share of the Roblox limit", accepted >= 100 and accepted <= 112, "accepted " .. accepted)
	check("critical events can still use the reserve", b:Economy(alice, "Source", "Coins", 1, 1, "Gameplay", nil) == true)
	local drained = 0
	for _ = 1, 200 do
		if b:Economy(alice, "Source", "Coins", 1, 1, "Gameplay", nil) then
			drained += 1
		end
	end
	check("even critical events never exceed the Roblox limit", accepted + 1 + drained <= 140, "total " .. (accepted + 1 + drained))
	now += 60
	check("budget refills over time", b:Progression(alice, "World1", "Start", 1) == true)

	local dry = make({ dryRun = true })
	calls = {}
	dry:Onboarding(alice, "Joined")
	check("dry-run sends nothing to the service and keeps a log", #calls == 0 and #dry:GetDryRunLog() == 1)

	local sunk = {}
	local withSink = make({ sink = function(record) table.insert(sunk, record) end })
	withSink:Onboarding(alice, "Joined")
	check("sink records carry UserId but no player names", #sunk == 1 and sunk[1].userId == 1001 and sunk[1].name == nil and sunk[1].displayName == nil)

	local passed = 0
	for _, r in results do
		if r.passed then
			passed += 1
		end
	end
	return { passed = passed, total = #results, results = results }
end

function EventValidator.formatSelfTest(summary): string
	local lines = { ("Analytics self-test: %d/%d passed"):format(summary.passed, summary.total) }
	for _, r in summary.results do
		if not r.passed then
			table.insert(lines, "FAIL  " .. r.name .. (if r.detail and #r.detail > 0 then " (" .. r.detail .. ")" else ""))
		end
	end
	return table.concat(lines, "\n")
end

return EventValidator
