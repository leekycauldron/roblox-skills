--[[ build_fixture: build a small test game with known game-feel problems, or its healthy twin.
Datamodel: Edit. THIS MODIFIES THE OPEN PLACE. Use an empty scratch place, never a real game.

Everything it creates is named GameFeelFixture (one folder or object per
service) and remove_fixture.luau deletes all of it and restores
Players.RespawnTime. Pass { confirm = true } to run.

variant = "broken"   deliberately wrong in the ways listed below
variant = "healthy"  the same game done properly: the control for false positives

Problem (broken variant)                        Expected to be caught by
  F waits 0.25 s before any feedback            input_latency_audit, source_scan
  walk speed ramps over 1.5 s                   movement_audit (platformer target)
  platform moved per frame without dt           source_scan
  jump height randomised                        movement_audit
  attack animation at Core priority             combat_audit, animation_audit
  damage lands 0.6 s later with no feedback     combat_audit
  9-degree white-noise camera shake             camera_audit, source_scan
  12 emitters at 500 particles per second       vfx_audit
  identical footstep sound every 0.3 s          audio_audit
  20 px button, button over the jump button     mobile_audit
  aim remote fired every frame                  network_audit, source_scan
  flung part and vibrating parts                physics_audit
  15 s respawn                                  inspect_gameplay
  coins awarded silently                        gameplay_telemetry

Sounds use files that ship with Roblox (rbxasset://sounds/...); the attack
animation is Roblox's own default R15 tool slash.
]]
local CONFIG = { variant = "broken", confirm = false, force = false }
local OVERRIDES = ...
if type(OVERRIDES) == "table" then
	for key, value in OVERRIDES do
		CONFIG[key] = value
	end
end

local RunService = game:GetService("RunService")
local NAME = "GameFeelFixture"
if RunService:IsRunning() then
	return "build_fixture must run in the Edit datamodel (stop the playtest first)."
end
if not CONFIG.confirm then
	return "build_fixture modifies the open place. Re-run with { confirm = true } on an empty scratch place."
end
if CONFIG.variant ~= "broken" and CONFIG.variant ~= "healthy" then
	return "variant must be 'broken' or 'healthy'."
end

local ServerScriptService = game:GetService("ServerScriptService")
local ReplicatedStorage = game:GetService("ReplicatedStorage")
local StarterPlayer = game:GetService("StarterPlayer")
local StarterGui = game:GetService("StarterGui")
local SoundService = game:GetService("SoundService")
local Players = game:GetService("Players")

if not CONFIG.force then
	local foreign = 0
	for _, service in { ServerScriptService, StarterPlayer, game:GetService("ReplicatedFirst") } do
		for _, inst in service:GetDescendants() do
			if inst:IsA("LuaSourceContainer") and not inst:FindFirstAncestor(NAME) and inst.Name ~= NAME .. "Client" then
				foreign += 1
			end
		end
	end
	if foreign > 0 then
		return "This place already contains " .. foreign .. " script(s) that are not part of the fixture. Use an empty scratch place, or pass { force = true } if you are sure."
	end
end

-- Remove any previous fixture, remembering the original respawn time.
local originalRespawn = Players.RespawnTime
local old = workspace:FindFirstChild(NAME)
if old and old:GetAttribute("OriginalRespawnTime") then
	originalRespawn = old:GetAttribute("OriginalRespawnTime")
end
local starterScripts = StarterPlayer:FindFirstChildOfClass("StarterPlayerScripts")
for _, parent in { workspace, ServerScriptService, ReplicatedStorage, StarterGui, SoundService, starterScripts } do
	for _, child in parent:GetChildren() do
		if child.Name == NAME or child.Name == NAME .. "Client" then
			child:Destroy()
		end
	end
end

local BROKEN = CONFIG.variant == "broken"
local function make(className, properties, parent)
	local inst = Instance.new(className)
	for key, value in properties do
		inst[key] = value
	end
	inst.Parent = parent
	return inst
end

-- World ---------------------------------------------------------------------------
local folder = make("Folder", { Name = NAME }, nil)
folder:SetAttribute("Variant", CONFIG.variant)
folder:SetAttribute("OriginalRespawnTime", originalRespawn)

local dummy = make("Model", { Name = "Dummy" }, folder)
local dummyRoot = make("Part", { Name = "HumanoidRootPart", Size = Vector3.new(2, 2, 1), Anchored = true, Position = Vector3.new(30, 3, -10), Transparency = 0.5 }, dummy)
make("Part", { Name = "Head", Size = Vector3.new(2, 1, 1), Anchored = true, Position = Vector3.new(30, 4.5, -10), BrickColor = BrickColor.new("Bright yellow") }, dummy)
make("Humanoid", { MaxHealth = 100, Health = 100 }, dummy)
dummy.PrimaryPart = dummyRoot

make("Part", { Name = "Platform", Size = Vector3.new(8, 1, 8), Anchored = true, Position = Vector3.new(50, 6, 0), BrickColor = BrickColor.new("Bright blue") }, folder)
make("Part", { Name = "FlingPart", Size = Vector3.new(2, 2, 2), Anchored = false, Position = Vector3.new(40, 2, 20), BrickColor = BrickColor.new("Bright red") }, folder)
for index = 1, 5 do
	make("Part", { Name = "Loose" .. index, Size = Vector3.new(2, 2, 2), Anchored = false, Position = Vector3.new(30 + index * 4, 1.5, 30) }, folder)
end

local storm = make("Part", { Name = "ParticleSource", Size = Vector3.new(4, 1, 4), Anchored = true, Position = Vector3.new(60, 1, -20) }, folder)
if BROKEN then
	for index = 1, 12 do
		make("ParticleEmitter", { Name = "Storm" .. index, Rate = 500, Lifetime = NumberRange.new(5), Speed = NumberRange.new(4) }, storm)
	end
else
	make("ParticleEmitter", { Name = "Ambient", Rate = 20, Lifetime = NumberRange.new(1), Speed = NumberRange.new(2) }, storm)
end

-- Remotes and sounds -----------------------------------------------------------------
local remotes = make("Folder", { Name = NAME }, ReplicatedStorage)
make("RemoteEvent", { Name = "Attack" }, remotes)
make("RemoteEvent", { Name = "HitConfirm" }, remotes)
make("RemoteEvent", { Name = "Aim" }, remotes)

local sounds = make("Folder", { Name = NAME }, SoundService)
local group = make("SoundGroup", { Name = "SFX" }, sounds)
make("Sound", { Name = "Ping", SoundId = "rbxasset://sounds/electronicpingshort.wav", Volume = 0.4, SoundGroup = group }, sounds)
make("Sound", { Name = "Slash", SoundId = "rbxasset://sounds/swordslash.wav", Volume = 0.4, SoundGroup = group }, sounds)
make("Sound", { Name = "Step", SoundId = "rbxasset://sounds/switch.wav", Volume = 0.2, SoundGroup = group }, sounds)

-- GUI --------------------------------------------------------------------------------
local gui = make("ScreenGui", { Name = NAME, ResetOnSpawn = false }, StarterGui)
if BROKEN then
	make("TextButton", { Name = "TinyButton", Text = "x", Size = UDim2.fromOffset(20, 20), Position = UDim2.fromOffset(300, 120) }, gui)
	make("TextButton", { Name = "OverJump", Text = "Skill", Size = UDim2.fromOffset(80, 80), AnchorPoint = Vector2.new(1, 1), Position = UDim2.new(1, -50, 1, -50) }, gui)
else
	make("TextButton", { Name = "Skill", Text = "Skill", TextSize = 16, Size = UDim2.fromOffset(64, 64), AnchorPoint = Vector2.new(1, 0.5), Position = UDim2.new(1, -40, 0.35, 0) }, gui)
end

Players.RespawnTime = BROKEN and 15 or 3

-- Scripts ------------------------------------------------------------------------------
-- One source per script with variant blocks: lines between "--@BROKEN{" and "--@}" are
-- kept only in the broken variant, "--@HEALTHY{" blocks only in the healthy one. The two
-- variants therefore have different code, as two real games would.
local function variantSource(source)
	local out, mode = {}, nil
	for line in string.gmatch(source .. "\n", "(.-)\n") do
		local trimmed = string.match(line, "^%s*(.-)%s*$")
		if trimmed == "--@BROKEN{" then
			mode = "broken"
		elseif trimmed == "--@HEALTHY{" then
			mode = "healthy"
		elseif trimmed == "--@}" then
			mode = nil
		elseif mode == nil or mode == CONFIG.variant then
			table.insert(out, line)
		end
	end
	return table.concat(out, "\n")
end

local SERVER = [==[
-- GameFeelFixture server.
local Players = game:GetService("Players")
local RunService = game:GetService("RunService")
local ReplicatedStorage = game:GetService("ReplicatedStorage")
local fixture = workspace:WaitForChild("GameFeelFixture")
local remotes = ReplicatedStorage:WaitForChild("GameFeelFixture")
local dummy = fixture.Dummy
local dummyHumanoid = dummy.Humanoid
local lastAttack = {}

remotes.Attack.OnServerEvent:Connect(function(player)
	local now = os.clock()
	if lastAttack[player] and now - lastAttack[player] < 0.3 then
		return
	end
	lastAttack[player] = now
	--@BROKEN{
	task.wait(0.6) -- the hit lands long after the swing
	--@}
	if dummyHumanoid.Health < 30 then
		dummyHumanoid.Health = 100
	end
	dummyHumanoid:TakeDamage(5)
	--@HEALTHY{
	remotes.HitConfirm:FireClient(player, dummy, 5)
	--@}
end)
remotes.Aim.OnServerEvent:Connect(function() end)

local function addPlayer(player)
	local stats = Instance.new("Folder")
	stats.Name = "leaderstats"
	local coins = Instance.new("IntValue")
	coins.Name = "Coins"
	coins.Parent = stats
	stats.Parent = player
	task.spawn(function()
		while player.Parent do
			task.wait(2)
			coins.Value += 1
		end
	end)
end
Players.PlayerAdded:Connect(addPlayer)
for _, player in Players:GetPlayers() do
	addPlayer(player)
end

for _, part in fixture:GetChildren() do
	if part:IsA("BasePart") and not part.Anchored then
		part:SetNetworkOwner(nil)
	end
end
--@BROKEN{

task.spawn(function()
	while true do
		task.wait(3)
		fixture.FlingPart.AssemblyLinearVelocity = Vector3.new(0, 420, 0)
	end
end)

local phase = 0
RunService.Heartbeat:Connect(function(dt)
	phase += dt * 40
	local wobble = math.sin(phase) * 1.5
	for index = 1, 5 do
		fixture["Loose" .. index].AssemblyLinearVelocity = Vector3.new(wobble, 0, 0)
	end
end)

-- A fixed step per frame: the speed of the platform depends on the frame rate of the server.
local platform = fixture.Platform
RunService.Heartbeat:Connect(function()
	platform.Position += Vector3.new(0.02, 0, 0)
	if platform.Position.X > 70 then
		platform.Position = Vector3.new(50, 6, 0)
	end
end)
--@}
]==]

local CLIENT = [==[
-- GameFeelFixture client.
local Players = game:GetService("Players")
local RunService = game:GetService("RunService")
local UserInputService = game:GetService("UserInputService")
local ReplicatedStorage = game:GetService("ReplicatedStorage")
local SoundService = game:GetService("SoundService")
local GuiService = game:GetService("GuiService")
local remotes = ReplicatedStorage:WaitForChild("GameFeelFixture")
local sounds = SoundService:WaitForChild("GameFeelFixture")
local ping, slash, step = sounds:WaitForChild("Ping"), sounds:WaitForChild("Slash"), sounds:WaitForChild("Step")
local player = Players.LocalPlayer
local camera = workspace.CurrentCamera
local rng = Random.new()

local slashAnimation = Instance.new("Animation")
slashAnimation.AnimationId = "rbxassetid://522635514"
local trackOwner, track
local function attackTrack()
	local character = player.Character
	local humanoid = character and character:FindFirstChildOfClass("Humanoid")
	local animator = humanoid and humanoid:FindFirstChildOfClass("Animator")
	if not animator then
		return nil
	end
	if trackOwner ~= animator then
		trackOwner = animator
		track = animator:LoadAnimation(slashAnimation)
		--@BROKEN{
		track.Priority = Enum.AnimationPriority.Core -- slash attack hidden under the walk animation
		--@}
		--@HEALTHY{
		track.Priority = Enum.AnimationPriority.Action
		--@}
	end
	return track
end

--@BROKEN{
local shakeUntil = 0
RunService:BindToRenderStep("GameFeelFixtureShake", Enum.RenderPriority.Camera.Value + 1, function()
	if os.clock() < shakeUntil then
		local x = math.random(-90, 90) / 10
		local y = math.random(-90, 90) / 10
		camera.CFrame *= CFrame.Angles(math.rad(x), math.rad(y), 0)
	end
end)
--@}
--@HEALTHY{
local trauma = 0
local shakeScale = GuiService.ReducedMotionEnabled and 0 or 1
RunService:BindToRenderStep("GameFeelFixtureShake", Enum.RenderPriority.Camera.Value + 1, function(dt)
	trauma = math.max(0, trauma - dt * 2)
	local amount = math.rad(1.2) * trauma * trauma * shakeScale
	local t = os.clock() * 20
	camera.CFrame *= CFrame.Angles(amount * math.noise(t, 1.5) * 2, amount * math.noise(t, 9.5) * 2, 0)
end)
--@}

UserInputService.InputBegan:Connect(function(input)
	if input.KeyCode ~= Enum.KeyCode.F then
		return
	end
	--@BROKEN{
	task.wait(0.25) -- nothing happens for a quarter of a second
	--@}
	local current = attackTrack()
	if current then
		current:Play(0.05)
	end
	--@HEALTHY{
	slash.PlaybackSpeed = rng:NextNumber(0.93, 1.07)
	trauma = 0.7
	--@}
	--@BROKEN{
	shakeUntil = os.clock() + 0.4
	--@}
	slash:Play()
	remotes.Attack:FireServer()
end)

--@HEALTHY{
remotes.HitConfirm.OnClientEvent:Connect(function()
	ping.PlaybackSpeed = rng:NextNumber(0.95, 1.05)
	ping:Play()
end)

-- Reward presentation: mark the moment the coins arrive.
task.spawn(function()
	local coins = player:WaitForChild("leaderstats"):WaitForChild("Coins")
	coins.Changed:Connect(function()
		ping.PlaybackSpeed = rng:NextNumber(1.2, 1.3)
		ping:Play()
	end)
end)
--@}

-- Footsteps.
task.spawn(function()
	while true do
		task.wait(0.3)
		local character = player.Character
		local humanoid = character and character:FindFirstChildOfClass("Humanoid")
		if humanoid and humanoid.MoveDirection.Magnitude > 0 and humanoid.FloorMaterial ~= Enum.Material.Air then
			--@HEALTHY{
			step.PlaybackSpeed = rng:NextNumber(0.9, 1.1)
			--@}
			step:Play()
		end
	end
end)

--@HEALTHY{
local SEND_INTERVAL = 1 / 10
local accum = 0
RunService.Heartbeat:Connect(function(dt)
	accum += dt
	if accum >= SEND_INTERVAL then
		accum -= SEND_INTERVAL
		remotes.Aim:FireServer(camera.CFrame.LookVector)
	end
end)
--@}
--@BROKEN{
local speed = 0
RunService.Heartbeat:Connect(function(dt)
	local character = player.Character
	local humanoid = character and character:FindFirstChildOfClass("Humanoid")
	if not humanoid then
		return
	end
	-- Sluggish ramp to full speed.
	if humanoid.MoveDirection.Magnitude > 0 then
		speed = math.min(16, speed + 16 / 1.5 * dt)
	else
		speed = 0
	end
	humanoid.WalkSpeed = math.max(speed, 0.5)
	-- A different jump every time.
	humanoid.UseJumpPower = false
	humanoid.JumpHeight = rng:NextNumber(4, 10)
end)

RunService.RenderStepped:Connect(function()
	remotes.Aim:FireServer(camera.CFrame.LookVector)
end)
--@}
]==]

local serverFolder = make("Folder", { Name = NAME }, ServerScriptService)
local serverScript = make("Script", { Name = "Server" }, serverFolder)
serverScript.Source = variantSource(SERVER)
local clientScript = make("LocalScript", { Name = NAME .. "Client" }, starterScripts)
clientScript.Source = variantSource(CLIENT)

folder.Parent = workspace
return "built " .. CONFIG.variant .. " fixture: Workspace." .. NAME .. ", ServerScriptService." .. NAME .. ", ReplicatedStorage." .. NAME .. ", SoundService." .. NAME .. ", StarterGui." .. NAME .. ", StarterPlayerScripts." .. NAME .. "Client; Players.RespawnTime = " .. Players.RespawnTime .. " (was " .. originalRespawn .. ")"
