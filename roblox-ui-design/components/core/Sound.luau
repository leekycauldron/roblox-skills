-- Sound: UI audio by role, not by asset id. Components call Sound.play("click");
-- the project decides what "click" sounds like through the sound tokens. No
-- audio assets ship with the skill, so every role is silent until a theme sets
-- an asset id (e.g. sound = { click = "rbxassetid://123" }).

local function use(name)
	local bundle = rawget(_G, "NRUI")
	if bundle and bundle[name] then
		return bundle[name]
	end
	return require(script.Parent.Parent:FindFirstChild(name, true))
end
local Tokens = use("Tokens")

local SoundService = game:GetService("SoundService")

local Sound = { enabled = true, volume = 0.5 }
local cache = {}
local lastPlayed = {}

-- Conventions (see references/motion-design.md):
--   click    any button press            hover    pointer enters a control (desktop only)
--   open     panel / menu opens          close    panel closes
--   success  confirm, upgrade, equip     error    rejected action, insufficient currency
--   purchase a purchase completed        reward   reward reveal
--   tick     counters, sliders, tabs
function Sound.play(role, opts)
	if not Sound.enabled then
		return
	end
	local id = Tokens.get("sound." .. role, "")
	if type(id) ~= "string" or id == "" then
		return
	end
	-- never stack the same role faster than 40 ms (rapid taps, list scrolling)
	local now = os.clock()
	if lastPlayed[role] and now - lastPlayed[role] < 0.04 then
		return
	end
	lastPlayed[role] = now
	local sound = cache[id]
	if not sound then
		sound = Instance.new("Sound")
		sound.Name = "NRUI_" .. role
		sound.SoundId = id
		cache[id] = sound
	end
	sound.Volume = Sound.volume * ((opts and opts.volume) or 1)
	sound.PlaybackSpeed = (opts and opts.pitch) or 1
	SoundService:PlayLocalSound(sound)
end

return Sound
