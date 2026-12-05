--[[
	ExperimentAssignment — stable, server-authoritative A/B assignment.

	Prefer Roblox's built-in Experiments (Creator Dashboard > Experiments, read with
	ConfigService:GetConfigForPlayerAsync) when the change can be expressed as a config value: Roblox
	then handles assignment, exposure and analysis. Use this module when you need your own split
	(more than the built-in limits allow, or analysis in your own event data).

	Assignment is a pure function of UserId and experiment id (FNV-1a 32-bit hash with a mixing finalizer), so a player gets
	the same variant in every server and session without any storage, and different experiments are
	independent of each other. The same function exists in Python (scripts/ralib/assignment.py) and
	the two are tested against each other.

		local Assign = require(ServerScriptService.ExperimentAssignment)
		local variant = Assign.variant(player.UserId, "onboarding_v2", { { "control", 50 }, { "short_tutorial", 50 } })
		-- log exposure once, when the player first meets the changed feature:
		analytics:Custom(player, "ExperimentExposed", 1, { Experiment = "onboarding_v2", Variant = variant })

	Never assign on the client and never let the client report its own variant.
]]

local ExperimentAssignment = {}

local FNV_OFFSET = 2166136261
local FNV_PRIME = 16777619

-- (a * b) mod 2^32 without losing precision in doubles
local function mul32(a: number, b: number): number
	local aLow, aHigh = a % 65536, math.floor(a / 65536)
	return ((aLow * b) % 4294967296 + ((aHigh * b) % 65536) * 65536) % 4294967296
end

function ExperimentAssignment.hash(text: string): number
	local h = FNV_OFFSET
	for i = 1, #text do
		h = bit32.bxor(h, string.byte(text, i))
		h = mul32(h, FNV_PRIME)
	end
	-- Finalizer (murmur3 fmix32). FNV alone leaves the high bits of near-identical inputs such as
	-- consecutive UserIds correlated, which skews the split; this spreads every input bit.
	h = bit32.bxor(h, bit32.rshift(h, 16))
	h = mul32(h, 0x85EBCA6B)
	h = bit32.bxor(h, bit32.rshift(h, 13))
	h = mul32(h, 0xC2B2AE35)
	h = bit32.bxor(h, bit32.rshift(h, 16))
	return h
end

-- variants: array of { name, weight }. Returns the variant name, or nil when the player is outside
-- `exposure` (0..1, share of players in the experiment at all; default 1).
function ExperimentAssignment.variant(userId: number, experimentId: string, variants: { { any } }, exposure: number?): string?
	assert(type(experimentId) == "string" and #experimentId > 0, "experimentId must be a non-empty string")
	assert(#variants >= 2, "an experiment needs at least two variants")
	if exposure ~= nil and exposure < 1 then
		local gate = ExperimentAssignment.hash("exposure:" .. experimentId .. ":" .. tostring(userId)) / 4294967296
		if gate >= exposure then
			return nil
		end
	end
	local total = 0
	for _, v in variants do
		assert(type(v[2]) == "number" and v[2] > 0, "variant weights must be positive numbers")
		total += v[2]
	end
	local point = ExperimentAssignment.hash(experimentId .. ":" .. tostring(userId)) / 4294967296 * total
	local running = 0
	for _, v in variants do
		running += v[2]
		if point < running then
			return v[1]
		end
	end
	return variants[#variants][1]
end

return ExperimentAssignment
