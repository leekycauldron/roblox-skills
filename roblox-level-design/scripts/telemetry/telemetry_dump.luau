--!rld telemetry_dump: PLAY MODE (datamodel_type = Server), read-only. Pull one page of recorded playtest events.
--#include ../studio/common.luau
-- Config: page (1), page_size (400)
-- Save each page's returned text to a file, then: rld.py ingest page1.txt page2.txt ... --out events.json
local fn = game:GetService("ServerStorage"):FindFirstChild("RLD_TelemetryDump")
if not fn then
	error("recorder is not running: install it (install_recorder), set RLD_TelemetryEnabled = true on the Loader, start Play, then retry")
end
local data = fn:Invoke(RLD.cfg("page", 1), RLD.cfg("page_size", 400))
__CFG.max_return = 10000000 -- pages are already sized by page_size
__CFG.page = nil
return RLD.emit("telemetry", data)
