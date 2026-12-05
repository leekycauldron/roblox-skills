-- composition_audit: how the UI uses the screen. Measures coverage, how much
-- of the play area is blocked, and where the weight sits, and flags the
-- structural habits that make generated UI look generic.
--
-- The numbers are measured from element rects. Whether a composition is GOOD
-- is still a judgment call; these findings point at where to look.

local function use(name)
	local bundle = rawget(_G, "NRUI")
	if bundle and bundle[name] then
		return bundle[name]
	end
	return require(script.Parent:FindFirstChild(name))
end
local Core = use("nrui_core")

local Audit = { name = "composition" }

local COLS, ROWS = 64, 36

function Audit.run(snapshot, cfg)
	cfg = cfg or Core.config()
	local c = cfg.composition
	local out = Core.collector(cfg, "composition")
	local screen = Core.screenRect(snapshot)
	local screenArea = Core.area(screen)
	local rendered = Core.rendered(snapshot)

	-- Is a modal / full-screen menu open? Then covering the screen is the point.
	local menuOpen = false
	for _, n in ipairs(rendered) do
		if n.vis and (Core.area(n.vis) >= screenArea * 0.8 and (n.active or n.bgT < 0.9)) or (n.flags and n.flags.modal) then
			menuOpen = true
			break
		end
	end

	local grid = table.create(COLS * ROWS, false)
	local cellW, cellH = screen.w / COLS, screen.h / ROWS
	local painted = {}
	for _, n in ipairs(rendered) do
		if n.paints and n.vis and not Core.hasFlag(snapshot, n, "decorative") then
			local r = Core.intersect(n.vis, screen)
			if r then
				table.insert(painted, n)
				local x1, x2 = math.floor(r.x / cellW), math.min(COLS - 1, math.floor((r.x + r.w - 0.01) / cellW))
				local y1, y2 = math.floor(r.y / cellH), math.min(ROWS - 1, math.floor((r.y + r.h - 0.01) / cellH))
				for gy = y1, y2 do
					for gx = x1, x2 do
						grid[gy * COLS + gx + 1] = true
					end
				end
			end
		end
	end

	local covered, centerCovered, centerCells = 0, 0, 0
	local quadrants = { 0, 0, 0, 0 } -- TL, TR, BL, BR
	for gy = 0, ROWS - 1 do
		for gx = 0, COLS - 1 do
			local inCenter = gx >= COLS * 0.3 and gx < COLS * 0.7 and gy >= ROWS * 0.25 and gy < ROWS * 0.75
			if inCenter then
				centerCells += 1
			end
			if grid[gy * COLS + gx + 1] then
				covered += 1
				if inCenter then
					centerCovered += 1
				end
				local q = (if gy < ROWS / 2 then 0 else 2) + (if gx < COLS / 2 then 1 else 2)
				quadrants[q] += 1
			end
		end
	end
	local coverage = covered / (COLS * ROWS)
	local centerCoverage = centerCovered / math.max(1, centerCells)
	local shares = {}
	for i = 1, 4 do
		shares[i] = if covered > 0 then quadrants[i] / covered else 0
	end

	if not menuOpen then
		if coverage > c.maxHudCoverage then
			out:add({
				rule = "composition.hud_coverage",
				severity = "warn",
				path = snapshot.meta.root,
				rect = { x = 0, y = 0, w = 0, h = 0 },
				message = string.format("The HUD covers %d%% of the screen during play (guide: under %d%%)", coverage * 100, c.maxHudCoverage * 100),
				measured = { coverage = Core.round(coverage, 3) },
				fix = "Demote secondary information into menus, show contextual elements only when relevant, and shrink or remove backing panels.",
			})
		end
		if centerCoverage > c.maxCenterCoverage then
			local cx = { x = screen.w * 0.3, y = screen.h * 0.25, w = screen.w * 0.4, h = screen.h * 0.5 }
			out:add({
				rule = "composition.center_obstructed",
				severity = "warn",
				path = snapshot.meta.root,
				rect = cx,
				message = string.format("%d%% of the central play area is covered by UI (guide: under %d%%)", centerCoverage * 100, c.maxCenterCoverage * 100),
				measured = { centerCoverage = Core.round(centerCoverage, 3), centerRect = Core.roundRect(cx) },
				fix = "Keep the middle of the screen for the game: move readouts to the edges and make prompts transient.",
			})
		end
		local names = { "top-left", "top-right", "bottom-left", "bottom-right" }
		for i = 1, 4 do
			if shares[i] > c.maxQuadrantShare and #painted >= 8 and coverage > 0.04 then
				out:add({
					rule = "composition.corner_crowding",
					severity = "info",
					path = snapshot.meta.root,
					rect = {
						x = if i % 2 == 1 then 0 else screen.w / 2,
						y = if i <= 2 then 0 else screen.h / 2,
						w = screen.w / 2,
						h = screen.h / 2,
					},
					message = string.format("%d%% of all HUD area is packed into the %s quadrant", shares[i] * 100, names[i]),
					measured = { quadrantShare = Core.round(shares[i], 2), quadrant = names[i] },
					fix = "Spread by function: status in one corner, currencies in another, actions near the thumbs, objectives up top.",
				})
			end
		end
	end

	-- Structural habits ------------------------------------------------------
	local kids = {}
	for _, n in ipairs(rendered) do
		if n.parent then
			kids[n.parent] = kids[n.parent] or {}
			table.insert(kids[n.parent], n)
		end
	end

	-- a backing panel whose whole job is to hold one short stat
	for _, n in ipairs(rendered) do
		if n.class == "Frame" and n.bgT < 0.6 and not n.interactive and not Core.hasFlag(snapshot, n, "decorative") then
			local list = kids[n.id] or {}
			local texts, others = {}, 0
			for _, child in ipairs(list) do
				if child.text and child.textLen > 0 then
					table.insert(texts, child)
				elseif child.paints or child.interactive or child.children > 0 then
					others += 1
				end
			end
			if #texts == 1 and others == 0 and texts[1].textLen <= 14 and not texts[1].interactive and n.rect.w < screen.w * 0.35 then
				local hasShape = n.mods and (n.mods.stroke or n.mods.gradient)
				if not hasShape then
					out:add({
						rule = "composition.panel_for_one_stat",
						severity = "info",
						basis = "heuristic",
						node = n,
						message = string.format('%s is a plain box whose only content is "%s"', n.name, texts[1].text),
						fix = "Drop the box and give the text an outline, or make it a designed chip with an icon. A bare rectangle behind a number adds clutter, not hierarchy.",
					})
				end
			end
		end
	end

	-- depth cues: outlines, gradients, images
	local buttons, flatButtons, translucentPanels, panels, roundedRects = 0, 0, 0, 0, 0
	local nestingDepth = 0
	for _, n in ipairs(rendered) do
		if n.isButton and n.paints then
			buttons += 1
			local dimensional = (n.mods and (n.mods.stroke or n.mods.gradient)) or (n.image and n.image ~= "")
			if not dimensional then
				-- a child image/stroke also counts
				for _, child in ipairs(kids[n.id] or {}) do
					if (child.image and child.image ~= "") or (child.mods and (child.mods.stroke or child.mods.gradient)) then
						dimensional = true
					end
				end
			end
			if not dimensional then
				flatButtons += 1
			end
		end
		if n.class == "Frame" and n.paints and n.children > 0 then
			panels += 1
			if n.bgT >= 0.25 and n.bgT <= 0.9 then
				translucentPanels += 1
			end
		end
		if n.paints and n.mods and n.mods.corner and not n.text then
			roundedRects += 1
		end
		if n.class == "Frame" and n.paints then
			-- how many painted frames is this one nested inside?
			local depth, cur = 0, n
			local byId = Core.index(snapshot)
			while cur.parent do
				cur = byId[cur.parent]
				if cur.class == "Frame" and cur.paints then
					depth += 1
				end
			end
			nestingDepth = math.max(nestingDepth, depth)
		end
	end
	local genre = cfg.genre
	if buttons >= 6 and flatButtons / buttons > 0.8 and genre ~= "competitive" then
		out:add({
			rule = "composition.flat_buttons",
			severity = "info",
			basis = "heuristic",
			path = snapshot.meta.root,
			rect = { x = 0, y = 0, w = 0, h = 0 },
			message = string.format("%d of %d buttons are flat fills with no outline, gradient, shadow or art", flatButtons, buttons),
			measured = { buttons = buttons, flat = flatButtons },
			fix = "If the genre is playful (simulator, collection, tycoon) give buttons depth: a darker bottom edge, a top highlight gradient and a 2px outline. Flat is a valid choice for competitive HUDs; confirm against the visual direction.",
		})
	end
	if panels >= 4 and translucentPanels / panels > 0.6 then
		out:add({
			rule = "composition.excess_transparency",
			severity = "info",
			basis = "heuristic",
			path = snapshot.meta.root,
			rect = { x = 0, y = 0, w = 0, h = 0 },
			message = string.format("%d of %d panels are semi-transparent; text on them changes contrast with the scene", translucentPanels, panels),
			measured = { panels = panels, translucent = translucentPanels },
			fix = "Use opaque (or nearly opaque) surfaces for anything holding text; keep transparency for scrims.",
		})
	end
	if nestingDepth >= 3 then
		out:add({
			rule = "composition.nested_containers",
			severity = "info",
			basis = "heuristic",
			path = snapshot.meta.root,
			rect = { x = 0, y = 0, w = 0, h = 0 },
			message = string.format("Painted frames are nested %d deep (box inside box inside box)", nestingDepth + 1),
			measured = { depth = nestingDepth + 1 },
			fix = "Group with spacing and alignment first; add a container only when it carries meaning (a card, a modal).",
		})
	end

	local result = out:result()
	result.stats = {
		coverage = Core.round(coverage, 3),
		centerCoverage = Core.round(centerCoverage, 3),
		quadrantShare = { topLeft = Core.round(shares[1], 2), topRight = Core.round(shares[2], 2), bottomLeft = Core.round(shares[3], 2), bottomRight = Core.round(shares[4], 2) },
		paintedElements = #painted,
		buttons = buttons,
		flatButtons = flatButtons,
		panels = panels,
		translucentPanels = translucentPanels,
		menuOpen = menuOpen,
	}
	return result
end

return Audit
