-- run_audit: one entry point for the whole in-Studio audit.
--
--   local NRUI = _G.NRUI                       -- after loading the bundle
--   NRUI.run_audit.run()                       -- audit what is on screen now
--   NRUI.run_audit.run({ config = { touch = { minTarget = 48 } }, audits = { "layout", "touch" } })
--   NRUI.run_audit.brief(results, 30)          -- compact table for the tool result
--   NRUI.run_audit.send("hud_iphone13.json")   -- Edit mode: save full results through the bridge
--
-- Results follow schema roblox.ui_audit/1 (schemas/audit_results.json).

local function use(name)
	local bundle = rawget(_G, "NRUI")
	if bundle and bundle[name] then
		return bundle[name]
	end
	return require(script.Parent:FindFirstChild(name))
end
local Core = use("nrui_core")
local Inspector = use("ui_inspector")

local HttpService = game:GetService("HttpService")
local RunService = game:GetService("RunService")

local Run = { last = nil, lastSnapshot = nil, bridge = "http://127.0.0.1:8765" }

Run.AUDITS = {
	{ key = "layout", module = "layout_audit" },
	{ key = "overlap", module = "overlap_audit" },
	{ key = "safe_area", module = "safe_area_audit" },
	{ key = "touch", module = "touch_target_audit" },
	{ key = "typography", module = "typography_audit" },
	{ key = "contrast", module = "contrast_audit" },
	{ key = "consistency", module = "consistency_audit" },
	{ key = "composition", module = "composition_audit" },
	{ key = "performance", module = "performance_audit" },
}

-- Audit an existing snapshot. opts = { audits = {keys}, sample = bool }
function Run.auditSnapshot(snapshot, cfg, opts)
	opts = opts or {}
	local wanted = nil
	if opts.audits then
		wanted = {}
		for _, key in ipairs(opts.audits) do
			wanted[key] = true
		end
	end
	local findings, audits, notRun = {}, {}, {}
	for _, spec in ipairs(Run.AUDITS) do
		if wanted == nil or wanted[spec.key] then
			local module = use(spec.module)
			local ok, result = pcall(function()
				if spec.key == "performance" then
					return module.run(snapshot, cfg, { sample = opts.sample })
				end
				return module.run(snapshot, cfg)
			end)
			if ok then
				for _, f in ipairs(result.findings) do
					table.insert(findings, f)
				end
				local info = {}
				for k, v in pairs(result) do
					if k ~= "findings" then
						info[k] = v
					end
				end
				audits[spec.key] = info
			else
				table.insert(notRun, { audit = spec.key, reason = "error: " .. tostring(result) })
			end
		else
			table.insert(notRun, { audit = spec.key, reason = "not requested" })
		end
	end
	Core.sortFindings(findings)
	local limits = {}
	local meta = snapshot.meta
	if meta.mode == "edit" then
		table.insert(limits, "Edit mode: only StarterGui was inspected; UI created by scripts at runtime is missing, the top-bar inset is not applied, and Roblox's own controls are modelled rather than measured.")
		table.insert(limits, "No runtime performance sample (the game is not running).")
	end
	if meta.insets.basis ~= "measured" then
		table.insert(limits, "Device safe-area insets could not be read; cut-out checks assume none.")
	end
	if not meta.device or meta.device.id == "default" then
		table.insert(limits, "No simulated device is active: sizes are for the current Studio viewport, and thumb-reach distances use an assumed pixel density.")
	end
	table.insert(limits, "Contrast for text over images or the 3D world is not computed here; measure it from a screenshot with scripts/contrast_audit.py.")
	table.insert(limits, "Automated checks do not establish accessibility compliance and cannot judge visual hierarchy or genre fit; those need a rendered screenshot and a human or agent review.")
	return {
		schema = Core.RESULTS_SCHEMA,
		toolVersion = Core.VERSION,
		meta = meta,
		summary = Core.summarize(findings),
		findings = findings,
		audits = audits,
		notRun = notRun,
		limitations = limits,
	}
end

-- Inspect and audit in one call. opts = { root, config, audits, sample, label }
function Run.run(opts)
	opts = opts or {}
	local cfg = Core.config(opts.config)
	local snapshot = Inspector.inspect({ root = opts.root, config = opts.config, label = opts.label })
	local results = Run.auditSnapshot(snapshot, cfg, opts)
	Run.last = results
	Run.lastSnapshot = snapshot
	return results
end

-- Small enough to return from a tool call: counts plus the top findings.
function Run.brief(results, limit)
	results = results or Run.last
	limit = limit or 30
	local top = {}
	for i = 1, math.min(limit, #results.findings) do
		local f = results.findings[i]
		table.insert(top, {
			n = i,
			sev = f.severity,
			rule = f.rule,
			path = f.path,
			rect = f.rect and string.format("%d,%d %dx%d", f.rect.x, f.rect.y, f.rect.w, f.rect.h) or nil,
			basis = if f.basis ~= "measured" then f.basis else nil,
			msg = f.message,
		})
	end
	local m = results.meta
	return {
		viewport = string.format("%dx%d", m.viewport.w, m.viewport.h),
		mode = m.mode,
		device = m.device and m.device.name or "none",
		label = m.label,
		elements = { total = m.counts.guiObjects, visible = m.counts.shown },
		summary = { error = results.summary.error, warn = results.summary.warn, info = results.summary.info },
		byRule = results.summary.byRule,
		shown = #top,
		total = #results.findings,
		findings = top,
		performance = results.audits.performance and results.audits.performance.sampled or nil,
		limitations = results.limitations,
	}
end

-- Findings i..j in full, for paging through a long list.
function Run.page(from, to, results)
	results = results or Run.last
	local out = {}
	for i = from, math.min(to, #results.findings) do
		table.insert(out, results.findings[i])
	end
	return out
end

function Run.json(value)
	return HttpService:JSONEncode(value)
end

-- POST a table to the local bridge (scripts/bridge.py). Works in Edit mode; in
-- Play mode Studio blocks HTTP from the tool context, so return brief()/json()
-- from the call instead.
function Run.send(name, value)
	value = value or Run.last
	local ok, result = pcall(function()
		return HttpService:PostAsync(Run.bridge .. "/out/" .. name, HttpService:JSONEncode(value), Enum.HttpContentType.ApplicationJson)
	end)
	if ok then
		return result
	end
	return nil, "bridge unavailable: " .. tostring(result)
end

function Run.sendSnapshot(name, snapshot)
	return Run.send(name, Inspector.serializable(snapshot or Run.lastSnapshot))
end

-- ---------------------------------------------------------------- play-mode install
-- The Client datamodel cannot fetch the bundle (no HTTP, no loadstring), so for
-- runtime audits the toolkit is placed in ReplicatedStorage as ONE ModuleScript
-- before pressing Play, and removed afterwards. This is the only edit a
-- read-only audit makes to the place; it is never saved unless you save.

Run.MODULE_NAME = "_NRUI_Toolkit"

function Run.install()
	if RunService:IsRunning() then
		return nil, "install from Edit mode, before starting Play"
	end
	local ok, source = pcall(function()
		return HttpService:GetAsync(Run.bridge .. "/bundle.luau?module=1&only=audits", true)
	end)
	if not ok then
		return nil, "bridge unavailable: " .. tostring(source)
	end
	local rs = game:GetService("ReplicatedStorage")
	local existing = rs:FindFirstChild(Run.MODULE_NAME)
	if existing then
		existing:Destroy()
	end
	local module = Instance.new("ModuleScript")
	module.Name = Run.MODULE_NAME
	module.Source = source
	module:SetAttribute("NRUITemporary", true)
	module.Parent = rs
	return string.format("installed ReplicatedStorage.%s (%d bytes); remove with run_audit.uninstall()", Run.MODULE_NAME, #source)
end

function Run.uninstall()
	local rs = game:GetService("ReplicatedStorage")
	local removed = 0
	for _, child in ipairs(rs:GetChildren()) do
		if child.Name == Run.MODULE_NAME then
			child:Destroy()
			removed += 1
		end
	end
	return removed
end

-- Edit mode: push every LuaSourceContainer under the usual client locations to
-- the bridge so scripts/static_scan.py can scan them.
function Run.dumpSources(name)
	local roots = { "StarterGui", "StarterPlayer", "ReplicatedStorage", "ReplicatedFirst" }
	local scripts = {}
	for _, rootName in ipairs(roots) do
		local root = game:GetService(rootName)
		for _, d in ipairs(root:GetDescendants()) do
			if d:IsA("LuaSourceContainer") and d.Name ~= Run.MODULE_NAME then
				local ok, source = pcall(function()
					return d.Source
				end)
				if ok then
					table.insert(scripts, { path = d:GetFullName(), class = d.ClassName, source = source })
				end
			end
		end
	end
	local path, err = Run.send(name or "sources.json", { schema = "roblox.ui_sources/1", scripts = scripts })
	return { scripts = #scripts, saved = path, error = err }
end

return Run
