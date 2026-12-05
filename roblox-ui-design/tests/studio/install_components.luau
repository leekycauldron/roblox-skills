-- Installs components/ and examples/ into the open place as ordinary
-- ModuleScripts (the way a project would vendor them), plus an optional demo
-- LocalScript. Edit mode, bridge running. Everything is removed by uninstall().
--
--   local I = loadstring(HttpService:GetAsync("http://127.0.0.1:8765/file/tests/studio/install_components.luau", true))()
--   return I.install("simulator_hud")     -- demo = an examples/ file to build at runtime
--   return I.uninstall()

local HttpService = game:GetService("HttpService")
local ReplicatedStorage = game:GetService("ReplicatedStorage")
local StarterPlayer = game:GetService("StarterPlayer")
local BRIDGE = "http://127.0.0.1:8765"
local I = {}

local function fetch(rel)
	return HttpService:GetAsync(BRIDGE .. "/file/" .. rel, true)
end

function I.uninstall()
	local n = 0
	local root = ReplicatedStorage:FindFirstChild("NRUI")
	if root then
		root:Destroy()
		n += 1
	end
	local scripts = StarterPlayer:FindFirstChildOfClass("StarterPlayerScripts")
	local demo = scripts and scripts:FindFirstChild("_NRUI_Demo")
	if demo then
		demo:Destroy()
		n += 1
	end
	return n
end

function I.install(demo)
	I.uninstall()
	local root = Instance.new("Folder")
	root.Name = "NRUI"
	local count = 0
	for _, dir in ipairs({ "components", "examples" }) do
		local files = HttpService:JSONDecode(HttpService:GetAsync(BRIDGE .. "/list?dir=" .. dir, true))
		for _, rel in ipairs(files) do
			local parts = string.split(rel, "/")
			local parent = root
			-- components/buttons/Button.luau -> NRUI.buttons.Button ; examples/x.luau -> NRUI.examples.x
			local first = if dir == "components" then 2 else 1
			for i = first, #parts - 1 do
				local folder = parent:FindFirstChild(parts[i])
				if not folder then
					folder = Instance.new("Folder")
					folder.Name = parts[i]
					folder.Parent = parent
				end
				parent = folder
			end
			local module = Instance.new("ModuleScript")
			module.Name = string.gsub(parts[#parts], "%.luau$", "")
			module.Source = fetch(rel)
			module.Parent = parent
			count += 1
		end
	end
	root.Parent = ReplicatedStorage
	if demo then
		local scripts = StarterPlayer:FindFirstChildOfClass("StarterPlayerScripts")
		local ls = Instance.new("LocalScript")
		ls.Name = "_NRUI_Demo"
		ls.Source = string.format(
			[[
local NRUI = game:GetService("ReplicatedStorage"):WaitForChild("NRUI")
-- N.Button -> require(NRUI.buttons.Button), resolved by name on first use
local N = setmetatable({}, { __index = function(self, key)
	local module = NRUI:FindFirstChild(key, true)
	local value = module and require(module) or nil
	rawset(self, key, value)
	return value
end })
local playerGui = game:GetService("Players").LocalPlayer:WaitForChild("PlayerGui")
local ui = require(NRUI.examples[%q])(playerGui, N)
shared.NRUI_demo = ui
]],
			demo
		)
		ls.Parent = scripts
	end
	return { modules = count, demo = demo }
end

return I
