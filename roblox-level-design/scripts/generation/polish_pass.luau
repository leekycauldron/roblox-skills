--!rld polish_pass: WRITES to the place (needs authorization). Art pass over a built map without changing gameplay collision.
--#include ../studio/common.luau
-- Config: map ("Workspace.Map.<Name>"), theme (table from templates/themes/*.json), lighting (true), trims (true),
--         dry_run (false): report what would change without changing it.
-- Guarantee: only Color/Material/Reflectance of gameplay parts are edited; every part it ADDS is non-colliding
-- (CanCollide, CanQuery, CanTouch = false) inside <map>.Decor. The collision signature is compared before and after.
local ChangeHistoryService = game:GetService("ChangeHistoryService")
local Lighting = game:GetService("Lighting")

local map = RLD.resolve(RLD.cfg("map", ""))
if not map then
	error("map not found: set map = 'Workspace.<...>.<MapName>'")
end
local theme = RLD.cfg("theme", nil)
if not theme then
	error("no theme: pass one of templates/themes/*.json as config.theme")
end
local dry = RLD.cfg("dry_run", false)
local tagId = "polish:" .. (theme.name or "theme")

local function signature()
	local n, sx, sy, sz, vol = 0, 0, 0, 0, 0
	for _, d in map:GetDescendants() do
		if d:IsA("BasePart") and d.CanCollide then
			n += 1
			sx += d.Position.X
			sy += d.Position.Y
			sz += d.Position.Z
			vol += d.Size.X * d.Size.Y * d.Size.Z
		end
	end
	return { parts = n, sum = { RLD.round(sx, 1), RLD.round(sy, 1), RLD.round(sz, 1) }, volume = RLD.round(vol, 0) }
end

local function rgb(c)
	return Color3.fromRGB(c[1], c[2], c[3])
end

local before = signature()
local recording
if not dry then
	pcall(function()
		recording = ChangeHistoryService:TryBeginRecording("RLD polish " .. map.Name)
	end)
end
local stats = { recoloured = 0, trims = 0, lights = 0, lighting_changed = {}, skipped_kinds = {} }

local ok, err = pcall(function()
	local decor = map:FindFirstChild("Decor")
	if not decor and not dry then
		decor = Instance.new("Folder")
		decor.Name = "Decor"
		decor.Parent = map
	end
	-- remove the previous polish output of this tool (never anything else)
	if decor and not dry then
		for _, d in decor:GetDescendants() do
			if d:GetAttribute("RLD_Polish") ~= nil then
				d:Destroy()
			end
		end
	end
	local trimFolder
	if not dry then
		trimFolder = Instance.new("Folder")
		trimFolder.Name = "Trims_" .. (theme.name or "theme")
		trimFolder:SetAttribute("RLD_Polish", tagId)
		trimFolder:SetAttribute("RLD_Generated", tagId)
		trimFolder.Parent = decor
	end
	local surfaces = theme.surfaces or {}
	local teamTint = theme.team_tints or {}
	local count = 0
	for _, p in map:GetDescendants() do
		count += 1
		if count % 500 == 0 then
			task.wait()
		end
		if p:IsA("BasePart") and p:GetAttribute("RLD_Polish") == nil and not p:IsA("SpawnLocation") then
			local kind = p:GetAttribute("RLD_Kind")
			local rule = kind and surfaces[kind]
			if rule then
				if not dry then
					if rule.material and Enum.Material[rule.material] then
						p.Material = Enum.Material[rule.material]
					end
					if rule.color then
						local c = rgb(rule.color)
						-- deterministic value variation so repeated pieces do not look stamped
						if rule.variation then
							local h = (math.floor(p.Position.X) * 73856093 + math.floor(p.Position.Z) * 19349663) % 1000 / 1000
							local k = 1 + (h - 0.5) * 2 * rule.variation
							c = Color3.new(math.clamp(c.R * k, 0, 1), math.clamp(c.G * k, 0, 1), math.clamp(c.B * k, 0, 1))
						end
						p.Color = c
					end
					if rule.reflectance then
						p.Reflectance = rule.reflectance
					end
				end
				stats.recoloured += 1
				-- trims: caps and base strips give walls a silhouette and a ground line; all non-colliding
				if RLD.cfg("trims", true) and rule.trim and p.CanCollide and math.abs(p.CFrame.UpVector.Y) > 0.99 and p.Size.Y >= 6 then
					local long = math.max(p.Size.X, p.Size.Z)
					if long >= 6 then
						for _, spec in rule.trim do
							local h = spec.height or 0.6
							local grow = spec.overhang or 0.4
							local y = (spec.at == "top") and (p.Size.Y / 2 + h / 2 - (spec.inset or 0)) or (-p.Size.Y / 2 + h / 2)
							if not dry then
								local t = Instance.new("Part")
								t.Name = "Trim_" .. (spec.at or "base")
								t.Size = Vector3.new(p.Size.X + grow, h, p.Size.Z + grow)
								t.CFrame = p.CFrame * CFrame.new(0, y, 0)
								t.Anchored = true
								t.CanCollide = false
								t.CanQuery = false
								t.CanTouch = false
								t.CastShadow = false
								t.Material = (spec.material and Enum.Material[spec.material]) or Enum.Material.Metal
								t.Color = rgb(spec.color or { 40, 44, 52 })
								if spec.emissive then
									t.Material = Enum.Material.Neon
								end
								t:AddTag("MapDecor")
								t:SetAttribute("RLD_Polish", tagId)
								t:SetAttribute("RLD_Generated", tagId)
								t.Parent = trimFolder
							end
							stats.trims += 1
						end
					end
				end
			elseif kind then
				stats.skipped_kinds[kind] = (stats.skipped_kinds[kind] or 0) + 1
			end
			local team = p:GetAttribute("Team") or (p.Parent and p.Parent:GetAttribute("Team"))
			if team and teamTint[tostring(team)] and not dry and rule then
				p.Color = p.Color:Lerp(rgb(teamTint[tostring(team)]), 0.35)
			end
		end
	end
	-- landmark beacons: one motivated light per landmark marker, no shadows
	local markers = map:FindFirstChild("Markers")
	if markers and theme.landmark_light then
		for _, m in markers:GetChildren() do
			if m:GetAttribute("RLD_Kind") == "landmark" and m:IsA("BasePart") then
				if not dry then
					local a = Instance.new("Attachment")
					a.Name = "RLD_LandmarkLight"
					a:SetAttribute("RLD_Polish", tagId)
					a.Parent = m
					local l = Instance.new("PointLight")
					l.Color = rgb(theme.landmark_light.color or { 255, 220, 160 })
					l.Range = math.min(theme.landmark_light.range or 60, 60)
					l.Brightness = theme.landmark_light.brightness or 2
					l.Shadows = false
					l:SetAttribute("RLD_Polish", tagId)
					l.Parent = a
				end
				stats.lights += 1
			end
		end
	end
	-- lighting preset: stored values are reported so the change can be reverted by hand
	if RLD.cfg("lighting", true) and theme.lighting then
		for prop, v in theme.lighting.properties or {} do
			local okOld, old = pcall(function()
				return Lighting[prop]
			end)
			if okOld then
				local newV = v
				if typeof(old) == "Color3" then
					newV = rgb(v)
					old = { math.round(old.R * 255), math.round(old.G * 255), math.round(old.B * 255) }
				elseif typeof(old) == "EnumItem" then
					old = old.Name
				end
				local applied = dry or pcall(function()
					if typeof(Lighting[prop]) == "EnumItem" then
						Lighting[prop] = (Lighting[prop].EnumType :: any)[v]
					else
						Lighting[prop] = newV
					end
				end)
				stats.lighting_changed[prop] = { old = old, new = v, applied = applied }
			end
		end
		for class, props in theme.lighting.effects or {} do
			if not dry then
				local inst = Lighting:FindFirstChild("RLD_" .. class)
				if not inst then
					local okNew, made = pcall(Instance.new, class)
					if okNew then
						inst = made
						inst.Name = "RLD_" .. class
						inst:SetAttribute("RLD_Polish", tagId)
						inst.Parent = Lighting
					end
				end
				if inst then
					for prop, v in props do
						pcall(function()
							if typeof(inst[prop]) == "Color3" then
								inst[prop] = rgb(v)
							else
								inst[prop] = v
							end
						end)
					end
				end
			end
			stats.lighting_changed[class] = { new = "RLD_" .. class .. " under Lighting" }
		end
	end
end)
pcall(function()
	if recording then
		ChangeHistoryService:FinishRecording(recording, ok and Enum.FinishRecordingOperation.Commit or Enum.FinishRecordingOperation.Cancel)
	end
end)
if not ok then
	error(err)
end
local after = signature()
local preserved = before.parts == after.parts and before.volume == after.volume and before.sum[1] == after.sum[1] and before.sum[2] == after.sum[2] and before.sum[3] == after.sum[3]
return RLD.emit("polish", {
	map = map:GetFullName(), theme = theme.name, dry_run = dry, stats = stats,
	collision_signature = { before = before, after = after, gameplay_layout_preserved = preserved },
	undo = "Ctrl+Z (single step), or run the cleanup tool with polish = true. Lighting values changed are listed under stats.lighting_changed with their old values.",
	next = "Capture screenshots (screen_capture) from player eye height at each spawn and objective, run `rld.py contrast`, then re-run the audit to confirm metrics did not move.",
})
