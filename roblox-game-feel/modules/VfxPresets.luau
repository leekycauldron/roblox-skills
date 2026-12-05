--[[ VfxPresets: tuned, layered particle effects for bright cartoon Roblox games.

Every preset here was rendered in Studio and screenshot-checked against a bright sky and a
green ground (see references/vfx-presets.md for the shots, the textures and why each value
is what it is). Start from these; tint and scale them to the game; do not invent emitter
numbers from scratch.

    local Vfx = require(path.to.VfxPresets)
    Vfx.setQuality(Vfx.autoQuality())            -- 0.35 .. 1, decorative layers only

    -- one-shot bursts (pooled, nothing created after warm-up)
    Vfx.play("impact", hitPosition, { color = Color3.fromRGB(255, 200, 60), scale = 1 })
    Vfx.play("pickupPop", coin.Position, { color = Vfx.palette.gold })
    Vfx.play("levelUp", rocket:GetPivot().Position, { color = Vfx.palette.purple, scale = 1.5 })
    Vfx.play("dustPuff", footPosition)
    Vfx.play("confetti", podium.Position + Vector3.new(0, 4, 0))
    Vfx.fireworks(skyPosition, { count = 3 })

    -- looping effects attached to something; returns a handle
    local flame = Vfx.attach("thruster", nozzleAttachment, { scale = 1.2 })
    flame:SetLevel(0)      -- off
    flame:SetLevel(1)      -- cruise
    flame:SetLevel(1.6)    -- boost (bigger, faster, brighter)
    flame:Destroy()

    local lines = Vfx.attach("speedLines", workspace.CurrentCamera, { scale = 1 })
    lines:SetLevel(speed01)            -- 0 hides them

    Vfx.coinFly(fromPos, function() return targetPos end, { count = 6, onArrive = function(i) end })
    Vfx.flashModel(rocketModel, Color3.new(1, 1, 1), 0.18)

Rules baked in (do not undo them without a screenshot that proves it looks better):
  * Every layer names a texture from rbxasset://textures/particles/ (ships with every client,
    never moderated, never 404s). Never leave Texture at the default.
  * Every Size and Transparency is a curve: pop in fast, hold, fall off. No constant sizes.
  * Additive light is rationed: flashes and glows 0.7 with Brightness 1.5, rings 0.5, flame body
    0.2, smoke / confetti / debris 0. Anything brighter washes to white on a bright sky. The star
    texture needs LightEmission >= 0.25 or its rays show dark fringes.
  * Layers are ordered with ZOffset: flash/core in front (+2/+1), body 0, smoke behind (-1).
  * Bursts are Emit() on disabled emitters, from a pool. Counts are already mobile-sized and
    scale with setQuality(); `critical` layers (the ones that carry the information) never drop.

Client only. Everything it makes lives in one folder under workspace.CurrentCamera (local,
never replicates) unless you pass `parent`.
]]

local RunService = game:GetService("RunService")
local TweenService = game:GetService("TweenService")

local Vfx = {}

----------------------------------------------------------------------------------------------
-- Textures (all verified: present in the Player and Studio installs, rendered in Studio)
----------------------------------------------------------------------------------------------
local T = {
	glow = "rbxasset://textures/particles/explosion01_implosion_main.dds", -- soft round blob: cores, flashes, flame body, streaks
	ring = "rbxasset://textures/particles/explosion01_shockwave_main.dds", -- soft ring: shockwaves
	star = "rbxasset://textures/particles/sparkles_main.dds", -- 4+4 point star: sparkles, twinkles, firework stars
	puff = "rbxasset://textures/particles/smoke_main.dds", -- lumpy cloud: smoke, dust
	square = "rbxasset://textures/particles/SquareParticle.png", -- solid square: confetti, debris chips
	fireball = "rbxasset://textures/particles/explosion01_core_main.dds", -- noisy orange fire: big explosions only
}
Vfx.textures = T

-- Bright cartoon palette. Use these (or the game's own UI palette) for `color`.
Vfx.palette = {
	gold = Color3.fromRGB(255, 205, 50),
	orange = Color3.fromRGB(255, 140, 40),
	red = Color3.fromRGB(255, 70, 80),
	pink = Color3.fromRGB(255, 105, 200),
	purple = Color3.fromRGB(170, 100, 255),
	blue = Color3.fromRGB(70, 160, 255),
	cyan = Color3.fromRGB(60, 230, 255),
	green = Color3.fromRGB(90, 230, 110),
	white = Color3.fromRGB(255, 255, 255),
}
local P = Vfx.palette
local CONFETTI = { P.red, P.gold, P.green, P.blue, P.pink }

----------------------------------------------------------------------------------------------
-- Helpers
----------------------------------------------------------------------------------------------
local function NS(points: { number }): NumberSequence
	-- flat list: t0, v0, t1, v1, ...
	local kps = {}
	for i = 1, #points, 2 do
		table.insert(kps, NumberSequenceKeypoint.new(points[i], points[i + 1]))
	end
	return NumberSequence.new(kps)
end

local function CS(points: { any }): ColorSequence
	local kps = {}
	for i = 1, #points, 2 do
		table.insert(kps, ColorSequenceKeypoint.new(points[i], points[i + 1]))
	end
	return ColorSequence.new(kps)
end

local function lighten(c: Color3, a: number): Color3
	return c:Lerp(Color3.new(1, 1, 1), a)
end

local function darken(c: Color3, a: number): Color3
	return c:Lerp(Color3.new(0, 0, 0), a)
end

local function scaleNS(seq: NumberSequence, k: number): NumberSequence
	local kps = {}
	for _, kp in seq.Keypoints do
		table.insert(kps, NumberSequenceKeypoint.new(kp.Time, kp.Value * k, kp.Envelope * k))
	end
	return NumberSequence.new(kps)
end

local function scaleNR(r: NumberRange, k: number): NumberRange
	return NumberRange.new(r.Min * k, r.Max * k)
end

-- Colour functions: given the tint, return the ColorSequence for a layer.
local TINT = {
	-- pale centre fading to the tint (a pure-white start washes out on a bright sky)
	hot = function(c)
		return CS({ 0, lighten(c, 0.6), 0.4, lighten(c, 0.15), 1, c })
	end,
	-- tint fading to a slightly deeper tint
	solid = function(c)
		return CS({ 0, lighten(c, 0.2), 1, darken(c, 0.15) })
	end,
	flat = function(c)
		return ColorSequence.new(c)
	end,
}

----------------------------------------------------------------------------------------------
-- Quality
----------------------------------------------------------------------------------------------
local quality = 1

-- q in [0.35, 1]. Scales Emit counts and Rates of non-critical layers.
function Vfx.setQuality(q: number)
	quality = math.clamp(q, 0.35, 1)
end

function Vfx.getQuality(): number
	return quality
end

-- Starting value from the player's graphics slider; touch devices start at 0.7.
function Vfx.autoQuality(): number
	local ok, level = pcall(function()
		return UserSettings().GameSettings.SavedQualityLevel.Value
	end)
	local touch = game:GetService("UserInputService").TouchEnabled
	if not ok or level == 0 then
		return touch and 0.7 or 1
	end
	if level <= 3 then
		return 0.35
	elseif level <= 6 then
		return 0.7
	end
	return 1
end

local function scaledCount(n: number, critical: boolean?): number
	if critical then
		return n
	end
	return math.max(1, math.floor(n * quality + 0.5))
end

----------------------------------------------------------------------------------------------
-- Preset definitions
--   layers: list of { name, emit = count (bursts) or rate = per second (loops), critical,
--                     tint = TINT function or nil (fixed Color), delay = seconds, props = {...} }
--   budget: peak live particles at quality 1, for the docs and the self-check
----------------------------------------------------------------------------------------------
local PRESETS = {}

-- Rocket / jetpack / car boost flame. Attach to an Attachment whose -Y points out of the nozzle
-- (EmissionDirection Bottom). scale 1 = a nozzle about 2 studs wide.
PRESETS.thruster = {
	loop = true,
	defaultColor = P.orange,
	light = { color = Color3.fromRGB(255, 170, 70), brightness = 3, range = 12 },
	budget = 55, -- at level 1; about 80 at boost level 1.6
	layers = {
		{
			name = "Core",
			rate = 50,
			critical = true,
			props = {
				Texture = T.glow,
				Color = CS({ 0, Color3.fromRGB(255, 255, 240), 1, Color3.fromRGB(255, 235, 140) }),
				LightEmission = 1,
				LightInfluence = 0,
				Brightness = 2,
				Size = NS({ 0, 2, 1, 1.1 }),
				Transparency = NS({ 0, 0, 0.6, 0.1, 1, 1 }),
				Lifetime = NumberRange.new(0.1, 0.14),
				Speed = NumberRange.new(10, 12),
				EmissionDirection = Enum.NormalId.Bottom,
				SpreadAngle = Vector2.new(0, 0),
				ZOffset = 1,
				LockedToPart = true,
			},
		},
		{
			name = "Flame",
			rate = 55,
			critical = true,
			tint = function(c)
				return CS({
					0, Color3.fromRGB(255, 245, 170),
					0.2, lighten(c, 0.25),
					0.55, c,
					1, darken(c, 0.35),
				})
			end,
			props = {
				Texture = T.glow,
				LightEmission = 0.2,
				LightInfluence = 0,
				Brightness = 1.6,
				Size = NS({ 0, 1.8, 0.25, 2.4, 1, 0.5 }),
				Transparency = NS({ 0, 0, 0.55, 0.05, 1, 1 }),
				Lifetime = NumberRange.new(0.3, 0.4),
				Speed = NumberRange.new(14, 19),
				EmissionDirection = Enum.NormalId.Bottom,
				SpreadAngle = Vector2.new(7, 7),
				Drag = 1.5,
				ZOffset = 0,
			},
		},
		{
			name = "Sparks",
			rate = 12,
			props = {
				Texture = T.star,
				Color = CS({ 0, Color3.fromRGB(255, 250, 200), 1, Color3.fromRGB(255, 170, 60) }),
				LightEmission = 1,
				LightInfluence = 0,
				Size = NS({ 0, 0.55, 1, 0 }),
				Transparency = NS({ 0, 0, 0.7, 0, 1, 1 }),
				Lifetime = NumberRange.new(0.35, 0.55),
				Speed = NumberRange.new(16, 26),
				EmissionDirection = Enum.NormalId.Bottom,
				SpreadAngle = Vector2.new(22, 22),
				Rotation = NumberRange.new(0, 360),
				RotSpeed = NumberRange.new(-250, 250),
				Drag = 2,
				ZOffset = 1.5,
			},
		},
		{
			name = "Smoke",
			rate = 12,
			props = {
				Texture = T.puff,
				Color = CS({ 0, Color3.fromRGB(255, 255, 255), 1, Color3.fromRGB(200, 200, 215) }),
				LightEmission = 0,
				LightInfluence = 0,
				Size = NS({ 0, 2, 1, 5 }),
				Transparency = NS({ 0, 0.05, 0.6, 0.3, 1, 1 }),
				Lifetime = NumberRange.new(0.9, 1.3),
				Speed = NumberRange.new(7, 10),
				EmissionDirection = Enum.NormalId.Bottom,
				SpreadAngle = Vector2.new(12, 12),
				Rotation = NumberRange.new(0, 360),
				RotSpeed = NumberRange.new(-40, 40),
				Drag = 2,
				ZOffset = -1,
			},
		},
	},
}

-- Hit / crash / damage burst. scale 1 = about 8 studs across at its peak.
PRESETS.impact = {
	defaultColor = P.gold,
	lifetime = 1,
	budget = 26,
	layers = {
		{
			name = "Flash",
			emit = 1,
			critical = true,
			tint = TINT.hot,
			props = {
				Texture = T.glow,
				LightEmission = 0.7,
				LightInfluence = 0,
				Brightness = 1.5,
				Size = NS({ 0, 5, 1, 7.5 }),
				Transparency = NS({ 0, 0.15, 1, 1 }),
				Lifetime = NumberRange.new(0.12),
				Speed = NumberRange.new(0),
				ZOffset = 2,
			},
		},
		{
			name = "Ring",
			emit = 1,
			critical = true,
			tint = TINT.flat,
			props = {
				Texture = T.ring,
				LightEmission = 0.5,
				LightInfluence = 0,
				Brightness = 2.5,
				Size = NS({ 0, 1, 0.35, 7, 1, 9 }),
				Transparency = NS({ 0, 0, 0.6, 0, 1, 1 }),
				Lifetime = NumberRange.new(0.32),
				Speed = NumberRange.new(0),
				ZOffset = 1.5,
			},
		},
		{
			name = "Streaks",
			emit = 9,
			tint = TINT.hot,
			props = {
				Texture = T.glow,
				LightEmission = 1,
				LightInfluence = 0,
				Brightness = 2,
				Orientation = Enum.ParticleOrientation.VelocityParallel,
				Squash = NS({ 0, 2.2, 1, 1.2 }),
				Size = NS({ 0, 0.9, 1, 0 }),
				Transparency = NS({ 0, 0, 0.7, 0, 1, 1 }),
				Lifetime = NumberRange.new(0.22, 0.32),
				Speed = NumberRange.new(38, 52),
				SpreadAngle = Vector2.new(180, 180),
				Drag = 7,
				ZOffset = 1,
			},
		},
		{
			name = "Stars",
			emit = 5,
			tint = TINT.solid,
			props = {
				Texture = T.star,
				LightEmission = 0.25,
				LightInfluence = 0,
				Brightness = 2,
				Size = NS({ 0, 0, 0.12, 1.8, 1, 0 }),
				Transparency = NS({ 0, 0, 0.8, 0, 1, 1 }),
				Lifetime = NumberRange.new(0.45, 0.6),
				Speed = NumberRange.new(12, 18),
				SpreadAngle = Vector2.new(180, 180),
				Rotation = NumberRange.new(0, 360),
				RotSpeed = NumberRange.new(-220, 220),
				Drag = 4,
				ZOffset = 1.2,
			},
		},
		{
			name = "Puff",
			emit = 4,
			props = {
				Texture = T.puff,
				Color = CS({ 0, Color3.fromRGB(255, 255, 255), 1, Color3.fromRGB(210, 210, 220) }),
				LightEmission = 0,
				LightInfluence = 0,
				Size = NS({ 0, 1.8, 1, 4.5 }),
				Transparency = NS({ 0, 0.1, 0.5, 0.4, 1, 1 }),
				Lifetime = NumberRange.new(0.45, 0.65),
				Speed = NumberRange.new(5, 9),
				SpreadAngle = Vector2.new(180, 180),
				Rotation = NumberRange.new(0, 360),
				Drag = 5,
				ZOffset = -1,
			},
		},
		{
			name = "Debris",
			emit = 6,
			props = {
				Texture = T.square,
				Color = CS({ 0, Color3.fromRGB(120, 110, 100), 1, Color3.fromRGB(90, 80, 75) }),
				LightEmission = 0,
				LightInfluence = 0.6,
				Size = NS({ 0, 0.55, 0.8, 0.45, 1, 0 }),
				Transparency = NS({ 0, 0, 1, 0 }),
				Lifetime = NumberRange.new(0.6, 0.85),
				Speed = NumberRange.new(20, 28),
				SpreadAngle = Vector2.new(60, 60),
				EmissionDirection = Enum.NormalId.Top,
				Acceleration = Vector3.new(0, -70, 0),
				Rotation = NumberRange.new(0, 360),
				RotSpeed = NumberRange.new(-400, 400),
				ZOffset = 0.5,
			},
		},
	},
}

-- Coin / scrap / gem collected. scale 1 = a 2-stud pickup.
PRESETS.pickupPop = {
	defaultColor = P.gold,
	lifetime = 0.9,
	budget = 9,
	layers = {
		{
			name = "Glow",
			emit = 1,
			critical = true,
			tint = TINT.hot,
			props = {
				Texture = T.glow,
				LightEmission = 0.7,
				LightInfluence = 0,
				Brightness = 1.5,
				Size = NS({ 0, 1.5, 0.3, 3, 1, 0 }),
				Transparency = NS({ 0, 0.15, 1, 0.7 }),
				Lifetime = NumberRange.new(0.22),
				Speed = NumberRange.new(0),
				ZOffset = 2,
			},
		},
		{
			name = "Ring",
			emit = 1,
			critical = true,
			tint = TINT.flat,
			props = {
				Texture = T.ring,
				LightEmission = 0.5,
				LightInfluence = 0,
				Brightness = 2.5,
				Size = NS({ 0, 0.8, 0.4, 4.5, 1, 5.5 }),
				Transparency = NS({ 0, 0, 0.6, 0, 1, 1 }),
				Lifetime = NumberRange.new(0.28),
				Speed = NumberRange.new(0),
				ZOffset = 1.5,
			},
		},
		{
			name = "Sparkles",
			emit = 7,
			tint = TINT.hot,
			props = {
				Texture = T.star,
				LightEmission = 0.3,
				LightInfluence = 0,
				Brightness = 2,
				Size = NS({ 0, 0, 0.15, 1.4, 1, 0 }),
				Transparency = NS({ 0, 0, 0.8, 0, 1, 1 }),
				Lifetime = NumberRange.new(0.5, 0.75),
				Speed = NumberRange.new(7, 11),
				SpreadAngle = Vector2.new(180, 180),
				Acceleration = Vector3.new(0, 6, 0),
				Rotation = NumberRange.new(0, 360),
				RotSpeed = NumberRange.new(-200, 200),
				Drag = 3,
				ZOffset = 1,
			},
		},
	},
}

-- Zone reached / level up / upgrade bought: the milestone burst. scale 1 = about 26 studs across.
PRESETS.levelUp = {
	defaultColor = P.purple,
	lifetime = 1.8,
	budget = 39,
	layers = {
		{
			name = "Flash",
			emit = 1,
			critical = true,
			tint = TINT.hot,
			props = {
				Texture = T.glow,
				LightEmission = 0.7,
				LightInfluence = 0,
				Brightness = 1.5,
				Size = NS({ 0, 7, 1, 12 }),
				Transparency = NS({ 0, 0.15, 1, 1 }),
				Lifetime = NumberRange.new(0.22),
				Speed = NumberRange.new(0),
				ZOffset = 2,
			},
		},
		{
			name = "Rings",
			emit = 2,
			critical = true,
			tint = TINT.flat,
			props = {
				Texture = T.ring,
				LightEmission = 0.5,
				LightInfluence = 0,
				Brightness = 2.5,
				Size = NS({ 0, 2, 0.4, 22, 1, 28 }),
				Transparency = NS({ 0, 0, 0.6, 0, 1, 1 }),
				Lifetime = NumberRange.new(0.45, 0.75),
				Speed = NumberRange.new(0),
				ZOffset = 1.5,
			},
		},
		{
			name = "StarBurst",
			emit = 14,
			tint = TINT.solid,
			props = {
				Texture = T.star,
				LightEmission = 0.6, -- the star texture shows dark fringes below about 0.25
				LightInfluence = 0,
				Brightness = 1.2,
				Size = NS({ 0, 0, 0.1, 4, 0.7, 3.2, 1, 0 }),
				Transparency = NS({ 0, 0, 0.8, 0, 1, 1 }),
				Lifetime = NumberRange.new(0.8, 1.2),
				Speed = NumberRange.new(30, 44),
				SpreadAngle = Vector2.new(180, 180),
				Rotation = NumberRange.new(0, 360),
				RotSpeed = NumberRange.new(-180, 180),
				Drag = 3.5,
				ZOffset = 1,
			},
		},
		{
			name = "Glitter",
			emit = 22,
			delay = 0.08,
			tint = TINT.solid,
			props = {
				Texture = T.glow,
				LightEmission = 0.3,
				LightInfluence = 0,
				Brightness = 2,
				Size = NS({ 0, 0, 0.1, 1.3, 1, 0 }),
				Transparency = NS({ 0, 0, 0.7, 0, 1, 1 }),
				Lifetime = NumberRange.new(1, 1.5),
				Speed = NumberRange.new(6, 14),
				SpreadAngle = Vector2.new(180, 180),
				Acceleration = Vector3.new(0, 9, 0),
				Drag = 2,
				ZOffset = 0.5,
			},
		},
	},
}

-- Landing / footstep / skid / something hits the ground. scale 1 = a character-sized landing.
PRESETS.dustPuff = {
	defaultColor = Color3.fromRGB(235, 220, 190),
	lifetime = 1.1,
	budget = 12,
	layers = {
		{
			name = "Puffs",
			emit = 8,
			critical = true,
			tint = function(c)
				return CS({ 0, lighten(c, 0.3), 1, darken(c, 0.1) })
			end,
			props = {
				Texture = T.puff,
				LightEmission = 0,
				LightInfluence = 0.2,
				Size = NS({ 0, 1.2, 0.3, 2.8, 1, 3.6 }),
				Transparency = NS({ 0, 0, 0.6, 0.3, 1, 1 }),
				Lifetime = NumberRange.new(0.6, 0.9),
				Speed = NumberRange.new(14, 20),
				EmissionDirection = Enum.NormalId.Top,
				SpreadAngle = Vector2.new(88, 88),
				Acceleration = Vector3.new(0, 3, 0),
				Rotation = NumberRange.new(0, 360),
				RotSpeed = NumberRange.new(-60, 60),
				Drag = 6,
				ZOffset = 0,
			},
		},
		{
			name = "Chips",
			emit = 4,
			props = {
				Texture = T.square,
				Color = ColorSequence.new(Color3.fromRGB(170, 150, 120)),
				LightEmission = 0,
				LightInfluence = 0.5,
				Size = NS({ 0, 0.35, 0.8, 0.3, 1, 0 }),
				Lifetime = NumberRange.new(0.45, 0.6),
				Speed = NumberRange.new(10, 16),
				EmissionDirection = Enum.NormalId.Top,
				SpreadAngle = Vector2.new(50, 50),
				Acceleration = Vector3.new(0, -60, 0),
				Rotation = NumberRange.new(0, 360),
				RotSpeed = NumberRange.new(-300, 300),
				ZOffset = 0.5,
			},
		},
	},
}

-- Win / landing / record: a cone of confetti upwards. One emitter per colour (a ParticleEmitter's
-- Color is over lifetime, so one emitter cannot give each piece its own colour).
PRESETS.confetti = {
	defaultColor = P.gold,
	lifetime = 4,
	budget = 60,
	layers = (function()
		local layers = {}
		for i, c in CONFETTI do
			table.insert(layers, {
				name = "Confetti" .. i,
				emit = 12,
				critical = i == 1,
				props = {
					Texture = T.square,
					Color = CS({ 0, lighten(c, 0.1), 1, c }),
					LightEmission = 0,
					LightInfluence = 0,
					Brightness = 1,
					Size = NS({ 0, 1, 1, 0.9 }),
					-- flutter: width flips between thin and wide as the piece "tumbles"
					Squash = NS({ 0, 0, 0.15, 1.2, 0.3, -0.6, 0.45, 1.2, 0.6, -0.6, 0.75, 1.2, 1, 0 }),
					Transparency = NS({ 0, 0, 0.85, 0, 1, 1 }),
					Lifetime = NumberRange.new(2.4, 3.4),
					Speed = NumberRange.new(38, 55),
					EmissionDirection = Enum.NormalId.Top,
					SpreadAngle = Vector2.new(32, 32),
					Acceleration = Vector3.new(0, -28, 0),
					Drag = 1.6,
					Rotation = NumberRange.new(0, 360),
					RotSpeed = NumberRange.new(-320, 320),
					ZOffset = 0.5,
				},
			})
		end
		return layers
	end)(),
}

-- One firework shell bursting. Use Vfx.fireworks() for a show. scale 1 = about 30 studs across.
PRESETS.firework = {
	defaultColor = P.pink,
	lifetime = 2,
	budget = 39,
	layers = {
		{
			name = "Flash",
			emit = 1,
			critical = true,
			tint = TINT.hot,
			props = {
				Texture = T.glow,
				LightEmission = 0.7,
				LightInfluence = 0,
				Brightness = 1.5,
				Size = NS({ 0, 8, 1, 12 }),
				Transparency = NS({ 0, 0, 1, 1 }),
				Lifetime = NumberRange.new(0.18),
				Speed = NumberRange.new(0),
				ZOffset = 2,
			},
		},
		{
			name = "Stars",
			emit = 28,
			critical = true,
			tint = TINT.hot,
			props = {
				Texture = T.star,
				LightEmission = 0.8,
				LightInfluence = 0,
				Brightness = 2.5,
				Size = NS({ 0, 2.6, 0.7, 2, 1, 0 }),
				Transparency = NS({ 0, 0, 0.75, 0, 1, 1 }),
				Lifetime = NumberRange.new(1.1, 1.5),
				Speed = NumberRange.new(26, 32),
				SpreadAngle = Vector2.new(180, 180),
				Acceleration = Vector3.new(0, -12, 0),
				Drag = 2.2,
				Rotation = NumberRange.new(0, 360),
				RotSpeed = NumberRange.new(-120, 120),
				ZOffset = 1,
			},
		},
		{
			name = "Twinkle",
			emit = 10,
			delay = 0.35,
			tint = TINT.solid,
			props = {
				Texture = T.glow,
				LightEmission = 1,
				LightInfluence = 0,
				Brightness = 2,
				Size = NS({ 0, 0, 0.2, 0.9, 0.4, 0.3, 0.6, 0.9, 1, 0 }),
				Lifetime = NumberRange.new(0.9, 1.2),
				Speed = NumberRange.new(14, 20),
				SpreadAngle = Vector2.new(180, 180),
				Acceleration = Vector3.new(0, -10, 0),
				Drag = 1.5,
				ZOffset = 0.5,
			},
		},
	},
}

-- Speed streaks around the camera or a vehicle. Attach to the Camera (follows it) or a part.
-- scale 1 = a 60 x 40 x 30 stud box in front of the camera. SetLevel(0..1) = how fast.
-- Tuned for streaks flying AT a forward camera. For a side-view climb/fall (streaks crossing the view):
-- attach to an Attachment turned so its +Z points along the streak travel (e.g. world-down:
-- CFrame.new(pos) * CFrame.Angles(math.rad(90), 0, 0)), pull it back by 45 * scale along the travel
-- axis so the box sits in frame, and set handle.emitters.Streaks.Squash = NumberSequence.new(-3):
-- positive Squash stretches across the velocity and renders as horizontal dashes there. Use scale
-- ~1.6 when the camera is 50-90 studs away.
PRESETS.speedLines = {
	loop = true,
	defaultColor = P.white,
	boxSize = Vector3.new(60, 40, 30),
	boxOffset = CFrame.new(0, 0, -45),
	budget = 30,
	layers = {
		{
			name = "Streaks",
			rate = 60,
			tint = TINT.flat,
			props = {
				Texture = T.glow,
				LightEmission = 0.4,
				LightInfluence = 0,
				Brightness = 2,
				Orientation = Enum.ParticleOrientation.VelocityParallel,
				Squash = NS({ 0, 2.5, 1, 2.5 }),
				Size = NS({ 0, 0.9, 1, 0.9 }),
				Transparency = NS({ 0, 1, 0.2, 0.25, 0.8, 0.25, 1, 1 }),
				Lifetime = NumberRange.new(0.35, 0.5),
				Speed = NumberRange.new(90, 120),
				EmissionDirection = Enum.NormalId.Back, -- towards the camera when the box faces forwards
				SpreadAngle = Vector2.new(0, 0),
				ZOffset = 3,
			},
		},
	},
}

Vfx.presets = PRESETS

----------------------------------------------------------------------------------------------
-- Building
----------------------------------------------------------------------------------------------
local rootFolder: Instance? = nil

local function root(): Instance
	if rootFolder and rootFolder.Parent then
		return rootFolder
	end
	local f = Instance.new("Folder")
	f.Name = "VfxPresets"
	f.Parent = workspace.CurrentCamera or workspace
	rootFolder = f
	return f
end

function Vfx.setParent(parent: Instance)
	if rootFolder then
		rootFolder.Parent = parent
	else
		local f = Instance.new("Folder")
		f.Name = "VfxPresets"
		f.Parent = parent
		rootFolder = f
	end
end

local function makeEmitter(layer, color: Color3, scale: number): ParticleEmitter
	local e = Instance.new("ParticleEmitter")
	e.Name = layer.name
	e.Enabled = false
	e.Rate = 0
	for k, v in layer.props do
		(e :: any)[k] = v
	end
	if layer.tint then
		e.Color = layer.tint(color)
	end
	if scale ~= 1 then
		e.Size = scaleNS(layer.props.Size, scale)
		if layer.props.Speed then
			e.Speed = scaleNR(layer.props.Speed, scale)
		end
		if layer.props.Acceleration then
			e.Acceleration = layer.props.Acceleration * scale
		end
	end
	e:SetAttribute("Critical", layer.critical == true)
	return e
end

local function applyLook(container: Instance, def, color: Color3, scale: number)
	for _, layer in def.layers do
		local e = container:FindFirstChild(layer.name, true) :: ParticleEmitter?
		if e then
			if layer.tint then
				e.Color = layer.tint(color)
			end
			e.Size = scale == 1 and layer.props.Size or scaleNS(layer.props.Size, scale)
			if layer.props.Speed then
				e.Speed = scale == 1 and layer.props.Speed or scaleNR(layer.props.Speed, scale)
			end
			if layer.props.Acceleration then
				e.Acceleration = layer.props.Acceleration * scale
			end
		end
	end
end

local function buildBurst(def): BasePart
	local p = Instance.new("Part")
	p.Name = "VfxBurst"
	p.Anchored = true
	p.CanCollide = false
	p.CanQuery = false
	p.CanTouch = false
	p.CastShadow = false
	p.Transparency = 1
	p.Size = Vector3.new(0.5, 0.5, 0.5)
	local att = Instance.new("Attachment")
	att.Parent = p
	for _, layer in def.layers do
		makeEmitter(layer, def.defaultColor, 1).Parent = att
	end
	return p
end

----------------------------------------------------------------------------------------------
-- One-shot bursts (pooled)
----------------------------------------------------------------------------------------------
local pools: { [string]: { BasePart } } = {}
local MAX_POOL = 8

-- Vfx.play(name, positionOrCFrame, { color, scale, parent }) -> the container (do not keep it)
function Vfx.play(name: string, where: Vector3 | CFrame, opts: { [string]: any }?)
	local def = PRESETS[name]
	assert(def and not def.loop, "VfxPresets.play: unknown burst preset " .. tostring(name))
	opts = opts or {}
	local color = opts.color or def.defaultColor
	local scale = opts.scale or 1
	local pool = pools[name]
	if not pool then
		pool = {}
		pools[name] = pool
	end
	local p = table.remove(pool) or buildBurst(def)
	p.CFrame = typeof(where) == "CFrame" and where or CFrame.new(where)
	p.Parent = opts.parent or root()
	applyLook(p, def, color, scale)
	for _, layer in def.layers do
		local e = p.Attachment:FindFirstChild(layer.name) :: ParticleEmitter
		local n = scaledCount(layer.emit or 1, layer.critical)
		if layer.delay then
			task.delay(layer.delay, function()
				e:Emit(n)
			end)
		else
			e:Emit(n)
		end
	end
	task.delay(def.lifetime or 1.5, function()
		if #pool < MAX_POOL then
			p.Parent = nil
			table.insert(pool, p)
		else
			p:Destroy()
		end
	end)
	return p
end

-- Build `count` of a burst up front so the first play does not hitch.
function Vfx.warm(name: string, count: number?)
	local def = PRESETS[name]
	pools[name] = pools[name] or {}
	for _ = 1, count or 2 do
		table.insert(pools[name], buildBurst(def))
	end
end

-- A short firework show: `count` shells in a spread above `center`, each a palette colour.
function Vfx.fireworks(center: Vector3, opts: { [string]: any }?)
	opts = opts or {}
	local count = opts.count or 3
	local colors = opts.colors or { P.pink, P.cyan, P.gold, P.green, P.purple }
	local spread = (opts.spread or 26) * (opts.scale or 1)
	for i = 1, count do
		task.delay((i - 1) * (opts.interval or 0.28), function()
			local offset = Vector3.new(math.random(-100, 100) / 100 * spread, math.random(0, 60) / 100 * spread, 0)
			Vfx.play("firework", center + offset, {
				color = colors[(i - 1) % #colors + 1],
				scale = (opts.scale or 1) * (0.85 + math.random() * 0.3),
				parent = opts.parent,
			})
		end)
	end
end

----------------------------------------------------------------------------------------------
-- Looping effects
----------------------------------------------------------------------------------------------
local Handle = {}
Handle.__index = Handle

-- level 0 = off, 1 = normal, up to 2 = boosted (rate, speed, size and light scale with it)
function Handle:SetLevel(level: number)
	self.level = level
	local def = self.def
	local s = self.scale
	for _, layer in def.layers do
		local e = self.emitters[layer.name]
		local rate = layer.rate or 0
		if level <= 0 then
			e.Rate = 0
			e.Enabled = false
		else
			e.Enabled = true
			local boost = math.max(level, 0.6)
			e.Rate = scaledCount(rate, layer.critical) * math.min(level, 1.5)
			if layer.props.Speed then
				e.Speed = scaleNR(layer.props.Speed, s * boost)
			end
			if self.name ~= "speedLines" then
				e.Size = scaleNS(layer.props.Size, s * (0.75 + 0.25 * boost))
			end
		end
	end
	if self.light then
		self.light.Enabled = level > 0
		self.light.Brightness = def.light.brightness * math.clamp(level, 0, 2)
	end
end

function Handle:SetColor(color: Color3)
	for _, layer in self.def.layers do
		if layer.tint then
			self.emitters[layer.name].Color = layer.tint(color)
		end
	end
end

function Handle:Destroy()
	if self.conn then
		self.conn:Disconnect()
	end
	if self.container then
		self.container:Destroy()
	end
end

-- Vfx.attach(name, target, { color, scale }) -> handle with SetLevel / SetColor / Destroy.
-- target: an Attachment (thruster: -Y is the exhaust direction), a BasePart, or the Camera.
function Vfx.attach(name: string, target: Instance, opts: { [string]: any }?)
	local def = PRESETS[name]
	assert(def and def.loop, "VfxPresets.attach: unknown looping preset " .. tostring(name))
	opts = opts or {}
	local color = opts.color or def.defaultColor
	local scale = opts.scale or 1
	local self = setmetatable({ def = def, name = name, scale = scale, emitters = {}, level = 0 }, Handle)

	local holder: Instance
	if def.boxSize then
		-- a box emitter that follows the target (the camera, usually)
		local box = Instance.new("Part")
		box.Name = "VfxBox_" .. name
		box.Anchored = true
		box.CanCollide = false
		box.CanQuery = false
		box.CanTouch = false
		box.Transparency = 1
		box.Size = def.boxSize * scale
		box.Parent = opts.parent or root()
		self.container = box
		holder = box
		local offset = def.boxOffset or CFrame.new()
		local function follow()
			local cf = if target:IsA("Attachment") then (target :: Attachment).WorldCFrame else (target :: any).CFrame
			box.CFrame = cf * CFrame.new(offset.Position * scale)
		end
		follow()
		self.conn = RunService.Heartbeat:Connect(follow)
	elseif target:IsA("Attachment") then
		local att = Instance.new("Attachment")
		att.Name = "Vfx_" .. name
		att.Parent = target
		self.container = att
		holder = att
	else
		local att = Instance.new("Attachment")
		att.Name = "Vfx_" .. name
		att.Parent = target
		self.container = att
		holder = att
	end

	for _, layer in def.layers do
		local e = makeEmitter(layer, color, scale)
		e.Parent = holder
		self.emitters[layer.name] = e
	end
	if def.light then
		local l = Instance.new("PointLight")
		l.Color = def.light.color
		l.Range = def.light.range * scale
		l.Shadows = false
		l.Brightness = 0
		l.Enabled = false
		l.Parent = holder
		self.light = l
	end
	self:SetLevel(opts.level or 1)
	return self
end

----------------------------------------------------------------------------------------------
-- Non-particle helpers
----------------------------------------------------------------------------------------------

-- Fill-flash a model (hit confirmation). Uses one pooled Highlight per model.
function Vfx.flashModel(model: Instance, color: Color3?, duration: number?)
	local hl = model:FindFirstChild("VfxFlash") :: Highlight?
	if not hl then
		hl = Instance.new("Highlight")
		hl.Name = "VfxFlash"
		hl.DepthMode = Enum.HighlightDepthMode.Occluded
		hl.OutlineTransparency = 1
		hl.FillTransparency = 1
		hl.Adornee = model
		hl.Parent = model
	end
	hl.FillColor = color or Color3.new(1, 1, 1)
	hl.FillTransparency = 0.1
	TweenService:Create(hl, TweenInfo.new(duration or 0.18, Enum.EasingStyle.Quad, Enum.EasingDirection.Out), {
		FillTransparency = 1,
	}):Play()
end

-- Collected items fly from `from` to a target (a Vector3, a part, or a function returning a
-- Vector3, e.g. a point in front of the camera under the HUD counter). Scatter out, then home in
-- with an ease-in arc, spinning; a pickupPop plays on each arrival.
local coinPool: { BasePart } = {}

local function makeCoin(color: Color3, size: number): BasePart
	local c = table.remove(coinPool)
	if not c then
		c = Instance.new("Part")
		c.Name = "VfxCoin"
		c.Shape = Enum.PartType.Cylinder
		c.Anchored = true
		c.CanCollide = false
		c.CanQuery = false
		c.CanTouch = false
		c.CastShadow = false
		c.Material = Enum.Material.SmoothPlastic
	end
	c.Color = color
	c.Size = Vector3.new(0.3, 1, 1) * size
	return c
end

function Vfx.coinFly(from: Vector3, target: any, opts: { [string]: any }?)
	opts = opts or {}
	local count = math.min(opts.count or 6, 12)
	local color = opts.color or P.gold
	local size = (opts.scale or 1) * 1.2
	local parent = opts.parent or root()
	local function targetPos(): Vector3
		if typeof(target) == "Vector3" then
			return target
		elseif typeof(target) == "function" then
			return target()
		end
		return (target :: BasePart).Position
	end
	for i = 1, count do
		local coin = makeCoin(color, size)
		coin.Parent = parent
		local dir = Vector3.new(math.random() * 2 - 1, math.random() * 0.8 + 0.4, math.random() * 2 - 1).Unit
		local scatter = from + dir * (3 + math.random() * 3) * (opts.scale or 1)
		local delayS = (i - 1) * 0.04
		local t0 = os.clock() + delayS
		local scatterT, flyT = 0.22, 0.38 + math.random() * 0.12
		local spin = math.random() * 6
		local conn
		conn = RunService.Heartbeat:Connect(function()
			local t = os.clock() - t0
			if t < 0 then
				coin.CFrame = CFrame.new(from)
				return
			end
			local pos
			if t < scatterT then
				local a = 1 - (1 - t / scatterT) ^ 3 -- ease out
				pos = from:Lerp(scatter, a)
			else
				local a = math.min((t - scatterT) / flyT, 1)
				local e = a * a -- ease in: accelerates into the counter
				pos = scatter:Lerp(targetPos(), e) + Vector3.new(0, math.sin(a * math.pi) * 2, 0)
				if a >= 1 then
					conn:Disconnect()
					coin.Parent = nil
					if #coinPool < 24 then
						table.insert(coinPool, coin)
					else
						coin:Destroy()
					end
					if opts.popOnArrive ~= false and i == count then
						Vfx.play("pickupPop", pos, { color = color, scale = 0.7, parent = opts.parent })
					end
					if opts.onArrive then
						opts.onArrive(i)
					end
					return
				end
			end
			coin.CFrame = CFrame.new(pos) * CFrame.Angles(0, (t + spin) * 9, math.rad(90))
		end)
	end
end

----------------------------------------------------------------------------------------------
-- Screenshot self-check: play a burst and freeze it (TimeScale 0) at `freezeAt` seconds so a
-- screen capture taken a second later still shows that moment. Works in the Edit datamodel.
-- Returns the container; Destroy() it when done.
----------------------------------------------------------------------------------------------
function Vfx.preview(name: string, where: Vector3 | CFrame, opts: { [string]: any }?)
	opts = opts or {}
	local def = PRESETS[name]
	local p = buildBurst(def)
	p.Name = "VfxPreview_" .. name
	p.CFrame = typeof(where) == "CFrame" and where or CFrame.new(where)
	p.Parent = opts.parent or root()
	applyLook(p, def, opts.color or def.defaultColor, opts.scale or 1)
	local emitters = {}
	for _, layer in def.layers do
		local e = p.Attachment:FindFirstChild(layer.name) :: ParticleEmitter
		table.insert(emitters, e)
		local n = scaledCount(layer.emit or 1, layer.critical)
		if layer.delay then
			task.delay(layer.delay, function()
				e:Emit(n)
			end)
		else
			e:Emit(n)
		end
	end
	task.wait(opts.freezeAt or 0.12)
	for _, e in emitters do
		e.TimeScale = 0
	end
	return p
end

----------------------------------------------------------------------------------------------
-- Budget: peak live particles of each preset at the current quality (for the self-check)
----------------------------------------------------------------------------------------------
function Vfx.budget(name: string): number
	local def = PRESETS[name]
	local total = 0
	for _, layer in def.layers do
		if layer.emit then
			total += scaledCount(layer.emit, layer.critical)
		else
			total += scaledCount(layer.rate or 0, layer.critical) * layer.props.Lifetime.Max
		end
	end
	return math.ceil(total)
end

return Vfx
