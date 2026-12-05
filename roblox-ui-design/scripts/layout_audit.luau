-- layout_audit: off-screen, clipped, mis-anchored, misaligned and unreachable
-- content, measured from a ui_inspector snapshot.

local function use(name)
	local bundle = rawget(_G, "NRUI")
	if bundle and bundle[name] then
		return bundle[name]
	end
	return require(script.Parent:FindFirstChild(name))
end
local Core = use("nrui_core")

local Audit = { name = "layout" }

local function hasText(n)
	return n.text ~= nil and n.textLen > 0 and n.textT < 1
end

local function matters(n)
	-- elements whose visibility a player would miss
	return n.interactive or hasText(n) or (n.image ~= nil and n.image ~= "" and n.imageT < 1)
end

local function childrenOf(snapshot)
	if snapshot._kids then
		return snapshot._kids
	end
	local kids = {}
	for _, n in ipairs(snapshot.nodes) do
		if n.parent then
			kids[n.parent] = kids[n.parent] or {}
			table.insert(kids[n.parent], n)
		end
	end
	snapshot._kids = kids
	return kids
end
Audit.childrenOf = childrenOf

local function checkOffscreen(snapshot, cfg, out)
	local screen = Core.screenRect(snapshot)
	local tol = cfg.layout.offscreenTolerance
	for _, n in ipairs(Core.rendered(snapshot)) do
		if matters(n) and not Core.scrollAncestor(snapshot, n) then
			local r = n.vis or n.rect
			local inside = Core.intersect(r, { x = -tol, y = -tol, w = screen.w + 2 * tol, h = screen.h + 2 * tol })
			local outside = 1 - Core.area(inside) / math.max(1, Core.area(r))
			if outside > cfg.layout.offscreenWarnFraction then
				local fully = outside >= 0.999
				out:add({
					rule = "layout.offscreen",
					severity = if (n.interactive and outside > 0.35) or fully then "error" else "warn",
					node = n,
					rect = n.rect,
					message = string.format(
						"%s is %d%% outside the %dx%d viewport",
						n.name,
						math.floor(outside * 100 + 0.5),
						screen.w,
						screen.h
					),
					measured = {
						outsideFraction = Core.round(outside, 2),
						overflowLeft = math.max(0, Core.round(-r.x)),
						overflowTop = math.max(0, Core.round(-r.y)),
						overflowRight = math.max(0, Core.round(r.x + r.w - screen.w)),
						overflowBottom = math.max(0, Core.round(r.y + r.h - screen.h)),
					},
					fix = "Position with Scale plus an AnchorPoint on the edge it hugs; clamp fixed sizes with UISizeConstraint or switch them to Scale.",
				})
			end
		end
	end
end

local function checkClipping(snapshot, cfg, out)
	for _, n in ipairs(snapshot.nodes) do
		if n.isGuiObject and n.shown and not Core.hasFlag(snapshot, n, "ignore") then
			-- text that does not fit its own box
			if hasText(n) and n.rect.w > 0 and n.rect.h > 0 then
				local overX = n.textBounds[1] - n.rect.w
				local overY = n.textBounds[2] - n.rect.h
				if n.textFits == false or overX > 1 or overY > 1 then
					if n.textTruncate then
						out:add({
							rule = "layout.text_truncated",
							severity = "warn",
							node = n,
							message = string.format('Text "%s" is truncated with an ellipsis', string.sub(n.text, 1, 40)),
							measured = { textBounds = n.textBounds, box = { n.rect.w, n.rect.h } },
							fix = "Shorten the copy, widen the label, or let it wrap (TextWrapped + AutomaticSize.Y).",
						})
					else
						out:add({
							rule = "layout.text_clipped",
							severity = "error",
							node = n,
							message = string.format('Text "%s" does not fit its %dx%d box', string.sub(n.text, 1, 40), n.rect.w, n.rect.h),
							measured = { textBounds = n.textBounds, box = { n.rect.w, n.rect.h }, textSize = n.textSize },
							fix = "Use AutomaticSize or a larger box; if the box must stay fixed, TextScaled with a UITextSizeConstraint (min >= 12).",
						})
					end
				end
			end
			-- Fits today, but not once the text grows: a phone's minimum text size, a translation or a
			-- wider font scales TextSize up after layout, and a fixed-height wrapped box then drops whole
			-- lines with no ellipsis (TextFits goes false only on the device, never in Studio).
			local growth = cfg.layout.textGrowth
			if
				growth
				and growth > 1
				and hasText(n)
				and not n.textScaled
				and not n.textTruncate
				and n.textFits ~= false
				and n.rect.w > 0
				and n.rect.h > 0
				and (n.textSize or 0) > 0
			then
				local auto = n.autoSize or ""
				local growsY = auto == "Y" or auto == "XY"
				local growsX = auto == "X" or auto == "XY"
				local lineH = n.textSize * (n.lineHeight or 1)
				local lines = math.max(1, math.floor(n.textBounds[2] / lineH + 0.5))
				local overY, overX = 0, 0
				if n.textWrapped then
					-- the text laid out on one line, grown, re-wrapped into the same width
					local grownLines = math.max(lines, math.ceil(n.textBounds[1] * lines * growth / n.rect.w - 0.05))
					overY = grownLines * lineH * growth - n.rect.h
				else
					overX = n.textBounds[1] * growth - n.rect.w
					overY = lines * lineH * growth - n.rect.h
				end
				if (not growsY and overY > 1) or (not growsX and overX > 1) then
					out:add({
						rule = "layout.text_no_headroom",
						severity = "warn",
						basis = "heuristic",
						node = n,
						message = string.format(
							'Text "%s" fits now but not at %.1fx its size (phone min text size, translations)',
							string.sub(n.text, 1, 40),
							growth
						),
						measured = {
							textBounds = n.textBounds,
							box = { n.rect.w, n.rect.h },
							textSize = n.textSize,
							overflowAtGrowth = { Core.round(math.max(0, overX)), Core.round(math.max(0, overY)) },
						},
						fix = "Let the box follow its text: AutomaticSize.Y on the label (and on the frame holding it), "
							.. "stacked in a UIListLayout so siblings move instead of overlapping. Never size a wrapping "
							.. "box to the design TextSize.",
					})
				end
			end
			-- zero-size but meant to be seen
			if matters(n) and (n.rect.w <= 0 or n.rect.h <= 0) then
				out:add({
					rule = "layout.zero_size",
					severity = if n.interactive then "error" else "warn",
					node = n,
					rect = { x = n.rect.x - 6, y = n.rect.y - 6, w = 12, h = 12 },
					message = string.format("%s is visible but has zero size (%dx%d)", n.name, n.rect.w, n.rect.h),
					measured = { size = n.size },
					fix = "Give it a non-zero Size or AutomaticSize; check that a parent layout is not collapsing it.",
				})
			end
			-- cut off by a clipping ancestor (not counting scroll content, which is meant to clip)
			if matters(n) and n.rect.w > 0 and n.rect.h > 0 and not Core.scrollAncestor(snapshot, n) then
				local visArea = Core.area(n.vis)
				local hidden = 1 - visArea / Core.area(n.rect)
				if hidden > cfg.layout.clipWarnFraction then
					out:add({
						rule = "layout.clipped_by_ancestor",
						severity = if n.interactive or hidden > 0.5 then "error" else "warn",
						node = n,
						rect = n.rect,
						message = string.format("%s is %d%% hidden by a ClipsDescendants ancestor", n.name, math.floor(hidden * 100 + 0.5)),
						measured = { hiddenFraction = Core.round(hidden, 2) },
						fix = "Move it inside the clipping frame's bounds, enlarge that frame, or turn ClipsDescendants off if clipping is not needed.",
					})
				end
			end
		end
	end
end

local function checkAnchors(snapshot, cfg, out)
	local byId = Core.index(snapshot)
	for _, n in ipairs(Core.rendered(snapshot)) do
		local parent = n.parent and byId[n.parent]
		local managed = parent and parent.mods and parent.mods.layout
		if parent and not managed and not n.rot then
			for axis = 1, 2 do
				local scale = n.pos[axis * 2 - 1]
				local offset = n.pos[axis * 2]
				local anchor = n.anchor[axis]
				local sizePx = if axis == 1 then n.rect.w else n.rect.h
				local axisName = if axis == 1 then "X" else "Y"
				if math.abs(scale - 0.5) < 0.001 and anchor == 0 and math.abs(offset) < 1 and sizePx > 8 then
					out:add({
						rule = "layout.anchor_mismatch",
						severity = "warn",
						basis = "heuristic",
						node = n,
						message = string.format(
							"%s sits at Position %s = 0.5 with AnchorPoint.%s = 0, so its edge (not its centre) is centred",
							n.name,
							axisName,
							axisName
						),
						measured = { position = n.pos, anchor = n.anchor },
						fix = string.format("Set AnchorPoint.%s to 0.5 to centre it.", axisName),
					})
				elseif scale >= 0.9 and anchor == 0 and offset > -sizePx + 1 and sizePx > 8 then
					out:add({
						rule = "layout.anchor_mismatch",
						severity = "warn",
						basis = "heuristic",
						node = n,
						message = string.format(
							"%s is positioned from the far edge (Position %s scale %.2f) but AnchorPoint.%s is 0, so it overflows by up to %dpx",
							n.name,
							axisName,
							scale,
							axisName,
							sizePx + offset
						),
						measured = { position = n.pos, anchor = n.anchor },
						fix = string.format("Set AnchorPoint.%s to 1 and use a small negative offset for the margin.", axisName),
					})
				end
			end
			-- big fixed pixel sizes do not survive small phones
			local sx, ox, sy, oy = n.size[1], n.size[2], n.size[3], n.size[4]
			if (sx == 0 and ox > 600) or (sy == 0 and oy > 340) then
				local hasMax = n.mods and (n.mods.sizeConstraint or n.mods.aspect or n.mods.scale)
				if not hasMax then
					out:add({
						rule = "layout.fixed_size_too_large",
						severity = "warn",
						basis = "heuristic",
						node = n,
						message = string.format("%s has a fixed %dx%d px size that cannot fit a 667x375 phone", n.name, ox, oy),
						measured = { size = n.size },
						fix = "Size with Scale (plus UISizeConstraint max) or scale the panel with a UIScale driven by viewport size.",
					})
				end
			end
		end
	end
end

local function checkSiblings(snapshot, cfg, out)
	local kids = childrenOf(snapshot)
	local byId = Core.index(snapshot)
	local lo, hi = cfg.layout.nearMissMin, cfg.layout.nearMissMax
	for parentId, list in pairs(kids) do
		local parent = byId[parentId]
		local managed = parent.mods and parent.mods.layout
		local shown = {}
		for _, n in ipairs(list) do
			if n.isGuiObject and n.shown and n.paints and n.rect.w > 0 and n.rect.h > 0 and not n.rot then
				table.insert(shown, n)
			end
		end
		if not managed and #shown >= 2 and #shown <= 40 and not Core.hasFlag(snapshot, parent, "ignore") then
			-- near-miss alignment: edges that are almost, but not exactly, lined up
			local reported = {}
			for i = 1, #shown do
				for j = i + 1, #shown do
					local a, b = shown[i], shown[j]
					if a.class == b.class and not reported[a.id] and not reported[b.id] then
						local sameRow = math.abs(a.rect.y - b.rect.y) <= hi and math.abs(a.rect.h - b.rect.h) <= hi
						local sameCol = math.abs(a.rect.x - b.rect.x) <= hi and math.abs(a.rect.w - b.rect.w) <= hi
						local dTop = math.abs(a.rect.y - b.rect.y)
						local dLeft = math.abs(a.rect.x - b.rect.x)
						local dH = math.abs(a.rect.h - b.rect.h)
						local dW = math.abs(a.rect.w - b.rect.w)
						local problem = nil
						if sameRow and not Core.intersect(a.rect, b.rect) then
							if dTop >= lo then
								problem = string.format("tops differ by %dpx", dTop)
							elseif dH >= lo then
								problem = string.format("heights differ by %dpx", dH)
							end
						elseif sameCol and not Core.intersect(a.rect, b.rect) then
							if dLeft >= lo then
								problem = string.format("left edges differ by %dpx", dLeft)
							elseif dW >= lo then
								problem = string.format("widths differ by %dpx", dW)
							end
						end
						if problem then
							reported[b.id] = true
							out:add({
								rule = "layout.misaligned_siblings",
								severity = "warn",
								node = b,
								message = string.format("%s and %s are almost aligned: %s", a.name, b.name, problem),
								measured = { a = Core.roundRect(a.rect), b = Core.roundRect(b.rect) },
								related = { a.path },
								fix = "Put the siblings in a UIListLayout/UIGridLayout, or give them identical Size and edge Position values.",
							})
						end
					end
				end
			end
			-- uneven spacing along a row or column of same-class siblings
			for _, axis in ipairs({ "x", "y" }) do
				local dim = if axis == "x" then "w" else "h"
				local cross = if axis == "x" then "y" else "x"
				local groups = {}
				for _, n in ipairs(shown) do
					local key = n.class .. ":" .. tostring(math.floor(n.rect[cross] / (hi + 1)))
					groups[key] = groups[key] or {}
					table.insert(groups[key], n)
				end
				for _, group in pairs(groups) do
					if #group >= 3 then
						table.sort(group, function(a, b)
							return a.rect[axis] < b.rect[axis]
						end)
						local gaps, minGap, maxGap = {}, math.huge, -math.huge
						for i = 2, #group do
							local g = group[i].rect[axis] - (group[i - 1].rect[axis] + group[i - 1].rect[dim])
							table.insert(gaps, Core.round(g))
							minGap = math.min(minGap, g)
							maxGap = math.max(maxGap, g)
						end
						if minGap >= 0 and maxGap - minGap >= math.max(lo, 2) and maxGap - minGap <= 24 then
							out:add({
								rule = "layout.uneven_spacing",
								severity = "info",
								node = group[1],
								rect = {
									x = group[1].rect.x,
									y = group[1].rect.y,
									w = group[#group].rect.x + group[#group].rect.w - group[1].rect.x,
									h = group[#group].rect.y + group[#group].rect.h - group[1].rect.y,
								},
								message = string.format(
									"%d sibling %ss under %s have uneven gaps (%s px)",
									#group,
									group[1].class,
									parent.name,
									table.concat(gaps, ", ")
								),
								measured = { gaps = gaps },
								fix = "Use a UIListLayout with a single Padding token so gaps cannot drift.",
							})
						end
					end
				end
			end
		end
	end
end

local function checkImages(snapshot, cfg, out)
	local byId = Core.index(snapshot)
	for _, n in ipairs(Core.rendered(snapshot)) do
		if n.image and n.image ~= "" and n.scaleType == "Stretch" and not Core.hasFlag(snapshot, n, "decorative") then
			local constrained = (n.mods and n.mods.aspect) or n.sizeConstraint
			local parent = n.parent and byId[n.parent]
			local gridManaged = parent and parent.mods and parent.mods.layout and parent.mods.layout.class == "UIGridLayout"
			local bothScale = n.size[1] > 0 and n.size[3] > 0
			if bothScale and not constrained and not gridManaged then
				out:add({
					rule = "layout.aspect_unconstrained",
					severity = "warn",
					basis = "heuristic",
					node = n,
					message = string.format(
						"Image %s stretches with Scale on both axes and has no aspect constraint, so it distorts as the screen shape changes (now %.2f:1)",
						n.name,
						n.rect.w / math.max(1, n.rect.h)
					),
					measured = { aspect = Core.round(n.rect.w / math.max(1, n.rect.h), 3), size = n.size },
					fix = "Add a UIAspectRatioConstraint (or ScaleType = Fit / Slice for 9-slice panels).",
				})
			end
		end
	end
end

local function checkScrolling(snapshot, cfg, out)
	local kids = childrenOf(snapshot)
	for _, n in ipairs(snapshot.nodes) do
		if n.class == "ScrollingFrame" and n.shown and not Core.hasFlag(snapshot, n, "ignore") then
			local s = n.scroll
			local list = kids[n.id] or {}
			-- extent of the content in canvas space
			local maxX, maxY, visibleKids = 0, 0, 0
			for _, c in ipairs(list) do
				if c.isGuiObject and c.visible and c.rect.w > 0 and c.rect.h > 0 then
					visibleKids += 1
					maxX = math.max(maxX, c.rect.x + c.rect.w - n.rect.x + s.pos[1])
					maxY = math.max(maxY, c.rect.y + c.rect.h - n.rect.y + s.pos[2])
				end
			end
			local overY = maxY - math.max(s.absCanvas[2], n.rect.h)
			local overX = maxX - math.max(s.absCanvas[1], n.rect.w)
			if overY > 4 or overX > 4 then
				out:add({
					rule = "layout.scroll_content_unreachable",
					severity = "error",
					node = n,
					message = string.format(
						"%s has content extending %dpx past its canvas (canvas %dx%d, content %dx%d); the end cannot be scrolled into view",
						n.name,
						math.max(overX, overY),
						s.absCanvas[1],
						s.absCanvas[2],
						maxX,
						maxY
					),
					measured = { canvas = s.absCanvas, contentExtent = { Core.round(maxX), Core.round(maxY) }, automaticCanvasSize = s.auto },
					fix = "Set AutomaticCanvasSize = Y (with CanvasSize 0,0,0,0) or size the canvas from UIListLayout.AbsoluteContentSize.",
				})
			end
			local scrollableY = s.absCanvas[2] > n.rect.h + 1
			local scrollableX = s.absCanvas[1] > n.rect.w + 1
			if (scrollableY or scrollableX) and not s.enabled then
				out:add({
					rule = "layout.scroll_disabled",
					severity = "error",
					node = n,
					message = string.format("%s has overflowing content but ScrollingEnabled is false", n.name),
					measured = { canvas = s.absCanvas, window = { n.rect.w, n.rect.h } },
					fix = "Enable scrolling or make the content fit.",
				})
			elseif scrollableY and s.direction == "X" or scrollableX and s.direction == "Y" then
				out:add({
					rule = "layout.scroll_wrong_direction",
					severity = "error",
					node = n,
					message = string.format("%s overflows on an axis that ScrollingDirection (%s) does not allow", n.name, s.direction),
					measured = { canvas = s.absCanvas, window = { n.rect.w, n.rect.h } },
					fix = "Set ScrollingDirection to match the overflow axis.",
				})
			end
			-- an empty list with nothing explaining why
			local layout = n.mods and n.mods.layout
			if layout and visibleKids == 0 then
				local explained = false
				local parentKids = n.parent and kids[n.parent] or {}
				for _, sib in ipairs(parentKids) do
					if sib ~= n and sib.shown and sib.text and sib.textLen > 0 and Core.intersect(sib.rect, n.rect) then
						explained = true
					end
				end
				if not explained then
					out:add({
						rule = "layout.missing_empty_state",
						severity = "warn",
						basis = "heuristic",
						node = n,
						message = string.format("%s is an empty list with no empty-state message", n.name),
						fix = "Show a short empty state (what goes here and how to get it) whenever the list has no items.",
					})
				end
			end
		end
	end
end

function Audit.run(snapshot, cfg)
	cfg = cfg or Core.config()
	local out = Core.collector(cfg, "layout")
	checkOffscreen(snapshot, cfg, out)
	checkClipping(snapshot, cfg, out)
	checkAnchors(snapshot, cfg, out)
	checkSiblings(snapshot, cfg, out)
	checkImages(snapshot, cfg, out)
	checkScrolling(snapshot, cfg, out)
	return out:result()
end

return Audit
