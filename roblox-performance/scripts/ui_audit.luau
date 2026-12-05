--!nonstrict
-- UI audit. In Edit mode it inspects StarterGui; on a running client it
-- inspects the live PlayerGui (which is where runtime-built UI and UI
-- duplication show up). Read-only.

local Players = game:GetService("Players")
local RunService = game:GetService("RunService")

local Util = require(script.Parent.Util)

local UiAudit = {}

local DEFAULTS = {
	top = 12,
	guiObjectsHigh = 4000,
	guiObjectsMedium = 1500,
	listChildrenHigh = 150, -- children in one ScrollingFrame / layout container
	viewportFramesHigh = 8,
	gradientsStrokesHigh = 600,
}

function UiAudit.run(args)
	args = args or {}
	local th = setmetatable(args.thresholds or {}, { __index = DEFAULTS })
	local top = args.top or th.top

	local root: Instance? = nil
	local source = "StarterGui"
	if RunService:IsRunning() and RunService:IsClient() and Players.LocalPlayer then
		root = Players.LocalPlayer:FindFirstChildOfClass("PlayerGui")
		source = "PlayerGui"
	end
	root = root or Util.service("StarterGui")
	if not root then
		return { schema = "perfkit.ui/1", error = "no GUI container available in this context" }
	end

	local c = {
		screenGuis = 0,
		enabledScreenGuis = 0,
		guiObjects = 0,
		visibleGuiObjects = 0,
		textObjects = 0,
		richText = 0,
		textScaled = 0,
		images = 0,
		viewportFrames = 0,
		canvasGroups = 0,
		gradients = 0,
		strokes = 0,
		scrollingFrames = 0,
		localScripts = 0,
		resetOnSpawnGuis = 0,
	}
	local perScreen = {}
	local bigLists = {}
	local names = {}
	local duplicates = {}

	for _, gui in root:GetChildren() do
		if gui:IsA("LayerCollector") and not Util.isPerfKit(gui) then
			c.screenGuis += 1
			if gui.Enabled then
				c.enabledScreenGuis += 1
			end
			if gui:IsA("ScreenGui") and gui.ResetOnSpawn then
				c.resetOnSpawnGuis += 1
			end
			names[gui.Name] = (names[gui.Name] or 0) + 1
			local count = 0
			for _, d in gui:GetDescendants() do
				local cn = d.ClassName
				if d:IsA("GuiObject") then
					count += 1
					c.guiObjects += 1
					if d.Visible then
						c.visibleGuiObjects += 1
					end
					if cn == "TextLabel" or cn == "TextButton" or cn == "TextBox" then
						c.textObjects += 1
						if d.RichText then
							c.richText += 1
						end
						if d.TextScaled then
							c.textScaled += 1
						end
					elseif cn == "ImageLabel" or cn == "ImageButton" then
						c.images += 1
					elseif cn == "ViewportFrame" then
						c.viewportFrames += 1
					elseif cn == "CanvasGroup" then
						c.canvasGroups += 1
					elseif cn == "ScrollingFrame" then
						c.scrollingFrames += 1
					end
					if cn == "ScrollingFrame" or d:FindFirstChildWhichIsA("UIGridStyleLayout") then
						local kids = 0
						for _, k in d:GetChildren() do
							if k:IsA("GuiObject") then
								kids += 1
							end
						end
						if kids >= th.listChildrenHigh then
							table.insert(bigLists, { path = Util.path(d), children = kids, descendants = #d:GetDescendants() })
						end
					end
				elseif cn == "UIGradient" then
					c.gradients += 1
				elseif cn == "UIStroke" then
					c.strokes += 1
				elseif cn == "LocalScript" then
					c.localScripts += 1
				end
			end
			perScreen[Util.path(gui)] = count
		end
	end
	for name, n in names do
		if n > 1 then
			table.insert(duplicates, { name = name, copies = n })
		end
	end
	table.sort(bigLists, function(a, b)
		return a.children > b.children
	end)

	local findings = {}
	local function add(id, severity, title, detail, fix, provenance, instances)
		table.insert(findings, {
			id = id,
			severity = severity,
			title = title,
			detail = detail,
			fix = fix,
			provenance = provenance or Util.Provenance.Static,
			instances = instances,
		})
	end

	if source == "PlayerGui" and #duplicates > 0 then
		local list = {}
		for _, d in duplicates do
			table.insert(list, string.format("%s x%d", d.name, d.copies))
		end
		add(
			"ui.duplicates",
			"high",
			string.format("%d ScreenGui name(s) exist more than once in PlayerGui", #duplicates),
			"Duplicate top-level GUIs usually mean a GUI is cloned on every respawn/round without removing the previous copy, so its scripts and connections run multiple times.",
			"Create the GUI once (ResetOnSpawn = false) or destroy the old copy before cloning. Re-run after several respawns to confirm the count stays at 1.",
			Util.Provenance.Measured,
			list
		)
	end
	if c.guiObjects >= th.guiObjectsMedium then
		add(
			"ui.total",
			if c.guiObjects >= th.guiObjectsHigh then "high" else "medium",
			string.format("%d GuiObjects under %s (%d visible)", c.guiObjects, source, c.visibleGuiObjects),
			"Layout and rendering cost grows with live GuiObjects; hidden ones still cost memory and layout when their ancestors change.",
			"Build screens lazily when opened, destroy or pool rows that are off screen, and virtualize long lists.",
			Util.Provenance.Static
		)
	end
	for i = 1, math.min(#bigLists, 5) do
		local l = bigLists[i]
		add(
			"ui.long_list",
			"medium",
			string.format("List with %d child items (%s)", l.children, l.path),
			string.format("%d descendants. Every item is laid out even when scrolled out of view.", l.descendants),
			"Virtualize: keep only the visible rows plus a small buffer and recycle them as the user scrolls. Coordinate with roblox-ui-design so scroll behaviour is preserved.",
			Util.Provenance.Static,
			{ l.path }
		)
	end
	if c.viewportFrames >= th.viewportFramesHigh then
		add(
			"ui.viewportframes",
			"medium",
			string.format("%d ViewportFrames in UI", c.viewportFrames),
			"Each visible ViewportFrame is an extra scene render.",
			"Populate only visible frames; replace static item previews with pre-rendered images.",
			Util.Provenance.Static
		)
	end
	if c.gradients + c.strokes >= th.gradientsStrokesHigh then
		add(
			"ui.effects",
			"low",
			string.format("%d UIGradients and %d UIStrokes", c.gradients, c.strokes),
			"Strokes on text are comparatively expensive on low-end mobile, especially on text that changes often.",
			"Keep strokes on headings and key numbers; drop them from list rows that repeat many times.",
			Util.Provenance.Static
		)
	end

	return {
		schema = "perfkit.ui/1",
		context = Util.contextName(),
		source = source,
		counts = c,
		largestScreens = Util.top(perScreen, top, "path", "guiObjects"),
		longLists = bigLists,
		duplicateScreenGuis = duplicates,
		findings = findings,
		note = "Per-frame UI updates are a code pattern: see script_audit.py rule ui-write-per-frame.",
		provenance = if source == "PlayerGui" then Util.Provenance.Measured else Util.Provenance.Static,
	}
end

return UiAudit
