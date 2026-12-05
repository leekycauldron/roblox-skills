-- device_matrix: run the audits across a set of simulated devices and merge
-- the results, using StudioDeviceSimulatorService (Studio only).
--
--   Matrix.run()                                  -- default matrix
--   Matrix.run({ devices = { "iPhone 13", { w = 2560, h = 1080 } }, portrait = true })
--
-- Device switching works in Edit mode and from the Client datamodel in Play.
-- Edit mode audits StarterGui only; for runtime-built UI set ONE device, press
-- Play, and run run_audit on the client instead (repeat per device).

local function use(name)
	local bundle = rawget(_G, "NRUI")
	if bundle and bundle[name] then
		return bundle[name]
	end
	return require(script.Parent:FindFirstChild(name))
end
local Core = use("nrui_core")
local Inspector = use("ui_inspector")

local Matrix = {}

-- Names are matched against the simulator's own device list at run time; a
-- { w, h } entry creates a temporary custom device. Covers the brief's example
-- resolutions: 667x375, 844x390, 1280x720, 1920x1080, a tablet and an ultrawide.
Matrix.DEFAULT = {
	{ name = "iPhone 7", w = 667, h = 375 },
	{ name = "iPhone 13", w = 844, h = 390 },
	{ name = "Samsung Galaxy A06", w = 800, h = 360 },
	{ name = "iPad 10th Generation", w = 1180, h = 820 },
	{ name = "HD 720", w = 1280, h = 720 },
	{ name = "HD 1080", w = 1920, h = 1080 },
	{ w = 2560, h = 1080, form = "Desktop", label = "Ultrawide 2560x1080" },
}

local CUSTOM_PREFIX = "NRUI "

local function service()
	return game:GetService("StudioDeviceSimulatorService")
end

function Matrix.list()
	local svc = service()
	local out = {}
	for _, id in ipairs(svc:GetDeviceListAsync()) do
		local info = svc:GetDeviceInfoAsync(id)
		table.insert(out, { id = id, name = info.Name, w = info.Width, h = info.Height, form = info.DeviceForm.Name, custom = info.IsCustom })
	end
	return out
end

local function resolve(entry, devices, created)
	local svc = service()
	if type(entry) == "string" then
		entry = { name = entry }
	end
	if entry.name then
		for _, d in ipairs(devices) do
			if d.name == entry.name then
				return d.id, d.name
			end
		end
	end
	if entry.w and entry.h then
		-- same resolution under another name is good enough
		if not entry.label then
			for _, d in ipairs(devices) do
				if d.w == entry.w and d.h == entry.h and (not entry.form or d.form == entry.form) then
					return d.id, d.name
				end
			end
		end
		local name = CUSTOM_PREFIX .. (entry.label or string.format("%dx%d", entry.w, entry.h))
		for _, d in ipairs(devices) do
			if d.name == name then
				return d.id, name
			end
		end
		local id = svc:CreateDeviceAsync({
			Name = name,
			Width = math.max(entry.w, entry.h),
			Height = math.min(entry.w, entry.h),
			PixelDensity = entry.dpi or 110,
			DeviceForm = Enum.DeviceForm[entry.form or "Desktop"],
		})
		table.insert(created, id)
		return id, name
	end
	return nil, entry.name
end

local function settle()
	-- viewport and layout update asynchronously after a device change
	task.wait(0.35)
	game:GetService("RunService").Heartbeat:Wait()
end

-- opts = { devices, portrait = bool, root, config, audits, keepResults = bool }
function Matrix.run(opts)
	opts = opts or {}
	local Run = use("run_audit")
	local svc = service()
	local cfg = Core.config(opts.config)
	local devices = Matrix.list()
	local created = {}
	local previous = svc:GetDeviceAsync()
	local okOrientation, previousOrientation = pcall(function()
		return svc:GetOrientationAsync()
	end)
	if not okOrientation then
		previousOrientation = Enum.ScreenOrientation.LandscapeLeft
	end
	local runs, skipped = {}, {}

	local function auditCurrent(label)
		local snapshot = Inspector.inspect({ root = opts.root, config = opts.config, label = label })
		local results = Run.auditSnapshot(snapshot, cfg, { audits = opts.audits, sample = false })
		table.insert(runs, { label = label, snapshot = snapshot, results = results })
	end

	local ok, err = pcall(function()
		for _, entry in ipairs(opts.devices or Matrix.DEFAULT) do
			local id, name = resolve(entry, devices, created)
			if not id then
				table.insert(skipped, { device = tostring(name), reason = "not in the simulator's device list" })
			else
				svc:SetDeviceAsync(id)
				-- orientation can only be set while a phone/tablet is active
				pcall(function()
					svc:SetOrientationAsync(Enum.ScreenOrientation.LandscapeLeft)
				end)
				settle()
				auditCurrent(name)
				local info = svc:GetDeviceInfoAsync(id)
				if opts.portrait and (info.DeviceForm == Enum.DeviceForm.Phone or info.DeviceForm == Enum.DeviceForm.Tablet) then
					svc:SetOrientationAsync(Enum.ScreenOrientation.Portrait)
					settle()
					auditCurrent(name .. " (portrait)")
					svc:SetOrientationAsync(Enum.ScreenOrientation.LandscapeLeft)
				end
			end
		end
	end)

	-- always put Studio back the way it was
	pcall(function()
		svc:SetOrientationAsync(previousOrientation)
	end)
	pcall(function()
		if previous == "default" then
			svc:StopSimulationAsync()
		else
			svc:SetDeviceAsync(previous)
		end
	end)
	for _, id in ipairs(created) do
		pcall(function()
			svc:RemoveDeviceAsync(id)
		end)
	end
	settle()
	if not ok then
		return { error = tostring(err), completed = #runs }
	end

	-- merge: one row per (rule, path) with the devices it occurs on
	local merged, order = {}, {}
	for _, run in ipairs(runs) do
		for _, f in ipairs(run.results.findings) do
			local key = f.rule .. "|" .. tostring(f.path)
			local m = merged[key]
			if not m then
				m = { rule = f.rule, category = f.category, severity = f.severity, path = f.path, message = f.message, fix = f.fix, basis = f.basis, devices = {} }
				merged[key] = m
				table.insert(order, m)
			end
			if Core.SEVERITY_ORDER[f.severity] < Core.SEVERITY_ORDER[m.severity] then
				m.severity = f.severity
				m.message = f.message
			end
			table.insert(m.devices, run.label)
		end
	end

	-- cross-device checks that a single snapshot cannot do
	local cross = {}
	local aspect, presence = {}, {}
	for _, run in ipairs(runs) do
		for _, n in ipairs(Core.rendered(run.snapshot)) do
			presence[n.path] = presence[n.path] or {}
			presence[n.path][run.label] = true
			if n.image and n.image ~= "" and n.scaleType == "Stretch" and n.rect.h > 0 then
				aspect[n.path] = aspect[n.path] or {}
				table.insert(aspect[n.path], { label = run.label, ratio = n.rect.w / n.rect.h })
			end
		end
	end
	for path, list in pairs(aspect) do
		local lo, hi = math.huge, -math.huge
		for _, a in ipairs(list) do
			lo, hi = math.min(lo, a.ratio), math.max(hi, a.ratio)
		end
		if #list >= 2 and (hi - lo) / lo > cfg.layout.aspectTolerance then
			table.insert(cross, {
				rule = "layout.aspect_distortion",
				category = "layout",
				severity = "warn",
				basis = "measured",
				path = path,
				message = string.format("Stretched image changes shape across devices: aspect %.2f to %.2f", lo, hi),
				measured = { minAspect = Core.round(lo, 3), maxAspect = Core.round(hi, 3) },
				fix = "Add a UIAspectRatioConstraint or use ScaleType Fit/Slice.",
				devices = { "cross-device" },
			})
		end
	end
	for path, seen in pairs(presence) do
		local missing = {}
		for _, run in ipairs(runs) do
			if not seen[run.label] then
				table.insert(missing, run.label)
			end
		end
		if #missing > 0 and #missing < #runs then
			table.insert(cross, {
				rule = "layout.missing_on_device",
				category = "layout",
				severity = "info",
				basis = "measured",
				path = path,
				message = string.format("Rendered on some devices but not on: %s", table.concat(missing, ", ")),
				fix = "Confirm this is deliberate responsive hiding and not an element pushed off-screen or collapsed to zero size.",
				devices = missing,
			})
		end
	end
	for _, c in ipairs(cross) do
		table.insert(order, c)
	end
	Core.sortFindings(order)

	local perDevice = {}
	for _, run in ipairs(runs) do
		local m = run.results.meta
		table.insert(perDevice, {
			device = run.label,
			viewport = string.format("%dx%d", m.viewport.w, m.viewport.h),
			error = run.results.summary.error,
			warn = run.results.summary.warn,
			info = run.results.summary.info,
			visible = m.counts.shown,
		})
	end
	local result = {
		schema = "roblox.ui_matrix/1",
		devices = perDevice,
		skipped = skipped,
		summary = Core.summarize(order),
		findings = order,
		restored = previous,
		limitations = runs[1] and runs[1].results.limitations or {},
	}
	if opts.keepResults then
		result.runs = {}
		for _, run in ipairs(runs) do
			result.runs[run.label] = run.results
		end
	end
	Matrix.last = result
	Matrix.lastRuns = runs
	return result
end

-- Compact view for a tool result.
function Matrix.brief(result, limit)
	result = result or Matrix.last
	limit = limit or 30
	local top = {}
	for i = 1, math.min(limit, #result.findings) do
		local f = result.findings[i]
		table.insert(top, {
			sev = f.severity,
			rule = f.rule,
			path = f.path,
			on = if #f.devices == #result.devices then "all" else table.concat(f.devices, "; "),
			msg = f.message,
		})
	end
	return { devices = result.devices, skipped = result.skipped, total = #result.findings, shown = #top, findings = top }
end

return Matrix
