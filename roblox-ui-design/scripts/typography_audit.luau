-- typography_audit: rendered text size, scaling hazards and type-system sprawl.

local function use(name)
	local bundle = rawget(_G, "NRUI")
	if bundle and bundle[name] then
		return bundle[name]
	end
	return require(script.Parent:FindFirstChild(name))
end
local Core = use("nrui_core")

local Audit = { name = "typography" }

local function lineCount(n)
	local _, newlines = string.gsub(n.contentText or n.text or "", "\n", "")
	return newlines + 1
end

-- Rendered font size in px. TextScaled hides the real size, so it is estimated
-- from TextBounds; `estimated` is true in that case.
function Audit.renderedSize(n, cfg)
	if not n.textScaled then
		return n.textSize, false
	end
	local lines = lineCount(n)
	local perLine = n.textBounds[2] / lines
	local size = perLine / ((n.lineHeight or 1) * cfg.text.scaledLineFactor)
	local c = n.mods and n.mods.textSizeConstraint
	if c then
		size = math.clamp(size, c.min, c.max)
	end
	return size, true
end

function Audit.run(snapshot, cfg)
	cfg = cfg or Core.config()
	local out = Core.collector(cfg, "typography")
	local meta = snapshot.meta
	local touch = Core.assumeTouch(snapshot, cfg)
	local small = Core.isSmallScreen(snapshot, cfg)
	local isTv = (meta.device and meta.device.form == "Console") or meta.displaySize == "Large"

	local warnAt, errorAt, context
	if isTv then
		warnAt = cfg.text.minSizeConsole * meta.viewport.h / 1080
		errorAt = warnAt * 0.7
		context = "TV at couch distance (Xbox Accessibility Guideline 101: 26px at 1080p)"
	elseif touch and small then
		warnAt, errorAt = cfg.text.minSize, cfg.text.minSizeError
		context = "a phone"
	else
		warnAt, errorAt = cfg.text.minSizeDesktop, 0
		context = "desktop"
	end

	local sizes, families = {}, {}
	local texts = {}
	for _, n in ipairs(Core.rendered(snapshot)) do
		if n.text and n.textLen > 0 and n.textT < 1 and not Core.hasFlag(snapshot, n, "decorative") then
			table.insert(texts, n)
		end
	end

	for _, n in ipairs(texts) do
		local size, estimated = Audit.renderedSize(n, cfg)
		if not estimated then
			sizes[n.textSize] = (sizes[n.textSize] or 0) + 1
		end
		if n.font then
			families[n.font.family] = (families[n.font.family] or 0) + 1
		end

		if size < warnAt - 0.25 then
			out:add({
				rule = "text.too_small",
				severity = if size < errorAt then "error" else "warn",
				basis = if estimated then "estimated" else "measured",
				node = n,
				message = string.format('"%s" renders at ~%dpx; minimum for %s is %dpx', string.sub(n.text, 1, 28), Core.round(size), context, Core.round(warnAt)),
				measured = { renderedPx = Core.round(size, 1), minimum = Core.round(warnAt, 1), textScaled = n.textScaled },
				fix = "Raise the size token. If the label cannot grow, cut words, abbreviate the number, or move the detail into a menu.",
			})
		end

		if n.textScaled and not (n.mods and n.mods.textSizeConstraint) then
			out:add({
				rule = "text.scaled_unbounded",
				severity = "warn",
				node = n,
				message = string.format('"%s" uses TextScaled with no UITextSizeConstraint, so its size is whatever the box allows (now ~%dpx)', string.sub(n.text, 1, 28), Core.round(size)),
				measured = { estimatedPx = Core.round(size, 1), box = { n.rect.w, n.rect.h } },
				fix = "Prefer a fixed TextSize token with AutomaticSize. If scaling is needed, add UITextSizeConstraint (min >= 12, max = the size token).",
			})
		end
		if n.textScaled and n.autoSize then
			out:add({
				rule = "text.scaled_with_autosize",
				severity = "warn",
				node = n,
				message = string.format("%s combines TextScaled with AutomaticSize; the two fight each other", n.name),
				fix = "Pick one: a fixed TextSize with AutomaticSize, or TextScaled in a fixed box.",
			})
		end

		if n.font and size < 18 and (n.font.weight == "Thin" or n.font.weight == "ExtraLight" or n.font.weight == "Light") then
			out:add({
				rule = "text.thin_weight",
				severity = "warn",
				node = n,
				message = string.format('"%s" uses %s %s at %dpx; thin strokes vanish over a 3D scene', string.sub(n.text, 1, 28), n.font.family, n.font.weight, Core.round(size)),
				measured = { weight = n.font.weight, renderedPx = Core.round(size, 1) },
				fix = "Use Medium or heavier for anything shown during play.",
			})
		end

		local inScroll = Core.scrollAncestor(snapshot, n) ~= nil
		if n.textLen > cfg.text.maxHudChars and not inScroll and not Core.hasFlag(snapshot, n, "modal") then
			out:add({
				rule = "text.excessive",
				severity = "info",
				basis = "heuristic",
				node = n,
				message = string.format("%s holds %d characters; players will not read a paragraph mid-game", n.name, n.textLen),
				measured = { characters = n.textLen },
				fix = "Cut to one short line, or reveal the detail on demand (tooltip / info panel).",
			})
		end
	end

	local distinct = {}
	for size in pairs(sizes) do
		table.insert(distinct, size)
	end
	table.sort(distinct)
	if #distinct > cfg.text.maxDistinctSizes then
		out:add({
			rule = "text.too_many_sizes",
			severity = "warn",
			rect = { x = 0, y = 0, w = 0, h = 0 },
			path = snapshot.meta.root,
			message = string.format("%d different fixed text sizes are on screen (%s); a type scale needs 4-6", #distinct, table.concat(distinct, ", ")),
			measured = { sizes = distinct },
			fix = "Map every label to a typography token (caption / body / label / title / display).",
		})
	end
	local fams = {}
	for family in pairs(families) do
		table.insert(fams, family)
	end
	table.sort(fams)
	if #fams > cfg.text.maxFamilies then
		out:add({
			rule = "text.too_many_fonts",
			severity = "warn",
			rect = { x = 0, y = 0, w = 0, h = 0 },
			path = snapshot.meta.root,
			message = string.format("%d font families are on screen (%s); use one display face and one body face", #fams, table.concat(fams, ", ")),
			measured = { families = fams },
			fix = "Pick a display family for headings/numbers and a body family for everything else.",
		})
	end

	local result = out:result()
	result.stats = { textNodes = #texts, sizes = distinct, families = fams }
	return result
end

return Audit
