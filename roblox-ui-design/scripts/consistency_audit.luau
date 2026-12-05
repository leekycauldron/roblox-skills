-- consistency_audit: does the UI behave like it was built from one set of
-- design tokens? Works with or without a design system:
--   * without: looks for drift (near-duplicate colours, too many radii...).
--   * with cfg.consistency.tokens (schemas/design_system.json shape): reports
--     every colour, text size, radius and font that is not a token.

local function use(name)
	local bundle = rawget(_G, "NRUI")
	if bundle and bundle[name] then
		return bundle[name]
	end
	return require(script.Parent:FindFirstChild(name))
end
local Core = use("nrui_core")

local Audit = { name = "consistency" }

local function parseHex(s)
	local r, g, b = string.match(s, "^#?(%x%x)(%x%x)(%x%x)")
	if r then
		return { tonumber(r, 16), tonumber(g, 16), tonumber(b, 16) }
	end
	return nil
end

local function collectColors(value, into)
	if type(value) == "string" then
		local c = parseHex(value)
		if c then
			table.insert(into, c)
		end
	elseif type(value) == "table" then
		if #value == 3 and type(value[1]) == "number" then
			table.insert(into, value)
		else
			for _, v in pairs(value) do
				collectColors(v, into)
			end
		end
	end
end

local function collectNumbers(value, into)
	if type(value) == "number" then
		into[value] = true
	elseif type(value) == "table" then
		for _, v in pairs(value) do
			collectNumbers(v, into)
		end
	end
end

local function tally(map, key, node)
	local e = map[key]
	if not e then
		e = { count = 0, example = node.path, node = node }
		map[key] = e
	end
	e.count += 1
end

function Audit.run(snapshot, cfg)
	cfg = cfg or Core.config()
	local out = Core.collector(cfg, "consistency")
	local c = cfg.consistency

	local colors, radii, strokes, textSizes, fonts, buttonHeights = {}, {}, {}, {}, {}, {}
	for _, n in ipairs(Core.rendered(snapshot)) do
		if not Core.hasFlag(snapshot, n, "decorative") then
			if n.bgT < 1 then
				tally(colors, Core.hex(n.bg), n)
			end
			if n.text and n.textLen > 0 and n.textT < 1 then
				tally(colors, Core.hex(n.textColor), n)
				if not n.textScaled then
					tally(textSizes, n.textSize, n)
				end
				if n.font then
					tally(fonts, n.font.family, n)
				end
			end
			if n.mods then
				if n.mods.corner then
					local r = n.mods.corner
					local key = if r.scale >= 0.5 then "pill" else (if r.scale > 0 then string.format("%.2f scale", r.scale) else tostring(r.offset))
					tally(radii, key, n)
				end
				if n.mods.stroke then
					tally(strokes, n.mods.stroke.thickness, n)
					tally(colors, Core.hex(n.mods.stroke.color), n)
				end
			end
			if n.isButton and n.text and n.textLen > 0 then
				tally(buttonHeights, Core.round(n.rect.h), n)
			end
		end
	end

	local function keys(map)
		local list = {}
		for k in pairs(map) do
			table.insert(list, k)
		end
		table.sort(list, function(a, b)
			return tostring(a) < tostring(b)
		end)
		return list
	end

	-- near-duplicate colours: almost certainly the same token typed twice
	local hexes = keys(colors)
	local pairsFound = 0
	for i = 1, #hexes do
		for j = i + 1, #hexes do
			local a, b = parseHex(hexes[i]), parseHex(hexes[j])
			local d = Core.colorDistance(a, b)
			if d > 0 and d < c.nearDuplicateDelta then
				pairsFound += 1
				local minor = if colors[hexes[i]].count <= colors[hexes[j]].count then hexes[i] else hexes[j]
				local major = if minor == hexes[i] then hexes[j] else hexes[i]
				out:add({
					rule = "consistency.near_duplicate_colors",
					severity = "warn",
					node = colors[minor].node,
					message = string.format(
						"%s (used %dx) is almost %s (used %dx); they should be one token",
						minor,
						colors[minor].count,
						major,
						colors[major].count
					),
					measured = { a = minor, b = major, distance = Core.round(d, 1) },
					fix = "Replace both with a single colour token.",
				})
			end
		end
	end

	if #hexes > c.maxColors then
		out:add({
			rule = "consistency.too_many_colors",
			severity = "info",
			path = snapshot.meta.root,
			rect = { x = 0, y = 0, w = 0, h = 0 },
			message = string.format("%d distinct colours are in use; a token palette this size is hard to keep coherent", #hexes),
			measured = { distinctColors = #hexes },
			fix = "Collapse to the palette in the design system (primary, secondary, surface, text, semantic, currency, rarity).",
		})
	end

	local radiusKeys = keys(radii)
	if #radiusKeys > c.maxRadii then
		out:add({
			rule = "consistency.too_many_radii",
			severity = "warn",
			path = snapshot.meta.root,
			rect = { x = 0, y = 0, w = 0, h = 0 },
			message = string.format("%d different corner radii are in use (%s)", #radiusKeys, table.concat(radiusKeys, ", ")),
			measured = { radii = radiusKeys },
			fix = "Use the radius scale (e.g. sm / md / lg / pill) and nothing else.",
		})
	end
	local strokeKeys = keys(strokes)
	if #strokeKeys > c.maxStrokeThicknesses then
		out:add({
			rule = "consistency.too_many_stroke_widths",
			severity = "info",
			path = snapshot.meta.root,
			rect = { x = 0, y = 0, w = 0, h = 0 },
			message = string.format("%d different outline thicknesses are in use (%s)", #strokeKeys, table.concat(strokeKeys, ", ")),
			measured = { thicknesses = strokeKeys },
			fix = "One thickness for text, one for containers.",
		})
	end
	local heightKeys = keys(buttonHeights)
	if #heightKeys > 4 then
		out:add({
			rule = "consistency.button_heights",
			severity = "info",
			path = snapshot.meta.root,
			rect = { x = 0, y = 0, w = 0, h = 0 },
			message = string.format("Text buttons come in %d different heights (%s px)", #heightKeys, table.concat(heightKeys, ", ")),
			measured = { heights = heightKeys },
			fix = "Define button sizes as tokens (sm / md / lg) and reuse them.",
		})
	end

	-- against an explicit design system
	local tokens = c.tokens
	if tokens then
		local allowedColors = {}
		collectColors(tokens.color, allowedColors)
		local allowedSizes, allowedRadii = {}, {}
		collectNumbers(tokens.typography and tokens.typography.size, allowedSizes)
		collectNumbers(tokens.radius, allowedRadii)
		local allowedFonts = {}
		if tokens.typography and tokens.typography.family then
			for _, f in pairs(tokens.typography.family) do
				allowedFonts[string.lower(f)] = true
			end
		end

		if #allowedColors > 0 then
			for _, hex in ipairs(hexes) do
				local col = parseHex(hex)
				local best = math.huge
				for _, t in ipairs(allowedColors) do
					best = math.min(best, Core.colorDistance(col, t))
				end
				if best > 3 then
					out:add({
						rule = "consistency.off_token_color",
						severity = "warn",
						node = colors[hex].node,
						message = string.format("%s (used %dx, e.g. %s) is not a colour token", hex, colors[hex].count, colors[hex].node.name),
						measured = { color = hex, uses = colors[hex].count, nearestTokenDistance = Core.round(best, 1) },
						fix = "Use the nearest token, or add this colour to the design system if it is intentional.",
					})
				end
			end
		end
		if next(allowedSizes) then
			for _, size in ipairs(keys(textSizes)) do
				if not allowedSizes[size] then
					out:add({
						rule = "consistency.off_token_text_size",
						severity = "warn",
						node = textSizes[size].node,
						message = string.format("TextSize %s (used %dx) is not in the type scale", tostring(size), textSizes[size].count),
						measured = { textSize = size, uses = textSizes[size].count },
						fix = "Snap to the nearest typography size token.",
					})
				end
			end
		end
		if next(allowedRadii) then
			for _, key in ipairs(radiusKeys) do
				local px = tonumber(key)
				if px and not allowedRadii[px] then
					out:add({
						rule = "consistency.off_token_radius",
						severity = "info",
						node = radii[key].node,
						message = string.format("Corner radius %dpx (used %dx) is not in the radius scale", px, radii[key].count),
						measured = { radius = px, uses = radii[key].count },
						fix = "Snap to a radius token.",
					})
				end
			end
		end
		if next(allowedFonts) then
			for _, family in ipairs(keys(fonts)) do
				if not allowedFonts[string.lower(family)] then
					out:add({
						rule = "consistency.off_token_font",
						severity = "warn",
						node = fonts[family].node,
						message = string.format("Font %s (used %dx) is not one of the design system's families", family, fonts[family].count),
						measured = { family = family, uses = fonts[family].count },
						fix = "Use the display or body family token.",
					})
				end
			end
		end
	end

	local result = out:result()
	result.stats = {
		distinctColors = #hexes,
		nearDuplicatePairs = pairsFound,
		radii = radiusKeys,
		strokeThicknesses = strokeKeys,
		textSizes = keys(textSizes),
		fonts = keys(fonts),
		buttonHeights = heightKeys,
		tokensProvided = tokens ~= nil,
	}
	return result
end

return Audit
