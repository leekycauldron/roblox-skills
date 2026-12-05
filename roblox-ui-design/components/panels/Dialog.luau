-- Dialog: a confirmation dialog built on Panel.
--
--   local dialog = Dialog.new({
--       title = "Buy Speed Potion?",
--       message = "Doubles walk speed for 10 minutes.",
--       details = { { label = "Price", value = "250 Coins" }, { label = "Type", value = "Consumable" } },
--       confirmText = "Buy", cancelText = "Cancel", danger = false,
--       onConfirm = function(dialog) dialog.setBusy(true) … dialog.close() end,
--       onCancel = function() end,
--       parent = playerGui,
--   })
--   dialog.open()
--
-- Cancel is always offered. Confirm cannot fire twice: it is debounced and
-- goes into a loading state once pressed (call dialog.close() or
-- dialog.setBusy(false) when the action resolves). For destructive actions
-- (danger = true) gamepad focus starts on Cancel.

local function use(name)
	local bundle = rawget(_G, "NRUI")
	if bundle and bundle[name] then
		return bundle[name]
	end
	return require(script.Parent.Parent:FindFirstChild(name, true))
end
local Tokens = use("Tokens")
local Util = use("Util")

local GuiService = game:GetService("GuiService")

local Dialog = {}

function Dialog.new(props)
	props = props or {}
	-- resolved here, not at load: in the bundle these modules load after this one
	local Button = use("Button")
	local Panel = use("Panel")
	local maid = Util.maid()
	local details = props.details or {}
	local rowH = Tokens.textSize("label") + Tokens.number("space.sm", 8)
	local gap = Tokens.number("space.sm", 8)
	local size = props.size or Vector2.new(420, 230 + #details * (rowH + gap))
	local busy = false
	local confirmed = false

	local self
	local panel = Panel.new({
		name = props.name or "Dialog",
		title = props.title or "Are you sure?",
		size = size,
		layer = props.layer or "modal",
		parent = props.parent,
		footer = true,
		closable = props.closable ~= false,
		onClose = function()
			if not confirmed and props.onCancel then
				props.onCancel()
			end
		end,
	})
	maid.give(panel.destroy)

	Util.list(panel.Body, "vertical", gap)
	local message = Util.text({
		name = "Message",
		text = props.message or "",
		size = "label",
		color = "color.text",
		align = "Left",
		valign = "Top",
		wrap = true,
		auto = "Y",
		frameSize = UDim2.new(1, 0, 0, 0),
	})
	message.LayoutOrder = 1
	message.Parent = panel.Body

	-- label / value rows: price, what you get, permanent or consumable…
	for index, detail in ipairs(details) do
		local row = Util.create("Frame", {
			Name = "Detail" .. index,
			Size = UDim2.new(1, 0, 0, rowH),
			BackgroundColor3 = Tokens.color("color.surfaceSunken"),
			BorderSizePixel = 0,
			LayoutOrder = 1 + index,
			Parent = panel.Body,
		})
		Util.corner(row, "sm")
		Util.padding(row, 0, "sm")
		local left = Util.text({ name = "Label", text = tostring(detail.label), size = "body", color = "color.textMuted", align = "Left" })
		left.Size = UDim2.fromScale(0.45, 1)
		left.Parent = row
		local right = Util.text({ name = "Value", text = tostring(detail.value), role = "strong", size = "body", align = "Right", truncate = true })
		right.AnchorPoint = Vector2.new(1, 0)
		right.Position = UDim2.fromScale(1, 0)
		right.Size = UDim2.fromScale(0.55, 1)
		right.Parent = row
	end

	local cancel = Button.new({
		name = "Cancel",
		text = props.cancelText or "Cancel",
		variant = "secondary",
		layoutOrder = 1,
		sound = "close",
		onActivated = function()
			panel.close()
		end,
		parent = panel.Footer,
	})
	maid.give(cancel.destroy)
	local confirm
	confirm = Button.new({
		name = "Confirm",
		text = props.confirmText or "Confirm",
		variant = if props.danger then "danger" else "primary",
		layoutOrder = 2,
		sound = "success",
		onActivated = function()
			if busy then
				return
			end
			confirmed = true
			self.setBusy(true)
			if props.onConfirm then
				props.onConfirm(self)
			else
				self.close()
			end
		end,
		parent = panel.Footer,
	})
	maid.give(confirm.destroy)

	self = { Instance = panel.Instance, Panel = panel, Confirm = confirm, Cancel = cancel }

	function self.open()
		confirmed = false
		self.setBusy(false)
		panel.open()
		if Util.inputKind() == "gamepad" then
			GuiService.SelectedObject = if props.danger then cancel.Instance else confirm.Instance
		end
	end
	function self.close()
		busy = false
		panel.close(confirmed)
	end
	function self.isOpen()
		return panel.isOpen()
	end
	-- Busy: confirm shows a loading state and both buttons stop responding.
	function self.setBusy(value)
		busy = value
		confirm.setLoading(value)
		cancel.setDisabled(value)
	end
	function self.setMessage(text)
		message.Text = text
	end
	function self.destroy()
		maid.clean()
	end
	return self
end

return Dialog
