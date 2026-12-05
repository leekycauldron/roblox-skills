--!nonstrict
-- Network audit.
--
--   census()    static list of remotes and where they live
--   startTap()  temporary listeners that count remote traffic arriving in
--               this context, with application-level payload size estimates
--
-- What the tap can and cannot see:
--   * On the server it counts client -> server events (OnServerEvent).
--   * On a client it counts server -> client events (OnClientEvent).
--   * It never sees the sending side, so FireAllClients fan-out is measured by
--     tapping a client and multiplying by player count (an estimate).
--   * RemoteFunctions cannot be tapped without replacing their callback, so
--     they are listed but not counted.
--   * Byte figures are ESTIMATES from argument types. Roblox exposes no
--     per-remote byte counts. Stats.DataSendKbps / DataReceiveKbps are the
--     measured totals for the whole connection and are reported alongside.
--   * Start the tap only after the game has finished initialising: a remote
--     with no listener queues events for its first listener, and the tap must
--     not be that first listener.

local Players = game:GetService("Players")
local RunService = game:GetService("RunService")
local Stats = game:GetService("Stats")

local Util = require(script.Parent.Util)

local NetworkAudit = {}

local REMOTE_CLASSES = { RemoteEvent = true, UnreliableRemoteEvent = true, RemoteFunction = true }

local function remoteRoots(): { Instance }
	local roots = {}
	for _, name in { "ReplicatedStorage", "Workspace", "ReplicatedFirst", "StarterGui", "StarterPack", "StarterPlayer", "Players", "Lighting" } do
		local svc = Util.service(name)
		if svc then
			table.insert(roots, svc)
		end
	end
	return roots
end

function NetworkAudit.census(args)
	args = args or {}
	local counts = { RemoteEvent = 0, UnreliableRemoteEvent = 0, RemoteFunction = 0 }
	local byContainer = {}
	local list = {}
	local inWorkspace = 0
	Util.forEachDescendant(remoteRoots(), function(inst)
		local cn = inst.ClassName
		if REMOTE_CLASSES[cn] and not Util.isPerfKit(inst) then
			counts[cn] += 1
			local parent = inst.Parent
			local key = Util.path(parent)
			byContainer[key] = (byContainer[key] or 0) + 1
			if inst:IsDescendantOf(workspace) then
				inWorkspace += 1
			end
			if #list < (args.limit or 300) then
				table.insert(list, { path = Util.path(inst), class = cn })
			end
		end
	end)
	local total = counts.RemoteEvent + counts.UnreliableRemoteEvent + counts.RemoteFunction
	local findings = {}
	if counts.RemoteFunction > 0 then
		table.insert(findings, {
			id = "network.remotefunctions",
			severity = "low",
			title = string.format("%d RemoteFunctions", counts.RemoteFunction),
			detail = "A server that calls InvokeClient waits on the client and can hang or error if the client never answers. Client-to-server invokes also hold a thread per call.",
			fix = "Never InvokeClient from the server. Prefer RemoteEvents with explicit replies for anything frequent.",
			provenance = Util.Provenance.Static,
		})
	end
	if inWorkspace > 20 then
		table.insert(findings, {
			id = "network.remotes_in_workspace",
			severity = "low",
			title = string.format("%d remotes live under Workspace", inWorkspace),
			detail = "Usually one remote per object (per NPC, per door). They replicate with the object and stream in and out with it.",
			fix = "Use one shared remote with the object as an argument.",
			provenance = Util.Provenance.Static,
		})
	end
	return {
		schema = "perfkit.network_census/1",
		context = Util.contextName(),
		total = total,
		counts = counts,
		byContainer = Util.top(byContainer, 15, "path", "remotes"),
		remotes = list,
		findings = findings,
		provenance = Util.Provenance.Static,
	}
end

local Tap = {}
Tap.__index = Tap

local DEFAULTS = {
	callsPerSecHigh = 30, -- calls to one remote in its busiest second
	callsPerSecMedium = 15,
	payloadLarge = 900, -- estimated bytes; UnreliableRemoteEvent drops above ~1000
	bytesPerSecHigh = 8000, -- estimated, one remote
}

function NetworkAudit.startTap(args)
	args = args or {}
	local isClient = RunService:IsClient()
	local self = setmetatable({
		args = args,
		isClient = isClient,
		th = setmetatable(args.thresholds or {}, { __index = DEFAULTS }),
		remotes = {},
		conns = {},
		untappable = 0,
		t0 = os.clock(),
		overheadS = 0,
		kbpsSend = {},
		kbpsRecv = {},
	}, Tap)

	local function attach(inst: Instance)
		local cn = inst.ClassName
		if cn == "RemoteFunction" then
			self.untappable += 1
			return
		end
		if (cn ~= "RemoteEvent" and cn ~= "UnreliableRemoteEvent") or Util.isPerfKit(inst) or self.remotes[inst] then
			return
		end
		local rec = { path = Util.path(inst), class = cn, calls = 0, bytes = 0, maxBytes = 0, senders = {}, maxPerSecond = 0, _bucket = 0, _bucketCount = 0 }
		self.remotes[inst] = rec
		local function record(sender, ...)
			local c0 = os.clock()
			rec.calls += 1
			local size = Util.estimateArgsSize(...)
			rec.bytes += size
			if size > rec.maxBytes then
				rec.maxBytes = size
			end
			if sender then
				rec.senders[sender] = (rec.senders[sender] or 0) + 1
			end
			local bucket = math.floor(c0)
			if bucket ~= rec._bucket then
				rec._bucket = bucket
				rec._bucketCount = 0
			end
			rec._bucketCount += 1
			if rec._bucketCount > rec.maxPerSecond then
				rec.maxPerSecond = rec._bucketCount
			end
			self.overheadS += os.clock() - c0
		end
		local ok, conn = pcall(function()
			if isClient then
				return (inst :: any).OnClientEvent:Connect(function(...)
					record(nil, ...)
				end)
			end
			return (inst :: any).OnServerEvent:Connect(function(player, ...)
				record(player.UserId, ...)
			end)
		end)
		if ok then
			table.insert(self.conns, conn)
		end
	end

	for _, root in remoteRoots() do
		for _, inst in root:GetDescendants() do
			attach(inst)
		end
		table.insert(self.conns, root.DescendantAdded:Connect(attach))
	end

	-- Measured whole-connection throughput, sampled once a second.
	self._sampler = task.spawn(function()
		while true do
			local send, okS = Util.safeGet(Stats, "DataSendKbps")
			local recv, okR = Util.safeGet(Stats, "DataReceiveKbps")
			if okS then
				table.insert(self.kbpsSend, send)
			end
			if okR then
				table.insert(self.kbpsRecv, recv)
			end
			task.wait(1)
		end
	end)
	return self
end

function Tap:stop()
	local duration = math.max(os.clock() - self.t0, 0.001)
	for _, c in self.conns do
		c:Disconnect()
	end
	table.clear(self.conns)
	task.cancel(self._sampler)

	local th = self.th
	local players = math.max(#Players:GetPlayers(), 1)
	local list, findings = {}, {}
	local totalCalls, totalBytes, tapped = 0, 0, 0
	for _, rec in self.remotes do
		tapped += 1
		if rec.calls > 0 then
			totalCalls += rec.calls
			totalBytes += rec.bytes
			local senders = 0
			local busiest = 0
			for _, n in rec.senders do
				senders += 1
				busiest = math.max(busiest, n)
			end
			local perSec = rec.calls / duration
			local perSender = if senders > 0 then busiest / duration else perSec
			local entry = {
				path = rec.path,
				class = rec.class,
				calls = rec.calls,
				callsPerSec = Util.round(perSec, 2),
				peakCallsInOneSecond = rec.maxPerSecond,
				senders = if self.isClient then nil else senders,
				busiestSenderCallsPerSec = if self.isClient then nil else Util.round(perSender, 2),
				estBytes = rec.bytes,
				estBytesPerSec = Util.round(rec.bytes / duration, 1),
				estMeanPayload = Util.round(rec.bytes / rec.calls, 1),
				estMaxPayload = rec.maxBytes,
			}
			table.insert(list, entry)

			-- Bursts matter more than the window average: judge the busiest second.
			local rate = rec.maxPerSecond
			if rate >= th.callsPerSecMedium then
				table.insert(findings, {
					id = "network.remote_rate",
					severity = if rate >= th.callsPerSecHigh then "high" else "medium",
					title = string.format(
						"%s peaks at %d calls in one second%s",
						rec.path,
						rate,
						if self.isClient then " to this client" else string.format(" (%d sender(s))", senders)
					),
					detail = string.format(
						"%d calls in %.1f s, estimated %.0f B/s (estimate). %s",
						rec.calls,
						duration,
						rec.bytes / duration,
						if self.isClient
							then string.format("If every client receives the same, server send for this remote scales by player count (x%d now).", players)
							else "Server cost and bandwidth scale with player count."
					),
					fix = "Send on change instead of on a timer, batch several updates into one event, lower the rate for distant or unimportant targets, and use UnreliableRemoteEvent for cosmetic or continuously-superseded data. Keep gameplay-critical events reliable and validated on the server.",
					provenance = Util.Provenance.Measured,
					instances = { rec.path },
				})
			end
			if rec.maxBytes >= th.payloadLarge then
				table.insert(findings, {
					id = "network.payload_size",
					severity = if rec.class == "UnreliableRemoteEvent" then "high" else "medium",
					title = string.format("%s sends payloads of ~%d bytes", rec.path, rec.maxBytes),
					detail = if rec.class == "UnreliableRemoteEvent"
						then "Estimated size is near or above the UnreliableRemoteEvent limit; oversized unreliable events are dropped."
						else "Large payloads sent repeatedly usually mean whole tables are resent instead of what changed. Size is an application-level estimate.",
					fix = "Send deltas, strip fields the receiver already has, and pack numeric data into a buffer.",
					provenance = Util.Provenance.Estimate,
					instances = { rec.path },
				})
			end
		end
	end
	table.sort(list, function(a, b)
		return a.estBytesPerSec > b.estBytesPerSec
	end)
	local top = self.args.top or 25
	for i = #list, top + 1, -1 do
		list[i] = nil
	end

	local function kbps(values)
		if #values == 0 then
			return nil
		end
		local s = Util.summarize(values)
		return { mean = Util.round(s.mean, 2), max = Util.round(s.max, 2), samples = s.n }
	end

	return {
		schema = "perfkit.network_tap/1",
		context = if self.isClient then "client" else "server",
		direction = if self.isClient then "server -> this client" else "clients -> server",
		durationS = Util.round(duration, 2),
		players = #Players:GetPlayers(),
		remotesTapped = tapped,
		remoteFunctionsNotTapped = self.untappable,
		totalCalls = totalCalls,
		callsPerSec = Util.round(totalCalls / duration, 2),
		estBytesPerSec = Util.round(totalBytes / duration, 1),
		measuredConnection = {
			DataSendKbps = kbps(self.kbpsSend),
			DataReceiveKbps = kbps(self.kbpsRecv),
			note = "engine totals for the whole connection (all replication, not only remotes); on the server these sum all clients",
			provenance = Util.Provenance.Measured,
		},
		remotes = list,
		findings = findings,
		overheadMs = Util.round(self.overheadS * 1000, 3),
		byteFiguresAre = "application-level estimates from argument types, not wire bytes",
		provenance = Util.Provenance.Measured,
	}
end

return NetworkAudit
