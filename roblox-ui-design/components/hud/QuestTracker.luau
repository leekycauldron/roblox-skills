-- QuestTracker: compact objective list for the HUD.
--
--   local quest = QuestTracker.new({
--       title = "Slime Trouble",
--       objectives = { { id = "kill", text = "Defeat slimes", current = 2, goal = 5 } },
--       reward = "350 coins", collapsible = true, parent = hud,
--   })
--   quest.setProgress("kill", 3)   quest.complete("kill")   quest.setCollapsed(true)
--   quest.setQuest(nil)            -- no active quest: the tracker hides itself
--
-- Contextual by design: it is invisible when there is nothing to track, never
-- wider than ~28% of the screen, and a finished objective gets a check glyph
-- and dimmed text (not just a colour change).

local function use(name)
	local bundle = rawget(_G, "NRUI")
	if bundle and bundle[name] then
		return bundle[name]
	end
	return require(script.Parent.Parent:FindFirstChild(name, true))
end
local Tokens = use("Tokens")
local Motion = use("Motion")
local Sound = use("Sound")
local Util = use("Util")

local QuestTracker = {}

local CHECK, BULLET = "✓", "•"

function QuestTracker.new(props)
	props = props or {}
	local maid = Util.maid()
	local minTouch = Tokens.number("button.minTouch", 44)
	local camera = workspace.CurrentCamera
	local screenWidth = camera and camera.ViewportSize.X or 1280
	local maxWidth = math.max(180, math.floor(screenWidth * (props.maxWidthFraction or 0.28)))

	local root = Util.create("Frame", {
		Name = props.name or "QuestTracker",
		BackgroundColor3 = Tokens.color("color.surface"),
		BackgroundTransparency = if props.plain then 1 else 0.1,
		BorderSizePixel = 0,
		AutomaticSize = Enum.AutomaticSize.Y,
		Size = UDim2.fromOffset(maxWidth, 0),
		LayoutOrder = props.layoutOrder or 0,
		AnchorPoint = props.anchor or Vector2.zero,
		Position = props.position or UDim2.new(),
		Visible = false,
	})
	local constraint = Util.create("UISizeConstraint", { MaxSize = Vector2.new(maxWidth, math.huge), Parent = root })
	Util.corner(root, "md")
	if not props.plain then
		Util.outline(root)
	end
	Util.padding(root, "sm")
	Util.list(root, "vertical", "xs")

	-- header: title (and the collapse toggle, a full-size touch target)
	local header = Util.create(if props.collapsible then "TextButton" else "Frame", {
		Name = "Header",
		BackgroundTransparency = 1,
		Size = UDim2.new(1, 0, 0, if props.collapsible then minTouch else Tokens.textSize("label") + Tokens.number("space.xs", 4)),
		LayoutOrder = 1,
		Parent = root,
	})
	if props.collapsible then
		header.Text = ""
		header.AutoButtonColor = false
	end
	local title = Util.text({ name = "Title", text = "", role = "display", size = "label", color = "color.accent", align = "Left", truncate = true })
	title.Size = UDim2.new(1, if props.collapsible then -minTouch else 0, 1, 0)
	title.Parent = header
	local chevron = nil
	if props.collapsible then
		chevron = Util.text({ name = "Chevron", text = "▾", role = "strong", size = "label" })
		chevron.AnchorPoint = Vector2.new(1, 0)
		chevron.Position = UDim2.fromScale(1, 0)
		chevron.Size = UDim2.new(0, minTouch, 1, 0)
		chevron.Parent = header
	end

	local body = Util.create("Frame", { Name = "Objectives", BackgroundTransparency = 1, AutomaticSize = Enum.AutomaticSize.Y, Size = UDim2.new(1, 0, 0, 0), LayoutOrder = 2, Parent = root })
	Util.list(body, "vertical", "xs")
	local reward = Util.text({ name = "Reward", text = "", size = "caption", color = "color.textMuted", align = "Left", wrap = true, auto = "Y", frameSize = UDim2.new(1, 0, 0, 0) })
	reward.LayoutOrder = 3
	reward.Parent = root

	local rows = {} -- id -> { data, label }
	local collapsed = false
	local self = { Instance = root }

	local function rowText(o)
		local done = o.done or (o.goal and o.current and o.current >= o.goal)
		local count = if o.goal then string.format(" (%d/%d)", math.min(o.current or 0, o.goal), o.goal) else ""
		return (if done then CHECK else BULLET) .. " " .. o.text .. count, done
	end
	local function paintRow(row)
		local text, done = rowText(row.data)
		row.label.Text = text
		row.label.TextColor3 = Tokens.color(if done then "color.textMuted" else "color.text")
		row.label.TextTransparency = if done then 0.3 else 0
	end

	function self.setQuest(quest)
		for _, row in pairs(rows) do
			row.label:Destroy()
		end
		table.clear(rows)
		if not quest or not quest.objectives or #quest.objectives == 0 then
			root.Visible = false -- nothing to track: take no screen space
			return
		end
		title.Text = if Tokens.get("typography.upperCaseTitles", false) then string.upper(quest.title or "") else (quest.title or "")
		reward.Text = if quest.reward then "Reward: " .. quest.reward else ""
		reward.Visible = quest.reward ~= nil and not collapsed
		for i, o in ipairs(quest.objectives) do
			local label = Util.text({ name = "Objective_" .. tostring(o.id), size = "body", align = "Left", wrap = true, auto = "Y", frameSize = UDim2.new(1, 0, 0, 0) })
			label.LayoutOrder = i
			label.Parent = body
			rows[o.id] = { data = table.clone(o), label = label }
			paintRow(rows[o.id])
		end
		root.Visible = true
	end

	function self.setProgress(id, current)
		local row = rows[id]
		if not row then
			return
		end
		local wasDone = select(2, rowText(row.data))
		row.data.current = current
		paintRow(row)
		local isDone = select(2, rowText(row.data))
		if isDone and not wasDone then
			Motion.pop(row.label, 1.08)
			Sound.play("success")
		else
			Sound.play("tick")
		end
	end
	function self.complete(id)
		local row = rows[id]
		if row and not row.data.done then
			row.data.done = true
			paintRow(row)
			Motion.pop(row.label, 1.08)
			Sound.play("success")
		end
	end
	function self.allDone()
		for _, row in pairs(rows) do
			if not select(2, rowText(row.data)) then
				return false
			end
		end
		return next(rows) ~= nil
	end
	function self.setCollapsed(value)
		collapsed = value
		body.Visible = not collapsed
		reward.Visible = not collapsed and reward.Text ~= ""
		if chevron then
			chevron.Text = if collapsed then "▸" else "▾"
		end
	end

	if props.collapsible then
		local controller = Util.bindButton(header, {
			sound = "tick",
			onActivated = function()
				self.setCollapsed(not collapsed)
			end,
		})
		maid.give(controller.destroy)
	end
	if camera then
		maid.give(camera:GetPropertyChangedSignal("ViewportSize"):Connect(function()
			maxWidth = math.max(180, math.floor(camera.ViewportSize.X * (props.maxWidthFraction or 0.28)))
			constraint.MaxSize = Vector2.new(maxWidth, math.huge)
			root.Size = UDim2.fromOffset(maxWidth, 0)
		end))
	end
	maid.give(Tokens.onChanged(function()
		root.BackgroundColor3 = Tokens.color("color.surface")
		title.TextColor3 = Tokens.color("color.accent")
		for _, row in pairs(rows) do
			paintRow(row)
		end
	end))
	function self.destroy()
		maid.clean()
		root:Destroy()
	end

	self.setQuest(if props.objectives then { title = props.title, objectives = props.objectives, reward = props.reward } else nil)
	if props.collapsed then
		self.setCollapsed(true)
	end
	if props.parent then
		root.Parent = props.parent
	end
	return self
end

return QuestTracker
