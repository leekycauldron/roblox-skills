-- overlap_audit: unintended overlap, occluded controls and modal layering.
--
-- Intentional overlap is separated from accidental overlap by structure:
--   * ancestor/descendant pairs never count (an icon inside its button);
--   * a control fully inside another control and drawn on top is "stacked"
--     (info), e.g. an info button on a card;
--   * partial overlap between two controls, or a control hidden under an opaque
--     or input-sinking element, is an error;
--   * anything under an attribute NRUIAllowOverlap = true is skipped.

local function use(name)
	local bundle = rawget(_G, "NRUI")
	if bundle and bundle[name] then
		return bundle[name]
	end
	return require(script.Parent:FindFirstChild(name))
end
local Core = use("nrui_core")

local Audit = { name = "overlap" }

local MODAL_NAMES = { "modal", "dialog", "popup", "prompt", "confirm", "overlay" }

local function related(snapshot, a, b)
	return Core.isAncestor(snapshot, a, b) or Core.isAncestor(snapshot, b, a)
end

local function significant(cfg, a, b)
	local i = Core.intersect(a.vis, b.vis)
	if not i or i.w < cfg.overlap.minPx or i.h < cfg.overlap.minPx then
		return nil
	end
	local frac = Core.area(i) / math.max(1, math.min(Core.area(a.vis), Core.area(b.vis)))
	if frac < cfg.overlap.minFraction then
		return nil
	end
	return i, frac
end

-- Does this node stop input/sight for what is underneath it?
local function blocks(n)
	return n.interactive or n.active or (n.paints and n.bgT <= 0.35)
end

function Audit.findModals(snapshot)
	local screen = Core.screenRect(snapshot)
	local modals = {}
	for _, n in ipairs(Core.rendered(snapshot)) do
		local flagged = n.flags and n.flags.modal
		local named = false
		local lower = string.lower(n.name)
		for _, key in ipairs(MODAL_NAMES) do
			if string.find(lower, key, 1, true) then
				named = true
			end
		end
		local cx, cy = Core.center(n.rect)
		local centred = math.abs(cx - screen.w / 2) < screen.w * 0.2 and math.abs(cy - screen.h / 2) < screen.h * 0.25
		local big = Core.area(n.vis) > Core.area(screen) * 0.12
		if flagged or (named and big and centred and n.children > 0) then
			-- keep only the outermost modal of a nested set
			local nested = false
			for _, m in ipairs(modals) do
				if Core.isAncestor(snapshot, m, n) then
					nested = true
				end
			end
			if not nested then
				table.insert(modals, n)
			end
		end
	end
	return modals
end

function Audit.run(snapshot, cfg)
	cfg = cfg or Core.config()
	local out = Core.collector(cfg, "overlap")
	local interactive = Core.interactive(snapshot)
	local rendered = Core.rendered(snapshot)

	-- Full-screen scrims (modal backdrops) deliberately block what is under them.
	local screenArea = Core.area(Core.screenRect(snapshot))
	local scrims = {}
	for _, n in ipairs(rendered) do
		if n.vis and not n.interactive and Core.area(n.vis) >= screenArea * 0.8 and (n.active or n.bgT < 1) then
			table.insert(scrims, n)
		end
	end
	local function separatedByScrim(bottom, top)
		for _, s in ipairs(scrims) do
			if s.order > bottom.order and (s.order <= top.order) and not Core.isAncestor(snapshot, s, bottom) then
				return true
			end
		end
		return false
	end

	-- 1. control vs control
	local seen = {}
	for i = 1, #interactive do
		local a = interactive[i]
		if a.vis and not Core.hasFlag(snapshot, a, "allowOverlap") then
			for j = i + 1, #interactive do
				local b = interactive[j]
				if b.vis and not Core.hasFlag(snapshot, b, "allowOverlap") and not related(snapshot, a, b) then
					local inter, frac = significant(cfg, a, b)
					if inter then
						local top, bottom = a, b
						if b.order > a.order then
							top, bottom = b, a
						end
						local stacked = Core.contains(bottom.vis, top.vis, 1) and Core.area(top.vis) < Core.area(bottom.vis) * 0.6
						seen[a.id .. ":" .. b.id] = true
						if separatedByScrim(bottom, top) then
							-- a modal with a backdrop is open above `bottom`: intended
						elseif stacked then
							out:add({
								rule = "overlap.stacked_controls",
								severity = "info",
								node = top,
								basis = "heuristic",
								message = string.format("%s sits inside %s; taps on it never reach the control underneath", top.name, bottom.name),
								related = { bottom.path },
								fix = "Fine if intended (e.g. an info button on a card). Otherwise separate them, or mark the container NRUIAllowOverlap.",
							})
						else
							local covered = Core.area(inter) / math.max(1, Core.area(bottom.vis))
							out:add({
								rule = if covered > 0.9 then "overlap.control_occluded" else "overlap.controls",
								severity = "error",
								node = bottom,
								rect = inter,
								message = string.format(
									"%s overlaps %s by %dx%d px (%d%% of %s is covered and cannot be tapped)",
									top.name,
									bottom.name,
									inter.w,
									inter.h,
									math.floor(covered * 100 + 0.5),
									bottom.name
								),
								measured = {
									intersection = Core.roundRect(inter),
									coveredFraction = Core.round(covered, 2),
									top = top.path,
									topOrder = top.order,
									bottomOrder = bottom.order,
								},
								related = { top.path },
								fix = "Give each control its own space (UIListLayout / distinct anchors), or hide one of them in this state.",
							})
						end
					end
				end
			end
		end
	end

	-- 2. control hidden under a non-interactive element that paints or sinks input
	for _, ctrl in ipairs(interactive) do
		if ctrl.vis and not Core.hasFlag(snapshot, ctrl, "allowOverlap") then
			for _, cover in ipairs(rendered) do
				if
					cover ~= ctrl
					and cover.vis
					and not cover.interactive
					and cover.order > ctrl.order
					and blocks(cover)
					and Core.area(cover.vis) < screenArea * 0.8
					and not separatedByScrim(ctrl, cover)
					and not related(snapshot, cover, ctrl)
					and not Core.hasFlag(snapshot, cover, "allowOverlap")
				then
					local inter = Core.intersect(ctrl.vis, cover.vis)
					if inter then
						local covered = Core.area(inter) / math.max(1, Core.area(ctrl.vis))
						if covered > 0.5 then
							out:add({
								rule = "overlap.control_occluded",
								severity = "error",
								node = ctrl,
								message = string.format(
									"%s is %d%% covered by %s, which draws on top%s",
									ctrl.name,
									math.floor(covered * 100 + 0.5),
									cover.name,
									if cover.active then " and sinks input (Active = true)" else ""
								),
								measured = { coveredFraction = Core.round(covered, 2), cover = cover.path, coverActive = cover.active },
								related = { cover.path },
								fix = "Raise the control's layer (DisplayOrder / ZIndex), move the cover, or hide the control while the cover is shown.",
							})
							break
						end
					end
				end
			end
		end
	end

	-- 3. text vs text
	local texts = {}
	for _, n in ipairs(rendered) do
		if n.text and n.textLen > 0 and n.textT < 1 and n.vis and not Core.hasFlag(snapshot, n, "allowOverlap") then
			-- the glyph box, not the whole label box
			local tw, th = math.min(n.textBounds[1], n.rect.w), math.min(n.textBounds[2], n.rect.h)
			local tx = n.rect.x
			if n.xAlign == "Center" then
				tx = n.rect.x + (n.rect.w - tw) / 2
			elseif n.xAlign == "Right" then
				tx = n.rect.x + n.rect.w - tw
			end
			local ty = n.rect.y
			if n.yAlign == "Center" then
				ty = n.rect.y + (n.rect.h - th) / 2
			elseif n.yAlign == "Bottom" then
				ty = n.rect.y + n.rect.h - th
			end
			local glyphs = Core.intersect({ x = tx, y = ty, w = tw, h = th }, n.vis)
			if glyphs then
				table.insert(texts, { node = n, vis = glyphs })
			end
		end
	end
	for i = 1, #texts do
		for j = i + 1, #texts do
			local a, b = texts[i], texts[j]
			local lower, upper = a.node, b.node
			if lower.order > upper.order then
				lower, upper = upper, lower
			end
			if not related(snapshot, a.node, b.node) and not Core.separatedByScrim(snapshot, lower, upper) then
				local inter = Core.intersect(a.vis, b.vis)
				if inter and inter.w >= cfg.overlap.minPx and inter.h >= cfg.overlap.minPx then
					local frac = Core.area(inter) / math.max(1, math.min(Core.area(a.vis), Core.area(b.vis)))
					if frac >= 0.15 then
						out:add({
							rule = "overlap.text",
							severity = "warn",
							node = b.node,
							rect = inter,
							message = string.format(
								'Text "%s" and "%s" overlap by %dx%d px',
								string.sub(a.node.text, 1, 24),
								string.sub(b.node.text, 1, 24),
								inter.w,
								inter.h
							),
							measured = { intersection = Core.roundRect(inter), fraction = Core.round(frac, 2) },
							related = { a.node.path },
							fix = "Stack the labels in a layout or constrain their widths so they cannot collide when values grow.",
						})
					end
				end
			end
		end
	end

	-- 4. modal layering
	local modals = Audit.findModals(snapshot)
	for _, modal in ipairs(modals) do
		local sinks = modal.active
		for _, n in ipairs(rendered) do
			if n ~= modal and n.vis and not Core.isAncestor(snapshot, modal, n) and not Core.isAncestor(snapshot, n, modal) then
				local inter = Core.intersect(n.vis, modal.vis)
				if inter and inter.w >= cfg.overlap.minPx and inter.h >= cfg.overlap.minPx then
					if n.order > modal.order and (n.paints or n.interactive) then
						local frac = Core.area(inter) / math.max(1, Core.area(n.vis))
						if frac > 0.3 then
							out:add({
								rule = "overlap.modal_layering",
								severity = "error",
								node = n,
								rect = inter,
								message = string.format("%s draws on top of the modal %s", n.name, modal.name),
								measured = { modal = modal.path, modalOrder = modal.order, order = n.order, intersection = Core.roundRect(inter) },
								related = { modal.path },
								fix = "Put modals in their own ScreenGui with a higher DisplayOrder than the HUD (see the layering tokens), or hide the HUD while a modal is open.",
							})
						end
					elseif n.interactive and n.order < modal.order and not sinks and modal.bgT >= 1 then
						out:add({
							rule = "overlap.modal_click_through",
							severity = "warn",
							node = n,
							rect = inter,
							basis = "heuristic",
							message = string.format("%s under the modal %s may still receive taps (modal is not Active and has no opaque background)", n.name, modal.name),
							related = { modal.path },
							fix = "Add a full-screen Active backdrop behind the modal content (it also dims the HUD).",
						})
					end
				end
			end
		end
	end

	-- 5. ambiguous layer order
	local layers = {}
	for _, n in ipairs(snapshot.nodes) do
		if n.isLayer and n.enabled and n.children > 0 then
			table.insert(layers, n)
		end
	end
	local byOrder = {}
	for _, l in ipairs(layers) do
		byOrder[l.displayOrder] = byOrder[l.displayOrder] or {}
		table.insert(byOrder[l.displayOrder], l)
	end
	for displayOrder, group in pairs(byOrder) do
		if #group > 1 then
			-- only a problem when their content actually overlaps
			local conflict = false
			for _, m in ipairs(modals) do
				local ml = Core.screenGuiOf(snapshot, m)
				for _, l in ipairs(group) do
					if ml == l then
						conflict = true
					end
				end
			end
			if conflict then
				local names = {}
				for _, l in ipairs(group) do
					table.insert(names, l.name)
				end
				out:add({
					rule = "overlap.display_order_tie",
					severity = "warn",
					node = group[1],
					rect = { x = 0, y = 0, w = 0, h = 0 },
					message = string.format(
						"A modal shares DisplayOrder %d with %d other ScreenGuis (%s); which draws on top is not guaranteed",
						displayOrder,
						#group - 1,
						table.concat(names, ", ")
					),
					measured = { displayOrder = displayOrder, layers = names },
					fix = "Assign DisplayOrder from the layering tokens: world < HUD < panels < modals < toasts < transitions.",
				})
			end
		end
	end

	-- 6. Global ZIndexBehavior hiding children behind their own parent
	local byId = Core.index(snapshot)
	for _, n in ipairs(rendered) do
		local layer = Core.screenGuiOf(snapshot, n)
		local parent = n.parent and byId[n.parent]
		if layer and layer.zBehavior == "Global" and parent and parent.isGuiObject and parent.paints and n.z < parent.z and n.paints then
			out:add({
				rule = "overlap.child_behind_parent",
				severity = "warn",
				node = n,
				message = string.format(
					"%s (ZIndex %d) draws behind its parent %s (ZIndex %d) because the ScreenGui uses ZIndexBehavior.Global",
					n.name,
					n.z,
					parent.name,
					parent.z
				),
				measured = { z = n.z, parentZ = parent.z },
				fix = "Switch the ScreenGui to ZIndexBehavior.Sibling, or raise the child's ZIndex.",
			})
		end
	end

	return out:result()
end

return Audit
