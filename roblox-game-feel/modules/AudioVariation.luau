--[[ AudioVariation: play repeated sounds without them sounding repeated.

Wraps one or more variant Sounds for a single cue (a footstep, a hit, a coin):

    local hit = AudioVariation.new({ sounds.Hit1, sounds.Hit2, sounds.Hit3 }, {
        pitch = 0.08,        -- playback speed varies by plus or minus 8 percent
        volume = 0.1,        -- volume varies by plus or minus 10 percent
        minInterval = 0.04,  -- ignore plays closer together than this (stops stacking)
        maxVoices = 4,       -- at most this many copies sounding at once
    })
    hit:Play()                       -- 2D, or wherever the template sounds live
    hit:Play({ parent = part })      -- positional: plays from a pooled copy under `part`
    hit:Play({ intensity = 0.3 })    -- quieter and slightly lower for weak hits

It never plays the same variant twice in a row (when there is more than one),
keeps the templates' SoundGroup so volume categories still apply, and reuses
its Sound instances.

Whether other players should hear the cue is a design decision this module
does not make: call it on each client that should hear it.
]]
local AudioVariation = {}
AudioVariation.__index = AudioVariation

function AudioVariation.new(sounds, options)
	options = options or {}
	if typeof(sounds) == "Instance" then
		sounds = { sounds }
	end
	assert(#sounds > 0, "AudioVariation needs at least one Sound")
	local self = setmetatable({}, AudioVariation)
	self._variants = sounds
	self._basePitch = {}
	self._baseVolume = {}
	for index, sound in sounds do
		self._basePitch[index] = sound.PlaybackSpeed
		self._baseVolume[index] = sound.Volume
	end
	self.pitch = options.pitch or 0.07
	self.volume = options.volume or 0.08
	self.minInterval = options.minInterval or 0.04
	self.maxVoices = options.maxVoices or 4
	self._rng = options.random or Random.new()
	self._clock = options.clock or os.clock
	self._last = nil
	self._lastAt = -math.huge
	self._voices = {} -- pooled copies used for positional or overlapping playback
	return self
end

-- Pick a variant index, never the one just played when there is a choice.
function AudioVariation:_pick()
	local count = #self._variants
	if count == 1 then
		return 1
	end
	local index = self._rng:NextInteger(1, count - 1)
	if self._last and index >= self._last then
		index += 1
	end
	return index
end

function AudioVariation:_voice(index, parent)
	-- Reuse a finished copy of this variant under the same parent.
	local playing = 0
	for _, voice in self._voices do
		if voice.sound.IsPlaying then
			playing += 1
		elseif voice.index == index and voice.sound.Parent == parent then
			return voice.sound
		end
	end
	if playing >= self.maxVoices then
		return nil
	end
	if #self._voices >= self.maxVoices * #self._variants * 2 then
		-- Too many parked copies under old parents: recycle the first idle one.
		for position, voice in self._voices do
			if not voice.sound.IsPlaying then
				voice.sound:Destroy()
				table.remove(self._voices, position)
				break
			end
		end
	end
	local copy = self._variants[index]:Clone()
	copy.Parent = parent
	table.insert(self._voices, { sound = copy, index = index })
	return copy
end

-- Returns the Sound that played, or nil when throttled.
function AudioVariation:Play(options)
	options = options or {}
	local now = self._clock()
	if now - self._lastAt < self.minInterval then
		return nil
	end
	local index = self:_pick()
	local template = self._variants[index]
	local sound = self:_voice(index, options.parent or template.Parent)
	if not sound then
		return nil
	end
	local intensity = math.clamp(options.intensity or 1, 0, 1.5)
	local pitchJitter = 1 + self._rng:NextNumber(-self.pitch, self.pitch)
	local volumeJitter = 1 + self._rng:NextNumber(-self.volume, self.volume)
	-- Weak hits sit a little lower and quieter; strong ones a little higher.
	sound.PlaybackSpeed = self._basePitch[index] * pitchJitter * (0.94 + 0.06 * intensity)
	sound.Volume = self._baseVolume[index] * volumeJitter * (0.4 + 0.6 * intensity) * (options.volumeScale or 1)
	sound.TimePosition = 0
	sound:Play()
	self._last = index
	self._lastAt = now
	return sound
end

function AudioVariation:Destroy()
	for _, voice in self._voices do
		voice.sound:Destroy()
	end
	table.clear(self._voices)
end

return AudioVariation
