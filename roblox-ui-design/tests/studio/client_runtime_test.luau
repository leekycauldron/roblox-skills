-- Runtime fixture tests: audits the live PlayerGui on the client.
-- T.preparePlay() (Edit) installs this file as ReplicatedStorage._NRUI_ClientTest.
-- After starting Play, run in the Client datamodel:
--     return require(game.ReplicatedStorage._NRUI_ClientTest)
local ReplicatedStorage = game:GetService("ReplicatedStorage")
local NRUI = require(ReplicatedStorage:WaitForChild("_NRUI_Toolkit", 5))
local Fixtures = require(ReplicatedStorage:WaitForChild("_NRUI_Fixtures", 5))
local playerGui = game:GetService("Players").LocalPlayer:WaitForChild("PlayerGui")

local specs = {}
for _, spec in ipairs(Fixtures.build(Instance.new("Folder"))) do -- specs only; the real layers came from StarterGui
	specs[spec.name] = spec
end

local connection, animated = Fixtures.startRuntimeDefects(playerGui)
task.wait(0.5)

local rows, passed, failed = {}, 0, 0
local function run(name, sample)
	local spec = specs[name]
	local layer = playerGui:FindFirstChild(spec.layer)
	if not layer then
		failed += 1
		table.insert(rows, { case = name, ok = false, missing = { "layer not in PlayerGui" } })
		return nil
	end
	local results = NRUI.run_audit.run({
		root = layer,
		label = name,
		sample = sample,
		config = { touch = { assumeTouch = true }, performance = { sampleSeconds = 2 } },
	})
	local row = Fixtures.check(spec, results)
	if row.ok then
		passed += 1
	else
		failed += 1
		row.found = {}
		for i = 1, math.min(8, #results.findings) do
			local f = results.findings[i]
			table.insert(row.found, f.severity .. " " .. f.rule .. " @" .. tostring(f.path))
		end
	end
	table.insert(rows, row)
	return results
end

local perf = run("excessive_runtime_updates", true)
-- control: a static HUD must not be reported as updating every frame
local control = run("healthy_hud", true)
local controlPerf = 0
if control then
	for _, f in ipairs(control.findings) do
		if string.sub(f.rule, 1, 5) == "perf." then
			controlPerf += 1
		end
	end
	if controlPerf > 0 then
		failed += 1
		passed -= 1
		rows[#rows].ok = false
		rows[#rows].unexpected = { controlPerf .. " perf findings on a static HUD" }
	end
end
for _, name in ipairs({ "joystick_obstruction", "safe_area_violation", "modal_layering", "healthy_modal" }) do
	run(name, false)
end
connection:Disconnect()

local meta = perf and perf.meta or {}
return {
	suite = "fixtures-play-client",
	viewport = meta.viewport,
	device = meta.device and meta.device.name,
	touchEnabled = meta.touchEnabled,
	insets = meta.insets,
	native = meta.native,
	animatedTargets = animated,
	sampled = perf and perf.audits.performance.sampled,
	passed = passed,
	failed = failed,
	cases = rows,
}
