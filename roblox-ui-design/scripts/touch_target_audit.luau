-- touch_target_audit: target size, spacing, thumb reach and the cheap
-- "does this button react at all" heuristic.

local function use(name)
	local bundle = rawget(_G, "NRUI")
	if bundle and bundle[name] then
		return bundle[name]
	end
	return require(script.Parent:FindFirstChild(name))
end
local Core = use("nrui_core")

local Audit = { name = "touch" }

local function related(snapshot, a, b)
	return Core.isAncestor(snapshot, a, b) or Core.isAncestor(snapshot, b, a)
end

function Audit.run(snapshot, cfg)
	cfg = cfg or Core.config()
	local out = Core.collector(cfg, "touch")
	local touch = Core.assumeTouch(snapshot, cfg)
	local controls = {}
	for _, n in ipairs(Core.interactive(snapshot)) do
		if n.vis and n.vis.w > 0 and n.vis.h > 0 then
			table.insert(controls, n)
		end
	end

	local warnAt = if touch then cfg.touch.minTarget else cfg.touch.minTargetDesktop
	local errorAt = if touch then cfg.touch.minTargetError else 0
	local standard = if touch then "44px (Apple HIG 44pt / WCAG 2.5.5)" else "24px (WCAG 2.5.8)"

	for _, n in ipairs(controls) do
		local w, h = n.vis.w, n.vis.h
		local small = math.min(w, h)
		if small < warnAt - 0.5 then
			out:add({
				rule = "touch.target_too_small",
				severity = if small < errorAt then "error" else "warn",
				node = n,
				message = string.format("%s is %dx%d px; the minimum comfortable target is %s", n.name, w, h, standard),
				measured = { width = Core.round(w), height = Core.round(h), minimum = warnAt, touchAssumed = touch },
				fix = "Grow the button, or keep the art small and enlarge the hit area (transparent padding / a larger parent button). UISizeConstraint.MinSize keeps it from shrinking on small phones.",
			})
		end
	end

	-- spacing between neighbours
	if touch then
		local minGap = cfg.touch.minSpacing
		for i = 1, #controls do
			local a = controls[i]
			for j = i + 1, #controls do
				local b = controls[j]
				if not related(snapshot, a, b) and not Core.intersect(a.vis, b.vis) then
					local gap = Core.gap(a.vis, b.vis)
					local smaller = math.min(math.min(a.vis.w, a.vis.h), math.min(b.vis.w, b.vis.h))
					if gap < minGap - 0.5 and smaller < cfg.touch.minTarget * 1.5 then
						out:add({
							rule = "touch.spacing",
							severity = "warn",
							node = b,
							rect = {
								x = math.min(a.vis.x, b.vis.x),
								y = math.min(a.vis.y, b.vis.y),
								w = math.max(a.vis.x + a.vis.w, b.vis.x + b.vis.w) - math.min(a.vis.x, b.vis.x),
								h = math.max(a.vis.y + a.vis.h, b.vis.y + b.vis.h) - math.min(a.vis.y, b.vis.y),
							},
							message = string.format("%s and %s are %dpx apart (minimum %dpx)", a.name, b.name, Core.round(gap), minGap),
							measured = { gap = Core.round(gap, 1), minimum = minGap },
							related = { a.path },
							fix = "Increase UIListLayout.Padding / CellPadding to the spacing token, or merge the two into one larger control.",
						})
					end
				end
			end
		end
	end

	-- thumb reach on phones
	if touch and Core.isSmallScreen(snapshot, cfg) then
		local pxPerCm = Core.pxPerCm(snapshot)
		local basis = "estimated"
		if not pxPerCm then
			pxPerCm = 63 -- ~160 dpi
			basis = "modelled"
		end
		local v = snapshot.meta.viewport
		for _, n in ipairs(controls) do
			local cx, cy = Core.center(n.vis)
			local dl = math.sqrt(cx * cx + (v.h - cy) ^ 2)
			local dr = math.sqrt((v.w - cx) ^ 2 + (v.h - cy) ^ 2)
			local cm = math.min(dl, dr) / pxPerCm
			if cm > cfg.touch.reachStretchCm then
				local primary = Core.hasFlag(snapshot, n, "primary")
				out:add({
					rule = "touch.hard_to_reach",
					severity = if primary then "warn" else "info",
					basis = basis,
					node = n,
					message = string.format(
						"%s is ~%.1f cm from the nearest bottom corner; thumbs reach about %.1f cm without shifting grip",
						n.name,
						cm,
						cfg.touch.reachStretchCm
					),
					measured = { distanceCm = Core.round(cm, 1), pxPerCm = Core.round(pxPerCm, 1) },
					fix = "Fine for rarely-used controls. Anything pressed during play belongs near the lower left/right edges.",
				})
			end
		end
	end

	-- buttons with no visible reaction configured
	for _, n in ipairs(controls) do
		if n.isButton and n.autoButtonColor == false and not n.hoverImage and not n.pressedImage then
			local hasScale = n.mods and n.mods.scale ~= nil
			if not hasScale and not Core.hasFlag(snapshot, n, "component") then
				out:add({
					rule = "feedback.none_detected",
					category = "feedback",
					severity = "info",
					basis = "heuristic",
					node = n,
					message = string.format("%s has AutoButtonColor off and no hover/pressed image or UIScale, so a press may show no feedback", n.name),
					fix = "Confirm with the press probe (state_audit.watchPress). Add a pressed state: scale to ~0.95, darken, and play a click sound.",
				})
			end
		end
	end

	local result = out:result()
	result.touchAssumed = touch
	return result
end

return Audit
