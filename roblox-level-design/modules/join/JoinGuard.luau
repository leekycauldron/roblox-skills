--!strict
--[[ JoinGuard (roblox-level-design): no more "the avatar takes forever to load and I see under the map".
Server ModuleScript. Copy into ServerScriptService (e.g. ServerScriptService/Core/JoinGuard) and call
JoinGuard.start() once from the server entry point. Pair it with JoinCover.client.luau in ReplicatedFirst.

Two causes that can show up on live servers:

1. Roblox's own first character load can hang while fetching the avatar (worst on a fresh server just after a
   publish): the character may take a long time to appear. Calling LoadCharacter again RESTARTS the stuck
   fetch, so naive retry loops make it worse. Fix: if no character has arrived FIRST_BODY_SECONDS after the join,
   load ONE plain avatar (LoadCharacterWithHumanoidDescription, nothing to fetch), then put the player's own look
   back on it (GetHumanoidDescriptionFromUserId + ApplyDescription) when Roblox answers. Only one load at a time.
   A blank HumanoidDescription is ALL BLACK: the plain one sets ordinary skin and clothes colours.

2. With StreamingEnabled, a character teleported (PivotTo) to a spot the client has not streamed in yet falls
   through the missing floor: "stuck under the map", often a fall / respawn / teleport loop. Any spawn-time move
   outside StreamingMinRadius (64 studs) of where the character appeared does this. Fix: JoinGuard.teleport()
   anchors the root, moves it, waits for Player:RequestStreamAroundAsync, then releases it.

  local JoinGuard = require(ServerScriptService.Core.JoinGuard)
  JoinGuard.start()                                   -- watchdog for every player
  JoinGuard.teleport(player, character, padCFrame)    -- instead of character:PivotTo(...) for any spawn move

Options for start({ ... }): shouldHaveBody = function(player): boolean (default: Players.CharacterAutoLoads; give
one if the game loads characters itself, e.g. after a menu). Logs (warn) every slow join with its timing; those
lines are the only record of a live failure, so keep them.
]]

local Players = game:GetService("Players")

local JoinGuard = {}

JoinGuard.FIRST_BODY_SECONDS = 8 -- Roblox's own first load gets this long (normal joins take ~1 s)
JoinGuard.PLAIN_AFTER = 20 -- a load started here and still running this long is replaced by a plain one
JoinGuard.RELOAD_GAP = 12 -- seconds between two loads forced here, per player
JoinGuard.SLOW_JOIN_LOG = 5 -- log joins whose first character took longer than this
JoinGuard.STREAM_TIMEOUT = 5 -- teleport(): longest a root is held anchored waiting for the area to stream in

local SERVER_START = os.clock()

type Track = {
	joined: number,
	hadBody: boolean,
	noBodySince: number?,
	lastLoad: number,
	loadingSince: number?,
	plainDone: boolean,
}
local tracks: { [Player]: Track } = {}
local shouldHaveBody: (Player) -> boolean = function()
	return Players.CharacterAutoLoads
end

local function track(player: Player): Track
	local tr = tracks[player]
	if not tr then
		tr = { joined = os.clock(), hadBody = false, noBodySince = nil, lastLoad = -math.huge, loadingSince = nil, plainDone = false }
		tracks[player] = tr
	end
	return tr
end

local function hasBody(player: Player): boolean
	local char = player.Character
	local hum = char and char:FindFirstChildOfClass("Humanoid")
	return char ~= nil
		and char:IsDescendantOf(workspace)
		and char:FindFirstChild("HumanoidRootPart") ~= nil
		and hum ~= nil
		and hum.Health > 0
end

-- Roblox's default-looking body (not the blank description's all-black one).
local function plainDescription(): HumanoidDescription
	local d = Instance.new("HumanoidDescription")
	local skin = Color3.fromRGB(234, 184, 146)
	d.HeadColor, d.LeftArmColor, d.RightArmColor = skin, skin, skin
	d.TorsoColor = Color3.fromRGB(13, 105, 172)
	d.LeftLegColor, d.RightLegColor = Color3.fromRGB(39, 70, 45), Color3.fromRGB(39, 70, 45)
	return d
end

-- After a plain load: the player's own look on the character they have (no respawn), when Roblox answers.
local function restoreLook(player: Player)
	task.spawn(function()
		for attempt = 1, 8 do
			task.wait(if attempt == 1 then 3 else 10)
			if not player.Parent then
				return
			end
			local ok, desc = pcall(function()
				return Players:GetHumanoidDescriptionFromUserId(player.UserId)
			end)
			local hum = player.Character and player.Character:FindFirstChildOfClass("Humanoid")
			if ok and desc and hum and hum.Health > 0 then
				local applied, err = pcall(function()
					hum:ApplyDescription(desc)
				end)
				if applied then
					warn("[JoinGuard] put " .. player.Name .. "'s own look back on the plain character")
					return
				end
				warn("[JoinGuard] ApplyDescription failed for " .. player.Name .. ": " .. tostring(err))
			end
		end
	end)
end

local function reload(player: Player, tr: Track, why: string, firstJoin: boolean)
	local now = os.clock()
	if now - tr.lastLoad < JoinGuard.RELOAD_GAP then
		return
	end
	-- One load at a time: a new LoadCharacter while one is still fetching the avatar starts that fetch over.
	local stuck = tr.loadingSince ~= nil and now - tr.loadingSince >= JoinGuard.PLAIN_AFTER
	local plain = not tr.plainDone and (firstJoin or stuck)
	if tr.loadingSince and not plain then
		return
	end
	tr.lastLoad = now
	tr.noBodySince = nil
	tr.loadingSince = now
	if plain then
		tr.plainDone = true
	end
	warn(string.format("[JoinGuard] loading a %s character for %s (%s; %.0f s after joining, server up %.0f s)", if plain then "plain" else "new", player.Name, why, now - tr.joined, now - SERVER_START))
	local started = now
	task.spawn(function()
		local ok, err = pcall(function()
			if plain then
				player:LoadCharacterWithHumanoidDescription(plainDescription())
			else
				player:LoadCharacter()
			end
		end)
		if tr.loadingSince == started then
			tr.loadingSince = nil
		end
		if ok then
			warn(string.format("[JoinGuard] the %s character for %s took %.1f s", if plain then "plain" else "new", player.Name, os.clock() - started))
			if plain then
				player:SetAttribute("JoinGuardPlainAvatar", true)
				restoreLook(player)
			end
		else
			warn("[JoinGuard] load failed for " .. player.Name .. ": " .. tostring(err))
		end
	end)
end

local function check(player: Player, tr: Track)
	if hasBody(player) then
		if not tr.hadBody then
			tr.hadBody = true
			local took = os.clock() - tr.joined
			if took > JoinGuard.SLOW_JOIN_LOG then
				warn(string.format("[JoinGuard] slow join: %s got a character %.1f s after joining (server up %.0f s)", player.Name, took, os.clock() - SERVER_START))
			end
		end
		tr.noBodySince = nil
		return
	end
	if not shouldHaveBody(player) then
		tr.noBodySince = nil
		return
	end
	local now = os.clock()
	local since = tr.noBodySince or now
	tr.noBodySince = since
	-- after a death Roblox respawns on its own after RespawnTime; longer than that means it never came
	local wait = if tr.hadBody then Players.RespawnTime + 5 else JoinGuard.FIRST_BODY_SECONDS
	if now - since >= wait then
		reload(player, tr, string.format("no living character for %.0f s", now - since), not tr.hadBody)
	end
end

--[[ Move a character somewhere safely with StreamingEnabled: anchored until the client has the area, so it can't
fall through floor it hasn't received. Use for every spawn-time / respawn-time move (plots, pads, checkpoints,
lobbies). Returns at once; the root is released when streaming answers or after STREAM_TIMEOUT. ]]
function JoinGuard.teleport(player: Player, character: Model, cf: CFrame)
	local root = character:FindFirstChild("HumanoidRootPart") :: BasePart?
	if not root then
		character:PivotTo(cf)
		return
	end
	root.Anchored = true
	character:PivotTo(cf)
	root.AssemblyLinearVelocity = Vector3.zero
	root.AssemblyAngularVelocity = Vector3.zero
	if not workspace.StreamingEnabled then
		root.Anchored = false
		return
	end
	local released = false
	local function release()
		if released then
			return
		end
		released = true
		if root.Parent then
			root.Anchored = false
			root.AssemblyLinearVelocity = Vector3.zero
		end
	end
	task.spawn(function()
		pcall(function()
			player:RequestStreamAroundAsync(cf.Position, JoinGuard.STREAM_TIMEOUT)
		end)
		release()
	end)
	task.delay(JoinGuard.STREAM_TIMEOUT + 1, release)
end

function JoinGuard.start(opts: { shouldHaveBody: ((Player) -> boolean)? }?)
	if opts and opts.shouldHaveBody then
		shouldHaveBody = opts.shouldHaveBody
	end
	Players.PlayerAdded:Connect(track)
	Players.PlayerRemoving:Connect(function(p)
		tracks[p] = nil
	end)
	for _, p in ipairs(Players:GetPlayers()) do
		track(p)
	end
	task.spawn(function()
		while true do
			for _, p in ipairs(Players:GetPlayers()) do
				local ok, err = pcall(check, p, track(p))
				if not ok then
					warn("[JoinGuard] " .. tostring(err))
				end
			end
			task.wait(1)
		end
	end)
end

return JoinGuard
