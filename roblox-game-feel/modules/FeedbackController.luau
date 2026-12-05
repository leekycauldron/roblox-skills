--[[ FeedbackController: one place that decides how strong feedback is allowed to be.

Every effect in the game asks this module for a scale before it plays:

    local scale = Feedback:Scale("shake")   -- 0 means "do not play"

The scale combines the player's settings (master and per-channel sliders),
Roblox's Reduced Motion accessibility setting, and the visual quality tier.
It is also a small event hub so gameplay code can say what happened and
presentation code can decide how to show it:

    Feedback:On("Hit", function(info) ... end)   -- presentation side
    Feedback:Fire("Hit", { damage = 12 })        -- gameplay side

Client-side. Optional: nothing else in modules/ requires it, they accept it.
Gameplay-critical indicators (telegraphs, hit confirmation, health) should use
the "critical" channel, which quality tiers and reduced motion never scale to
zero.
]]
local GuiService = game:GetService("GuiService")

local FeedbackController = {}
FeedbackController.__index = FeedbackController

-- Player-facing sliders, 0 to 1 (values above 1 are allowed for an "intense" preset).
local DEFAULT_SETTINGS = {
	master = 1,
	shake = 1, -- camera shake and impulses
	flash = 1, -- screen and character flashes
	hitstop = 1, -- brief freezes on impact
	particles = 1, -- decorative particle amount
	fov = 1, -- field-of-view kicks and speed FOV
	damageNumbers = 1,
	haptics = 1,
	critical = 1, -- gameplay-critical indicators; never reduced by quality or reduced motion
}

-- Multiplier applied per channel when Reduced Motion is on.
local REDUCED_MOTION = { shake = 0, flash = 0.25, hitstop = 0.5, fov = 0, particles = 0.75 }

-- Multiplier applied per channel for each quality tier.
local QUALITY = {
	low = { particles = 0.35, flash = 1, shake = 1, damageNumbers = 1 },
	medium = { particles = 0.7 },
	high = {},
}

FeedbackController.Presets = {
	Off = { shake = 0, flash = 0, hitstop = 0, fov = 0, particles = 0.5 },
	Subtle = { shake = 0.4, flash = 0.5, hitstop = 0.5, fov = 0.5, particles = 0.8 },
	Standard = { shake = 1, flash = 1, hitstop = 1, fov = 1, particles = 1 },
	Intense = { shake = 1.4, flash = 1, hitstop = 1.2, fov = 1.2, particles = 1 },
}

function FeedbackController.new(options)
	options = options or {}
	local self = setmetatable({}, FeedbackController)
	self._settings = table.clone(DEFAULT_SETTINGS)
	self._handlers = {}
	self._changed = Instance.new("BindableEvent")
	self.Changed = self._changed.Event -- fires (key, value)
	self._quality = "high"
	self._reducedMotionOverride = options.reducedMotion -- nil follows the Roblox setting
	if options.followSystemSettings ~= false then
		pcall(function()
			GuiService:GetPropertyChangedSignal("ReducedMotionEnabled"):Connect(function()
				self._changed:Fire("reducedMotion", self:IsReducedMotion())
			end)
		end)
	end
	return self
end

function FeedbackController:IsReducedMotion()
	if self._reducedMotionOverride ~= nil then
		return self._reducedMotionOverride
	end
	local ok, value = pcall(function()
		return GuiService.ReducedMotionEnabled
	end)
	return ok and value == true
end

-- true / false forces it; nil goes back to following the player's Roblox setting.
function FeedbackController:SetReducedMotion(value)
	self._reducedMotionOverride = value
	self._changed:Fire("reducedMotion", self:IsReducedMotion())
end

function FeedbackController:Get(key)
	return self._settings[key]
end

function FeedbackController:Set(key, value)
	assert(type(value) == "number", "setting value must be a number")
	self._settings[key] = math.clamp(value, 0, 2)
	self._changed:Fire(key, self._settings[key])
end

function FeedbackController:ApplyPreset(name)
	local preset = FeedbackController.Presets[name]
	assert(preset, "unknown preset " .. tostring(name))
	for key, value in preset do
		self:Set(key, value)
	end
end

-- "low", "medium" or "high". Call FeedbackController.qualityFromDevice() for a starting value.
function FeedbackController:SetQuality(tier)
	assert(QUALITY[tier], "quality must be low, medium or high")
	self._quality = tier
	self._changed:Fire("quality", tier)
end

function FeedbackController:GetQuality()
	return self._quality
end

-- The multiplier an effect on this channel should use right now.
function FeedbackController:Scale(channel)
	local settings = self._settings
	local value = settings.master * (settings[channel] or 1)
	if channel == "critical" then
		return math.max(value, 0.5) -- critical information stays visible whatever the sliders say
	end
	if self:IsReducedMotion() then
		value *= REDUCED_MOTION[channel] or 1
	end
	value *= QUALITY[self._quality][channel] or 1
	return value
end

-- Subscribe presentation code to a named gameplay event. Returns a disconnect function.
function FeedbackController:On(eventName, handler)
	local list = self._handlers[eventName]
	if not list then
		list = {}
		self._handlers[eventName] = list
	end
	table.insert(list, handler)
	return function()
		local index = table.find(list, handler)
		if index then
			table.remove(list, index)
		end
	end
end

-- Announce a gameplay event. A failing handler never breaks gameplay or the other handlers.
function FeedbackController:Fire(eventName, info)
	local list = self._handlers[eventName]
	if not list then
		return 0
	end
	for _, handler in table.clone(list) do
		local ok, err = pcall(handler, info, self)
		if not ok then
			warn("[FeedbackController] handler for " .. eventName .. " failed: " .. tostring(err))
		end
	end
	return #list
end

-- Snapshot and restore, for saving player settings and for tuning experiments.
function FeedbackController:Export()
	return { settings = table.clone(self._settings), quality = self._quality }
end

function FeedbackController:Import(snapshot)
	for key, value in snapshot.settings or {} do
		if type(value) == "number" then
			self:Set(key, value)
		end
	end
	if snapshot.quality and QUALITY[snapshot.quality] then
		self:SetQuality(snapshot.quality)
	end
end

-- Starting quality tier from the player's saved graphics level (client only).
function FeedbackController.qualityFromDevice()
	local ok, level = pcall(function()
		return UserSettings():GetService("UserGameSettings").SavedQualityLevel.Value
	end)
	if not ok or level == 0 then
		return "medium" -- Automatic or unknown: stay in the middle
	end
	return level <= 3 and "low" or (level <= 7 and "medium" or "high")
end

return FeedbackController
