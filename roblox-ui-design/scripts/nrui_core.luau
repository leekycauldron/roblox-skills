-- nrui_core: shared config, geometry and finding helpers for the UI audits.
-- Pure Luau: no Roblox services are touched here, so every audit that only
-- uses this module can run against a stored snapshot.

local Core = {}
Core.VERSION = "1.0.0"
Core.SNAPSHOT_SCHEMA = "roblox.ui_snapshot/1"
Core.RESULTS_SCHEMA = "roblox.ui_audit/1"

-- Every threshold is configurable: pass { touch = { minTarget = 48 } } etc. to
-- run_audit and it is deep-merged over these defaults. Sources for the numbers
-- are in references/accessibility.md and references/mobile-first-design.md.
Core.defaults = {
	touch = {
		minTarget = 44, -- px (Roblox viewport px == pt on phones). Apple HIG 44pt; WCAG 2.5.5 (AAA) 44px.
		minTargetError = 32, -- below this a target is an error, not a warning
		minTargetDesktop = 24, -- WCAG 2.5.8 (AA) minimum, used when no touch device is assumed
		minSpacing = 8, -- px gap between neighbouring targets
		reachComfortCm = 7.0, -- thumb travel from a bottom corner, landscape two-thumb grip (heuristic)
		reachStretchCm = 9.5,
		assumeTouch = "auto", -- "auto" | true | false
	},
	text = {
		minSize = 14, -- px on small screens (warn)
		minSizeError = 11,
		minSizeDesktop = 12,
		minSizeConsole = 26, -- Xbox Accessibility Guideline 101 at 1080p
		maxDistinctSizes = 7,
		maxFamilies = 3,
		maxHudChars = 90, -- a single always-on HUD label longer than this is "too much text"
		-- TextBounds.Y per line / font size. Measured as exactly 1.0 for seven families (Gotham, Fredoka One,
		-- Merriweather, Montserrat, Source Sans, Luckiest Guy, Builder Sans), so a single-line TextScaled size
		-- is effectively read, not guessed; wrapped text stays an estimate.
		scaledLineFactor = 1.0,
	},
	contrast = {
		minNormal = 4.5, -- WCAG 1.4.3 AA
		minLarge = 3.0,
		largePx = 24, -- 18pt
		largeBoldPx = 19, -- 14pt bold
		minNonText = 3.0, -- WCAG 1.4.11
	},
	layout = {
		offscreenTolerance = 2, -- px
		offscreenWarnFraction = 0.10, -- fraction of an element's area outside the screen
		clipWarnFraction = 0.10,
		nearMissMin = 1, -- sibling edges that differ by 1..nearMissMax px read as misaligned
		nearMissMax = 4,
		minGap = 4, -- px between non-interactive siblings before it reads as cramped
		aspectTolerance = 0.06,
		edgeMargin = 6, -- px from the screen edge
		textGrowth = 1.4, -- text_no_headroom: fixed text boxes must survive TextSize x this (phone min size, i18n)
	},
	overlap = {
		minPx = 4, -- ignore intersections thinner than this
		minFraction = 0.08, -- of the smaller element's area
	},
	safe = {
		overscanFraction = 0.05, -- console/TV safe margin per edge
		-- Fallback model of Roblox's own UI, used only when it cannot be measured (Edit mode).
		model = { topbarHeight = 58, topbarLeftWidth = 164, jumpSmall = 70, jumpLarge = 120, smallScreenMinAxis = 500 },
	},
	consistency = {
		maxColors = 24,
		nearDuplicateDelta = 12, -- 0..441 RGB distance; colours closer than this but not equal look like token drift
		maxRadii = 4,
		maxStrokeThicknesses = 3,
		tokens = nil, -- optional design system table (schemas/design_system.json shape)
	},
	performance = {
		sampleSeconds = 3,
		perFrameHz = 20, -- an instance changing more often than this is "updated every frame"
		maxGuiInstances = 4000,
		maxVisibleGuiInstances = 1500,
		maxViewportFrames = 6,
		maxHiddenSubtree = 400,
		maxWatched = 6000,
	},
	composition = {
		maxHudCoverage = 0.30, -- fraction of the screen painted by HUD while no menu is open (heuristic guide)
		maxCenterCoverage = 0.12, -- of the central 40% x 50% play area
		maxQuadrantShare = 0.65,
	},
	genre = nil, -- "simulator" | "competitive" | "rpg" | ... tunes a few heuristics
	state = {},
	ignoreNames = { "^_NRUI", "^TouchGui$", "^Freecam$", "^BubbleChat$", "^Chat$", "^ContextActionGui$" },
	maxFindingsPerRule = 40,
}

Core.SEVERITY_ORDER = { error = 1, warn = 2, info = 3 }

function Core.deepMerge(base, over)
	local out = {}
	for k, v in pairs(base) do
		out[k] = if type(v) == "table" then Core.deepMerge(v, {}) else v
	end
	if type(over) == "table" then
		for k, v in pairs(over) do
			if type(v) == "table" and type(out[k]) == "table" and #v == 0 and next(v) ~= nil then
				out[k] = Core.deepMerge(out[k], v)
			else
				out[k] = v
			end
		end
	end
	return out
end

function Core.config(overrides)
	return Core.deepMerge(Core.defaults, overrides or {})
end

-- ---------------------------------------------------------------- geometry
-- Rects are { x, y, w, h } in screen pixels (origin = top-left of the viewport,
-- the same space a screenshot uses).

function Core.rect(x, y, w, h)
	return { x = x, y = y, w = w, h = h }
end

function Core.area(r)
	return if r and r.w > 0 and r.h > 0 then r.w * r.h else 0
end

function Core.intersect(a, b)
	local x1, y1 = math.max(a.x, b.x), math.max(a.y, b.y)
	local x2, y2 = math.min(a.x + a.w, b.x + b.w), math.min(a.y + a.h, b.y + b.h)
	if x2 <= x1 or y2 <= y1 then
		return nil
	end
	return { x = x1, y = y1, w = x2 - x1, h = y2 - y1 }
end

function Core.contains(outer, inner, tol)
	tol = tol or 0
	return inner.x >= outer.x - tol
		and inner.y >= outer.y - tol
		and inner.x + inner.w <= outer.x + outer.w + tol
		and inner.y + inner.h <= outer.y + outer.h + tol
end

-- Gap between two rects; 0 when they touch or overlap.
function Core.gap(a, b)
	local dx = math.max(0, math.max(a.x - (b.x + b.w), b.x - (a.x + a.w)))
	local dy = math.max(0, math.max(a.y - (b.y + b.h), b.y - (a.y + a.h)))
	return math.sqrt(dx * dx + dy * dy), dx, dy
end

function Core.center(r)
	return r.x + r.w / 2, r.y + r.h / 2
end

function Core.round(n, places)
	local m = 10 ^ (places or 0)
	return math.floor(n * m + 0.5) / m
end

function Core.roundRect(r)
	return { x = Core.round(r.x), y = Core.round(r.y), w = Core.round(r.w), h = Core.round(r.h) }
end

-- ---------------------------------------------------------------- colour

local function channel(v)
	v = v / 255
	return if v <= 0.04045 then v / 12.92 else ((v + 0.055) / 1.055) ^ 2.4
end

-- WCAG relative luminance of an { r, g, b } colour with 0..255 channels.
function Core.luminance(c)
	return 0.2126 * channel(c[1]) + 0.7152 * channel(c[2]) + 0.0722 * channel(c[3])
end

function Core.contrastRatio(a, b)
	local la, lb = Core.luminance(a), Core.luminance(b)
	if la < lb then
		la, lb = lb, la
	end
	return (la + 0.05) / (lb + 0.05)
end

-- Composite `top` over `bottom`; alpha is opacity 0..1.
function Core.blend(top, bottom, alpha)
	return {
		top[1] * alpha + bottom[1] * (1 - alpha),
		top[2] * alpha + bottom[2] * (1 - alpha),
		top[3] * alpha + bottom[3] * (1 - alpha),
	}
end

function Core.colorDistance(a, b)
	local dr, dg, db = a[1] - b[1], a[2] - b[2], a[3] - b[3]
	return math.sqrt(dr * dr + dg * dg + db * db)
end

function Core.hex(c)
	return string.format("#%02X%02X%02X", math.floor(c[1] + 0.5), math.floor(c[2] + 0.5), math.floor(c[3] + 0.5))
end

-- ---------------------------------------------------------------- snapshot helpers

function Core.index(snapshot)
	if snapshot._byId then
		return snapshot._byId
	end
	local byId = {}
	for _, n in ipairs(snapshot.nodes) do
		byId[n.id] = n
	end
	snapshot._byId = byId
	return byId
end

function Core.parentOf(snapshot, node)
	return node.parent and Core.index(snapshot)[node.parent] or nil
end

function Core.isAncestor(snapshot, maybeAncestor, node)
	local byId = Core.index(snapshot)
	local cur = node.parent and byId[node.parent]
	while cur do
		if cur == maybeAncestor then
			return true
		end
		cur = cur.parent and byId[cur.parent]
	end
	return false
end

function Core.screenGuiOf(snapshot, node)
	local byId = Core.index(snapshot)
	local cur = node
	while cur do
		if cur.isLayer then
			return cur
		end
		cur = cur.parent and byId[cur.parent]
	end
	return nil
end

-- Nearest ancestor that scrolls, if any.
function Core.scrollAncestor(snapshot, node)
	local byId = Core.index(snapshot)
	local cur = node.parent and byId[node.parent]
	while cur do
		if cur.class == "ScrollingFrame" then
			return cur
		end
		cur = cur.parent and byId[cur.parent]
	end
	return nil
end

function Core.hasFlag(snapshot, node, flag)
	-- flags are read from Instance attributes (NRUIIgnore, NRUIAllowOverlap,
	-- NRUIModal, NRUIDecorative, NRUIPrimary) and inherited by descendants.
	local byId = Core.index(snapshot)
	local cur = node
	while cur do
		if cur.flags and cur.flags[flag] then
			return true
		end
		cur = cur.parent and byId[cur.parent]
	end
	return false
end

-- Nodes an audit should look at: rendered (effectively visible, non-zero size)
-- GuiObjects that are not flagged NRUIIgnore.
function Core.rendered(snapshot)
	if snapshot._rendered then
		return snapshot._rendered
	end
	local out = {}
	for _, n in ipairs(snapshot.nodes) do
		if n.isGuiObject and n.shown and n.rect.w > 0 and n.rect.h > 0 and not Core.hasFlag(snapshot, n, "ignore") then
			table.insert(out, n)
		end
	end
	snapshot._rendered = out
	return out
end

function Core.interactive(snapshot)
	if snapshot._interactive then
		return snapshot._interactive
	end
	local out = {}
	for _, n in ipairs(Core.rendered(snapshot)) do
		if n.interactive then
			table.insert(out, n)
		end
	end
	snapshot._interactive = out
	return out
end

-- Full-screen scrims (modal backdrops). Anything drawn above one belongs to an
-- open menu; anything below it is deliberately blocked.
function Core.scrims(snapshot)
	if snapshot._scrims then
		return snapshot._scrims
	end
	local v = snapshot.meta.viewport
	local screenArea = v.w * v.h
	local out = {}
	for _, n in ipairs(Core.rendered(snapshot)) do
		if n.vis and not n.interactive and Core.area(n.vis) >= screenArea * 0.8 and (n.active or n.bgT < 1) then
			table.insert(out, n)
		end
	end
	snapshot._scrims = out
	return out
end

-- true when a scrim is drawn after `bottom` and at or before `top`
function Core.separatedByScrim(snapshot, bottom, top)
	for _, s in ipairs(Core.scrims(snapshot)) do
		if s.order > bottom.order and s.order <= top.order and not Core.isAncestor(snapshot, s, bottom) then
			return true
		end
	end
	return false
end

-- true when `node` is part of a menu drawn above a scrim
function Core.aboveScrim(snapshot, node)
	for _, s in ipairs(Core.scrims(snapshot)) do
		if node.order > s.order then
			return true
		end
	end
	return false
end

function Core.screenRect(snapshot)
	return { x = 0, y = 0, w = snapshot.meta.viewport.w, h = snapshot.meta.viewport.h }
end

function Core.isSmallScreen(snapshot, cfg)
	local v = snapshot.meta.viewport
	return math.min(v.w, v.h) <= cfg.safe.model.smallScreenMinAxis
end

function Core.assumeTouch(snapshot, cfg)
	local mode = cfg.touch.assumeTouch
	if mode == true or mode == false then
		return mode
	end
	local m = snapshot.meta
	if m.touchEnabled then
		return true
	end
	local form = m.device and m.device.form
	if form == "Phone" or form == "Tablet" then
		return true
	end
	if form == "Desktop" or form == "Console" or form == "VR" then
		return false
	end
	-- no device information: phone-sized viewports are treated as touch
	return Core.isSmallScreen(snapshot, cfg)
end

-- Pixels per centimetre of the emulated device, or nil when unknown.
function Core.pxPerCm(snapshot)
	local d = snapshot.meta.device
	if d and d.pixelDensity and d.resolutionScale and d.resolutionScale > 0 then
		return (d.pixelDensity / d.resolutionScale) / 2.54
	end
	return nil
end

-- ---------------------------------------------------------------- findings

local Collector = {}
Collector.__index = Collector

function Core.collector(cfg, category)
	return setmetatable({ cfg = cfg, category = category, findings = {}, counts = {}, suppressed = {} }, Collector)
end

-- f = { rule, severity, node?, path?, rect?, message, measured?, basis?, fix?, related? }
function Collector:add(f)
	local rule = f.rule
	self.counts[rule] = (self.counts[rule] or 0) + 1
	if self.counts[rule] > self.cfg.maxFindingsPerRule then
		self.suppressed[rule] = (self.suppressed[rule] or 0) + 1
		return
	end
	local node = f.node
	table.insert(self.findings, {
		rule = rule,
		category = f.category or self.category,
		severity = f.severity or "warn",
		path = f.path or (node and node.path) or nil,
		rect = f.rect and Core.roundRect(f.rect) or (node and node.vis and Core.roundRect(node.vis)) or nil,
		message = f.message,
		measured = f.measured,
		basis = f.basis or "measured", -- measured | estimated | heuristic | modelled
		fix = f.fix,
		related = f.related,
	})
end

function Collector:result()
	return { findings = self.findings, suppressed = self.suppressed }
end

function Core.sortFindings(findings)
	table.sort(findings, function(a, b)
		local sa, sb = Core.SEVERITY_ORDER[a.severity] or 9, Core.SEVERITY_ORDER[b.severity] or 9
		if sa ~= sb then
			return sa < sb
		end
		if a.rule ~= b.rule then
			return a.rule < b.rule
		end
		return (a.path or "") < (b.path or "")
	end)
	return findings
end

function Core.summarize(findings)
	local s = { error = 0, warn = 0, info = 0, byRule = {}, byCategory = {} }
	for _, f in ipairs(findings) do
		s[f.severity] = (s[f.severity] or 0) + 1
		s.byRule[f.rule] = (s.byRule[f.rule] or 0) + 1
		local c = s.byCategory[f.category] or { error = 0, warn = 0, info = 0 }
		c[f.severity] = (c[f.severity] or 0) + 1
		s.byCategory[f.category] = c
	end
	return s
end

function Core.matchesAny(name, patterns)
	for _, p in ipairs(patterns) do
		if string.match(name, p) then
			return true
		end
	end
	return false
end

return Core
