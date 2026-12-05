-- Example economy configuration for the inspector to discover.
local Config = {}

Config.DailyReward = 500
Config.OfflineRate = 0.5
Config.OFFLINE_CAP_SECONDS = 28800

Config.Items = {
	WoodSword = { Price = 100, Damage = 5 },
	IronSword = { Price = 1500, Damage = 20 },
	GoldSword = { Price = 25000, Damage = 80 },
}

Config.Upgrades = {
	ClickPower = { BaseCost = 25, Growth = 1.15, Multiplier = 1.1, MaxLevel = 50 },
	AutoMiner = { BaseCost = 400, Growth = 1.18, Income = 12, MaxLevel = 100 },
}

Config.Eggs = {
	Basic = { Cost = 250, Currency = "Coins" },
	Royal = { Cost = 90, Currency = "Robux" },
}

Config.Pets = {
	{ Name = "Dog", Rarity = "Common", Chance = 60, Multiplier = 1.2 },
	{ Name = "Fox", Rarity = "Rare", Chance = 30, Multiplier = 2 },
	{ Name = "Dragon", Rarity = "Legendary", Chance = 5, Multiplier = 12 },
}

function Config.upgradeCost(name, level)
	local u = Config.Upgrades[name]
	local cost = math.floor(u.BaseCost * u.Growth ^ level)
	return cost
end

return Config
