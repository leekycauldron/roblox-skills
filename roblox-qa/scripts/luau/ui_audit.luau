-- ui_audit: functional UI checks. `analyze` is pure geometry and runs anywhere (StarterGui in
-- Edit, PlayerGui on a client). `sweep` drives StudioDeviceSimulatorService across devices
-- (Edit datamodel). Only functional defects are reported; visual quality is out of scope.
return function(import)
	local U = import("util")
	local M = {}

	M.MIN_TOUCH = 44 -- minimum comfortable touch target, in viewport pixels

	local function rect(o)
		local p, s = o.AbsolutePosition, o.AbsoluteSize
		return { x0 = p.X, y0 = p.Y, x1 = p.X + s.X, y1 = p.Y + s.Y, w = s.X, h = s.Y }
	end

	local function overlapArea(a, b)
		local w = math.min(a.x1, b.x1) - math.max(a.x0, b.x0)
		local h = math.min(a.y1, b.y1) - math.max(a.y0, b.y0)
		return (w > 0 and h > 0) and w * h or 0
	end

	local function effectivelyVisible(o, root)
		local cur = o
		while cur and cur ~= root do
			if cur:IsA("GuiObject") and not cur.Visible then
				return false
			end
			if cur:IsA("LayerCollector") and not cur.Enabled then
				return false
			end
			cur = cur.Parent
		end
		return true
	end

	-- Approximate footprints of the default Roblox touch controls and top bar. These are not
	-- published constants; treat hits as "check on a device", not as confirmed defects.
	local function controlZones(vp)
		local small = math.min(vp.X, vp.Y) <= 500
		local jump = small and 70 or 120
		local stick = small and 160 or 240
		return {
			{ name = "jump button", x0 = vp.X - jump - (small and 25 or 95), y0 = vp.Y - jump - (small and 20 or 90), x1 = vp.X, y1 = vp.Y },
			{ name = "movement thumbstick", x0 = 0, y0 = vp.Y - stick - 40, x1 = stick + 60, y1 = vp.Y },
			{ name = "Roblox top bar buttons", x0 = 0, y0 = 0, x1 = 120, y1 = 58, topBar = true },
		}
	end

	-- roots: ScreenGui instances. opts: { viewport, inset = Vector2, touch = bool, defaultControls = bool, device = string }
	function M.analyze(roots, opts)
		local vp = opts.viewport
		local issues = {}
		local interactive = {}
		local function issue(kind, class, o, detail, extra)
			local e = { kind = kind, class = class, element = o and o:GetFullName() or nil, detail = detail, device = opts.device }
			if extra then
				for k, v in extra do
					e[k] = v
				end
			end
			table.insert(issues, e)
		end
		local names = {}
		for _, root in roots do
			if not root:IsA("ScreenGui") or not root.Enabled then
				continue
			end
			names[root.Name] = (names[root.Name] or 0) + 1
			local yOff = (not root.IgnoreGuiInset and opts.inset) and opts.inset.Y or 0
			for _, o in root:GetDescendants() do
				if not o:IsA("GuiObject") or not effectivelyVisible(o, root) then
					continue
				end
				local r = rect(o)
				if r.w <= 0 or r.h <= 0 then
					continue
				end
				r.y0 += 0 * yOff
				local isButton = o:IsA("GuiButton") or o:IsA("TextBox")
				local clipped = o:FindFirstAncestorWhichIsA("ScrollingFrame") ~= nil
				if isButton and not clipped then
					local outX = math.max(0, -r.x0) + math.max(0, r.x1 - vp.X)
					local outY = math.max(0, -r.y0) + math.max(0, r.y1 - vp.Y)
					local hidden = (outX * r.h + outY * r.w) / (r.w * r.h)
					if hidden >= 0.25 then
						issue("unreachable-button", "defect", o, string.format("%.0f%% of the button is outside the %dx%d viewport",
							math.min(100, hidden * 100), vp.X, vp.Y), { rect = { r.x0, r.y0, r.x1, r.y1 } })
					end
					if opts.touch and (r.w < M.MIN_TOUCH or r.h < M.MIN_TOUCH) then
						issue("small-touch-target", "risk", o, string.format("%dx%d px on a touch device (minimum %d)", r.w, r.h, M.MIN_TOUCH))
					end
					table.insert(interactive, { o = o, r = r, root = root })
				end
				if (o:IsA("TextLabel") or o:IsA("TextButton") or o:IsA("TextBox")) and o.Text ~= "" then
					local ok, fits = pcall(function()
						return o.TextFits
					end)
					if ok and fits == false and not o.TextScaled and o.TextTruncate == Enum.TextTruncate.None and not clipped then
						issue("text-clipped", "defect", o, "text does not fit its box and is neither scaled nor truncated: \""
							.. o.Text:sub(1, 40) .. "\"")
					end
				end
			end
		end
		for name, n in names do
			if n > 1 then
				issue("duplicate-screengui", "defect", nil, n .. " enabled ScreenGuis named \"" .. name .. "\" exist at once")
			end
		end
		-- overlapping interactive elements (neither contains the other)
		for i = 1, #interactive do
			for j = i + 1, #interactive do
				local a, b = interactive[i], interactive[j]
				if a.o:IsDescendantOf(b.o) or b.o:IsDescendantOf(a.o) then
					continue
				end
				local area = overlapArea(a.r, b.r)
				if area > 0 then
					local smaller = math.min(a.r.w * a.r.h, b.r.w * b.r.h)
					if area / smaller >= 0.2 then
						issue("overlapping-buttons", "defect", a.o, string.format("overlaps %s by %.0f%% of the smaller button",
							b.o:GetFullName(), area / smaller * 100), { other = b.o:GetFullName() })
					end
				end
			end
		end
		-- default control zones
		if opts.touch then
			for _, zone in controlZones(vp) do
				if zone.topBar or opts.defaultControls ~= false then
					for _, it in interactive do
						if zone.topBar and not it.root.IgnoreGuiInset then
							continue
						end
						local area = overlapArea(it.r, zone)
						if area / (it.r.w * it.r.h) >= 0.3 then
							issue("under-roblox-controls", "risk", it.o, "sits in the approximate area of the " .. zone.name
								.. "; verify on a device or screenshot", { zone = zone.name })
						end
					end
				end
			end
		end
		return issues
	end

	local function pickDevices(svc, wanted)
		local infos = {}
		for _, id in svc:GetDeviceListAsync() do
			local ok, info = pcall(svc.GetDeviceInfoAsync, svc, id)
			if ok and info then
				table.insert(infos, info)
			end
		end
		if wanted then
			local out = {}
			for _, name in wanted do
				for _, info in infos do
					if info.Name:lower():find(name:lower(), 1, true) then
						table.insert(out, info)
						break
					end
				end
			end
			return out
		end
		local function best(form, cmp)
			local pick
			for _, info in infos do
				if info.DeviceForm == form and (pick == nil or cmp(info, pick)) then
					pick = info
				end
			end
			return pick
		end
		local out = {}
		local smallest = best(Enum.DeviceForm.Phone, function(a, b)
			return a.Width * a.Height < b.Width * b.Height
		end)
		local largestPhone = best(Enum.DeviceForm.Phone, function(a, b)
			return a.Width * a.Height > b.Width * b.Height
		end)
		local tablet = best(Enum.DeviceForm.Tablet, function(a, b)
			return a.Width * a.Height > b.Width * b.Height
		end)
		local console = best(Enum.DeviceForm.Console, function(a, b)
			return a.Width < b.Width
		end)
		for _, d in { smallest, largestPhone, tablet, console } do
			if d and not table.find(out, d) then
				table.insert(out, d)
			end
		end
		return out
	end

	-- Edit datamodel. opts: { devices = {"iPhone 17 Pro", ...}?, portrait = bool? }
	function M.sweep(opts)
		opts = opts or {}
		local StarterGui = game:GetService("StarterGui")
		local StarterPlayer = game:GetService("StarterPlayer")
		local result = { schema = "roblox-qa/ui-audit@1", verification = "edit-time layout on simulated device viewports",
			devices = {}, issues = {}, limitations = {
				"Only GUIs present in StarterGui are measured; GUIs built at runtime need the client audit during a playtest.",
				"Control-zone positions are approximations of the default touch controls.",
				"Geometry only: contrast, readability and visual hierarchy are not assessed.",
			} }
		local ok, svc = pcall(game.GetService, game, "StudioDeviceSimulatorService")
		if not ok or not svc then
			result.blocked = "StudioDeviceSimulatorService is unavailable in this Studio build"
			return result
		end
		local roots = {}
		for _, g in StarterGui:GetChildren() do
			if g:IsA("ScreenGui") and not U.isKit(g) then
				table.insert(roots, g)
			end
		end
		if #roots == 0 then
			result.blocked = "StarterGui holds no ScreenGui; the UI is created at runtime"
			return result
		end
		local defaultControls = StarterPlayer.DevTouchMovementMode ~= Enum.DevTouchMovementMode.Scriptable
		local orientation = StarterGui.ScreenOrientation
		local orientations = { Enum.ScreenOrientation.LandscapeLeft }
		if opts.portrait or orientation == Enum.ScreenOrientation.Portrait or orientation == Enum.ScreenOrientation.Sensor then
			table.insert(orientations, Enum.ScreenOrientation.Portrait)
		end
		local okList, devices = pcall(pickDevices, svc, opts.devices)
		if not okList then
			result.blocked = "device list unavailable: " .. tostring(devices)
			return result
		end
		local startOrientation = select(2, pcall(svc.GetOrientationAsync, svc))
		for _, info in devices do
			for _, ori in orientations do
				local mobile = info.DeviceForm == Enum.DeviceForm.Phone or info.DeviceForm == Enum.DeviceForm.Tablet
				if ori == Enum.ScreenOrientation.Portrait and not mobile then
					continue
				end
				local okSet, err = pcall(function()
					svc:SetDeviceAsync(info.DeviceId)
				end)
				if okSet and mobile then
					-- orientation exists only for phones and tablets, and only once a device is active
					pcall(function()
						svc:SetOrientationAsync(ori)
					end)
				end
				task.wait(0.3)
				local vp = workspace.CurrentCamera.ViewportSize
				local label = info.Name .. " " .. (ori == Enum.ScreenOrientation.Portrait and "portrait" or "landscape")
				local entry = { device = label, form = tostring(info.DeviceForm), resolution = { info.Width, info.Height },
					viewport = { vp.X, vp.Y }, ok = okSet, error = not okSet and tostring(err) or nil }
				if okSet then
					local touch = info.DeviceForm == Enum.DeviceForm.Phone or info.DeviceForm == Enum.DeviceForm.Tablet
					local issues = M.analyze(roots, { viewport = vp, touch = touch, defaultControls = defaultControls, device = label })
					entry.issueCount = #issues
					for _, i in issues do
						table.insert(result.issues, i)
					end
				end
				table.insert(result.devices, entry)
			end
		end
		-- separate calls: restoring orientation fails when the last device was not a phone or
		-- tablet, and that must not skip stopping the simulation
		pcall(function()
			if typeof(startOrientation) == "EnumItem" then
				svc:SetOrientationAsync(startOrientation)
			end
		end)
		local stopped = pcall(function()
			svc:StopSimulationAsync()
		end)
		local okDevice, active = pcall(svc.GetDeviceAsync, svc)
		result.restoredDefaultViewport = stopped and okDevice and active == "default"
		return result
	end

	return M
end
