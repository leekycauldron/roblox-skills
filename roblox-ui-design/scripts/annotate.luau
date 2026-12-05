-- annotate: draws audit findings on top of the live UI so the next screenshot
-- IS the annotated screenshot. Always call Annotate.clear() afterwards.
--
--   Annotate.show(findings, { zones = safeAreaZones, max = 25 }) -> legend
--   ... take a screenshot ...
--   Annotate.clear()

local function use(name)
	local bundle = rawget(_G, "NRUI")
	if bundle and bundle[name] then
		return bundle[name]
	end
	return require(script.Parent:FindFirstChild(name))
end
local Core = use("nrui_core")

local Annotate = {}
local OVERLAY_NAME = "_NRUI_Annotations"

local COLORS = {
	error = Color3.fromRGB(255, 45, 85),
	warn = Color3.fromRGB(255, 176, 0),
	info = Color3.fromRGB(64, 196, 255),
	zone = Color3.fromRGB(170, 120, 255),
}

-- Studio's screen capture does not include CoreGui, so the overlay has to live
-- where game UI lives: PlayerGui while playing, StarterGui in Edit mode. The
-- StarterGui overlay is a temporary edit: Annotate.clear() removes it, and it
-- is marked Archivable = false so it is never saved or copied into a play session.
local function hosts()
	local list = {}
	local player = game:GetService("Players").LocalPlayer
	local playerGui = player and player:FindFirstChildOfClass("PlayerGui")
	if playerGui then
		table.insert(list, playerGui)
	end
	table.insert(list, game:GetService("StarterGui"))
	pcall(function()
		table.insert(list, game:GetService("CoreGui"))
	end)
	return list
end

local function host()
	local RunService = game:GetService("RunService")
	local player = game:GetService("Players").LocalPlayer
	if RunService:IsRunning() then
		return player and player:FindFirstChildOfClass("PlayerGui")
	end
	return game:GetService("StarterGui")
end

function Annotate.clear()
	local removed = 0
	for _, place in ipairs(hosts()) do
		pcall(function()
			for _, child in ipairs(place:GetChildren()) do
				if child.Name == OVERLAY_NAME then
					child:Destroy()
					removed += 1
				end
			end
		end)
	end
	return removed
end

local function box(parent, rect, color, label, dashed)
	local frame = Instance.new("Frame")
	frame.Name = "Box"
	frame.Position = UDim2.fromOffset(rect.x, rect.y)
	frame.Size = UDim2.fromOffset(math.max(rect.w, 6), math.max(rect.h, 6))
	frame.BackgroundColor3 = color
	frame.BackgroundTransparency = if dashed then 0.88 else 0.8
	frame.BorderSizePixel = 0
	frame.Parent = parent
	local stroke = Instance.new("UIStroke")
	stroke.Color = color
	stroke.Thickness = 2
	stroke.Parent = frame
	if label then
		local tag = Instance.new("TextLabel")
		tag.Name = "Tag"
		tag.AutomaticSize = Enum.AutomaticSize.XY
		tag.BackgroundColor3 = color
		tag.BorderSizePixel = 0
		tag.TextColor3 = Color3.new(0, 0, 0)
		tag.Font = Enum.Font.GothamBold
		tag.TextSize = 12
		tag.Text = " " .. label .. " "
		-- keep the tag on screen: inside the top-left corner when the box touches the top edge
		tag.Position = if rect.y < 16 then UDim2.fromOffset(0, 0) else UDim2.fromOffset(0, -16)
		tag.ZIndex = 2
		tag.Parent = frame
	end
	return frame
end

-- findings: array from an audit result. Returns a legend { { n, rule, severity, path, message } }.
function Annotate.show(findings, opts)
	opts = opts or {}
	Annotate.clear()
	local parent = host()
	if not parent then
		return { error = "no place to draw: in Play mode run this in the Client datamodel" }
	end
	local gui = Instance.new("ScreenGui")
	gui.Name = OVERLAY_NAME
	gui.DisplayOrder = 2147483000
	gui.IgnoreGuiInset = true
	gui.ScreenInsets = Enum.ScreenInsets.None
	gui.ResetOnSpawn = false
	gui:SetAttribute("NRUIIgnore", true)
	gui.Archivable = false

	if opts.zones then
		for _, zone in ipairs(opts.zones) do
			box(gui, zone.rect, COLORS.zone, zone.kind .. (if zone.basis == "measured" then "" else " (modelled)"), true)
		end
	end

	local legend = {}
	local max = opts.max or 25
	local sorted = Core.sortFindings(table.clone(findings))
	local n = 0
	for _, f in ipairs(sorted) do
		if f.rect and f.rect.w + f.rect.h > 0 and (not opts.rules or opts.rules[f.rule]) then
			n += 1
			if n > max then
				break
			end
			box(gui, f.rect, COLORS[f.severity] or COLORS.info, tostring(n))
			table.insert(legend, { n = n, rule = f.rule, severity = f.severity, path = f.path, message = f.message })
		end
	end
	gui.Parent = parent
	return { drawn = #legend, host = parent.ClassName, legend = legend }
end

return Annotate
