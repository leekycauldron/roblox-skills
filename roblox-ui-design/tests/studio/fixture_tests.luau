-- Fixture test runner (Roblox Studio, Edit mode, via execute_luau).
--
-- Prerequisites: scripts/bridge.py is running and the toolkit bundle is loaded
-- (see tests/README.md). Usage:
--
--   local T = loadstring(game:GetService("HttpService"):GetAsync(
--       "http://127.0.0.1:8765/file/tests/studio/fixture_tests.luau", true))()
--   return T.runEdit()                 -- static cases, on a simulated iPhone 13
--   return T.preparePlay()             -- then press Play and paste client_runtime_test.luau
--   return T.cleanup()

local HttpService = game:GetService("HttpService")
local StarterGui = game:GetService("StarterGui")
local ReplicatedStorage = game:GetService("ReplicatedStorage")

local BRIDGE = "http://127.0.0.1:8765"
local T = {}

local function fetch(rel)
	return HttpService:GetAsync(BRIDGE .. "/file/" .. rel, true)
end

local function loadFixtures()
	local source = fetch("tests/fixtures/fixtures.luau")
	return loadstring(source)(), source
end

-- opts = { device = "iPhone 13", keep = bool, only = {names} }
function T.runEdit(opts)
	opts = opts or {}
	local NRUI = _G.NRUI
	assert(NRUI and NRUI.run_audit, "load the NRUI bundle first")
	local Fixtures = loadFixtures()
	local svc = game:GetService("StudioDeviceSimulatorService")
	local deviceName = opts.device or "iPhone 13"
	local previous = svc:GetDeviceAsync()
	for _, id in ipairs(svc:GetDeviceListAsync()) do
		if svc:GetDeviceInfoAsync(id).Name == deviceName then
			svc:SetDeviceAsync(id)
			pcall(function()
				svc:SetOrientationAsync(Enum.ScreenOrientation.LandscapeLeft)
			end)
		end
	end
	task.wait(0.4)

	local specs = Fixtures.build(StarterGui, opts.only)
	task.wait(0.3)
	local viewport = workspace.CurrentCamera.ViewportSize
	local rows, passed, failed, skipped = {}, 0, 0, {}
	for _, spec in ipairs(specs) do
		if spec.needs == "play" then
			table.insert(skipped, spec.name .. " (needs Play mode)")
		else
			local results = NRUI.run_audit.run({
				root = StarterGui[spec.layer],
				label = spec.name,
				sample = false,
				config = { touch = { assumeTouch = true } },
			})
			local row = Fixtures.check(spec, results)
			if row.ok then
				passed += 1
			else
				failed += 1
				-- include what WAS found to make failures debuggable
				row.found = {}
				for i = 1, math.min(8, #results.findings) do
					local f = results.findings[i]
					table.insert(row.found, f.severity .. " " .. f.rule .. " @" .. tostring(f.path))
				end
			end
			table.insert(rows, row)
		end
	end

	if not opts.keep then
		Fixtures.destroy(StarterGui)
		if previous == "default" then
			svc:StopSimulationAsync()
		else
			svc:SetDeviceAsync(previous)
		end
	end
	local summary = {
		suite = "fixtures-edit",
		device = deviceName,
		viewport = string.format("%dx%d", viewport.X, viewport.Y),
		passed = passed,
		failed = failed,
		skipped = skipped,
		cases = rows,
	}
	pcall(function()
		NRUI.run_audit.send("test_fixtures_edit.json", summary)
	end)
	return summary
end

-- Build the fixtures and install the toolkit + fixtures as ModuleScripts so the
-- Client datamodel can require them once Play starts.
function T.preparePlay(opts)
	opts = opts or {}
	local NRUI = _G.NRUI
	assert(NRUI and NRUI.run_audit, "load the NRUI bundle first")
	local Fixtures, source = loadFixtures()
	local message = NRUI.run_audit.install()
	local old = ReplicatedStorage:FindFirstChild("_NRUI_Fixtures")
	if old then
		old:Destroy()
	end
	local module = Instance.new("ModuleScript")
	module.Name = "_NRUI_Fixtures"
	module.Source = source
	module.Parent = ReplicatedStorage
	local oldTest = ReplicatedStorage:FindFirstChild("_NRUI_ClientTest")
	if oldTest then
		oldTest:Destroy()
	end
	local test = Instance.new("ModuleScript")
	test.Name = "_NRUI_ClientTest"
	test.Source = fetch("tests/studio/client_runtime_test.luau")
	test.Parent = ReplicatedStorage
	local specs = Fixtures.build(StarterGui, opts.only)
	return { toolkit = message, fixtures = #specs, next = "start Play, then in the Client datamodel: return require(game.ReplicatedStorage._NRUI_ClientTest)" }
end

function T.cleanup()
	local Fixtures = loadFixtures()
	local removed = Fixtures.destroy(StarterGui)
	local NRUI = _G.NRUI
	local modules = NRUI and NRUI.run_audit.uninstall() or 0
	for _, name in ipairs({ "_NRUI_Fixtures", "_NRUI_ClientTest" }) do
		local m = ReplicatedStorage:FindFirstChild(name)
		if m then
			m:Destroy()
		end
	end
	pcall(function()
		game:GetService("StudioDeviceSimulatorService"):StopSimulationAsync()
	end)
	return { fixtureLayersRemoved = removed, toolkitModulesRemoved = modules }
end

return T
