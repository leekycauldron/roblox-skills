--[[ JoinCover (roblox-level-design): a full-screen cover from the first frame until the player stands on streamed
ground. LocalScript in ReplicatedFirst (Rojo: map "ReplicatedFirst" in the project file; name it
JoinCover.client.lua(u)). Pair with JoinGuard on the server.

Without it, a join shows Roblox's loading screen, then the camera's starting spot (usually under or inside the
map) for as long as the character and the ground around it take to arrive: the "I'm under the map" view.

Lifts when the local character has a HumanoidRootPart, is not held anchored by JoinGuard.teleport, and has
ground under it (or StreamingEnabled is off and the game is loaded). Always lifts after MAX_SECONDS so a broken
join is never a permanent black screen. Runs before ReplicatedStorage is available, so it cannot read the game's
UI theme: set BACKGROUND / TEXT_COLOR / FONT below to match it.
]]
local Players = game:GetService("Players")
local ReplicatedFirst = game:GetService("ReplicatedFirst")
local TweenService = game:GetService("TweenService")

local BACKGROUND = Color3.fromRGB(22, 26, 51)
local TEXT_COLOR = Color3.fromRGB(255, 255, 255)
local FONT = Enum.Font.FredokaOne
local TEXT = "Loading..."
local MAX_SECONDS = 45
local GROUND_PROBE = 60 -- studs below the root to look for streamed-in ground

local player = Players.LocalPlayer
local started = os.clock()

local gui = Instance.new("ScreenGui")
gui.Name = "JoinCover"
gui.IgnoreGuiInset = true
gui.ResetOnSpawn = false
gui.DisplayOrder = 1000
local cover = Instance.new("Frame")
cover.Size = UDim2.fromScale(1, 1)
cover.BackgroundColor3 = BACKGROUND
cover.BorderSizePixel = 0
cover.Parent = gui
local label = Instance.new("TextLabel")
label.AnchorPoint = Vector2.new(0.5, 0.5)
label.Position = UDim2.fromScale(0.5, 0.5)
label.Size = UDim2.fromOffset(400, 60)
label.BackgroundTransparency = 1
label.Font = FONT
label.TextSize = 32
label.TextColor3 = TEXT_COLOR
label.Text = TEXT
label.Parent = cover
gui.Parent = player:WaitForChild("PlayerGui")
ReplicatedFirst:RemoveDefaultLoadingScreen()

local rayParams = RaycastParams.new()
rayParams.FilterType = Enum.RaycastFilterType.Exclude

local function ready(): boolean
	local char = player.Character
	local root = char and char:FindFirstChild("HumanoidRootPart")
	if not (char and root and root:IsA("BasePart")) then
		return false
	end
	if root.Anchored then
		return false -- JoinGuard.teleport is holding it until the area streams in
	end
	if not workspace.StreamingEnabled then
		return game:IsLoaded()
	end
	rayParams.FilterDescendantsInstances = { char }
	return workspace:Raycast(root.Position, Vector3.new(0, -GROUND_PROBE, 0), rayParams) ~= nil
end

local dots = 0
while not ready() and os.clock() - started < MAX_SECONDS do
	dots = (dots + 1) % 4
	label.Text = string.sub(TEXT, 1, #TEXT - 3) .. string.rep(".", dots)
	task.wait(0.25)
end
if os.clock() - started >= MAX_SECONDS then
	warn(string.format("[JoinCover] lifted after %d s without a character on streamed ground", MAX_SECONDS))
end

local info = TweenInfo.new(0.35)
TweenService:Create(cover, info, { BackgroundTransparency = 1 }):Play()
local t = TweenService:Create(label, info, { TextTransparency = 1 })
t:Play()
t.Completed:Wait()
gui:Destroy()
