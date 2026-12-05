--[[ network_audit: remote traffic, round-trip time, and the networking setup.
Read-only with respect to the place. The echo modes add one temporary
RemoteEvent to the RUNNING playtest only; it disappears when the playtest stops.

mode = "static"         any datamodel. Lists remotes and networking settings.
mode = "traffic"        Server or Client during a playtest. Counts every remote
                        message for CONFIG.duration seconds, per remote, with an
                        approximate payload size. Server sees client-to-server
                        traffic; Client sees server-to-client traffic.
                        action = "run" | "start" | "stop".
mode = "echo_install"   Server. Creates the temporary echo remote.
mode = "echo_measure"   Client. Sends CONFIG.echoCount pings through the echo
                        remote and times the round trip on the client's own
                        clock (no cross-machine clock comparison). This is the
                        floor for "input to server acknowledgement".
mode = "echo_remove"    Server. Removes the echo remote.

Studio's local server has almost no latency. For realistic numbers turn on
network simulation first (Studio skill rbx-network-simulator, or the Network
pill of the device simulator) and state the simulated conditions in the
report. Never describe a condition as tested unless it was actually applied.
]]
local CONFIG = {
	print = false,
	mode = "static",
	action = "run",
	duration = 10,
	echoCount = 40,
	spamPerSecond = 30, -- messages per second per player on one remote treated as excessive
}

--#region prelude
-- Shared helpers. Source of truth: scripts/_prelude.luau. Copied into every
-- tool by scripts/sync_embeds.py; edit it there, never in a tool file.
local HttpService = game:GetService("HttpService")
local RunService = game:GetService("RunService")
local GF = {}

-- When the tool is loaded through the bridge (loadstring(source)(overrides)),
-- the table passed in overrides CONFIG. Pasted directly, there is nothing to apply.
local OVERRIDES = ...
if type(OVERRIDES) == "table" then
	for key, value in OVERRIDES do
		CONFIG[key] = value
	end
end

function GF.round(n, places)
	if type(n) ~= "number" or n ~= n or n == math.huge or n == -math.huge then
		return nil
	end
	local m = 10 ^ (places or 2)
	return math.floor(n * m + 0.5) / m
end

-- n, min, max, mean, median, p95, p99, stdev of a list of numbers (nil when empty).
function GF.stats(values)
	local n = #values
	if n == 0 then
		return nil
	end
	local sorted = table.clone(values)
	table.sort(sorted)
	local sum = 0
	for _, v in sorted do
		sum += v
	end
	local mean = sum / n
	local var = 0
	for _, v in sorted do
		var += (v - mean) ^ 2
	end
	local function pct(p)
		local k = (n - 1) * p + 1
		local lo = math.floor(k)
		local hi = math.min(n, lo + 1)
		return sorted[lo] + (sorted[hi] - sorted[lo]) * (k - lo)
	end
	return { n = n, min = sorted[1], max = sorted[n], mean = mean, median = pct(0.5), p95 = pct(0.95), p99 = pct(0.99), stdev = math.sqrt(var / n) }
end

function GF.median(values)
	local s = GF.stats(values)
	return s and s.median or nil
end

-- Evenly thin two parallel lists to at most maxPoints, rounded for transport.
function GF.downsample(xs, ys, maxPoints)
	local n = math.min(#xs, #ys)
	local ox, oy = {}, {}
	if n == 0 then
		return ox, oy
	end
	local step = math.max(1, n / maxPoints)
	local i = 1
	while math.floor(i + 0.5) <= n do
		local k = math.floor(i + 0.5)
		table.insert(ox, GF.round(xs[k], 3) or 0)
		table.insert(oy, GF.round(ys[k], 3) or 0)
		i += step
	end
	return ox, oy
end

function GF.datamodel()
	if not RunService:IsRunning() then
		return "Edit"
	end
	return RunService:IsClient() and "Client" or "Server"
end

function GF.path(inst)
	local ok, name = pcall(function()
		return inst:GetFullName()
	end)
	return ok and name or "?"
end

function GF.get(inst, property)
	local ok, value = pcall(function()
		return inst[property]
	end)
	if ok then
		return value
	end
	return nil
end

-- Script source, or nil when this context is not allowed to read it.
function GF.source(inst)
	local src = GF.get(inst, "Source")
	if type(src) == "string" and src ~= "" then
		return src
	end
	local ok, edited = pcall(function()
		return game:GetService("ScriptEditorService"):GetEditorSource(inst)
	end)
	if ok and type(edited) == "string" and edited ~= "" then
		return edited
	end
	return nil
end

GF.ROOTS = { "Workspace", "ReplicatedFirst", "ReplicatedStorage", "ServerScriptService", "ServerStorage", "StarterGui", "StarterPack", "StarterPlayer", "SoundService", "Lighting" }

-- Visit every descendant of the named services, yielding now and then so a
-- large place does not freeze Studio.
function GF.each(rootNames, fn)
	local count = 0
	for _, name in rootNames do
		local ok, service = pcall(function()
			return game:GetService(name)
		end)
		if ok and service then
			for _, inst in service:GetDescendants() do
				count += 1
				if count % 5000 == 0 then
					task.wait()
				end
				fn(inst, name)
			end
		end
	end
	return count
end

-- Result builder. Every tool returns R.finish(): one JSON string shaped like
-- 'tool_result' in schemas/audit_results.json.
function GF.new(tool, mode, config)
	local result = { tool = tool, version = 1, ok = true, datamodel = GF.datamodel(), mode = mode, config = config, metrics = {}, info = {}, findings = {}, series = {}, limitations = {} }
	local R = { result = result }
	function R.metric(key, value, places)
		if type(value) == "number" then
			value = GF.round(value, places or 2)
		end
		result.metrics[key] = value
	end
	function R.info(key, value)
		result.info[key] = value
	end
	function R.finding(f)
		f.confidence = f.confidence or "medium"
		f.basis = f.basis or "measured"
		table.insert(result.findings, f)
	end
	function R.line(name, title, xlabel, ylabel, xs, ys)
		local dx, dy = GF.downsample(xs, ys, 90)
		if #dx > 1 then
			result.series[name] = { kind = "line", title = title, xlabel = xlabel, ylabel = ylabel, x = dx, y = dy }
		end
	end
	function R.hist(name, title, xlabel, values)
		local out = {}
		local step = math.max(1, #values / 300)
		local i = 1
		while math.floor(i + 0.5) <= #values do
			table.insert(out, GF.round(values[math.floor(i + 0.5)], 2) or 0)
			i += step
		end
		if #out > 1 then
			result.series[name] = { kind = "hist", title = title, xlabel = xlabel, values = out }
		end
	end
	function R.timeline(name, title, xlabel, events)
		local out = {}
		for i = 1, math.min(#events, 160) do
			local e = events[i]
			table.insert(out, { t = GF.round(e.t, 3), t2 = e.t2 and GF.round(e.t2, 3) or nil, lane = e.lane, label = e.label })
		end
		if #out > 0 then
			result.series[name] = { kind = "timeline", title = title, xlabel = xlabel, events = out }
		end
	end
	function R.limit(text)
		table.insert(result.limitations, text)
	end
	function R.fail(message)
		result.ok = false
		result.error = message
	end
	function R.finish()
		local ok, json = pcall(function()
			return HttpService:JSONEncode(result)
		end)
		if not ok then
			json = HttpService:JSONEncode({ tool = tool, version = 1, ok = false, error = "could not encode result: " .. tostring(json), metrics = {}, findings = {} })
		end
		if config and config.print then
			print("GAMEFEEL_RESULT " .. json)
		end
		return json
	end
	-- Guard: returns true when the tool may continue in this datamodel.
	function R.requires(...)
		local here = result.datamodel
		for _, wanted in { ... } do
			if wanted == here then
				return true
			end
		end
		R.fail(tool .. " must run in the " .. table.concat({ ... }, " or ") .. " datamodel (start a playtest first); this call ran in " .. here .. ".")
		return false
	end
	return R
end

-- Local player's character once it is fully spawned: character, humanoid, root, player.
function GF.character(timeout)
	local player = game:GetService("Players").LocalPlayer
	if not player then
		return nil
	end
	local started = os.clock()
	while true do
		local character = player.Character
		if character and character.Parent then
			local humanoid = character:FindFirstChildOfClass("Humanoid")
			local root = character:FindFirstChild("HumanoidRootPart")
			if humanoid and root and humanoid.Health > 0 then
				return character, humanoid, root, player
			end
		end
		if os.clock() - started > (timeout or 10) then
			return nil
		end
		task.wait(0.1)
	end
end

-- Recorder lifecycle shared by the tools that observe play over time.
--   action "run":   record for config.duration seconds, then return the result.
--   action "start": begin recording and return at once; play, then call again with
--   action "stop":  to end the recording and get the result.
-- Recording state lives in a BindableFunction inside the running playtest, so
-- nothing is written to the place file.
function GF.record(tool, config, begin)
	local store = game:GetService("ReplicatedStorage")
	local key = "__GameFeel_" .. tool
	local existing = store:FindFirstChild(key)
	local function plain(tbl)
		return HttpService:JSONEncode(tbl)
	end
	if GF.datamodel() == "Edit" then
		return plain({ tool = tool, version = 1, ok = false, error = tool .. " records live play; start a playtest and run it in the Client or Server datamodel.", metrics = {}, findings = {} })
	end
	if config.action == "stop" then
		if not existing then
			return plain({ tool = tool, version = 1, ok = false, error = "no recording in progress; call with action = 'start' first.", metrics = {}, findings = {} })
		end
		local ok, json = pcall(function()
			return existing:Invoke()
		end)
		existing:Destroy()
		if ok then
			return json
		end
		return plain({ tool = tool, version = 1, ok = false, error = "recording failed: " .. tostring(json), metrics = {}, findings = {} })
	end
	if existing then
		pcall(function()
			existing:Invoke()
		end)
		existing:Destroy()
	end
	local finish = begin()
	if type(finish) ~= "function" then
		return finish -- begin() already produced a failure result
	end
	if config.action == "start" then
		local fn = Instance.new("BindableFunction")
		fn.Name = key
		fn.OnInvoke = finish
		fn.Parent = store
		return plain({ tool = tool, version = 1, ok = true, started = true, note = "recording; call again with action = 'stop' to collect the result", metrics = {}, findings = {} })
	end
	task.wait(config.duration or 10)
	return finish()
end
--#endregion

local TOOL = "network_audit"
local ReplicatedStorage = game:GetService("ReplicatedStorage")
local Players = game:GetService("Players")
local ECHO = "__GameFeelEcho"
local here = GF.datamodel()

local function isRemote(inst)
	return inst:IsA("RemoteEvent") or inst:IsA("UnreliableRemoteEvent")
end

-- Rough wire size of a remote argument, enough to tell 20 bytes from 2,000.
local function sizeOf(value, depth)
	local kind = typeof(value)
	if kind == "number" then
		return 9
	elseif kind == "string" then
		return #value + 2
	elseif kind == "boolean" or kind == "nil" then
		return 2
	elseif kind == "Vector3" then
		return 13
	elseif kind == "CFrame" then
		return 25
	elseif kind == "Instance" then
		return 5
	elseif kind == "table" then
		if depth > 6 then
			return 8
		end
		local total = 2
		for key, item in value do
			total += sizeOf(key, depth + 1) + sizeOf(item, depth + 1)
		end
		return total
	end
	return 12
end

if CONFIG.mode == "static" then
	local R = GF.new(TOOL, "static", CONFIG)
	local counts = { RemoteEvent = 0, UnreliableRemoteEvent = 0, RemoteFunction = 0 }
	local names, odd = {}, {}
	GF.each(GF.ROOTS, function(inst, rootName)
		if counts[inst.ClassName] ~= nil then
			counts[inst.ClassName] += 1
			if #names < 60 then
				table.insert(names, inst.ClassName .. " " .. GF.path(inst))
			end
			if rootName ~= "ReplicatedStorage" and rootName ~= "Workspace" and rootName ~= "StarterGui" and rootName ~= "StarterPack" and rootName ~= "StarterPlayer" and #odd < 8 then
				table.insert(odd, GF.path(inst))
			end
		end
	end)
	R.metric("remote_events", counts.RemoteEvent)
	R.metric("unreliable_remote_events", counts.UnreliableRemoteEvent)
	R.metric("remote_functions", counts.RemoteFunction)
	local authority = GF.get(workspace, "AuthorityMode")
	R.metric("authority_mode", authority and authority.Name or nil)
	R.metric("streaming_enabled", GF.get(workspace, "StreamingEnabled"))
	R.info("remotes", names)
	if #odd > 0 then
		R.info("remotes_not_reachable_by_clients", odd)
	end
	if counts.RemoteFunction > 0 and counts.RemoteEvent == 0 then
		R.finding({
			id = "REMOTE_FUNCTIONS_ONLY",
			category = "network",
			severity = "minor",
			basis = "static",
			confidence = "low",
			title = "All client-server calls use RemoteFunctions",
			detail = "InvokeServer blocks the calling thread for a full round trip. Used for gameplay actions it puts the player's ping in front of every response.",
			evidence = counts.RemoteFunction .. " RemoteFunctions, 0 RemoteEvents",
			fix = "Use RemoteEvents for actions (fire, respond locally, reconcile on the reply); keep RemoteFunctions for data requests where waiting is acceptable.",
			effort = "M",
		})
	end
	R.limit("Static listing only. Run mode = 'traffic' during play for message rates, and the echo modes for round-trip time.")
	return R.finish()
end

if CONFIG.mode == "echo_install" or CONFIG.mode == "echo_remove" then
	local R = GF.new(TOOL, CONFIG.mode, CONFIG)
	if not R.requires("Server") then
		return R.finish()
	end
	local existing = ReplicatedStorage:FindFirstChild(ECHO)
	if existing then
		existing:Destroy()
	end
	if CONFIG.mode == "echo_install" then
		local remote = Instance.new("RemoteEvent")
		remote.Name = ECHO
		remote.OnServerEvent:Connect(function(player, id)
			if type(id) == "number" then
				remote:FireClient(player, id)
			end
		end)
		remote.Parent = ReplicatedStorage
		R.metric("echo_installed", true)
	else
		R.metric("echo_installed", false)
	end
	return R.finish()
end

if CONFIG.mode == "echo_measure" then
	local R = GF.new(TOOL, "echo_measure", CONFIG)
	if not R.requires("Client") then
		return R.finish()
	end
	local remote = ReplicatedStorage:WaitForChild(ECHO, 3)
	if not remote then
		R.fail("Echo remote not found. Run mode = 'echo_install' in the Server datamodel first.")
		return R.finish()
	end
	local sent, trips = {}, {}
	local connection = remote.OnClientEvent:Connect(function(id)
		if sent[id] then
			table.insert(trips, (os.clock() - sent[id]) * 1000)
			sent[id] = nil
		end
	end)
	for id = 1, CONFIG.echoCount do
		sent[id] = os.clock()
		remote:FireServer(id)
		task.wait(0.1)
	end
	task.wait(1)
	connection:Disconnect()
	local lost = 0
	for _ in sent do
		lost += 1
	end
	local s = GF.stats(trips)
	if s then
		R.metric("remote_rtt_ms_p50", s.median, 1)
		R.metric("remote_rtt_ms_p95", s.p95, 1)
		R.metric("remote_rtt_ms_stdev", s.stdev, 1)
		R.hist("remote_rtt", "Remote round trip (client clock)", "milliseconds", trips)
	end
	R.metric("echo_sent", CONFIG.echoCount)
	R.metric("echo_lost", lost)
	local okPing, ping = pcall(function()
		return Players.LocalPlayer:GetNetworkPing() * 1000
	end)
	if okPing then
		R.metric("ping_ms", ping, 1)
	end
	R.limit("Round trip includes one server frame of processing, so it is the realistic floor for a server-confirmed action. Measured under whatever network conditions Studio was set to at the time; state them.")
	return R.finish()
end

if CONFIG.mode ~= "traffic" then
	local R = GF.new(TOOL, CONFIG.mode, CONFIG)
	R.fail("Unknown mode '" .. tostring(CONFIG.mode) .. "'. Use static, traffic, echo_install, echo_measure or echo_remove.")
	return R.finish()
end

local function begin()
	local R = GF.new(TOOL, "traffic", CONFIG)
	if not R.requires("Client", "Server") then
		return R.finish()
	end
	local isServer = here == "Server"
	local stats, connections = {}, {}
	local t0 = os.clock()
	local hooked = 0
	local function hook(inst)
		if not isRemote(inst) or hooked >= 500 or inst.Name == ECHO then
			return
		end
		hooked += 1
		local entry = { path = GF.path(inst), unreliable = inst:IsA("UnreliableRemoteEvent"), count = 0, bytes = 0, perSecond = {}, senders = {} }
		stats[inst] = entry
		local function record(sender, ...)
			entry.count += 1
			local bytes = 0
			for index = 1, select("#", ...) do
				bytes += sizeOf((select(index, ...)), 0)
			end
			entry.bytes += bytes
			local second = math.floor(os.clock() - t0)
			entry.perSecond[second] = (entry.perSecond[second] or 0) + 1
			if sender then
				entry.senders[sender] = (entry.senders[sender] or 0) + 1
			end
		end
		if isServer then
			table.insert(connections, inst.OnServerEvent:Connect(function(player, ...)
				record(player, ...)
			end))
		else
			table.insert(connections, inst.OnClientEvent:Connect(function(...)
				record(nil, ...)
			end))
		end
	end
	for _, root in { ReplicatedStorage, workspace } do
		for index, inst in root:GetDescendants() do
			if index % 5000 == 0 then
				task.wait()
			end
			hook(inst)
		end
		table.insert(connections, root.DescendantAdded:Connect(hook))
	end
	local Stats = game:GetService("Stats")
	local sendSamples, receiveSamples = {}, {}
	local accumulator = 0
	table.insert(connections, RunService.Heartbeat:Connect(function(dt)
		accumulator += dt
		if accumulator >= 0.5 then
			accumulator = 0
			local send, receive = GF.get(Stats, "DataSendKbps"), GF.get(Stats, "DataReceiveKbps")
			if type(send) == "number" then
				table.insert(sendSamples, send)
			end
			if type(receive) == "number" then
				table.insert(receiveSamples, receive)
			end
		end
	end))

	return function()
		for _, connection in connections do
			connection:Disconnect()
		end
		local elapsed = math.max(0.5, os.clock() - t0)
		local players = math.max(1, #Players:GetPlayers())
		local rows, total = {}, 0
		for _, entry in stats do
			if entry.count > 0 then
				total += entry.count
				local peak, senders = 0, 0
				for _, count in entry.perSecond do
					peak = math.max(peak, count)
				end
				for _ in entry.senders do
					senders += 1
				end
				local divisor = isServer and math.max(1, senders) or 1
				table.insert(rows, { path = entry.path, unreliable = entry.unreliable, messages = entry.count, per_s = GF.round(entry.count / elapsed, 1), per_s_per_player = GF.round(entry.count / elapsed / divisor, 1), peak_per_s = peak, avg_bytes = math.floor(entry.bytes / entry.count), senders = senders })
			end
		end
		table.sort(rows, function(a, b)
			return a.messages > b.messages
		end)
		R.metric("remotes_hooked", hooked)
		R.metric("remotes_active", #rows)
		R.metric("recorded_s", elapsed)
		R.metric("players", players)
		R.metric(isServer and "events_per_s_client_to_server" or "events_per_s_server_to_client", total / elapsed, 1)
		if rows[1] then
			R.metric("busiest_remote_events_per_s", rows[1].per_s_per_player, 1)
			R.metric("busiest_remote", rows[1].path)
		end
		local send, receive = GF.stats(sendSamples), GF.stats(receiveSamples)
		if send then
			R.metric("data_send_kbps", send.mean, 1)
		end
		if receive then
			R.metric("data_receive_kbps", receive.mean, 1)
		end
		if isServer then
			local pings = {}
			for _, player in Players:GetPlayers() do
				local ok, ping = pcall(function()
					return player:GetNetworkPing() * 1000
				end)
				if ok and type(ping) == "number" then
					table.insert(pings, ping)
				end
			end
			local pingStats = GF.stats(pings)
			if pingStats then
				R.metric("ping_ms", pingStats.mean, 1)
			end
		else
			local ok, ping = pcall(function()
				return Players.LocalPlayer:GetNetworkPing() * 1000
			end)
			if ok then
				R.metric("ping_ms", ping, 1)
			end
		end
		R.info("remotes_by_traffic", { table.unpack(rows, 1, math.min(#rows, 15)) })

		for index = 1, math.min(#rows, 5) do
			local row = rows[index]
			if row.per_s_per_player > CONFIG.spamPerSecond / 2 then
				R.finding({
					id = isServer and "REMOTE_SPAM" or "SERVER_BROADCAST_SPAM",
					category = "network",
					severity = row.per_s_per_player > CONFIG.spamPerSecond and "major" or "minor",
					confidence = "high",
					title = string.format("%s carries %.0f messages per second%s", row.path, row.per_s_per_player, isServer and " per player" or " to each client"),
					detail = "At this rate the remote is being fired from a per-frame loop. It scales with player count and frame rate, competes with everything else for bandwidth, and on reliable remotes a single lost packet delays all later messages.",
					evidence = string.format("%d messages in %.0f s, peak %d in one second, about %d bytes each, %s", row.messages, elapsed, row.peak_per_s, row.avg_bytes, row.unreliable and "unreliable" or "reliable"),
					system = row.path,
					fix = "Send at a fixed 10 to 20 Hz and only when the value changed; use UnreliableRemoteEvent for continuous state; let clients interpolate between updates.",
					effort = "S",
				})
			end
			if row.unreliable and row.avg_bytes > 900 then
				R.finding({
					id = "UNRELIABLE_PAYLOAD_TOO_LARGE",
					category = "network",
					severity = "major",
					confidence = "medium",
					title = row.path .. " sends about " .. row.avg_bytes .. " bytes per message on an unreliable remote",
					detail = "UnreliableRemoteEvent drops payloads over 1,000 bytes, so these messages may be silently lost.",
					evidence = "estimated average payload " .. row.avg_bytes .. " bytes",
					system = row.path,
					fix = "Send smaller deltas or split the data; keep unreliable payloads well under 900 bytes.",
					effort = "M",
				})
			end
		end

		R.limit(isServer and "Server side: counts client-to-server messages only." or "Client side: counts server-to-client messages for this one client only.")
		R.limit("Payload sizes are rough estimates from argument types. " .. players .. " player(s) were connected; traffic in a full server will be higher.")
		R.limit("Listening adds a second handler to each remote for the length of the recording. Remotes created outside ReplicatedStorage and Workspace are not seen.")
		R.limit("Remote-player interpolation and what other clients see need a second client; a single-client Studio session cannot show them.")
		return R.finish()
	end
end

return GF.record(TOOL, CONFIG, begin)
