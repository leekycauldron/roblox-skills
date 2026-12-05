-- contrast_audit (in-engine half): resolves each label's background from the
-- instance tree and computes a WCAG contrast ratio.
--
-- What the tree can and cannot tell us is kept explicit in `basis`:
--   measured   solid text over a single opaque colour: exact.
--   estimated  gradients, translucency or an outline are involved: a worst-case
--              or blended figure.
--   unknown    the text sits over an image or the 3D world: no ratio is claimed.
-- scripts/contrast_audit.py re-measures any of these from a real screenshot.

local function use(name)
	local bundle = rawget(_G, "NRUI")
	if bundle and bundle[name] then
		return bundle[name]
	end
	return require(script.Parent:FindFirstChild(name))
end
local Core = use("nrui_core")
local Typography = use("typography_audit")

local Audit = { name = "contrast" }

-- Walk from `start` up the tree collecting what is painted behind it.
-- Returns { candidates = { {r,g,b}, ... } | nil, basis, reason }.
function Audit.resolveBackground(snapshot, start, includeSelf)
	local byId = Core.index(snapshot)
	local layers = {} -- nearest first: { colors, alpha }
	local cur = if includeSelf then start else (start.parent and byId[start.parent])
	local estimated = false
	local ending = nil
	while cur and cur.isGuiObject do
		local hasImage = cur.image ~= nil and cur.image ~= "" and (cur.imageT or 1) < 0.9
		if cur.viewportFrame then
			ending = "viewport"
			break
		end
		if hasImage and cur ~= start then
			ending = "image"
			break
		end
		if cur.bgT < 1 then
			local colors = { cur.bg }
			if cur.mods and cur.mods.gradient then
				colors = {}
				for _, c in ipairs(cur.mods.gradient.colors) do
					-- a UIGradient multiplies the background colour
					table.insert(colors, { c[1] * cur.bg[1] / 255, c[2] * cur.bg[2] / 255, c[3] * cur.bg[3] / 255 })
				end
				estimated = true
			end
			local alpha = 1 - cur.bgT
			if cur.groupT then
				alpha *= (1 - cur.groupT)
			end
			table.insert(layers, { colors = colors, alpha = alpha })
			if alpha >= 0.98 then
				ending = "solid"
				break
			end
			estimated = true
		end
		cur = cur.parent and byId[cur.parent]
	end
	if ending ~= "solid" then
		return { candidates = nil, basis = "unknown", reason = ending or "world", translucentLayers = #layers }
	end
	-- composite from the solid layer outwards, tracking every gradient stop
	local candidates = layers[#layers].colors
	for i = #layers - 1, 1, -1 do
		local nextSet = {}
		for _, under in ipairs(candidates) do
			for _, over in ipairs(layers[i].colors) do
				table.insert(nextSet, Core.blend(over, under, layers[i].alpha))
			end
		end
		candidates = nextSet
		if #candidates > 16 then
			break
		end
	end
	return { candidates = candidates, basis = if estimated then "estimated" else "measured", reason = "solid" }
end

local function strokeOf(n)
	local s = n.mods and n.mods.stroke
	if s and s.transparency < 0.5 and s.thickness >= 1 and (s.mode == "Contextual" or n.class == "TextLabel" or n.class == "TextButton") then
		return s.color, s.thickness
	end
	if n.textStrokeT ~= nil and n.textStrokeT < 0.5 then
		return n.textStroke, 1
	end
	return nil
end

function Audit.run(snapshot, cfg)
	cfg = cfg or Core.config()
	local out = Core.collector(cfg, "contrast")
	local records = {}
	local stats = { measured = 0, estimated = 0, unknown = 0 }

	for _, n in ipairs(Core.rendered(snapshot)) do
		if n.text and n.textLen > 0 and n.textT < 1 and n.vis and not Core.hasFlag(snapshot, n, "decorative") then
			local size = Typography.renderedSize(n, cfg)
			local bold = n.font and n.font.bold
			local large = size >= cfg.contrast.largePx or (bold and size >= cfg.contrast.largeBoldPx)
			local required = if large then cfg.contrast.minLarge else cfg.contrast.minNormal
			local bgInfo = Audit.resolveBackground(snapshot, n, true)
			local strokeColor, strokeThickness = strokeOf(n)
			local fg = n.textColor
			local record = {
				path = n.path,
				rect = Core.roundRect(n.vis),
				text = string.sub(n.text, 1, 40),
				fg = fg,
				fgAlpha = Core.round(1 - n.textT, 2),
				sizePx = Core.round(size, 1),
				large = large or false,
				required = required,
				stroke = strokeColor,
				basis = bgInfo.basis,
			}

			if bgInfo.candidates then
				local worst, worstBg = math.huge, nil
				for _, bg in ipairs(bgInfo.candidates) do
					local effFg = if n.textT > 0 then Core.blend(fg, bg, 1 - n.textT) else fg
					local ratio = Core.contrastRatio(effFg, bg)
					if ratio < worst then
						worst, worstBg = ratio, bg
					end
				end
				local basis = bgInfo.basis
				if n.textT > 0 then
					basis = "estimated"
				end
				record.ratio = Core.round(worst, 2)
				record.bg = { Core.round(worstBg[1]), Core.round(worstBg[2]), Core.round(worstBg[3]) }
				record.basis = basis
				stats[basis] += 1
				-- an outline rescues legibility when it contrasts with both sides
				local rescued = false
				if strokeColor and worst < required then
					local fgVsStroke = Core.contrastRatio(fg, strokeColor)
					record.strokeRatio = Core.round(fgVsStroke, 2)
					if fgVsStroke >= required then
						rescued = true
						record.basis = "estimated"
					end
				end
				if worst < required and not rescued then
					out:add({
						rule = "contrast.text_low",
						severity = if worst < required * 0.67 then "error" else "warn",
						basis = basis,
						node = n,
						message = string.format(
							'"%s" %s on %s is %.2f:1; %s text needs %.1f:1',
							string.sub(n.text, 1, 28),
							Core.hex(fg),
							Core.hex(worstBg),
							worst,
							if large then "large" else "normal",
							required
						),
						measured = { ratio = Core.round(worst, 2), required = required, fg = Core.hex(fg), bg = Core.hex(worstBg), sizePx = Core.round(size, 1) },
						fix = "Darken/lighten one side until the ratio passes, or add a 2px dark UIStroke to the text.",
					})
				end
			else
				stats.unknown += 1
				record.reason = bgInfo.reason
				if strokeColor then
					local fgVsStroke = Core.contrastRatio(fg, strokeColor)
					record.strokeRatio = Core.round(fgVsStroke, 2)
					if fgVsStroke < required then
						out:add({
							rule = "contrast.weak_outline",
							severity = "warn",
							basis = "estimated",
							node = n,
							message = string.format('"%s" sits over %s and its outline is only %.2f:1 against the text', string.sub(n.text, 1, 28), bgInfo.reason, fgVsStroke),
							measured = { strokeRatio = Core.round(fgVsStroke, 2), required = required, fg = Core.hex(fg), stroke = Core.hex(strokeColor) },
							fix = "Use a near-black outline for light text (or near-white for dark text), at least 2px.",
						})
					end
				else
					out:add({
						rule = "contrast.unprotected_text",
						severity = "warn",
						basis = "estimated",
						node = n,
						message = string.format(
							'"%s" is drawn over %s with no outline or backing; its contrast changes with whatever is behind it',
							string.sub(n.text, 1, 28),
							if bgInfo.reason == "world" then "the 3D world" else "an image"
						),
						measured = { fg = Core.hex(fg), background = bgInfo.reason },
						fix = "Add a 2px UIStroke in a contrasting colour, or a backing plate. Then confirm with contrast_audit.py on a real screenshot.",
					})
				end
			end
			if #records < 400 then
				table.insert(records, record)
			end
		end
	end

	-- control boundary: a button that is nearly the same colour as what it sits on
	for _, n in ipairs(Core.interactive(snapshot)) do
		if n.isButton and n.bgT < 0.5 and n.vis and not (n.mods and n.mods.stroke) and not (n.image and n.image ~= "") then
			local bgInfo = Audit.resolveBackground(snapshot, n, false)
			if bgInfo.candidates then
				local worst = math.huge
				for _, bg in ipairs(bgInfo.candidates) do
					worst = math.min(worst, Core.contrastRatio(n.bg, bg))
				end
				if worst < 1.25 then
					out:add({
						rule = "contrast.control_boundary",
						category = "contrast",
						severity = "info",
						basis = bgInfo.basis,
						node = n,
						message = string.format("%s is %.2f:1 against its surroundings; it does not read as a button (WCAG 1.4.11 asks 3:1 for control boundaries)", n.name, worst),
						measured = { ratio = Core.round(worst, 2) },
						fix = "Give buttons their own fill or an outline so they separate from the panel.",
					})
				end
			end
		end
	end

	-- information carried by colour alone: identical unlabeled swatches that differ only in fill
	local kids = {}
	for _, n in ipairs(Core.rendered(snapshot)) do
		if n.parent then
			kids[n.parent] = kids[n.parent] or {}
			table.insert(kids[n.parent], n)
		end
	end
	local byId = Core.index(snapshot)
	for parentId, list in pairs(kids) do
		local swatches, colors, distinct = {}, {}, 0
		for _, n in ipairs(list) do
			local bare = n.children == 0 and not (n.text and n.textLen > 0) and not (n.image and n.image ~= "") and n.bgT < 0.5
			if bare and n.rect.w <= 64 and n.rect.h <= 64 then
				table.insert(swatches, n)
				local key = Core.hex(n.bg)
				if not colors[key] then
					colors[key] = true
					distinct += 1
				end
			end
		end
		if #swatches >= 3 and distinct >= 2 then
			local same = true
			for _, s in ipairs(swatches) do
				if math.abs(s.rect.w - swatches[1].rect.w) > 1 or math.abs(s.rect.h - swatches[1].rect.h) > 1 then
					same = false
				end
			end
			if same then
				out:add({
					rule = "a11y.color_only",
					category = "accessibility",
					severity = "info",
					basis = "heuristic",
					node = byId[parentId],
					message = string.format("%d identical swatches under %s differ only by colour; colour-blind players cannot tell them apart", #swatches, byId[parentId].name),
					measured = { swatches = #swatches, colors = distinct },
					fix = "Pair each colour with a second cue: an icon, a shape, a label or a pattern.",
				})
			end
		end
	end

	local result = out:result()
	result.records = records
	result.stats = stats
	return result
end

return Audit
