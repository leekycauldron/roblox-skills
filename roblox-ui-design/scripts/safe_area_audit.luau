-- safe_area_audit: device cut-outs, Roblox's top bar, the native touch controls
-- and TV overscan.
--
-- Roblox's own controls are measured from the live CoreGui / TouchGui when the
-- snapshot was taken in Play mode on the client. Otherwise they are modelled
-- from PlayerModule's layout rules and every finding says basis = "modelled".

local function use(name)
	local bundle = rawget(_G, "NRUI")
	if bundle and bundle[name] then
		return bundle[name]
	end
	return require(script.Parent:FindFirstChild(name))
end
local Core = use("nrui_core")

local Audit = { name = "safe_area" }

local function union(rects)
	local x1, y1, x2, y2 = math.huge, math.huge, -math.huge, -math.huge
	for _, r in ipairs(rects) do
		x1, y1 = math.min(x1, r.x), math.min(y1, r.y)
		x2, y2 = math.max(x2, r.x + r.w), math.max(y2, r.y + r.h)
	end
	return { x = x1, y = y1, w = x2 - x1, h = y2 - y1 }
end

-- Zones occupied by Roblox's own UI: { kind, rect, basis }.
function Audit.nativeZones(snapshot, cfg)
	local meta = snapshot.meta
	local W, H = meta.viewport.w, meta.viewport.h
	local model = cfg.safe.model
	local zones = {}
	local measured = { topbar = {}, jump = {}, thumbstick = {} }
	for _, n in ipairs(meta.native or {}) do
		if measured[n.kind] then
			table.insert(measured[n.kind], n.rect)
		end
	end

	if #measured.topbar > 0 then
		local u = union(measured.topbar)
		table.insert(zones, { kind = "topbar", basis = "measured", rect = { x = u.x - 4, y = 0, w = u.w + 8, h = u.y + u.h + 4 } })
	elseif meta.mode ~= "play-server" then
		local safe = meta.insets.DeviceSafeInsets
		table.insert(zones, {
			kind = "topbar",
			basis = "modelled",
			rect = { x = safe.x, y = safe.y, w = model.topbarLeftWidth, h = model.topbarHeight },
		})
	end

	if Core.assumeTouch(snapshot, cfg) then
		-- Roblox lays its touch controls out inside the device safe area.
		local safe = meta.insets.DeviceSafeInsets
		local small = math.min(safe.w, safe.h) <= model.smallScreenMinAxis
		local portrait = H > W
		if #measured.jump > 0 then
			table.insert(zones, { kind = "jump", basis = "measured", rect = union(measured.jump) })
		else
			local s = if small then model.jumpSmall else model.jumpLarge
			local x = safe.x + safe.w - (s * 1.5 - 10)
			local y = if small then safe.y + safe.h - s - 20 else safe.y + safe.h - s * 1.75
			table.insert(zones, { kind = "jump", basis = "modelled", rect = { x = x, y = y, w = s, h = s } })
		end
		local capture
		local captureBasis = "modelled"
		if #measured.thumbstick > 0 then
			capture = union(measured.thumbstick)
			captureBasis = "measured"
		elseif portrait then
			capture = { x = safe.x, y = safe.y + safe.h * 0.6, w = safe.w, h = safe.h * 0.4 }
		else
			capture = { x = safe.x, y = safe.y + safe.h / 3, w = safe.w * 0.4, h = safe.h * 2 / 3 }
		end
		capture = Core.intersect(capture, { x = 0, y = 0, w = W, h = H }) or capture
		table.insert(zones, { kind = "thumbstick_capture", basis = captureBasis, rect = capture })
		-- where the thumb actually rests and drags; a heuristic sub-region of the capture area
		table.insert(zones, {
			kind = "thumbstick_core",
			basis = "modelled",
			rect = { x = capture.x, y = capture.y + capture.h * 0.33, w = capture.w * 0.6, h = capture.h * 0.67 },
		})
	end
	return zones
end

local function isContent(n)
	return n.interactive or (n.text ~= nil and n.textLen > 0 and n.textT < 1) or (n.image ~= nil and n.image ~= "" and n.imageT < 1)
end

function Audit.run(snapshot, cfg)
	cfg = cfg or Core.config()
	local out = Core.collector(cfg, "safe_area")
	local meta = snapshot.meta
	local screen = Core.screenRect(snapshot)
	local safe = meta.insets.DeviceSafeInsets
	local hasCutout = safe.x > 1 or safe.y > 1 or safe.w < screen.w - 1 or safe.h < screen.h - 1
	local zones = Audit.nativeZones(snapshot, cfg)
	local rendered = Core.rendered(snapshot)
	local editMode = meta.mode == "edit"

	for _, n in ipairs(rendered) do
		if isContent(n) and n.vis and not Core.scrollAncestor(snapshot, n) then
			local layer = Core.screenGuiOf(snapshot, n)
			local onScreen = Core.intersect(n.vis, screen)
			local inMenu = Core.aboveScrim(snapshot, n)
			if onScreen then
				-- device cut-outs (notch, rounded corners, home indicator)
				if hasCutout then
					local inside = Core.intersect(onScreen, safe)
					local outside = 1 - Core.area(inside) / Core.area(onScreen)
					if outside > 0.05 then
						out:add({
							rule = "safe.device_cutout",
							severity = if n.interactive then "error" else "warn",
							basis = meta.insets.basis,
							node = n,
							message = string.format(
								"%s extends %d%% outside the device safe area (%d,%d %dx%d)",
								n.name,
								math.floor(outside * 100 + 0.5),
								safe.x,
								safe.y,
								safe.w,
								safe.h
							),
							measured = { safeArea = safe, outsideFraction = Core.round(outside, 2), screenInsets = layer and layer.screenInsets },
							fix = "Use ScreenInsets = CoreUISafeInsets (or DeviceSafeInsets) on this ScreenGui; reserve ScreenInsets.None for full-bleed backgrounds.",
						})
					end
				end

				for _, zone in ipairs(zones) do
					local inter = Core.intersect(onScreen, zone.rect)
					if inter and inter.w >= 4 and inter.h >= 4 then
						local frac = Core.area(inter) / Core.area(onScreen)
						if zone.kind == "topbar" then
							-- In Edit mode a CoreUISafeInsets layer has not been pushed below the top bar yet.
							local willBeInset = editMode and layer and (layer.screenInsets == "CoreUISafeInsets" or layer.screenInsets == "TopbarSafeInsets")
							if not willBeInset and frac > 0.1 then
								out:add({
									rule = "safe.topbar_overlap",
									severity = if n.interactive then "error" else "warn",
									basis = zone.basis,
									node = n,
									rect = inter,
									message = string.format("%s overlaps Roblox's top bar controls by %dx%d px", n.name, inter.w, inter.h),
									measured = { zone = Core.roundRect(zone.rect), intersection = Core.roundRect(inter), screenInsets = layer and layer.screenInsets },
									fix = "Keep the top-left clear: use CoreUISafeInsets, or TopbarSafeInsets with GuiService.TopbarInset if you want to sit beside the Roblox buttons.",
								})
							end
						elseif inMenu then
							-- part of an open full-screen menu: the player is not moving or jumping
						elseif zone.kind == "jump" and frac > 0.05 then
							out:add({
								rule = "safe.jump_button_overlap",
								severity = "error",
								basis = zone.basis,
								node = n,
								rect = inter,
								message = string.format("%s overlaps the mobile jump button by %dx%d px", n.name, inter.w, inter.h),
								measured = { zone = Core.roundRect(zone.rect), intersection = Core.roundRect(inter) },
								fix = "Move it out of the bottom-right corner, or place custom action buttons in an arc around the jump button (see the mobile ability controls component).",
							})
						elseif zone.kind == "thumbstick_core" and frac > 0.3 then
							out:add({
								rule = "safe.thumbstick_zone",
								severity = if n.interactive then "warn" else "info",
								basis = zone.basis,
								node = n,
								rect = inter,
								message = string.format(
									"%s sits where the left thumb rests and drags to move (%d%% inside the thumbstick zone)",
									n.name,
									math.floor(frac * 100 + 0.5)
								),
								measured = { zone = Core.roundRect(zone.rect), fraction = Core.round(frac, 2) },
								fix = if n.interactive
									then "Move the control above or beside the movement zone; buttons here shrink the stick area and get pressed by accident."
									else "The thumb will cover this on phones; move the readout up or to the screen edge above the zone.",
							})
						end
					end
				end

				-- TV overscan
				local isTv = (meta.device and meta.device.form == "Console") or meta.displaySize == "Large"
				if isTv then
					local m = cfg.safe.overscanFraction
					local tvSafe = { x = screen.w * m, y = screen.h * m, w = screen.w * (1 - 2 * m), h = screen.h * (1 - 2 * m) }
					if not Core.contains(tvSafe, onScreen, 1) and onScreen.w < screen.w * 0.9 then
						out:add({
							rule = "safe.tv_overscan",
							severity = "warn",
							basis = "modelled",
							node = n,
							message = string.format("%s is inside the outer %d%% of the screen that TVs may crop", n.name, m * 100),
							measured = { tvSafe = Core.roundRect(tvSafe) },
							fix = "Pad console layouts by ~5% per edge.",
						})
					end
				end

				-- hugging the physical edge
				if n.interactive and not isTv then
					local e = cfg.layout.edgeMargin
					local nearEdge = onScreen.x < e or onScreen.y < e or onScreen.x + onScreen.w > screen.w - e or onScreen.y + onScreen.h > screen.h - e
					if nearEdge and onScreen.w < screen.w * 0.9 and onScreen.h < screen.h * 0.9 and Core.contains(screen, n.rect, 2) then
						out:add({
							rule = "safe.edge_hugging",
							severity = "info",
							node = n,
							message = string.format("%s is within %dpx of the screen edge", n.name, e),
							fix = "Leave an 8-16px margin; edge taps are unreliable under cases and system gestures.",
						})
					end
				end
			end
		end
	end

	-- ScreenGui configuration
	local interactiveLayers = {}
	for _, n in ipairs(Core.interactive(snapshot)) do
		local layer = Core.screenGuiOf(snapshot, n)
		if layer then
			interactiveLayers[layer.id] = layer
		end
	end
	for _, layer in pairs(interactiveLayers) do
		if layer.screenInsets == "None" then
			out:add({
				rule = "safe.insets_none_interactive",
				severity = "warn",
				node = layer,
				rect = { x = 0, y = 0, w = 0, h = 0 },
				message = string.format("ScreenGui %s uses ScreenInsets.None but contains interactive controls", layer.name),
				measured = { screenInsets = layer.screenInsets },
				fix = "ScreenInsets.None is for non-interactive full-bleed art. Split the background into its own ScreenGui and put controls under CoreUISafeInsets.",
			})
		end
	end

	local result = out:result()
	result.zones = zones
	return result
end

return Audit
