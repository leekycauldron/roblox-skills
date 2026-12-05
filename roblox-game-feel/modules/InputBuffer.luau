--[[ InputBuffer: remember a press for a moment so it still counts if it came slightly early.

Players press jump a few frames before landing and attack a few frames before
the previous attack ends. Without a buffer those presses are thrown away and
the game feels like it ignores input. With one, the press is held for a short
window and consumed the moment the action becomes possible.

    local buffer = InputBuffer.new({ window = 0.12 })
    -- on input:
    buffer:Press("Jump")
    -- every frame, where the action is decided:
    if canJump and buffer:Consume("Jump") then jump() end

Also provides a grace timer for the mirror-image problem (coyote time): the
action stays possible for a moment after its condition ended.

    local grounded = InputBuffer.grace(0.1)
    if onGround then grounded:Mark() end
    local canJump = grounded:IsActive()

Pure logic, no engine dependencies beyond the clock. Client-side: buffering is
about the local feel of input. The server still validates whatever the client
then requests.

Typical windows: 0.08 to 0.15 s for jump and attacks; up to 0.2 to 0.3 s for
combo follow-ups. Coyote time 0.06 to 0.12 s. Longer windows start to fire
actions the player no longer intends.
]]
local InputBuffer = {}
InputBuffer.__index = InputBuffer

function InputBuffer.new(options)
	options = options or {}
	local self = setmetatable({}, InputBuffer)
	self.window = options.window or 0.12
	self._windows = options.windows or {} -- per-action overrides: { Dash = 0.2 }
	self._clock = options.clock or os.clock -- injectable for tests
	self._pressed = {}
	return self
end

function InputBuffer:WindowFor(action)
	return self._windows[action] or self.window
end

-- Record a press. Call from the input handler.
function InputBuffer:Press(action)
	self._pressed[action] = self._clock()
end

-- True while a press of this action is still inside its window.
function InputBuffer:IsBuffered(action)
	local at = self._pressed[action]
	return at ~= nil and self._clock() - at <= self:WindowFor(action)
end

-- If the action is buffered, use it up and return true. Call where the action is decided.
function InputBuffer:Consume(action)
	if self:IsBuffered(action) then
		self._pressed[action] = nil
		return true
	end
	return false
end

-- Of several actions, consume the most recently pressed one that is still buffered.
-- Useful when one moment can accept any of a set (attack, dash, jump out of a recovery).
function InputBuffer:ConsumeLatest(actions)
	local best, bestAt
	for _, action in actions do
		local at = self._pressed[action]
		if at and self:IsBuffered(action) and (not bestAt or at > bestAt) then
			best, bestAt = action, at
		end
	end
	if best then
		self._pressed[best] = nil
	end
	return best
end

-- Forget one action, or everything (on death, stun, or a menu opening).
function InputBuffer:Clear(action)
	if action then
		self._pressed[action] = nil
	else
		table.clear(self._pressed)
	end
end

-- Seconds since the action was last pressed, or nil. Handy for debugging and tuning.
function InputBuffer:Age(action)
	local at = self._pressed[action]
	return at and (self._clock() - at) or nil
end

-- Grace timer (coyote time and similar): stays active for `duration` after the last Mark.
local Grace = {}
Grace.__index = Grace

function InputBuffer.grace(duration, clock)
	return setmetatable({ duration = duration, _clock = clock or os.clock, _at = nil }, Grace)
end

function Grace:Mark()
	self._at = self._clock()
end

function Grace:IsActive()
	return self._at ~= nil and self._clock() - self._at <= self.duration
end

-- Use the grace up, so one coyote jump does not become two.
function Grace:Expire()
	self._at = nil
end

return InputBuffer
