--#region watch
-- Feedback watcher. Source of truth: scripts/_watch.luau (copied in by
-- sync_embeds.py). Timestamps every perceivable local response it can see:
-- animations starting, sounds starting, effect instances appearing or being
-- switched on, GUI objects appearing, and remotes arriving from the server.
-- It cannot see ParticleEmitter:Emit() calls or tweens of existing GUI, so a
-- "no feedback" result needs a visual check before it is reported.
function GF.watch(character, player, options)
	options = options or {}
	local W = { anim = {}, sound = {}, vfx = {}, gui = {}, remote = {}, tracks = {} }
	local connections = {}
	local hooked = 0
	local FX = { ParticleEmitter = true, Beam = true, Trail = true, Highlight = true, Explosion = true, PointLight = true, SpotLight = true, SurfaceLight = true, BillboardGui = true, Sparkles = true, Fire = true, Smoke = true }
	local TOGGLED = { ParticleEmitter = true, Beam = true, Trail = true, Highlight = true, PointLight = true, SpotLight = true }

	local function push(list, label)
		if #list < 3000 then
			table.insert(list, { t = os.clock(), label = label })
		end
	end
	local function connect(signal, fn)
		table.insert(connections, signal:Connect(fn))
	end
	-- Sound.Played does not fire when Play() restarts a sound that is still
	-- playing, so playing sounds are polled: a non-looped sound whose
	-- TimePosition moves backwards was restarted.
	local playing = {}
	connect(game:GetService("RunService").Heartbeat, function()
		for sound, last in playing do
			if not sound.IsPlaying then
				playing[sound] = nil
			else
				local position = sound.TimePosition
				if position < last - 0.001 and not sound.Looped then
					push(W.sound, sound.SoundId)
				end
				playing[sound] = position
			end
		end
	end)
	local function hook(inst)
		if hooked >= 4000 then
			return
		end
		if inst:IsA("Sound") then
			hooked += 1
			connect(inst.Played, function()
				push(W.sound, inst.SoundId)
				playing[inst] = 0
			end)
		elseif TOGGLED[inst.ClassName] then
			hooked += 1
			connect(inst:GetPropertyChangedSignal("Enabled"), function()
				if inst.Enabled then
					push(W.vfx, inst.ClassName .. " " .. inst.Name)
				end
			end)
		end
	end
	local function added(inst)
		if inst:IsA("Sound") then
			hook(inst)
			if inst.IsPlaying then
				push(W.sound, inst.SoundId)
			end
		elseif FX[inst.ClassName] then
			push(W.vfx, inst.ClassName .. " " .. inst.Name)
			hook(inst)
		end
	end

	local humanoid = character and character:FindFirstChildOfClass("Humanoid")
	local animator = humanoid and humanoid:FindFirstChildOfClass("Animator")
	if animator then
		connect(animator.AnimationPlayed, function(track)
			local id = track.Animation and track.Animation.AnimationId or "?"
			push(W.anim, id)
			if #W.tracks < 400 then
				table.insert(W.tracks, { t = os.clock(), track = track, id = id, name = track.Name })
			end
		end)
	end

	local roots = { workspace, game:GetService("SoundService") }
	local playerGui = player and player:FindFirstChildOfClass("PlayerGui")
	for _, root in roots do
		for index, inst in root:GetDescendants() do
			if index % 5000 == 0 then
				task.wait()
			end
			hook(inst)
		end
		connect(root.DescendantAdded, added)
	end
	if playerGui then
		for _, inst in playerGui:GetDescendants() do
			hook(inst)
		end
		connect(playerGui.DescendantAdded, function(inst)
			if inst:IsA("Sound") then
				added(inst)
			elseif inst:IsA("GuiObject") or inst:IsA("LayerCollector") then
				push(W.gui, inst.ClassName .. " " .. inst.Name)
			end
		end)
	end
	if options.remotes then
		local count = 0
		for _, inst in game:GetService("ReplicatedStorage"):GetDescendants() do
			if (inst:IsA("RemoteEvent") or inst:IsA("UnreliableRemoteEvent")) and count < 300 and string.sub(inst.Name, 1, 10) ~= "__GameFeel" then
				count += 1
				connect(inst.OnClientEvent, function()
					push(W.remote, inst.Name)
				end)
			end
		end
	end

	function W.stop()
		for _, connection in connections do
			connection:Disconnect()
		end
		table.clear(connections)
	end
	-- First event in list at or after t0 and before t0 + window.
	function W.first(list, t0, window)
		for _, event in list do
			if event.t >= t0 then
				if event.t - t0 <= window then
					return event
				end
				return nil
			end
		end
		return nil
	end
	-- Earliest local (non-network) response after t0: event, channel name.
	function W.firstLocal(t0, window)
		local best, channel
		for _, name in { "anim", "sound", "vfx", "gui" } do
			local event = W.first(W[name], t0, window)
			if event and (not best or event.t < best.t) then
				best, channel = event, name
			end
		end
		return best, channel
	end
	return W
end
--#endregion
