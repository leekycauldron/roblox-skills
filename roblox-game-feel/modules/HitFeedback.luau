--[[ HitFeedback: the presentation of a confirmed hit, in one call.

    local hits = HitFeedback.new({
        controller = Feedback,          -- optional FeedbackController
        camera = cameraFx,              -- optional CameraFeedback
        sounds = { hit = hitCue, critical = critCue, kill = killCue },  -- optional AudioVariation objects or Sounds
        sparks = sparksPool,            -- optional EffectPool played at the impact point
    })

    -- When the SERVER confirms the hit (for example in an OnClientEvent handler):
    hits:Confirm({
        target = targetModel,           -- Model that was hit
        position = hitPosition,         -- Vector3 impact point
        damage = 24,
        critical = false,
        killed = false,
        attacker = localCharacter,      -- Model whose animation should hit-stop (usually the local character)
    })

    -- Optional light acknowledgement the instant the client's own hit test passes:
    hits:Predict({ position = hitPosition })

What Confirm does, each part scaled by the controller and individually switchable:
  hit marker (screen centre), damage number (floats up from the impact point),
  target flash (a short Highlight), hit-stop (animations pause for a few
  hundredths of a second), impact sound, camera impulse or trauma, and pooled
  impact particles.

This module is cosmetic and client-side by design. It never decides whether a
hit happened and never changes health: call Confirm from the server's hit
event. Predict exists so the player gets something within a frame even at
high ping; keep it light (marker tick only) so a server refusal is not jarring.
]]
local Players = game:GetService("Players")
local TweenService = game:GetService("TweenService")

local HitFeedback = {}
HitFeedback.__index = HitFeedback

local DEFAULTS = {
	marker = true,
	markerSize = 22, -- pixels
	markerSeconds = 0.12,
	markerColor = Color3.fromRGB(255, 255, 255),
	criticalColor = Color3.fromRGB(255, 196, 64),
	killColor = Color3.fromRGB(255, 72, 72),
	damageNumbers = true,
	numberSeconds = 0.7,
	numberRise = 2.5, -- studs
	numberPoolSize = 12,
	flash = true,
	flashSeconds = 0.08,
	maxFlashes = 6, -- concurrent Highlights; the engine renders 31 at most
	hitstop = true,
	hitstopSeconds = 0.05, -- light hit; critical and kill scale it up
	maxHitstopSeconds = 0.14,
	cameraTrauma = 0.12,
	cameraImpulse = 0.25,
}

function HitFeedback.new(options)
	options = options or {}
	local self = setmetatable({}, HitFeedback)
	self.config = table.clone(DEFAULTS)
	for key, value in options.config or {} do
		self.config[key] = value
	end
	self.controller = options.controller
	self.camera = options.camera
	self.sounds = options.sounds or {}
	self.sparks = options.sparks
	self._player = options.player or Players.LocalPlayer
	self._gui = nil
	self._numbers = {}
	self._flashes = {}
	self._activeFlashes = 0
	self._hitstopUntil = 0
	self._frozen = nil
	return self
end

function HitFeedback:_scale(channel)
	if self.controller then
		return self.controller:Scale(channel)
	end
	return 1
end

function HitFeedback:_screen()
	if self._gui and self._gui.Parent then
		return self._gui
	end
	local gui = Instance.new("ScreenGui")
	gui.Name = "HitFeedback"
	gui.ResetOnSpawn = false
	gui.IgnoreGuiInset = true
	gui.DisplayOrder = 50
	local marker = Instance.new("Frame")
	marker.Name = "Marker"
	marker.AnchorPoint = Vector2.new(0.5, 0.5)
	marker.Position = UDim2.fromScale(0.5, 0.5)
	marker.BackgroundTransparency = 1
	marker.Visible = false
	marker.Parent = gui
	for _, rotation in { 45, -45 } do
		local bar = Instance.new("Frame")
		bar.Name = "Bar"
		bar.AnchorPoint = Vector2.new(0.5, 0.5)
		bar.Position = UDim2.fromScale(0.5, 0.5)
		bar.Size = UDim2.new(1, 0, 0, 3)
		bar.Rotation = rotation
		bar.BorderSizePixel = 0
		bar.Parent = marker
	end
	gui.Parent = self._player:WaitForChild("PlayerGui")
	self._gui = gui
	return gui
end

function HitFeedback:_marker(color, sizeScale)
	local config = self.config
	local marker = self:_screen().Marker
	local size = config.markerSize * sizeScale
	self._markerToken = (self._markerToken or 0) + 1
	local token = self._markerToken
	marker.Size = UDim2.fromOffset(size * 1.5, size * 1.5)
	for _, bar in marker:GetChildren() do
		bar.BackgroundColor3 = color
		bar.BackgroundTransparency = 0
	end
	marker.Visible = true
	TweenService:Create(marker, TweenInfo.new(config.markerSeconds, Enum.EasingStyle.Quad, Enum.EasingDirection.Out), { Size = UDim2.fromOffset(size, size) }):Play()
	task.delay(config.markerSeconds, function()
		if self._markerToken == token then
			marker.Visible = false
		end
	end)
end

function HitFeedback:_number(position, text, color, sizeScale)
	local config = self.config
	local entry = table.remove(self._numbers)
	if not entry then
		if (self._numbersCreated or 0) >= config.numberPoolSize then
			return -- budget reached: skip rather than grow
		end
		self._numbersCreated = (self._numbersCreated or 0) + 1
		local anchor = Instance.new("Attachment")
		local billboard = Instance.new("BillboardGui")
		billboard.Size = UDim2.fromOffset(120, 40)
		billboard.AlwaysOnTop = true
		billboard.LightInfluence = 0
		local label = Instance.new("TextLabel")
		label.Size = UDim2.fromScale(1, 1)
		label.BackgroundTransparency = 1
		label.Font = Enum.Font.GothamBold
		label.TextStrokeTransparency = 0.4
		label.Parent = billboard
		billboard.Parent = anchor
		anchor.Parent = workspace.Terrain
		entry = { anchor = anchor, billboard = billboard, label = label }
	end
	entry.anchor.WorldPosition = position
	entry.label.Text = text
	entry.label.TextColor3 = color
	entry.label.TextSize = math.floor(20 * sizeScale)
	entry.label.TextTransparency = 0
	entry.billboard.Enabled = true
	entry.billboard.StudsOffsetWorldSpace = Vector3.zero
	local info = TweenInfo.new(config.numberSeconds, Enum.EasingStyle.Quad, Enum.EasingDirection.Out)
	TweenService:Create(entry.billboard, info, { StudsOffsetWorldSpace = Vector3.new(0, config.numberRise, 0) }):Play()
	TweenService:Create(entry.label, TweenInfo.new(config.numberSeconds, Enum.EasingStyle.Quad, Enum.EasingDirection.In), { TextTransparency = 1 }):Play()
	task.delay(config.numberSeconds, function()
		entry.billboard.Enabled = false
		table.insert(self._numbers, entry)
	end)
end

function HitFeedback:_flash(target, color)
	local config = self.config
	if self._activeFlashes >= config.maxFlashes then
		return
	end
	local highlight = table.remove(self._flashes)
	if not highlight then
		highlight = Instance.new("Highlight")
		highlight.OutlineTransparency = 1
		highlight.DepthMode = Enum.HighlightDepthMode.Occluded
	end
	self._activeFlashes += 1
	highlight.FillColor = color
	highlight.FillTransparency = 1 - 0.75 * math.min(1, self:_scale("flash"))
	highlight.Adornee = target
	highlight.Parent = target
	task.delay(config.flashSeconds, function()
		highlight.Adornee = nil
		highlight.Parent = nil
		self._activeFlashes -= 1
		table.insert(self._flashes, highlight)
	end)
end

-- Pause the playing animations of the given models for `seconds`, then restore their speeds.
-- Overlapping calls extend the freeze; they never stack speeds or leave tracks frozen.
function HitFeedback:_hitstop(models, seconds)
	local now = os.clock()
	local untilTime = now + seconds
	if self._frozen then
		self._hitstopUntil = math.max(self._hitstopUntil, untilTime)
		return
	end
	local frozen = {}
	for _, model in models do
		local humanoid = model and model:FindFirstChildOfClass("Humanoid")
		local animator = humanoid and humanoid:FindFirstChildOfClass("Animator")
		if animator then
			for _, track in animator:GetPlayingAnimationTracks() do
				table.insert(frozen, { track = track, speed = track.Speed })
				track:AdjustSpeed(0)
			end
		end
	end
	self._frozen = frozen
	self._hitstopUntil = untilTime
	task.spawn(function()
		while os.clock() < self._hitstopUntil do
			task.wait()
		end
		for _, entry in frozen do
			if entry.track.IsPlaying then
				entry.track:AdjustSpeed(entry.speed)
			end
		end
		self._frozen = nil
	end)
end

local function playCue(cue, intensity)
	if not cue then
		return
	end
	if typeof(cue) == "Instance" then
		cue:Play()
	else
		cue:Play({ intensity = intensity })
	end
end

-- Light, immediate acknowledgement of a locally detected hit, before the server answers.
function HitFeedback:Predict(info)
	if self.config.marker then
		self:_marker(self.config.markerColor, 0.8 * math.max(0.5, self:_scale("critical")))
	end
end

-- Full presentation of a hit the server confirmed. See the header for `info`.
function HitFeedback:Confirm(info)
	local config = self.config
	local tier = info.killed and "kill" or (info.critical and "critical" or "hit")
	local weight = tier == "kill" and 1.8 or (tier == "critical" and 1.4 or 1)
	local color = tier == "kill" and config.killColor or (tier == "critical" and config.criticalColor or config.markerColor)

	if config.marker then
		self:_marker(color, weight * math.max(0.5, self:_scale("critical")))
	end
	if config.damageNumbers and info.damage and info.position and self:_scale("damageNumbers") > 0 then
		self:_number(info.position, tostring(math.floor(info.damage + 0.5)), color, weight)
	end
	if config.flash and info.target and self:_scale("flash") > 0 then
		self:_flash(info.target, Color3.new(1, 1, 1))
	end
	local stop = self:_scale("hitstop")
	if config.hitstop and stop > 0 then
		local seconds = math.min(config.maxHitstopSeconds, config.hitstopSeconds * weight * stop)
		self:_hitstop({ info.attacker, info.target }, seconds)
	end
	playCue(self.sounds[tier] or self.sounds.hit, math.min(1.5, weight * 0.7))
	if self.camera then
		if info.position then
			self.camera:ImpulseFrom(info.position, config.cameraImpulse * weight)
		end
		self.camera:AddTrauma(config.cameraTrauma * weight)
	end
	if self.sparks and info.position then
		self.sparks:Play(CFrame.new(info.position), { emit = math.floor(8 * weight) })
	end
end

function HitFeedback:Destroy()
	if self._gui then
		self._gui:Destroy()
	end
	for _, entry in self._numbers do
		entry.anchor:Destroy()
	end
	for _, highlight in self._flashes do
		highlight:Destroy()
	end
	table.clear(self._numbers)
	table.clear(self._flashes)
end

return HitFeedback
