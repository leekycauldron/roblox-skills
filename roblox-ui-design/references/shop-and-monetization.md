# Shop and monetization UI

Load this when you are designing, building or auditing any surface where a player spends Robux or
in-game currency: shops, offers, pass and product prompts, bundles, random-item purchases, ownership
states. Read the policy section before building, and re-check the live Roblox pages because policy changes.

Tags: `[official]` marks official guidance and `[convention]` marks a design convention.

## Principle

A purchase should be attractive because the product is good and clearly explained. Roblox's stated
standard: users must "never be misled, confused, or pressured into purchases" `[official]`. If a design
only converts because the player misread it, it is a defect and a policy risk.

## Surface types

| Surface | Product kind | Must show |
|---|---|---|
| Game pass shop | Permanent, one per account | What it does, "permanent", price, Owned state |
| Developer product shop | Consumable, repeatable | Exactly what one purchase gives, "consumable", price |
| Currency packs | Developer products | Amount per pack, price; any bonus as a real number |
| Starter pack | Usually a one-time bundle | Every item in it, one-time limit, price, whether it expires and when |
| Bundles | Pass or product | Itemised contents; a saving only if computed from real prices |
| Cosmetic store | Passes, products or in-game currency | Preview on the character, try-on versus buy, Owned / Equipped |
| Character unlocks | Usually permanent | What the character does, how else it can be earned, price |
| Upgrade shop | In-game currency | Current to next value, price, max level |
| Random item (egg, crate, spin) | Any | Every outcome with its percentage before purchase |
| Purchase confirmation | All | Item, price, currency, balance after; a cancel as easy as confirm |
| Ownership indicators | All | Owned, Equipped, Locked (and why), Unaffordable |

## Card anatomy

1. Product image or icon, large enough to recognise at phone size.
2. Name, in the player's language.
3. One line of effect, concrete: "2x Cash from all sources", not "Boost your game!".
4. Type tag: `PERMANENT` or `CONSUMABLE`, plus limits ("1 per account", "lasts 15 minutes").
5. Price button: currency icon plus number. This is the only purchase control on the card.
6. State: Owned replaces the price button with a non-interactive "OWNED" label and a check icon.

Colour roles `[official]`: unaffordable price in red, lock icon for locked, grey for disabled. Add an icon
or label to every state so it does not depend on colour. Separate premium from free content visibly
(Roblox's example: a coloured stripe under premium season-pass items) `[official]`.

Keep Robux prices and in-game-currency prices visually distinct (different icon, different button
colour) so a player always knows which they are spending. A common convention is that Robux prices carry the Robux
mark; an in-game price and a Robux alternative are shown side by side as `($50T / 540 R$)`.

## Layout

- Tabs by intent, few of them: example `Featured / Stars / Speed / Money`;
  or one scrolling list with section headers.
- Grid of cards on desktop and tablet; one or two columns on phones; cards at least 44 px tall targets
  with 8 px gaps.
- The close button sits in the same corner on every dialog `[official]`, 44 px, never hidden or delayed.
- Opening the shop is the player's choice. A badge on the shop button is fine; an unrequested modal
  during play is not.
- In-world offers (a treadmill boost button that appears on the treadmill) work because they are
  contextual and dismissable by walking away.

## Roblox rules that shape the UI `[official]`

Paid random items:
- Disclose every possible outcome with its numeric odds as percentages that total 100%, before the
  purchase and before any in-game currency is spent.
- Rounding is allowed with a disclaimer.
- A long list may live in a pop-up, but the control that opens it must carry a word such as "Info" or
  "Details"; an (i) icon alone is not enough.
- Luck boosts and other odds modifiers must show their numeric effect, and displayed odds must update.
- Indirect purchases (keys, tickets, currency bought to open a crate) are covered too.
- Some users are restricted. Check policy per player and offer a compliant path or hide the item:

```lua
local PolicyService = game:GetService("PolicyService")
local ok, policy = pcall(PolicyService.GetPolicyInfoForPlayerAsync, PolicyService, player)
local randomItemsBlocked = (not ok) or policy.ArePaidRandomItemsRestricted   -- fail closed
```

Other keys on the same table: `IsPaidItemTradingAllowed`, `IsSubjectToChinaPolicies`, `AreAdsAllowed`,
`IsEligibleToPurchaseSubscription`, `IsEligibleToPurchaseCommerceProduct`. For restricted users Roblox
lists options including an unpaid earnable path, a disclosed predetermined order, direct purchase,
hiding the item, or blocking with an error.

Prices:
- Prices can differ by region under Managed Pricing. Fetch them at runtime
  (`MarketplaceService:GetProductInfoAsync` returns `PriceInRobux`); a hardcoded price label can be wrong.
- Show a loading state on the price button until the fetch returns, and an error state if it fails.

Fulfilment:
- Grant developer products only in the server `ProcessReceipt` callback. `PromptProductPurchaseFinished`
  does not mean the purchase succeeded. Return `NotProcessedYet` when the grant fails.
- Game passes: `UserOwnsGamePassAsync` is cached; update the UI on `PromptGamePassPurchaseFinished` and
  from server-confirmed ownership.
- The UI shows "success" only after the server confirms. Until then show "processing" and disable the button.

Honest presentation:
- Discounts must be genuine: not a permanent "sale", not offered only for a very short time.
- Do not claim limited stock or limited time unless it is true.
- No countdown timer that is inaccurate or restarts automatically.
- Promotions should suit all audiences; avoid high-pressure wording, especially with minors
  ("View Item" rather than "GET IT NOW").
- Subscriptions need a clear, deliberate choice and an eligibility check.

## Purchase flow states

| State | UI |
|---|---|
| Idle | Price shown, button enabled |
| Price loading | Skeleton or spinner on the price; button disabled |
| Insufficient in-game currency | Price in red; tapping explains the shortfall and offers a way to earn; no dead button |
| Confirming (in-game currency) | Dialog: item, price, balance after; Cancel and Confirm the same size |
| Prompt open (Robux) | Roblox's own prompt; dim your UI, block double prompts |
| Processing | Button disabled, "Processing" |
| Success | Reward feedback, state flips to Owned or the count increases |
| Failed or cancelled | Return to idle quietly; on error, one plain sentence and a retry |
| Owned | Non-interactive Owned label; for equippables, an Equip button |
| Locked | Lock icon and the requirement ("Reach level 10") |
| Sold out / expired | Removed or clearly inactive, with real dates only |

Guard against rapid repeated taps: one request in flight per product.

## Refuse to build

Decline, and say why, if asked for any of these:
- Fake or perpetual discounts, crossed-out prices that were never charged.
- Countdown timers that reset, loop, or are not tied to a real end.
- False scarcity ("only 3 left") without real stock.
- Purchase buttons disguised as close, claim, continue or free-reward buttons, or placed where the
  close button normally is.
- A paid option styled as the default while the free option is hidden, tiny or low-contrast.
- Random-item purchases without odds shown first, or with odds hidden behind an unlabeled icon.
- Unskippable or repeated purchase prompts that interrupt play, or a prompt fired on join.
- Prices hardcoded where regional pricing applies; ambiguous currency.
- Wording that pressures children, or shames declining ("No, I don't want to win").
- Close buttons that are delayed, moved or under 44 px.

Offer the honest version instead: a clear card, a real price, a real limit.

## Audit checklist

- Every purchasable shows contents, price, currency, permanence and ownership.
- Random items show complete odds before purchase; restricted users handled.
- Prices fetched at runtime; no hardcoded Robux values in the UI code.
- Close and cancel are always available, 44 px, consistent position.
- No timer, discount or scarcity claim without a real basis in data.
- Flow tested for: insufficient funds, success, failure, cancel, already owned, rapid taps.
- These scores and checks describe clarity; they do not predict revenue or conversion.
