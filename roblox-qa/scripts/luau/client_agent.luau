-- client_agent: runs on each test client. Stays inert until the server driver activates the
-- kit's RemoteEvent, then executes commands sent by the server-side test runner: fire remotes
-- from a real client, reset or leave, and report client-side errors and GUI state.
return function(import)
	local U = import("util")
	local Monitor = import("runtime_monitor")
	local UIAudit = import("ui_audit")
	local Players = game:GetService("Players")
	local ReplicatedStorage = game:GetService("ReplicatedStorage")
	local M = {}

	local function guiSnapshot(player)
		local pg = player:FindFirstChildOfClass("PlayerGui")
		local out = { screenGuis = {}, total = 0 }
		if not pg then
			return out
		end
		for _, g in pg:GetChildren() do
			if g:IsA("ScreenGui") then
				local e = out.screenGuis[g.Name]
				if not e then
					e = { count = 0, enabled = 0, descendants = 0 }
					out.screenGuis[g.Name] = e
				end
				e.count += 1
				e.enabled += g.Enabled and 1 or 0
				e.descendants += #g:GetDescendants()
				out.total += 1
			end
		end
		return out
	end

	local ops = {}

	function ops.fire(player, p)
		local remote = U.resolve(p.path)
		if not remote then
			return { fired = 0, error = "remote not found on client: " .. tostring(p.path) }
		end
		local args, n = U.decodeArgs(p.args or {}, player)
		local count = p.count or 1
		for _ = 1, count do
			remote:FireServer(table.unpack(args, 1, n))
		end
		return { fired = count }
	end

	function ops.invoke(player, p)
		local remote = U.resolve(p.path)
		if not remote then
			return { error = "remote not found on client: " .. tostring(p.path) }
		end
		local args, n = U.decodeArgs(p.args or {}, player)
		local count = p.count or 1
		local results, pending = {}, count
		for i = 1, count do
			task.spawn(function()
				local packed = table.pack(pcall(remote.InvokeServer, remote, table.unpack(args, 1, n)))
				results[i] = { ok = packed[1], returned = U.sanitize({ table.unpack(packed, 2, packed.n) }) }
				pending -= 1
			end)
		end
		local t0 = os.clock()
		while pending > 0 and os.clock() - t0 < (p.timeout or 5) do
			task.wait()
		end
		return { results = results, timedOut = pending > 0 and pending or nil }
	end

	function ops.reset(player)
		local char = player.Character
		local hum = char and char:FindFirstChildOfClass("Humanoid")
		if hum then
			hum.Health = 0
			return { ok = true }
		end
		return { ok = false, error = "no humanoid" }
	end

	function ops.gui(player)
		return guiSnapshot(player)
	end

	function ops.uiAudit(player)
		local pg = player:FindFirstChildOfClass("PlayerGui")
		local roots = {}
		for _, g in pg:GetChildren() do
			if g:IsA("ScreenGui") and g.Name ~= "Chat" and g.Name ~= "BubbleChat" and g.Name ~= "Freecam" then
				table.insert(roots, g)
			end
		end
		local UIS = game:GetService("UserInputService")
		local vp = workspace.CurrentCamera.ViewportSize
		return { viewport = { vp.X, vp.Y }, touch = UIS.TouchEnabled,
			issues = UIAudit.analyze(roots, { viewport = vp, touch = UIS.TouchEnabled, device = "playtest client" }) }
	end

	function ops.logs(_, p)
		return { counts = Monitor.counts(p.mark), entries = Monitor.summary(p.mark), mark = Monitor.mark() }
	end

	function ops.info(player)
		local UIS = game:GetService("UserInputService")
		local char = player.Character
		return {
			touch = UIS.TouchEnabled, keyboard = UIS.KeyboardEnabled, gamepad = UIS.GamepadEnabled,
			hasCharacter = char ~= nil and char.Parent ~= nil,
			characterCount = (function()
				local n = 0
				for _, m in workspace:GetDescendants() do
					if m:IsA("Model") and m.Name == player.Name and m:FindFirstChildOfClass("Humanoid") then
						n += 1
					end
				end
				return n
			end)(),
		}
	end

	function ops.leave()
		local STS = game:GetService("StudioTestService")
		local ok, can = pcall(STS.CanLeaveTest, STS)
		if ok and can then
			task.delay(0.1, function()
				pcall(STS.LeaveTest, STS)
			end)
			return { leaving = true }
		end
		return { leaving = false, error = "CanLeaveTest returned " .. tostring(can) }
	end

	function M.start()
		local player = Players.LocalPlayer
		local net = ReplicatedStorage:WaitForChild(U.NET, 60)
		if not net then
			return
		end
		if not net:GetAttribute("Active") then
			net:GetAttributeChangedSignal("Active"):Wait()
		end
		Monitor.start()
		net.OnClientEvent:Connect(function(id, op, payload)
			local handler = ops[op]
			local ok, result
			if handler then
				ok, result = pcall(handler, player, payload or {})
			else
				ok, result = false, "unknown op " .. tostring(op)
			end
			net:FireServer(id, ok, ok and result or tostring(result))
		end)
		net:FireServer("ready")
	end

	return M
end
