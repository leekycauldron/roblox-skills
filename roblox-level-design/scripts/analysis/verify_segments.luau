--!rld verify: READ-ONLY. Re-test offline findings against real geometry: is each line of sight / move line really clear?
--#include ../studio/common.luau
-- Config: segments = {{id, ax,ay,az, bx,by,bz, mode}, ...}  mode = "sight" | "move"
-- Produce the config with `rld.py verify-config analysis.json --out cfg.json`.
-- A finding whose segment is BLOCKED here was a false positive of the box approximation; CLEAR confirms it.
local segs = RLD.cfg("segments", {})
local sight, move = RLD.rayParams("sight"), RLD.rayParams("move")
local rows, clearN = {}, 0
for i, s in segs do
	local a, b = Vector3.new(s[2], s[3], s[4]), Vector3.new(s[5], s[6], s[7])
	local mode = s[8] or "sight"
	local hit, d
	if mode == "move" then
		hit = workspace:Raycast(a, b - a, move)
		d = hit and (hit.Position - a).Magnitude or nil
	else
		hit, d = RLD.sightCast(a, b - a, sight)
	end
	local clear = hit == nil
	if clear then
		clearN += 1
	end
	table.insert(rows, {
		id = s[1], clear = clear, length = RLD.round((b - a).Magnitude, 1),
		blocked_at = hit and RLD.round(d, 1) or nil, blocker = hit and hit.Instance:GetFullName() or nil,
		verdict = clear and "confirmed by engine raycast" or "refuted: blocked by real geometry (offline approximation false positive)",
	})
	if i % 200 == 0 then
		task.wait()
	end
end
return RLD.emit("verify", { method = "engine-raycast", segments = #segs, clear = clearN, blocked = #segs - clearN, rows = rows })
