--!nonstrict
-- QualityManager: client-side adaptive quality for COSMETIC detail only.
--
--   local QM = QualityManager.new({ targetFps = 60 })
--   QM:start()                         -- Auto mode, starts at High
--   QM:setMode("Low")                  -- player override; "Auto" hands control back
--   local n = math.ceil(12 * QM:scale("debris"))   -- game code scales its own cosmetics
--   QM:onChanged(function(level, reason) ... end)
--
-- Built-in channels act only on instances the game has tagged (CollectionService):
--   PerfCosmeticParticles  ParticleEmitter   Rate scaled
--   PerfCosmeticTrail      Trail             Lifetime scaled
--   PerfCosmeticShadow     BasePart / Light  CastShadow / Shadows switched off at low levels
--   PerfCosmeticDetail     any               hidden below the level in attribute PerfMinLevel
--
-- Fairness rules enforced here:
--   * Untagged instances are never touched.
--   * Anything tagged PerfGameplayCritical is never touched, whatever else it is tagged.
--   * PerfCosmeticDetail refuses parts that collide or answer spatial queries
--     (they may be cover or hit geometry) and hides with LocalTransparencyModifier,
--     which is local and does not replicate.
--   * Nothing here changes damage, hitboxes, collision, ranges, or server state.
--
-- Auto mode reacts to sustained trends: it evaluates whole windows of frames,
-- needs several consecutive bad windows to step down and more good ones to
-- step up, waits out a cooldown after every change, and backs off from a
-- level that recently failed.

local CollectionService = game:GetService("CollectionService")
local RunService = game:GetService("RunService")

local QualityManager = {}
QualityManager.__index = QualityManager

QualityManager.Levels = { "Low", "Medium", "High", "Ultra" }
local LEVEL_INDEX = { Low = 1, Medium = 2, High = 3, Ultra = 4 }

QualityManager.DefaultSettings = {
	Low = { particles = 0.25, trailLifetime = 0.4, shadows = false, effectDensity = 0.3, debris = 0, decorativeAnimation = 0, environment = 0.25, cosmeticNpcDensity = 0.25 },
	Medium = { particles = 0.5, trailLifetime = 0.7, shadows = false, effectDensity = 0.6, debris = 0.4, decorativeAnimation = 0.5, environment = 0.5, cosmeticNpcDensity = 0.5 },
	High = { particles = 1, trailLifetime = 1, shadows = true, effectDensity = 1, debris = 1, decorativeAnimation = 1, environment = 1, cosmeticNpcDensity = 1 },
	Ultra = { particles = 1.25, trailLifetime = 1.25, shadows = true, effectDensity = 1.25, debris = 1.5, decorativeAnimation = 1, environment = 1, cosmeticNpcDensity = 1 },
}

local TAG = {
	Particles = "PerfCosmeticParticles",
	Trail = "PerfCosmeticTrail",
	Shadow = "PerfCosmeticShadow",
	Detail = "PerfCosmeticDetail",
	Critical = "PerfGameplayCritical",
}
QualityManager.Tags = TAG

export type Options = {
	targetFps: number?, -- frame budget = 1000 / targetFps
	initialLevel: string?, -- level Auto starts from (default "High")
	maxAutoLevel: string?, -- Auto never goes above this (default "High"; Ultra is opt-in)
	evalInterval: number?, -- seconds per evaluation window (default 5)
	badWindows: number?, -- consecutive bad windows before stepping down (default 2)
	goodWindows: number?, -- consecutive good windows before stepping up (default 6)
	cooldown: number?, -- seconds after any change before another (default 20)
	downThreshold: number?, -- window is bad when p95 frame time > budget * this (default 1.25)
	upThreshold: number?, -- window is good when p95 frame time < budget * this (default 1.08)
	probeWindow: number?, -- a step down within this many seconds of a step up counts as a failed probe (default 45)
	lockout: number?, -- first lockout after a failed probe, doubles each time (default 60, max 600)
	settings: { [string]: { [string]: any } }?,
	clock: (() -> number)?, -- injectable for tests
	applyTags: boolean?, -- false disables the built-in tag channels
}

function QualityManager.new(options: Options?)
	local o: Options = options or {}
	local target = o.targetFps or 60
	local self = setmetatable({
		budgetMs = 1000 / target,
		mode = "Auto",
		level = o.initialLevel or "High",
		maxAutoLevel = o.maxAutoLevel or "High",
		evalInterval = o.evalInterval or 5,
		badWindows = o.badWindows or 2,
		goodWindows = o.goodWindows or 6,
		cooldown = o.cooldown or 20,
		downThreshold = o.downThreshold or 1.25,
		upThreshold = o.upThreshold or 1.08,
		probeWindow = o.probeWindow or 45,
		baseLockout = o.lockout or 60,
		settings = o.settings or QualityManager.DefaultSettings,
		applyTags = o.applyTags ~= false,
		_clock = o.clock or os.clock,
		_frames = {},
		_windowStart = nil,
		_bad = 0,
		_good = 0,
		_lastChange = -math.huge,
		_lastUpgradeAt = nil,
		_lockouts = {}, -- level -> { untilT, duration }
		_listeners = {},
		_channels = {},
		_conns = {},
		_history = {},
		_skipped = {},
	}, QualityManager)
	return self
end

-- Level / mode ---------------------------------------------------------------

function QualityManager:getLevel(): string
	return self.level
end

function QualityManager:getMode(): string
	return self.mode
end

function QualityManager:scale(key: string): any
	local s = self.settings[self.level]
	local v = s and s[key]
	if v == nil then
		return 1
	end
	return v
end

function QualityManager:onChanged(fn: (string, string) -> ()): () -> ()
	table.insert(self._listeners, fn)
	return function()
		local i = table.find(self._listeners, fn)
		if i then
			table.remove(self._listeners, i)
		end
	end
end

-- Custom channel: fn(level, settingsForLevel) is called on every change.
function QualityManager:registerChannel(name: string, fn: (string, { [string]: any }) -> ())
	self._channels[name] = fn
	fn(self.level, self.settings[self.level])
end

function QualityManager:_setLevel(level: string, reason: string)
	if level == self.level then
		return
	end
	local previous = self.level
	self.level = level
	self._lastChange = self._clock()
	self._bad, self._good = 0, 0
	table.insert(self._history, { t = self._lastChange, from = previous, to = level, reason = reason })
	if #self._history > 50 then
		table.remove(self._history, 1)
	end
	if self.applyTags then
		self:_applyTags()
	end
	for name, fn in self._channels do
		local ok, err = pcall(fn, level, self.settings[level])
		if not ok then
			warn(string.format("[QualityManager] channel %s failed: %s", name, tostring(err)))
		end
	end
	for _, fn in table.clone(self._listeners) do
		task.spawn(fn, level, reason)
	end
end

-- "Auto" or a level name. A level name is a player override and disables Auto.
function QualityManager:setMode(mode: string)
	if mode == "Auto" then
		self.mode = "Auto"
		self._bad, self._good = 0, 0
		self._windowStart = nil
		table.clear(self._frames)
		return
	end
	if not LEVEL_INDEX[mode] then
		error("unknown quality mode " .. tostring(mode))
	end
	self.mode = mode
	self:_setLevel(mode, "player override")
end

-- Auto controller ---------------------------------------------------------------

local function p95(values: { number }): number
	local sorted = table.clone(values)
	table.sort(sorted)
	return sorted[math.max(1, math.ceil(#sorted * 0.95))]
end

-- Feed one frame's delta time (seconds). start() does this from PreRender;
-- tests call it directly with a fake clock.
function QualityManager:pushFrame(dt: number)
	if self.mode ~= "Auto" then
		return
	end
	local now = self._clock()
	if not self._windowStart then
		self._windowStart = now
	end
	table.insert(self._frames, dt * 1000)
	if now - self._windowStart < self.evalInterval then
		return
	end
	local frames = self._frames
	local elapsed = now - self._windowStart
	self._frames = {}
	self._windowStart = now
	-- A window with almost no frames means the app was backgrounded or stalled
	-- on loading; do not treat it as a performance signal.
	if #frames < math.max(5, elapsed * 5) then
		return
	end
	self:_evaluate(p95(frames), now)
end

function QualityManager:_evaluate(p95Ms: number, now: number)
	local idx = LEVEL_INDEX[self.level]
	if p95Ms > self.budgetMs * self.downThreshold then
		self._bad += 1
		self._good = 0
	elseif p95Ms < self.budgetMs * self.upThreshold then
		self._good += 1
		self._bad = 0
	else
		-- In the dead band: hold, and decay both counters so a mixed run does not trigger.
		self._bad = math.max(0, self._bad - 1)
		self._good = math.max(0, self._good - 1)
	end
	if now - self._lastChange < self.cooldown then
		return
	end
	if self._bad >= self.badWindows and idx > 1 then
		-- Stepping down soon after stepping up means the higher level failed.
		if self._lastUpgradeAt and now - self._lastUpgradeAt <= self.probeWindow then
			local failed = self.level
			local lock = self._lockouts[failed]
			local duration = if lock then math.min(lock.duration * 2, 600) else self.baseLockout
			self._lockouts[failed] = { untilT = now + duration, duration = duration }
		end
		self._lastUpgradeAt = nil
		self:_setLevel(QualityManager.Levels[idx - 1], string.format("auto: p95 %.1f ms over budget", p95Ms))
	elseif self._good >= self.goodWindows and idx < LEVEL_INDEX[self.maxAutoLevel] then
		local nextLevel = QualityManager.Levels[idx + 1]
		local lock = self._lockouts[nextLevel]
		if lock and now < lock.untilT then
			self._good = 0
			return
		end
		self._lastUpgradeAt = now
		self:_setLevel(nextLevel, string.format("auto: p95 %.1f ms with headroom", p95Ms))
	end
end

-- Tag channels ------------------------------------------------------------------

local function baseValue(inst: Instance, attr: string, current: any): any
	local base = inst:GetAttribute(attr)
	if base == nil then
		inst:SetAttribute(attr, current)
		return current
	end
	return base
end

function QualityManager:_applyOne(inst: Instance, kind: string)
	if CollectionService:HasTag(inst, TAG.Critical) then
		return
	end
	local s = self.settings[self.level]
	if kind == "Particles" and inst:IsA("ParticleEmitter") then
		inst.Rate = baseValue(inst, "PerfBaseRate", inst.Rate) * s.particles
	elseif kind == "Trail" and inst:IsA("Trail") then
		inst.Lifetime = baseValue(inst, "PerfBaseLifetime", inst.Lifetime) * s.trailLifetime
	elseif kind == "Shadow" then
		if inst:IsA("BasePart") then
			inst.CastShadow = baseValue(inst, "PerfBaseShadow", inst.CastShadow) and s.shadows
		elseif inst:IsA("Light") then
			inst.Shadows = baseValue(inst, "PerfBaseShadow", inst.Shadows) and s.shadows
		end
	elseif kind == "Detail" then
		local minLevel = LEVEL_INDEX[inst:GetAttribute("PerfMinLevel") or "Medium"] or 2
		local show = LEVEL_INDEX[self.level] >= minLevel
		if inst:IsA("BasePart") then
			if inst.CanCollide or inst.CanQuery then
				-- Could be cover or hit geometry: hiding it would change what a
				-- low-quality player can see through. Refuse and record it.
				self._skipped[inst] = "PerfCosmeticDetail on a part with CanCollide/CanQuery"
				return
			end
			inst.LocalTransparencyModifier = if show then 0 else 1
		elseif inst:IsA("ParticleEmitter") or inst:IsA("Beam") or inst:IsA("Trail") or inst:IsA("Light") then
			inst.Enabled = baseValue(inst, "PerfBaseEnabled", inst.Enabled) and show
		end
	end
end

function QualityManager:_applyTags()
	for kind, tag in TAG do
		if kind ~= "Critical" then
			for _, inst in CollectionService:GetTagged(tag) do
				self:_applyOne(inst, kind)
			end
		end
	end
end

function QualityManager:start()
	if self._started then
		return
	end
	self._started = true
	if self.applyTags then
		self:_applyTags()
		for kind, tag in TAG do
			if kind ~= "Critical" then
				table.insert(
					self._conns,
					CollectionService:GetInstanceAddedSignal(tag):Connect(function(inst)
						self:_applyOne(inst, kind)
					end)
				)
			end
		end
	end
	if RunService:IsClient() then
		table.insert(
			self._conns,
			RunService.PreRender:Connect(function(dt)
				self:pushFrame(dt)
			end)
		)
	end
end

function QualityManager:stop()
	self._started = false
	for _, c in self._conns do
		c:Disconnect()
	end
	table.clear(self._conns)
end

function QualityManager:debugInfo()
	local skipped = {}
	for inst, why in self._skipped do
		table.insert(skipped, inst:GetFullName() .. ": " .. why)
	end
	return {
		mode = self.mode,
		level = self.level,
		budgetMs = self.budgetMs,
		badWindows = self._bad,
		goodWindows = self._good,
		history = self._history,
		lockouts = self._lockouts,
		skipped = skipped,
	}
end

return QualityManager
