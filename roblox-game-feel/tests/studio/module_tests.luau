--[[ module_tests: unit tests for modules/ that need no running game.
Datamodel: Edit (or any). Creates only unparented instances; the place is not modified.

Run through the bridge:

    local H = game:GetService("HttpService")
    local B = "http://127.0.0.1:47615"
    return loadstring(H:GetAsync(B .. "/test/module_tests", true))({ bridge = B })

Returns JSON: { passed, failed, results = [{ name, ok, error? }] }.
HitFeedback needs a PlayerGui and playing animations; it is covered by
runtime_tests.luau during a playtest.
]]
local options = ... or {}
local HttpService = game:GetService("HttpService")
local BRIDGE = options.bridge or "http://127.0.0.1:47615"

local function load(name)
	local source = HttpService:GetAsync(BRIDGE .. "/module/" .. name, true)
	local chunk, err = loadstring(source, name)
	assert(chunk, "syntax error in " .. name .. ": " .. tostring(err))
	return chunk()
end

local results, passed, failed = {}, 0, 0
local function test(name, fn)
	local ok, err = pcall(fn)
	if ok then
		passed += 1
	else
		failed += 1
	end
	table.insert(results, { name = name, ok = ok, error = (not ok) and tostring(err) or nil })
end
local function near(a, b, tolerance, label)
	assert(math.abs(a - b) <= tolerance, string.format("%s: expected %.4f within %.4f of %.4f", label or "value", a, tolerance, b))
end

-- Compile check for every module, including the ones only exercised at runtime.
for _, name in { "FeedbackController", "InputBuffer", "EffectPool", "AudioVariation", "CameraFeedback", "HitFeedback" } do
	test("compiles: " .. name, function()
		local source = HttpService:GetAsync(BRIDGE .. "/module/" .. name, true)
		assert(loadstring(source, name))
	end)
end

-- InputBuffer -------------------------------------------------------------------
do
	local InputBuffer = load("InputBuffer")
	local now = 0
	local function clock()
		return now
	end
	test("InputBuffer: press is buffered inside the window and expires after it", function()
		local buffer = InputBuffer.new({ window = 0.12, clock = clock })
		now = 1
		buffer:Press("Jump")
		now = 1.10
		assert(buffer:IsBuffered("Jump"), "should be buffered at 100 ms")
		now = 1.13
		assert(not buffer:IsBuffered("Jump"), "should have expired at 130 ms")
	end)
	test("InputBuffer: Consume returns true once", function()
		local buffer = InputBuffer.new({ window = 0.12, clock = clock })
		now = 2
		buffer:Press("Attack")
		assert(buffer:Consume("Attack") == true)
		assert(buffer:Consume("Attack") == false, "second consume must fail")
	end)
	test("InputBuffer: per-action windows and ConsumeLatest", function()
		local buffer = InputBuffer.new({ window = 0.1, windows = { Dash = 0.3 }, clock = clock })
		now = 3
		buffer:Press("Dash")
		now = 3.05
		buffer:Press("Jump")
		now = 3.08
		assert(buffer:ConsumeLatest({ "Dash", "Jump" }) == "Jump", "latest press wins")
		now = 3.25
		assert(buffer:IsBuffered("Dash"), "Dash has a longer window")
		assert(buffer:ConsumeLatest({ "Dash", "Jump" }) == "Dash")
		assert(buffer:ConsumeLatest({ "Dash", "Jump" }) == nil)
	end)
	test("InputBuffer: Clear forgets presses", function()
		local buffer = InputBuffer.new({ clock = clock })
		now = 4
		buffer:Press("Jump")
		buffer:Clear()
		assert(not buffer:IsBuffered("Jump"))
	end)
	test("InputBuffer.grace: coyote window", function()
		local grace = InputBuffer.grace(0.1, clock)
		assert(not grace:IsActive(), "inactive before first mark")
		now = 5
		grace:Mark()
		now = 5.09
		assert(grace:IsActive())
		grace:Expire()
		assert(not grace:IsActive(), "Expire uses it up")
		grace:Mark()
		now = 5.25
		assert(not grace:IsActive(), "expired by time")
	end)
end

-- FeedbackController ------------------------------------------------------------
do
	local FeedbackController = load("FeedbackController")
	test("FeedbackController: scales combine master and channel", function()
		local controller = FeedbackController.new({ reducedMotion = false, followSystemSettings = false })
		near(controller:Scale("shake"), 1, 1e-6)
		controller:Set("shake", 0.5)
		controller:Set("master", 0.5)
		near(controller:Scale("shake"), 0.25, 1e-6)
	end)
	test("FeedbackController: reduced motion removes shake and FOV but not critical feedback", function()
		local controller = FeedbackController.new({ reducedMotion = true, followSystemSettings = false })
		near(controller:Scale("shake"), 0, 1e-6, "shake")
		near(controller:Scale("fov"), 0, 1e-6, "fov")
		assert(controller:Scale("critical") >= 0.5, "critical stays visible")
		controller:SetReducedMotion(false)
		near(controller:Scale("shake"), 1, 1e-6, "shake restored")
	end)
	test("FeedbackController: critical channel survives zeroed sliders and low quality", function()
		local controller = FeedbackController.new({ reducedMotion = false, followSystemSettings = false })
		controller:Set("master", 0)
		controller:SetQuality("low")
		assert(controller:Scale("critical") >= 0.5)
		near(controller:Scale("particles"), 0, 1e-6, "particles follow master")
	end)
	test("FeedbackController: quality tiers scale particles only", function()
		local controller = FeedbackController.new({ reducedMotion = false, followSystemSettings = false })
		controller:SetQuality("low")
		near(controller:Scale("particles"), 0.35, 1e-6)
		near(controller:Scale("shake"), 1, 1e-6)
	end)
	test("FeedbackController: events reach handlers and disconnect works", function()
		local controller = FeedbackController.new({ followSystemSettings = false })
		local seen = 0
		local disconnect = controller:On("Hit", function(info)
			seen += info.damage
		end)
		controller:Fire("Hit", { damage = 5 })
		disconnect()
		controller:Fire("Hit", { damage = 5 })
		assert(seen == 5, "handler ran " .. seen)
	end)
	test("FeedbackController: export, preset, import round trip", function()
		local controller = FeedbackController.new({ followSystemSettings = false })
		local snapshot = controller:Export()
		controller:ApplyPreset("Off")
		near(controller:Get("shake"), 0, 1e-6)
		controller:Import(snapshot)
		near(controller:Get("shake"), 1, 1e-6)
	end)
	test("FeedbackController: Changed fires on Set", function()
		local controller = FeedbackController.new({ followSystemSettings = false })
		local got
		controller.Changed:Connect(function(key, value)
			got = key .. "=" .. tostring(value)
		end)
		controller:Set("flash", 0.3)
		task.wait()
		assert(got == "flash=0.3", "got " .. tostring(got))
	end)
end

-- CameraFeedback ----------------------------------------------------------------
do
	local CameraFeedback = load("CameraFeedback")
	local FeedbackController = load("FeedbackController")
	local function simulate(fx, seconds, fps)
		local dt = 1 / fps
		for _ = 1, math.floor(seconds * fps + 0.5) do
			fx:Update(dt)
		end
	end
	test("CameraFeedback: spring returns to rest", function()
		local position, velocity = 1, 0
		for _ = 1, 120 do
			position, velocity = CameraFeedback.stepSpring(position, velocity, 180, 22, 1 / 60)
		end
		near(position, 0, 0.01, "position after 2 s")
	end)
	test("CameraFeedback: impulse decay matches at 30 and 144 FPS", function()
		local a = CameraFeedback.new({ camera = {}, clock = function() return 0 end })
		local b = CameraFeedback.new({ camera = {}, clock = function() return 0 end })
		a:Impulse(Vector3.new(0, 0, 1), 1)
		b:Impulse(Vector3.new(0, 0, 1), 1)
		simulate(a, 0.1, 30)
		simulate(b, 0.1, 144)
		near(a._impulse.Z, b._impulse.Z, 0.08, "impulse after 0.1 s")
	end)
	test("CameraFeedback: trauma decays at the same rate at any frame rate", function()
		local a = CameraFeedback.new({ camera = {} })
		local b = CameraFeedback.new({ camera = {} })
		a:AddTrauma(1)
		b:AddTrauma(1)
		simulate(a, 0.3, 30)
		simulate(b, 0.3, 144)
		near(a.trauma, b.trauma, 0.02, "trauma after 0.3 s")
		assert(a.trauma < 1 and a.trauma > 0)
	end)
	test("CameraFeedback: shake never exceeds configured limits", function()
		local t = 0
		local fx = CameraFeedback.new({ camera = {}, clock = function() return t end, config = { traumaDecay = 0, maxAngleDeg = 2, maxOffset = 0.5, maxRollDeg = 1 } })
		fx:AddTrauma(5) -- clamps to 1
		assert(fx.trauma == 1, "trauma clamps to 1")
		local worstAngle, worstOffset = 0, 0
		for _ = 1, 600 do
			t += 1 / 60
			local offset = fx:Update(1 / 60)
			local rx, ry, rz = offset:ToEulerAnglesXYZ()
			worstAngle = math.max(worstAngle, math.abs(math.deg(rx)), math.abs(math.deg(ry)))
			worstOffset = math.max(worstOffset, offset.Position.Magnitude)
			assert(math.abs(math.deg(rz)) <= 1.2, "roll exceeded limit")
		end
		assert(worstAngle <= 2.05, "angle " .. worstAngle)
		assert(worstOffset <= 0.501, "offset " .. worstOffset)
		assert(worstAngle > 0.2, "shake should be visible at full trauma, got " .. worstAngle)
	end)
	test("CameraFeedback: reduced motion produces no shake or FOV change", function()
		local controller = FeedbackController.new({ reducedMotion = true, followSystemSettings = false })
		local fx = CameraFeedback.new({ camera = {}, controller = controller })
		fx:AddTrauma(1)
		fx:KickFov(8)
		fx:SetSpeedFov(1)
		local offset, fov = fx:Update(1 / 60)
		near(offset.Position.Magnitude, 0, 1e-5, "offset")
		near(fov, 0, 1e-5, "fov")
	end)
	test("CameraFeedback: offsets do not accumulate on a camera nobody else updates", function()
		local t = 0
		local camera = { CFrame = CFrame.new(0, 10, 0), FieldOfView = 70 }
		local fx = CameraFeedback.new({ camera = camera, clock = function() return t end, config = { traumaDecay = 0 } })
		fx:AddTrauma(1)
		fx:KickFov(6)
		for _ = 1, 300 do
			t += 1 / 60
			fx:_apply(1 / 60)
			assert((camera.CFrame.Position - Vector3.new(0, 10, 0)).Magnitude <= fx.config.maxOffset + fx.config.maxImpulseOffset + 0.01, "camera drifted")
			assert(camera.FieldOfView <= 70 + fx.config.maxFovKick + 0.01 and camera.FieldOfView >= 70 - 0.01, "fov drifted to " .. camera.FieldOfView)
		end
		fx._running = true
		pcall(function()
			fx:Stop() -- unbinding a name that was never bound may warn; state must still restore
		end)
		near((camera.CFrame.Position - Vector3.new(0, 10, 0)).Magnitude, 0, 1e-3, "camera restored")
		near(camera.FieldOfView, 70, 1e-3, "fov restored")
	end)
	test("CameraFeedback: recoil and FOV kick are clamped", function()
		local fx = CameraFeedback.new({ camera = {} })
		for _ = 1, 50 do
			fx:Recoil(5, 5)
			fx:KickFov(10)
		end
		assert(fx._recoil.X <= fx.config.maxRecoilDeg and fx._recoil.Y <= fx.config.maxRecoilDeg)
		assert(fx._fovKick <= fx.config.maxFovKick)
	end)
end

-- EffectPool --------------------------------------------------------------------
do
	local EffectPool = load("EffectPool")
	local function fixture(poolOptions)
		local template = Instance.new("Part")
		template.Name = "Spark"
		local emitter = Instance.new("ParticleEmitter")
		emitter.Parent = template
		local container = Instance.new("Folder") -- never parented: nothing enters the place
		local delays = {}
		poolOptions.container = container
		poolOptions.delay = function(_, fn)
			table.insert(delays, fn)
		end
		return EffectPool.new(template, poolOptions), delays, container, template
	end
	test("EffectPool: prewarms, reuses, and never exceeds its budget", function()
		local pool, delays, container, template = fixture({ size = 2, maxActive = 3, lifetime = 1 })
		assert(pool:GetStats().created == 2 and pool:GetStats().idle == 2)
		local first = pool:Play(CFrame.new(0, 5, 0))
		pool:Play(CFrame.new(1, 5, 0))
		pool:Play(CFrame.new(2, 5, 0))
		assert(pool:GetStats().created == 3 and pool:GetStats().active == 3)
		local fourth = pool:Play(CFrame.new(3, 5, 0))
		local stats = pool:GetStats()
		assert(stats.created == 3, "over budget must recycle, not create (created " .. stats.created .. ")")
		assert(stats.active == 3)
		assert(fourth == first, "the oldest effect is the one recycled")
		-- The first play's timer fires late: it must not release the instance its new owner is using.
		delays[1]()
		assert(pool:GetStats().active == 3, "stale timer released a recycled effect")
		for index = 2, #delays do
			delays[index]()
		end
		stats = pool:GetStats()
		assert(stats.active == 0 and stats.idle == 3, "all returned to the pool")
		assert(#container:GetChildren() == 3)
		pool:Destroy()
		container:Destroy()
		template:Destroy()
	end)
	test("EffectPool: parked effects are disabled and moved away", function()
		local pool, delays, container, template = fixture({ size = 1, lifetime = 1 })
		local instance = pool:Play(CFrame.new(0, 5, 0), { enable = true })
		assert(instance:FindFirstChildOfClass("ParticleEmitter").Enabled == true)
		near(instance.Position.Y, 5, 0.01)
		delays[1]()
		assert(instance:FindFirstChildOfClass("ParticleEmitter").Enabled == false)
		assert(instance.Position.Y < -1000, "parked far away")
		pool:Destroy()
		container:Destroy()
		template:Destroy()
	end)
	test("EffectPool: distance culling skips far effects unless critical", function()
		local pool, _, container, template = fixture({ size = 1, cullDistance = 100 })
		assert(pool:Play(CFrame.new(1e6, 0, 0)) == nil, "far effect should be culled")
		pool.critical = true
		assert(pool:Play(CFrame.new(1e6, 0, 0)) ~= nil, "critical effects are never culled")
		pool:Destroy()
		container:Destroy()
		template:Destroy()
	end)
end

-- AudioVariation ----------------------------------------------------------------
do
	local AudioVariation = load("AudioVariation")
	local function variants()
		local list = {}
		for index = 1, 3 do
			local sound = Instance.new("Sound") -- unparented and with no asset: silent
			sound.Name = "V" .. index
			sound.PlaybackSpeed = 1
			sound.Volume = 0.5
			table.insert(list, sound)
		end
		return list
	end
	test("AudioVariation: never repeats a variant and stays inside the pitch and volume range", function()
		local now = 0
		local cue = AudioVariation.new(variants(), { pitch = 0.08, volume = 0.1, random = Random.new(7), clock = function() return now end, maxVoices = 100 })
		local last, speeds = nil, {}
		for _ = 1, 60 do
			now += 0.2
			local sound = cue:Play()
			assert(sound, "play was throttled unexpectedly")
			assert(sound.Name ~= last, "variant " .. sound.Name .. " played twice in a row")
			last = sound.Name
			assert(sound.PlaybackSpeed >= 0.92 - 1e-4 and sound.PlaybackSpeed <= 1.08 + 1e-4, "pitch " .. sound.PlaybackSpeed)
			assert(sound.Volume >= 0.45 - 1e-4 and sound.Volume <= 0.55 + 1e-4, "volume " .. sound.Volume)
			speeds[string.format("%.3f", sound.PlaybackSpeed)] = true
		end
		local distinct = 0
		for _ in speeds do
			distinct += 1
		end
		assert(distinct > 20, "pitch should vary, only " .. distinct .. " distinct values")
		cue:Destroy()
	end)
	test("AudioVariation: minInterval throttles stacked plays", function()
		local now = 10
		local cue = AudioVariation.new(variants(), { minInterval = 0.05, clock = function() return now end, maxVoices = 100 })
		assert(cue:Play() ~= nil)
		now += 0.01
		assert(cue:Play() == nil, "second play 10 ms later should be dropped")
		now += 0.05
		assert(cue:Play() ~= nil)
		cue:Destroy()
	end)
	test("AudioVariation: intensity lowers pitch and volume for weak hits", function()
		local now = 0
		local cue = AudioVariation.new(variants()[1], { pitch = 0, volume = 0, clock = function() return now end, maxVoices = 100 })
		now = 1
		local strong = cue:Play({ intensity = 1 })
		local strongSpeed, strongVolume = strong.PlaybackSpeed, strong.Volume
		now = 2
		local weak = cue:Play({ intensity = 0.2 })
		assert(weak.PlaybackSpeed < strongSpeed and weak.Volume < strongVolume)
		cue:Destroy()
	end)
end

return HttpService:JSONEncode({ suite = "module_tests", passed = passed, failed = failed, results = results })
