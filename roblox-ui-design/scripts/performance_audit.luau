-- performance_audit: structural cost (from the snapshot) plus a live sample of
-- what the UI is actually doing each frame.
--
-- Two kinds of numbers come out of this file and they are labelled apart:
--   static   counts read from the instance tree. Exact, but only a proxy for cost.
--   sampled  property-change rates, frame time and memory measured while the
--            game runs in Studio. Real measurements of THIS machine in Studio,
--            not of a phone; use them to compare before/after, not as device FPS.

local function use(name)
	local bundle = rawget(_G, "NRUI")
	if bundle and bundle[name] then
		return bundle[name]
	end
	return require(script.Parent:FindFirstChild(name))
end
local Core = use("nrui_core")

local RunService = game:GetService("RunService")

local Audit = { name = "performance" }

-- ---------------------------------------------------------------- static

function Audit.static(snapshot, cfg, out)
	local p = cfg.performance
	local counts = snapshot.meta.counts
	local byId = Core.index(snapshot)

	if counts.guiObjects > p.maxGuiInstances then
		out:add({
			rule = "perf.instance_count",
			severity = "warn",
			basis = "static",
			path = snapshot.meta.root,
			rect = { x = 0, y = 0, w = 0, h = 0 },
			message = string.format("%d GuiObjects exist under %s (budget %d)", counts.guiObjects, snapshot.meta.root, p.maxGuiInstances),
			measured = { guiObjects = counts.guiObjects, instances = counts.instances },
			fix = "Build panels when they are first opened, pool list rows, and destroy one-off screens (loading, intro) after use.",
		})
	end
	if counts.shown > p.maxVisibleGuiInstances then
		out:add({
			rule = "perf.visible_count",
			severity = "warn",
			basis = "static",
			path = snapshot.meta.root,
			rect = { x = 0, y = 0, w = 0, h = 0 },
			message = string.format("%d GuiObjects are visible at once (budget %d)", counts.shown, p.maxVisibleGuiInstances),
			measured = { visible = counts.shown },
			fix = "Flatten decorative nesting, virtualise long lists, and consider a CanvasGroup for static, complex panels.",
		})
	end

	-- hidden subtrees: built, laid out on every change of their inputs, never shown
	local subtree = {}
	for i = #snapshot.nodes, 1, -1 do
		local n = snapshot.nodes[i]
		subtree[n.id] = (subtree[n.id] or 0) + 1
		if n.parent then
			subtree[n.parent] = (subtree[n.parent] or 0) + subtree[n.id]
		end
	end
	local viewports, canvasGroups, textStrokes, textGradients = 0, 0, 0, 0
	local images = {}
	for _, n in ipairs(snapshot.nodes) do
		local parent = n.parent and byId[n.parent]
		local hiddenRoot = (n.isGuiObject and not n.visible and (not parent or parent.isLayer or parent.shown))
			or (n.isLayer and not n.enabled)
		if hiddenRoot and subtree[n.id] > p.maxHiddenSubtree then
			out:add({
				rule = "perf.large_hidden_subtree",
				severity = "info",
				basis = "static",
				node = n,
				rect = { x = 0, y = 0, w = 0, h = 0 },
				message = string.format("%s is hidden but holds %d GuiObjects that stay in memory and in the layout tree", n.name, subtree[n.id]),
				measured = { descendants = subtree[n.id] },
				fix = "Create it on first open (and optionally destroy it on close) instead of keeping it parented and invisible. Run the live sample to see whether it still updates while hidden.",
			})
		end
		if n.viewportFrame and n.shown then
			viewports += 1
		end
		if n.class == "CanvasGroup" then
			canvasGroups += 1
		end
		if n.text and n.mods then
			if n.mods.stroke then
				textStrokes += 1
			end
			if n.mods.gradient then
				textGradients += 1
			end
		end
		if n.image and n.image ~= "" then
			images[n.image] = (images[n.image] or 0) + 1
		end
		if n.class == "ScrollingFrame" and n.children > 100 then
			out:add({
				rule = "perf.unvirtualized_list",
				severity = "warn",
				basis = "static",
				node = n,
				message = string.format("%s holds %d rows at once; only ~%d can be visible", n.name, n.children, math.max(1, math.floor(n.rect.h / 40))),
				measured = { rows = n.children, windowHeight = Core.round(n.rect.h) },
				fix = "Virtualise: keep a pool of rows sized to the window and rebind them as CanvasPosition changes (see the InventoryGrid component).",
			})
		end
	end
	if viewports > p.maxViewportFrames then
		out:add({
			rule = "perf.viewport_frames",
			severity = "warn",
			basis = "static",
			path = snapshot.meta.root,
			rect = { x = 0, y = 0, w = 0, h = 0 },
			message = string.format("%d ViewportFrames are visible at once (budget %d); each one renders its own 3D scene", viewports, p.maxViewportFrames),
			measured = { viewportFrames = viewports },
			fix = "Use pre-rendered thumbnails for grids and keep live ViewportFrames for the selected item only.",
		})
	end
	local distinctImages = 0
	for _ in pairs(images) do
		distinctImages += 1
	end
	if distinctImages > 60 then
		out:add({
			rule = "perf.image_assets",
			severity = "info",
			basis = "static",
			path = snapshot.meta.root,
			rect = { x = 0, y = 0, w = 0, h = 0 },
			message = string.format("%d distinct image assets are referenced; each is a separate download and texture", distinctImages),
			measured = { distinctImages = distinctImages },
			fix = "Pack icons into sprite sheets (ImageRectOffset / ImageRectSize) and preload only what the first screen needs.",
		})
	end
	return {
		guiObjects = counts.guiObjects,
		visible = counts.shown,
		layers = counts.layers,
		viewportFrames = viewports,
		canvasGroups = canvasGroups,
		strokedText = textStrokes,
		gradientText = textGradients,
		distinctImages = distinctImages,
	}
end

-- ---------------------------------------------------------------- live sample

-- Watches every GuiObject in the snapshot for `seconds` and reports what changed.
-- Yields. Must run where the UI is live (Play, Client datamodel).
function Audit.sample(snapshot, cfg, out)
	local p = cfg.performance
	local seconds = p.sampleSeconds
	local instances = snapshot._instances
	if not instances then
		return { skipped = "snapshot has no live instance handles (it was deserialised)" }
	end
	local byId = Core.index(snapshot)
	local changes = {} -- id -> { total, props = { name -> count } }
	local connections = {}
	local watched = 0
	for id, inst in pairs(instances) do
		if watched >= p.maxWatched then
			break
		end
		if inst:IsA("GuiObject") then
			watched += 1
			local rec = { total = 0, props = {} }
			changes[id] = rec
			table.insert(
				connections,
				inst.Changed:Connect(function(prop)
					rec.total += 1
					rec.props[prop] = (rec.props[prop] or 0) + 1
				end)
			)
			for _, prop in ipairs({ "AbsoluteSize", "AbsolutePosition" }) do
				table.insert(
					connections,
					inst:GetPropertyChangedSignal(prop):Connect(function()
						rec.layout = (rec.layout or 0) + 1
					end)
				)
			end
		end
	end
	local added, removed = 0, 0
	local rootInst = nil
	for _, n in ipairs(snapshot.nodes) do
		if n.isLayer then
			local layer = instances[n.id]
			if layer then
				table.insert(connections, layer.DescendantAdded:Connect(function()
					added += 1
				end))
				table.insert(connections, layer.DescendantRemoving:Connect(function()
					removed += 1
				end))
				rootInst = rootInst or layer
			end
		end
	end

	local frames = {}
	local signal = if RunService:IsClient() and RunService:IsRunning() then RunService.RenderStepped else RunService.Heartbeat
	table.insert(connections, signal:Connect(function(dt)
		table.insert(frames, dt)
	end))

	local stats = game:GetService("Stats")
	local function memory(tag)
		local ok, mb = pcall(function()
			return stats:GetMemoryUsageMbForTag(Enum.DeveloperMemoryTag[tag])
		end)
		return if ok then mb else nil
	end
	local memBefore = memory("Gui")

	task.wait(seconds)

	for _, c in ipairs(connections) do
		c:Disconnect()
	end

	local elapsed = 0
	for _, dt in ipairs(frames) do
		elapsed += dt
	end
	elapsed = math.max(elapsed, 0.001)
	table.sort(frames)
	local p95 = frames[math.max(1, math.ceil(#frames * 0.95))] or 0
	local avg = elapsed / math.max(1, #frames)

	local hot = {}
	local totalChanges, layoutChanges, hiddenActive = 0, 0, 0
	for id, rec in pairs(changes) do
		totalChanges += rec.total
		layoutChanges += rec.layout or 0
		local hz = rec.total / elapsed
		if hz >= p.perFrameHz then
			local n = byId[id]
			local props = {}
			for prop, count in pairs(rec.props) do
				table.insert(props, { prop = prop, hz = Core.round(count / elapsed, 1) })
			end
			table.sort(props, function(a, b)
				return a.hz > b.hz
			end)
			table.insert(hot, { node = n, hz = hz, props = props, layout = (rec.layout or 0) / elapsed })
		end
	end
	table.sort(hot, function(a, b)
		return a.hz > b.hz
	end)

	for _, h in ipairs(hot) do
		local n = h.node
		local names = {}
		for i = 1, math.min(3, #h.props) do
			table.insert(names, string.format("%s %.0f/s", h.props[i].prop, h.props[i].hz))
		end
		local hidden = not n.shown
		if hidden then
			hiddenActive += 1
		end
		out:add({
			rule = if hidden then "perf.hidden_ui_updating" else "perf.per_frame_update",
			severity = if hidden then "warn" else (if h.layout >= p.perFrameHz then "warn" else "info"),
			basis = "sampled",
			node = n,
			rect = if hidden then { x = 0, y = 0, w = 0, h = 0 } else nil,
			message = string.format(
				"%s changed %.0f times/s over %.1fs (%s)%s",
				n.name,
				h.hz,
				elapsed,
				table.concat(names, ", "),
				if hidden then " while not visible" else (if h.layout >= p.perFrameHz then ", forcing a layout pass each frame" else "")
			),
			measured = { changesPerSecond = Core.round(h.hz, 1), properties = h.props, layoutChangesPerSecond = Core.round(h.layout, 1), visible = n.shown },
			fix = if hidden
				then "Stop the update loop when the screen closes: disconnect the signal or gate it on visibility."
				else "Drive it from an event (value changed) instead of every frame; if it is an animation, tween a UIScale/transparency rather than Size/Position, and only while it is on screen.",
		})
	end

	local churn = (added + removed) / elapsed
	if churn > 30 then
		out:add({
			rule = "perf.instance_churn",
			severity = "warn",
			basis = "sampled",
			path = snapshot.meta.root,
			rect = { x = 0, y = 0, w = 0, h = 0 },
			message = string.format("%.0f GUI instances are created or destroyed per second", churn),
			measured = { addedPerSecond = Core.round(added / elapsed, 1), removedPerSecond = Core.round(removed / elapsed, 1) },
			fix = "Pool and reuse rows, damage numbers and toasts instead of Instance.new / Destroy each time.",
		})
	end

	local memAfter = memory("Gui")
	return {
		basis = "sampled in Studio; not a device measurement",
		seconds = Core.round(elapsed, 2),
		watched = watched,
		frames = #frames,
		frameMsAvg = Core.round(avg * 1000, 2),
		frameMsP95 = Core.round(p95 * 1000, 2),
		propertyChangesPerSecond = Core.round(totalChanges / elapsed, 1),
		layoutChangesPerSecond = Core.round(layoutChanges / elapsed, 1),
		perFrameInstances = #hot,
		hiddenInstancesUpdating = hiddenActive,
		instancesAddedPerSecond = Core.round(added / elapsed, 1),
		instancesRemovedPerSecond = Core.round(removed / elapsed, 1),
		guiMemoryMb = memAfter and Core.round(memAfter, 2) or nil,
		guiMemoryDeltaMb = (memAfter and memBefore) and Core.round(memAfter - memBefore, 3) or nil,
	}
end

-- opts.sample: true | false | nil (nil = sample only when the game is running)
function Audit.run(snapshot, cfg, opts)
	cfg = cfg or Core.config()
	opts = opts or {}
	local out = Core.collector(cfg, "performance")
	local result = {}
	result.static = Audit.static(snapshot, cfg, out)
	local wantSample = opts.sample
	if wantSample == nil then
		wantSample = RunService:IsRunning()
	end
	if wantSample then
		result.sampled = Audit.sample(snapshot, cfg, out)
	else
		result.sampled = {
			skipped = if opts.sample == false
				then "not sampled: sampling was turned off for this run"
				else "not sampled: the game is not running (Edit mode shows no runtime updates)",
		}
	end
	local collected = out:result()
	result.findings = collected.findings
	result.suppressed = collected.suppressed
	return result
end

return Audit
