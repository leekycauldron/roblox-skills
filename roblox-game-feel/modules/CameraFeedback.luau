--[[ CameraFeedback: bounded, layered camera effects that sit on top of any camera.

    local cameraFx = CameraFeedback.new({ controller = Feedback })
    cameraFx:Start()
    cameraFx:AddTrauma(0.4)                      -- explosion nearby, heavy landing
    cameraFx:Impulse(Vector3.new(0, 0, 1), 0.6)  -- shove along a camera-space direction (here: backwards)
    cameraFx:Recoil(1.2, 0.3)                    -- degrees up, degrees sideways
    cameraFx:KickFov(4)                          -- brief widen, springs back
    cameraFx:SetSpeedFov(speed / topSpeed)       -- 0..1, widens smoothly with speed

How it works
  Shake is trauma-based: events add to a 0..1 "trauma" value that decays over
  time; the visible shake is trauma squared times smooth noise, so small events
  barely register and big ones hit hard, and overlapping events never exceed
  the configured maximum. Impulses, recoil and FOV kicks are springs: they
  displace instantly and settle without oscillating for long.

  The offset is applied after the game's camera has updated each frame and is
  removed again before the next update, so it works with the default camera
  and with scripted cameras, and never accumulates.

Limits and comfort
  Every effect is clamped (maxAngleDeg, maxOffset, maxFovKick). Strength is
  multiplied by FeedbackController:Scale("shake") / ("fov") when a controller
  is given, which is where player settings and Reduced Motion come in. Keep
  rotational shake under about 2 degrees in aiming games: more than that moves
  the crosshair off target.

Client-side only.
]]
local RunService = game:GetService("RunService")

local CameraFeedback = {}
CameraFeedback.__index = CameraFeedback

local DEFAULTS = {
	maxAngleDeg = 2.5, -- rotational shake at full trauma
	maxOffset = 0.6, -- positional shake at full trauma, studs
	maxRollDeg = 1.5,
	traumaDecay = 1.6, -- trauma lost per second
	noiseFrequency = 22, -- shake speed
	impulseStiffness = 180, -- spring that returns impulses and recoil to rest
	impulseDamping = 22,
	maxImpulseOffset = 1.5, -- studs
	maxRecoilDeg = 8,
	fovStiffness = 120,
	fovDamping = 20,
	maxFovKick = 12, -- degrees
	speedFovMax = 10, -- degrees added at SetSpeedFov(1)
	speedFovRate = 6, -- how quickly speed FOV follows its target, per second
	renderPriority = Enum.RenderPriority.Camera.Value + 1,
}

-- One semi-implicit Euler step of a damped spring pulling `position` toward 0.
-- Sub-stepped so large frame times stay stable and results match across frame rates.
function CameraFeedback.stepSpring(position, velocity, stiffness, damping, dt)
	local steps = math.max(1, math.ceil(dt / (1 / 120)))
	local h = dt / steps
	for _ = 1, steps do
		velocity += (-stiffness * position - damping * velocity) * h
		position += velocity * h
	end
	return position, velocity
end

function CameraFeedback.new(options)
	options = options or {}
	local self = setmetatable({}, CameraFeedback)
	self.config = table.clone(DEFAULTS)
	for key, value in options.config or {} do
		self.config[key] = value
	end
	self.controller = options.controller
	self._camera = options.camera -- injectable for tests; defaults to workspace.CurrentCamera at use
	self._name = options.name or "CameraFeedback"
	self._clock = options.clock or os.clock
	self._seed = options.seed or math.random() * 1000
	self.trauma = 0
	self._impulse, self._impulseVelocity = Vector3.zero, Vector3.zero
	self._recoil, self._recoilVelocity = Vector2.zero, Vector2.zero -- x = pitch, y = yaw, degrees
	self._fovKick, self._fovVelocity = 0, 0
	self._speedFov, self._speedFovTarget = 0, 0
	self._appliedOffset = nil
	self._appliedCFrame = nil
	self._appliedFov = 0
	self._running = false
	return self
end

function CameraFeedback:_scale(channel)
	if self.controller then
		return self.controller:Scale(channel)
	end
	return 1
end

-- Add trauma (0..1). Roughly: 0.15 light hit, 0.35 heavy hit or landing, 0.6 explosion, 1 catastrophe.
function CameraFeedback:AddTrauma(amount)
	self.trauma = math.clamp(self.trauma + amount, 0, 1)
end

-- Push the camera along a camera-space direction (X right, Y up, Z toward the viewer). strength in studs.
function CameraFeedback:Impulse(direction, strength)
	if direction.Magnitude < 1e-4 then
		return
	end
	local push = direction.Unit * math.min(strength or 0.5, self.config.maxImpulseOffset) * self:_scale("shake")
	self._impulse += push
	if self._impulse.Magnitude > self.config.maxImpulseOffset then
		self._impulse = self._impulse.Unit * self.config.maxImpulseOffset
	end
end

-- Convenience for hits: shove the camera away from a world-space point.
function CameraFeedback:ImpulseFrom(worldPosition, strength)
	local camera = self._camera or workspace.CurrentCamera
	local localDirection = camera.CFrame:PointToObjectSpace(worldPosition)
	self:Impulse(-localDirection, strength)
end

-- Weapon recoil in degrees: positive pitch looks up. Cosmetic only; it springs back and does not move the aim the game uses.
function CameraFeedback:Recoil(pitchDeg, yawDeg)
	local scale = self:_scale("shake")
	local limit = self.config.maxRecoilDeg
	local x = math.clamp(self._recoil.X + pitchDeg * scale, -limit, limit)
	local y = math.clamp(self._recoil.Y + (yawDeg or 0) * scale, -limit, limit)
	self._recoil = Vector2.new(x, y)
end

-- Brief FOV change in degrees (positive widens), returning by spring.
function CameraFeedback:KickFov(degrees)
	local limit = self.config.maxFovKick
	self._fovKick = math.clamp(self._fovKick + degrees * self:_scale("fov"), -limit, limit)
end

-- Sustained FOV widening for speed. fraction 0..1 of top speed.
function CameraFeedback:SetSpeedFov(fraction)
	self._speedFovTarget = math.clamp(fraction, 0, 1) * self.config.speedFovMax * self:_scale("fov")
end

-- Advance the simulation and return (offset CFrame, FOV delta). Exposed for tests and for games that apply it themselves.
function CameraFeedback:Update(dt)
	local config = self.config
	dt = math.min(dt, 0.1)
	self.trauma = math.max(0, self.trauma - config.traumaDecay * dt)
	local shake = self.trauma * self.trauma * self:_scale("shake")

	local t = self._clock() * config.noiseFrequency
	local seed = self._seed
	local yaw = math.rad(config.maxAngleDeg) * shake * math.noise(t, seed)
	local pitch = math.rad(config.maxAngleDeg) * shake * math.noise(t, seed + 17.3)
	local roll = math.rad(config.maxRollDeg) * shake * math.noise(t, seed + 41.7)
	local offset = Vector3.new(math.noise(t, seed + 67.1), math.noise(t, seed + 89.9), 0) * config.maxOffset * shake

	self._impulse, self._impulseVelocity = CameraFeedback.stepSpring(self._impulse, self._impulseVelocity, config.impulseStiffness, config.impulseDamping, dt)
	self._recoil, self._recoilVelocity = CameraFeedback.stepSpring(self._recoil, self._recoilVelocity, config.impulseStiffness, config.impulseDamping, dt)
	self._fovKick, self._fovVelocity = CameraFeedback.stepSpring(self._fovKick, self._fovVelocity, config.fovStiffness, config.fovDamping, dt)
	-- Exponential approach: the same feel at any frame rate.
	self._speedFov += (self._speedFovTarget - self._speedFov) * (1 - math.exp(-config.speedFovRate * dt))

	-- math.noise is roughly -0.5..0.5 in practice; doubling uses the configured range. Clamp regardless.
	local maxAngle = math.rad(config.maxAngleDeg)
	yaw = math.clamp(yaw * 2, -maxAngle, maxAngle)
	pitch = math.clamp(pitch * 2, -maxAngle, maxAngle)
	roll = math.clamp(roll * 2, -math.rad(config.maxRollDeg), math.rad(config.maxRollDeg))
	offset *= 2
	if offset.Magnitude > config.maxOffset then
		offset = offset.Unit * config.maxOffset
	end

	local cframe = CFrame.new(offset + self._impulse) * CFrame.Angles(pitch + math.rad(self._recoil.X), yaw + math.rad(self._recoil.Y), roll)
	return cframe, self._fovKick + self._speedFov
end

function CameraFeedback:_apply(dt)
	local camera = self._camera or workspace.CurrentCamera
	if not camera then
		return
	end
	-- If nothing rewrote the camera since last frame (a scripted camera that is not
	-- updating), take last frame's offset back out so offsets never pile up.
	local base = camera.CFrame
	if self._appliedCFrame and base == self._appliedCFrame and self._appliedOffset then
		base = base * self._appliedOffset:Inverse()
	end
	local baseFov = camera.FieldOfView
	if self._appliedFovValue and math.abs(baseFov - self._appliedFovValue) < 1e-3 then
		baseFov -= self._appliedFov
	end
	local offset, fovDelta = self:Update(dt)
	camera.CFrame = base * offset
	camera.FieldOfView = math.clamp(baseFov + fovDelta, 1, 120)
	self._appliedOffset = offset
	self._appliedCFrame = camera.CFrame
	self._appliedFov = fovDelta
	self._appliedFovValue = camera.FieldOfView
end

function CameraFeedback:Start()
	if self._running then
		return
	end
	self._running = true
	RunService:BindToRenderStep(self._name, self.config.renderPriority, function(dt)
		self:_apply(dt)
	end)
end

function CameraFeedback:Stop()
	if not self._running then
		return
	end
	self._running = false
	RunService:UnbindFromRenderStep(self._name)
	local camera = self._camera or workspace.CurrentCamera
	if camera and self._appliedCFrame and camera.CFrame == self._appliedCFrame and self._appliedOffset then
		camera.CFrame = camera.CFrame * self._appliedOffset:Inverse()
	end
	if camera and self._appliedFovValue and math.abs(camera.FieldOfView - self._appliedFovValue) < 1e-3 then
		camera.FieldOfView -= self._appliedFov
	end
	self._appliedOffset, self._appliedCFrame, self._appliedFovValue, self._appliedFov = nil, nil, nil, 0
end

-- Drop all motion at once (cutscene start, respawn, settings change).
function CameraFeedback:Reset()
	self.trauma = 0
	self._impulse, self._impulseVelocity = Vector3.zero, Vector3.zero
	self._recoil, self._recoilVelocity = Vector2.zero, Vector2.zero
	self._fovKick, self._fovVelocity = 0, 0
end

return CameraFeedback
