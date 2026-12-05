--!rld debug_draw: WRITES TEMPORARY geometry (isolated, never saved). Draw findings, sightlines, routes or heat points in the viewport.
--#include ../studio/common.luau
-- Config: points {{x,y,z,size,r,g,b}}, lines {{ax,ay,az,bx,by,bz,r,g,b}}, labels {{x,y,z,text}}, clear (true)
-- Build the config from an analysis with `rld.py debug-config analysis.json --layers findings,sightlines,routes,exposure`.
-- Isolation: everything lives in Workspace.__RLD_Debug, is tagged RLD_Debug, has CanCollide/CanQuery/CanTouch = false and
-- Archivable = false (so it is not written to the place file). All RLD analysis tools exclude it. Remove it with the cleanup tool.
local folder = workspace:FindFirstChild(RLD.DEBUG_FOLDER)
if folder and RLD.cfg("clear", true) then
	folder:Destroy()
	folder = nil
end
if not folder then
	folder = Instance.new("Folder")
	folder.Name = RLD.DEBUG_FOLDER
	folder.Archivable = false
	folder:AddTag(RLD.DEBUG_TAG)
	folder.Parent = workspace
end
local made = 0
local container = Instance.new("Model")
container.Name = "Layer_" .. tostring(#folder:GetChildren() + 1)
container.Archivable = false

local function base(part)
	part.Anchored = true
	part.CanCollide = false
	part.CanQuery = false
	part.CanTouch = false
	part.CastShadow = false
	part.Locked = true
	part.Archivable = false
	part.Material = Enum.Material.Neon
	part:AddTag(RLD.DEBUG_TAG)
	made += 1
end

for i, p in RLD.cfg("points", {}) do
	local part = Instance.new("Part")
	part.Shape = Enum.PartType.Ball
	part.Size = Vector3.new(p[4] or 2, p[4] or 2, p[4] or 2)
	part.Position = Vector3.new(p[1], p[2], p[3])
	part.Color = Color3.fromRGB(p[5] or 255, p[6] or 60, p[7] or 60)
	part.Transparency = 0.25
	base(part)
	part.Parent = container
	if i % 300 == 0 then
		task.wait()
	end
end
for i, l in RLD.cfg("lines", {}) do
	local a, b = Vector3.new(l[1], l[2], l[3]), Vector3.new(l[4], l[5], l[6])
	local len = (b - a).Magnitude
	if len > 0.05 then
		local part = Instance.new("Part")
		part.Size = Vector3.new(0.35, 0.35, len)
		part.CFrame = CFrame.lookAt((a + b) / 2, b)
		part.Color = Color3.fromRGB(l[7] or 255, l[8] or 60, l[9] or 60)
		part.Transparency = 0.2
		base(part)
		part.Parent = container
	end
	if i % 300 == 0 then
		task.wait()
	end
end
for _, t in RLD.cfg("labels", {}) do
	local part = Instance.new("Part")
	part.Size = Vector3.new(0.5, 0.5, 0.5)
	part.Position = Vector3.new(t[1], t[2], t[3])
	part.Transparency = 1
	base(part)
	local gui = Instance.new("BillboardGui")
	gui.Size = UDim2.fromOffset(220, 28)
	gui.AlwaysOnTop = true
	gui.Archivable = false
	local label = Instance.new("TextLabel")
	label.Size = UDim2.fromScale(1, 1)
	label.BackgroundColor3 = Color3.fromRGB(20, 20, 24)
	label.BackgroundTransparency = 0.25
	label.TextColor3 = Color3.new(1, 1, 1)
	label.TextScaled = true
	label.Font = Enum.Font.GothamMedium
	label.Text = tostring(t[4])
	label.Parent = gui
	gui.Parent = part
	part.Parent = container
end
container.Parent = folder
return RLD.emit("debug_draw", {
	folder = folder:GetFullName(), layer = container.Name, instances = made,
	cleanup = "Run the cleanup tool (debug = true) when done. The folder is Archivable = false and excluded from every RLD analysis.",
})
