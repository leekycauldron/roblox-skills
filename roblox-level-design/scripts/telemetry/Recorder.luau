--!strict
-- roblox-level-design playtest telemetry recorder (ModuleScript, server only).
--
-- OFF BY DEFAULT. Nothing is recorded until Recorder.start() is called with enabled = true, and the installed
-- loader only does that when the attribute RLD_TelemetryEnabled is true on its Script (set it for a playtest,
-- clear it afterwards). There is no DataStore or external persistence: events live in memory for the life of
-- the server and are pulled out with the telemetry_dump tool (or posted to a localhost bridge in Studio).
--
-- Privacy: players are identified only by a random per-session id generated here. UserId, names and any
-- other personal data are never stored. Do not add them through Recorder.log's data argument.
--
-- Game code can add events:  Recorder.log("kill", player, {weapon = "rifle"}, position?)
-- Event types used by the analysis: pos, spawn, death, kill, damage, objective, ability, checkpoint, fall, lap, collision.
local Players = game:GetService("Players")
local RunService = game:GetService("RunService")
local HttpService = game:GetService("HttpService")
local ServerStorage = game:GetService("ServerStorage")

local Recorder = {}

export type Config = {
	enabled: boolean?,
	sample_hz: number?, -- position samples per second per player (default 2)
	max_events: number?, -- ring buffer size (default 20000)
	min_move: number?, -- skip a position sample if the player moved less than this (default 0.5 studs)
	fall_y: number?, -- log a "fall" when a character drops below this height
	archetype_attribute: string?, -- player or character attribute holding the character/class name
	record_positions: boolean?,
}

local cfg: Config = {}
local events: { any } = {}
local head, count = 0, 0
local ids: { [Player]: string } = {}
local lastPos: { [Player]: Vector3 } = {}
local conns: { RBXScriptConnection } = {}
local running = false
local t0 = 0

local function r1(n: number): number
	return math.round(n * 10) / 10
end

local function push(e: any)
	local max = cfg.max_events or 20000
	head = head % max + 1
	events[head] = e
	count = math.min(count + 1, max)
end

local function idOf(plr: Player): string
	local id = ids[plr]
	if not id then
		id = string.sub(HttpService:GenerateGUID(false), 1, 8) -- random, unrelated to UserId
		ids[plr] = id
	end
	return id
end

local function archOf(plr: Player): string?
	local key = cfg.archetype_attribute
	if not key then
		return nil
	end
	local v = plr:GetAttribute(key)
	if v == nil and plr.Character then
		v = plr.Character:GetAttribute(key)
	end
	return v ~= nil and tostring(v) or nil
end

local function posOf(plr: Player): Vector3?
	local char = plr.Character
	local root = char and char:FindFirstChild("HumanoidRootPart")
	if root and root:IsA("BasePart") then
		return root.Position
	end
	return nil
end

function Recorder.log(kind: string, plr: Player?, data: { [string]: any }?, position: Vector3?)
	if not running then
		return
	end
	local p = position or (plr and posOf(plr))
	push({
		t = r1(os.clock() - t0),
		type = kind,
		p = p and { r1(p.X), r1(p.Y), r1(p.Z) } or nil,
		id = plr and idOf(plr) or nil,
		team = plr and plr.Team and plr.Team.Name or nil,
		arch = plr and archOf(plr) or nil,
		data = data,
	})
end

local function hookCharacter(plr: Player, char: Model)
	local hum = char:WaitForChild("Humanoid", 10)
	if not hum or not hum:IsA("Humanoid") then
		return
	end
	task.defer(function()
		Recorder.log("spawn", plr)
	end)
	table.insert(conns, hum.Died:Connect(function()
		Recorder.log("death", plr)
	end))
end

local function hookPlayer(plr: Player)
	if plr.Character then
		task.spawn(hookCharacter, plr, plr.Character)
	end
	table.insert(conns, plr.CharacterAdded:Connect(function(char)
		hookCharacter(plr, char)
	end))
end

function Recorder.start(config: Config?)
	if running then
		return
	end
	cfg = config or {}
	if cfg.enabled ~= true then
		return -- explicit opt-in only
	end
	if not RunService:IsServer() then
		error("Recorder must run on the server")
	end
	running = true
	t0 = os.clock()
	for _, plr in Players:GetPlayers() do
		hookPlayer(plr)
	end
	table.insert(conns, Players.PlayerAdded:Connect(hookPlayer))
	table.insert(conns, Players.PlayerRemoving:Connect(function(plr)
		ids[plr] = nil
		lastPos[plr] = nil
	end))
	if cfg.record_positions ~= false then
		local period = 1 / math.clamp(cfg.sample_hz or 2, 0.2, 10)
		task.spawn(function()
			while running do
				for _, plr in Players:GetPlayers() do
					local p = posOf(plr)
					if p then
						local last = lastPos[plr]
						if cfg.fall_y and p.Y < cfg.fall_y and (not last or last.Y >= cfg.fall_y) then
							Recorder.log("fall", plr)
						end
						if not last or (p - last).Magnitude >= (cfg.min_move or 0.5) then
							Recorder.log("pos", plr, nil, p)
						end
						lastPos[plr] = p
					end
				end
				task.wait(period)
			end
		end)
	end
	-- dump endpoint for the telemetry_dump tool: returns {meta, events} for a page of the buffer
	local fn = Instance.new("BindableFunction")
	fn.Name = "RLD_TelemetryDump"
	fn.OnInvoke = function(page: number?, pageSize: number?)
		return Recorder.dump(page, pageSize)
	end
	fn.Parent = ServerStorage
end

function Recorder.stop()
	running = false
	for _, c in conns do
		c:Disconnect()
	end
	table.clear(conns)
	local fn = ServerStorage:FindFirstChild("RLD_TelemetryDump")
	if fn then
		fn:Destroy()
	end
end

function Recorder.clear()
	table.clear(events)
	head, count = 0, 0
end

function Recorder.count(): number
	return count
end

-- Oldest-first page of events.
function Recorder.dump(page: number?, pageSize: number?)
	local size = pageSize or 400
	local max = cfg.max_events or 20000
	local start = (count < max) and 1 or (head % max + 1)
	local pg = math.max(1, page or 1)
	local out = {}
	for k = (pg - 1) * size, math.min(pg * size, count) - 1 do
		local idx = (start - 1 + k) % max + 1
		table.insert(out, events[idx])
	end
	return {
		meta = {
			schema = "rld.telemetry/1", place_id = game.PlaceId, job = game.JobId ~= "" and "live-server" or "studio",
			total_events = count, page = pg, pages = math.max(1, math.ceil(count / size)), sample_hz = cfg.sample_hz or 2,
			duration_seconds = r1(os.clock() - t0), ids = "random per-session ids; no UserId or names recorded",
		},
		events = out,
	}
end

return Recorder
