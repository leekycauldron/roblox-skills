--[[ EffectPool: reuse effect instances instead of creating and destroying them per event.

Wrap a template (a Part or Attachment holding ParticleEmitters, a Sound, a
Beam, anything) and ask the pool to play it somewhere:

    local sparks = EffectPool.new(ReplicatedStorage.Effects.HitSparks, {
        size = 12,          -- instances built up front
        maxActive = 24,     -- hard budget; beyond it the oldest effect is recycled
        lifetime = 0.6,     -- seconds before an effect returns to the pool
        cullDistance = 150, -- skip effects farther than this from the camera (nil = never)
    })
    sparks:Play(hitCFrame, { emit = 12 })

Play() moves an idle instance into place, emits its particles, plays its
sounds and returns it to the pool after `lifetime`. Nothing is created during
play once the pool is warm, so effects stop causing frame spikes and garbage.

Client-side: cosmetic effects belong on each client. Use `critical = true` for
effects that carry gameplay information so distance culling and the particle
scale never drop them.
]]
local EffectPool = {}
EffectPool.__index = EffectPool

local FAR = CFrame.new(0, -5000, 0)

local function setEnabled(instance, enabled)
	for _, item in instance:GetDescendants() do
		if item:IsA("ParticleEmitter") or item:IsA("Beam") or item:IsA("Trail") or item:IsA("Light") then
			item.Enabled = enabled
		end
	end
end

local function place(instance, cframe)
	if instance:IsA("Attachment") then
		instance.WorldCFrame = cframe
	elseif instance:IsA("PVInstance") then
		instance:PivotTo(cframe)
	end
end

function EffectPool.new(template, options)
	options = options or {}
	local self = setmetatable({}, EffectPool)
	self._template = template
	self._idle = {}
	self._active = {} -- array of { instance, startedAt, token }
	self._created = 0
	self.maxActive = options.maxActive or 24
	self.lifetime = options.lifetime or 1
	self.cullDistance = options.cullDistance
	self.critical = options.critical == true
	self.controller = options.controller -- optional FeedbackController for the particle scale
	self._clock = options.clock or os.clock
	self._delay = options.delay or task.delay -- injectable for tests
	-- Parts need a parent in the world to render; attachments need a part. Default: a folder under the camera,
	-- which is local to this client and never replicates.
	self._container = options.container
	if not self._container then
		local folder = Instance.new("Folder")
		folder.Name = "EffectPool_" .. template.Name
		folder.Parent = workspace.CurrentCamera
		self._container = folder
	end
	for _ = 1, options.size or 8 do
		table.insert(self._idle, self:_create())
	end
	return self
end

function EffectPool:_create()
	local instance = self._template:Clone()
	self._created += 1
	setEnabled(instance, false)
	if instance:IsA("BasePart") then
		instance.Anchored = true
		instance.CanCollide = false
		instance.CanQuery = false
		instance.CanTouch = false
	end
	place(instance, FAR)
	instance.Parent = self._container
	return instance
end

function EffectPool:_park(instance)
	setEnabled(instance, false)
	for _, item in instance:GetDescendants() do
		if item:IsA("Sound") then
			item:Stop()
		end
	end
	place(instance, FAR)
	table.insert(self._idle, instance)
end

-- Take an instance without playing anything; pair with Release. Returns nil when culled.
function EffectPool:Get(cframe)
	if self.cullDistance and not self.critical then
		local camera = workspace.CurrentCamera
		if camera and (camera.CFrame.Position - cframe.Position).Magnitude > self.cullDistance then
			return nil
		end
	end
	local instance = table.remove(self._idle)
	if not instance then
		if #self._active >= self.maxActive then
			-- Over budget: recycle the oldest active effect instead of growing.
			local oldest = table.remove(self._active, 1)
			instance = oldest.instance
			setEnabled(instance, false)
		else
			instance = self:_create()
		end
	end
	place(instance, cframe)
	local entry = { instance = instance, startedAt = self._clock(), token = {} }
	table.insert(self._active, entry)
	return instance, entry
end

-- Return an instance taken with Get.
function EffectPool:Release(instance)
	for index, entry in self._active do
		if entry.instance == instance then
			table.remove(self._active, index)
			self:_park(instance)
			return true
		end
	end
	return false
end

-- Play the effect at a CFrame. options: emit (particles per emitter; default each emitter's
-- "EmitCount" attribute or 10), lifetime (override), enable (true to switch emitters, beams
-- and trails on for the lifetime instead of bursting). Returns the instance, or nil if culled.
function EffectPool:Play(cframe, options)
	options = options or {}
	local instance, entry = self:Get(cframe)
	if not instance then
		return nil
	end
	local scale = 1
	if self.controller and not self.critical then
		scale = self.controller:Scale("particles")
	end
	for _, item in instance:GetDescendants() do
		if item:IsA("ParticleEmitter") then
			if options.enable then
				item.Enabled = true
			else
				local count = options.emit or item:GetAttribute("EmitCount") or 10
				count = math.floor(count * scale + 0.5)
				if count > 0 then
					item:Emit(count)
				end
			end
		elseif (item:IsA("Beam") or item:IsA("Trail") or item:IsA("Light")) and options.enable then
			item.Enabled = true
		elseif item:IsA("Sound") then
			item:Play()
		end
	end
	local token = entry.token
	self._delay(options.lifetime or self.lifetime, function()
		-- Only release if this play still owns the instance (it may have been recycled).
		for _, active in self._active do
			if active.token == token then
				self:Release(instance)
				return
			end
		end
	end)
	return instance
end

function EffectPool:GetStats()
	return { idle = #self._idle, active = #self._active, created = self._created, maxActive = self.maxActive }
end

function EffectPool:Destroy()
	for _, entry in self._active do
		entry.instance:Destroy()
	end
	for _, instance in self._idle do
		instance:Destroy()
	end
	table.clear(self._active)
	table.clear(self._idle)
end

return EffectPool
