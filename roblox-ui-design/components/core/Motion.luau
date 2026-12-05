-- Motion: named animation presets driven by the motion tokens, with reduced
-- motion handled in one place.
--
--   Motion.tween(frame, "panelIn", { Position = target })
--   Motion.press(button) / Motion.release(button)
--   Motion.pop(icon)            -- scale punch for rewards and currency ticks
--   Motion.shake(field)         -- error feedback
--   Motion.countTo(label, 100, 250, format)
--
-- Rules baked in: animate UIScale / transparency / position, never
-- UIStroke.Thickness on text; nothing here blocks input; with reduced motion
-- on, movement becomes a short fade or an instant change.

local function use(name)
	local bundle = rawget(_G, "NRUI")
	if bundle and bundle[name] then
		return bundle[name]
	end
	return require(script.Parent.Parent:FindFirstChild(name, true))
end
local Tokens = use("Tokens")

local GuiService = game:GetService("GuiService")
local RunService = game:GetService("RunService")
local TweenService = game:GetService("TweenService")

local Motion = {}
Motion.forceReduced = nil -- true/false to override the player's setting (tests, settings menus)
Motion.enabled = true

-- name -> { duration token, easing token, direction, essential }
-- `essential` presets still run (as fades) under reduced motion because they
-- carry state; decorative ones are skipped.
Motion.presets = {
	press = { "instant", "standard", "Out" },
	release = { "fast", "emphasis", "Out" },
	hover = { "fast", "standard", "Out" },
	select = { "fast", "standard", "Out" },
	panelIn = { "base", "enter", "Out", essential = true },
	panelOut = { "fast", "exit", "In", essential = true },
	toastIn = { "base", "enter", "Out", essential = true },
	toastOut = { "fast", "exit", "In", essential = true },
	fade = { "fast", "standard", "Out", essential = true },
	progress = { "base", "standard", "Out", essential = true },
	pop = { "fast", "emphasis", "Out" },
	reveal = { "reveal", "emphasis", "Out" },
	slow = { "slow", "standard", "InOut" },
}

function Motion.reduced()
	if Motion.forceReduced ~= nil then
		return Motion.forceReduced
	end
	local ok, value = pcall(function()
		return GuiService.ReducedMotionEnabled
	end)
	return ok and value == true
end

function Motion.duration(token)
	if type(token) == "number" then
		return token
	end
	return Tokens.number("motion.duration." .. token, 0.2)
end

function Motion.info(preset, overrideDuration)
	local p = Motion.presets[preset] or Motion.presets.fade
	local styleName = Tokens.get("motion.easing." .. p[2], "Quad")
	local style = Enum.EasingStyle[styleName] or Enum.EasingStyle.Quad
	local direction = Enum.EasingDirection[p[3]] or Enum.EasingDirection.Out
	local duration = overrideDuration or Motion.duration(p[1])
	if Motion.reduced() then
		-- overshoot easings read as motion; flatten them
		style = Enum.EasingStyle.Quad
		duration = math.min(duration, Motion.duration("fast"))
	end
	return TweenInfo.new(duration, style, direction)
end

-- Tween `inst` toward `goals` with a preset. Returns the Tween (already playing).
-- Under reduced motion, spatial goals (Position/Size/Rotation/Scale) are applied
-- instantly and only colour/transparency goals animate.
function Motion.tween(inst, preset, goals, overrideDuration)
	if not Motion.enabled then
		for k, v in pairs(goals) do
			inst[k] = v
		end
		return nil
	end
	if Motion.reduced() then
		local soft = {}
		for k, v in pairs(goals) do
			if k == "Position" or k == "Size" or k == "Rotation" or k == "Scale" or k == "CanvasPosition" then
				inst[k] = v
			else
				soft[k] = v
			end
		end
		if next(soft) == nil then
			return nil
		end
		goals = soft
	end
	local tween = TweenService:Create(inst, Motion.info(preset, overrideDuration), goals)
	tween:Play()
	return tween
end

-- The UIScale used for press / pop feedback (created once per instance).
function Motion.scaleOf(inst)
	local scale = inst:FindFirstChild("MotionScale")
	if not scale then
		scale = Instance.new("UIScale")
		scale.Name = "MotionScale"
		scale.Parent = inst
	end
	return scale
end

function Motion.press(inst)
	Motion.tween(Motion.scaleOf(inst), "press", { Scale = Tokens.number("motion.pressScale", 0.95) })
end

function Motion.release(inst, hovered)
	Motion.tween(Motion.scaleOf(inst), "release", { Scale = if hovered then Tokens.number("motion.hoverScale", 1.04) else 1 })
end

function Motion.hover(inst, hovered)
	Motion.tween(Motion.scaleOf(inst), "hover", { Scale = if hovered then Tokens.number("motion.hoverScale", 1.04) else 1 })
end

-- Scale punch: 1 -> peak -> 1. Decorative; skipped under reduced motion.
function Motion.pop(inst, peak)
	if Motion.reduced() or not Motion.enabled then
		return
	end
	local scale = Motion.scaleOf(inst)
	scale.Scale = peak or 1.18
	Motion.tween(scale, "pop", { Scale = 1 }, Motion.duration("base"))
end

-- Horizontal shake for errors. Under reduced motion the caller's colour
-- feedback is the whole signal, so this does nothing.
function Motion.shake(inst, magnitude)
	if Motion.reduced() or not Motion.enabled then
		return
	end
	magnitude = magnitude or 6
	local origin = inst.Position
	task.spawn(function()
		for i = 1, 4 do
			local dir = if i % 2 == 0 then 1 else -1
			local t = TweenService:Create(inst, TweenInfo.new(0.04), { Position = origin + UDim2.fromOffset(dir * magnitude * (1 - i / 6), 0) })
			t:Play()
			t.Completed:Wait()
		end
		inst.Position = origin
	end)
end

-- Count a number up/down in a label. `format(n)` returns the string to show.
-- Updates at most ~30 times a second and stops by itself.
function Motion.countTo(label, from, to, format, duration)
	format = format or function(n)
		return tostring(math.floor(n + 0.5))
	end
	local token = label:GetAttribute("CountToken")
	token = (token or 0) + 1
	label:SetAttribute("CountToken", token)
	if Motion.reduced() or not Motion.enabled or from == to then
		label.Text = format(to)
		return
	end
	duration = duration or Motion.duration("slow")
	local start = os.clock()
	local last = 0
	local conn
	conn = RunService.Heartbeat:Connect(function()
		if label:GetAttribute("CountToken") ~= token or not label.Parent then
			conn:Disconnect()
			return
		end
		local now = os.clock()
		local alpha = math.clamp((now - start) / duration, 0, 1)
		if alpha >= 1 then
			label.Text = format(to)
			conn:Disconnect()
		elseif now - last >= 1 / 30 then
			last = now
			local eased = 1 - (1 - alpha) ^ 3
			label.Text = format(from + (to - from) * eased)
		end
	end)
end

-- Fade + slide a panel in from `offset` (UDim2) to its current Position.
function Motion.enter(inst, offset)
	local target = inst.Position
	inst.Position = target + (offset or UDim2.fromOffset(0, 24))
	inst.Visible = true
	return Motion.tween(inst, "panelIn", { Position = target })
end

-- Slide out, then hide. Calls `done` when finished.
function Motion.exit(inst, offset, done)
	local origin = inst.Position
	local tween = Motion.tween(inst, "panelOut", { Position = origin + (offset or UDim2.fromOffset(0, 24)) })
	local function finish()
		inst.Visible = false
		inst.Position = origin
		if done then
			done()
		end
	end
	if tween then
		tween.Completed:Once(finish)
	else
		finish()
	end
end

return Motion
