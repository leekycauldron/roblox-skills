-- Tokens: the single source of truth for colour, type, spacing, radius, motion,
-- sound and layering. Components read every visual value from here; nothing
-- else in a UI should hold a literal Color3 or pixel size.
--
--   Tokens.register("simulator", require(script.Parent.Parent.themes.Simulator))
--   Tokens.use("simulator")
--   Tokens.color("color.primary")      -> Color3
--   Tokens.get("space.md")             -> 12
--   Tokens.font("display")             -> Font
--   Tokens.onChanged(function() ... end)
--
-- A theme is a plain table in the shape of schemas/design_system.json, with
-- colours as "#RRGGBB" strings. Generate one from JSON with
-- scripts/design_system.py luau.

local Tokens = {}

-- Neutral base. Every key a component may read exists here, so a project theme
-- only overrides what it wants to change.
Tokens.base = {
	name = "base",
	genre = "generic",
	color = {
		primary = "#3B82F6",
		primaryText = "#FFFFFF",
		secondary = "#475569",
		secondaryText = "#FFFFFF",
		accent = "#F59E0B",
		surface = "#1E2230",
		surfaceRaised = "#2A3042",
		surfaceSunken = "#141824",
		scrim = "#000000",
		text = "#FFFFFF",
		textMuted = "#B6BED0",
		textInverse = "#10131C",
		outline = "#0B0D14",
		disabled = "#4B5262",
		disabledText = "#E2E6EE",
		semantic = { success = "#22C55E", warning = "#F59E0B", danger = "#EF4444", info = "#38BDF8" },
		currency = { coins = "#FACC15", gems = "#60A5FA", premium = "#22C55E" },
		rarity = {
			common = "#9CA3AF",
			uncommon = "#22C55E",
			rare = "#3B82F6",
			epic = "#A855F7",
			legendary = "#F59E0B",
			mythic = "#EF4444",
		},
		team = { ally = "#3B82F6", enemy = "#EF4444", neutral = "#E5E7EB" },
		stat = { health = "#22C55E", healthLow = "#EF4444", energy = "#38BDF8", xp = "#A855F7", shield = "#93C5FD" },
	},
	typography = {
		family = { display = "GothamSSm", body = "GothamSSm" },
		weight = { display = "Bold", body = "Medium", strong = "Bold" },
		size = { caption = 12, body = 14, label = 16, title = 20, heading = 26, display = 36 },
		stroke = { thickness = 0, color = "#000000", transparency = 0 }, -- text outline; 0 = none
		upperCaseTitles = false,
	},
	space = { xxs = 2, xs = 4, sm = 8, md = 12, lg = 16, xl = 24, xxl = 32 },
	radius = { none = 0, sm = 6, md = 10, lg = 16, pill = 999 },
	border = { thickness = 0, color = "#0B0D14", transparency = 0 }, -- container outline
	button = {
		style = "flat", -- "flat" | "dimensional"
		depth = 4, -- px of bottom edge for dimensional buttons
		highlight = 0.18, -- strength of the top gradient highlight (0 = none)
		height = { sm = 36, md = 48, lg = 60 },
		minTouch = 44,
		paddingX = 16,
		textSize = { sm = "body", md = "label", lg = "title" },
	},
	icon = { size = { sm = 20, md = 28, lg = 40 }, style = "filled" },
	panel = { backdropTransparency = 0.45, headerHeight = 52, closeSize = 44 },
	motion = {
		duration = { instant = 0.06, fast = 0.12, base = 0.2, slow = 0.35, reveal = 0.6 },
		easing = { standard = "Quad", enter = "Back", exit = "Quad", emphasis = "Back", linear = "Linear" },
		pressScale = 0.95,
		hoverScale = 1.04,
	},
	sound = { click = "", hover = "", open = "", close = "", success = "", error = "", purchase = "", reward = "", tick = "" },
	layer = { world = 0, hud = 10, panel = 20, modal = 30, toast = 40, transition = 50, debug = 100 },
	responsive = { phoneMaxMinAxis = 500, tabletMaxMinAxis = 900, phoneScale = 1, tabletScale = 1.15, desktopScale = 1, tvScale = 1.5 },
}

local themes = { base = Tokens.base }
local active = Tokens.base
local activeName = "base"
local listeners = {}
local colorCache = {}

local function deepMerge(base, over)
	local out = {}
	for k, v in pairs(base) do
		out[k] = if type(v) == "table" then deepMerge(v, {}) else v
	end
	for k, v in pairs(over or {}) do
		if type(v) == "table" and type(out[k]) == "table" then
			out[k] = deepMerge(out[k], v)
		else
			out[k] = v
		end
	end
	return out
end

-- Register a theme (merged over the base, or over another registered theme).
function Tokens.register(name, theme, extends)
	local parent = themes[extends or "base"] or Tokens.base
	themes[name] = deepMerge(parent, theme)
	themes[name].name = name
	-- named variants inside the theme ("themes": { dark = {...} }) become name/variant
	if type(theme.themes) == "table" then
		for variant, overrides in pairs(theme.themes) do
			themes[name .. "/" .. variant] = deepMerge(themes[name], overrides)
			themes[name .. "/" .. variant].name = name .. "/" .. variant
		end
	end
	return themes[name]
end

function Tokens.use(name)
	local theme = themes[name]
	if not theme then
		error("Tokens.use: unknown theme '" .. tostring(name) .. "'", 2)
	end
	active, activeName = theme, name
	table.clear(colorCache)
	for _, fn in ipairs(listeners) do
		task.spawn(fn, name)
	end
end

function Tokens.active()
	return activeName, active
end

function Tokens.names()
	local list = {}
	for name in pairs(themes) do
		table.insert(list, name)
	end
	table.sort(list)
	return list
end

-- Tokens.get("button.height.md") -> raw value (number, string, table)
function Tokens.get(path, fallback)
	local cur = active
	for part in string.gmatch(path, "[^%.]+") do
		if type(cur) ~= "table" then
			return fallback
		end
		cur = cur[part]
	end
	if cur == nil then
		return fallback
	end
	return cur
end

local function parseColor(value)
	if typeof(value) == "Color3" then
		return value
	end
	if type(value) == "string" then
		local r, g, b = string.match(value, "^#?(%x%x)(%x%x)(%x%x)")
		if r then
			return Color3.fromRGB(tonumber(r, 16), tonumber(g, 16), tonumber(b, 16))
		end
	end
	if type(value) == "table" and #value == 3 then
		return Color3.fromRGB(value[1], value[2], value[3])
	end
	return nil
end

-- Tokens.color("color.rarity.epic") or Tokens.color("#FF00AA") -> Color3
function Tokens.color(path, fallback)
	local cached = colorCache[path]
	if cached then
		return cached
	end
	local value = parseColor(path) or parseColor(Tokens.get(path)) or parseColor(fallback) or Color3.new(1, 0, 1)
	colorCache[path] = value
	return value
end

function Tokens.number(path, fallback)
	local v = Tokens.get(path)
	return if type(v) == "number" then v else (fallback or 0)
end

-- role: "display" | "body" | "strong"
function Tokens.font(role)
	role = role or "body"
	local familyRole = if role == "strong" then "body" else role
	local family = Tokens.get("typography.family." .. familyRole, "GothamSSm")
	local weightName = Tokens.get("typography.weight." .. role, "Medium")
	local weight = Enum.FontWeight[weightName] or Enum.FontWeight.Medium
	local uri = if string.find(family, "://", 1, true) then family else "rbxasset://fonts/families/" .. family .. ".json"
	return Font.new(uri, weight, Enum.FontStyle.Normal)
end

-- Text size token name or number -> px
function Tokens.textSize(sizeToken)
	if type(sizeToken) == "number" then
		return sizeToken
	end
	return Tokens.number("typography.size." .. tostring(sizeToken), 14)
end

function Tokens.onChanged(fn)
	table.insert(listeners, fn)
	return function()
		local i = table.find(listeners, fn)
		if i then
			table.remove(listeners, i)
		end
	end
end

local function luminance(c)
	local function ch(v)
		return if v <= 0.04045 then v / 12.92 else ((v + 0.055) / 1.055) ^ 2.4
	end
	return 0.2126 * ch(c.R) + 0.7152 * ch(c.G) + 0.0722 * ch(c.B)
end

-- WCAG contrast ratio between two Color3 values.
function Tokens.contrast(a, b)
	local la, lb = luminance(a), luminance(b)
	if la < lb then
		la, lb = lb, la
	end
	return (la + 0.05) / (lb + 0.05)
end

-- Whichever of color.text / color.textInverse reads better on `fill`.
-- Returns the Color3 and its token path.
function Tokens.readableOn(fill)
	local light, dark = Tokens.color("color.text"), Tokens.color("color.textInverse")
	if Tokens.contrast(light, fill) >= Tokens.contrast(dark, fill) then
		return light, "color.text"
	end
	return dark, "color.textInverse"
end

-- Shade a colour: amount > 0 lightens, < 0 darkens (-1..1).
function Tokens.shade(color, amount)
	if amount >= 0 then
		return color:Lerp(Color3.new(1, 1, 1), amount)
	end
	return color:Lerp(Color3.new(0, 0, 0), -amount)
end

return Tokens
