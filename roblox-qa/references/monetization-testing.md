# Monetization testing

## Safety rule

No test opens a purchase prompt that can charge Robux, and nothing here changes prices, products or passes on the Creator Hub. Receipts are tables built by `mock_marketplace.luau` and passed to the game's own receipt handler inside a Studio session. Do not use `open_cloud_invoke` to create or edit products as part of QA unless the developer asks for exactly that.

## How the mock gets in

`QA.install{ instrument = true }` redirects `game:GetService("MarketplaceService")` in server scripts to a proxy (same mechanism and same safety limits as the DataStore mock; see `datastore-reliability.md`). The proxy:

- captures `ProcessReceipt` assignments and `BindReceiptHandler` handlers,
- records server-side `Prompt*Purchase` calls instead of opening dialogs,
- answers `UserOwnsGamePassAsync` from `options.marketplace.ownedGamePasses = { ["*"] = { passId, ... } }` when set, otherwise forwards to the real service,
- forwards everything else unchanged.

Client scripts are not rewritten: a client-side prompt still opens Studio's test-purchase dialog, which never charges.

## The `purchases` suite

Needs `products` in the game profile (ids, and ideally `expect` deltas). Without them the suite uses id candidates found in the receipt script and marks results unconfirmed.

| Test | Scenario | Confirmed defect when |
|---|---|---|
| `single_receipt_callback` | Count `ProcessReceipt` assignments | More than one: only the last handler runs |
| `receipt_grants` | One valid receipt per product | The handler throws; `PurchaseGranted` with no state change; wrong amount against `expect` |
| `duplicate_receipt` | The same receipt twice | The second delivery changes state again |
| `concurrent_duplicate_receipt` | The same receipt twice in the same frame | The grant is applied twice |
| `unknown_product` | A product id the game does not know | `PurchaseGranted` |
| `buyer_not_in_server` | A receipt for an absent UserId | `PurchaseGranted` with nothing persisted for that user |
| `failed_grant_not_acknowledged` | DataStore mock failing during the receipt | `PurchaseGranted` although the save failed. No DataStore call at all during the receipt is reported as suspected (acknowledged before persisted). |

## The contract being tested

From the `MarketplaceService.ProcessReceipt` documentation and Roblox's player-data purchasing guide:

1. Return `PurchaseGranted` only after the reward is applied **and** saved. Anything else returns `NotProcessedYet`, and Roblox delivers the receipt again (on rejoin, and periodically while the player stays).
2. Fulfilment is idempotent: record `receipt.PurchaseId` with the player's data, in the same `UpdateAsync` as the grant, and skip the grant when it is already there.
3. Return `NotProcessedYet` when the player is not in the server or their data has not loaded. Developer products listed for sale outside the experience deliver their receipt at join, often before data is ready.
4. One handler per experience. Do not grant from `PromptProductPurchaseFinished`; it fires on the client's word and is not a proof of payment.
5. `BindReceiptHandler` is the newer multi-handler API; `ProcessReceipt` is still supported. A project should use one of them, not both for the same product type.

## Game passes and subscriptions

Not covered generically. Write project tests (see `regression-testing.md`) that:

- set `options.marketplace.ownedGamePasses`, start a session, and assert the perk is present; then a session without ownership and assert it is absent,
- fire `PromptGamePassPurchaseFinished` handling paths by calling the game's own grant function, if it exposes one,
- check the perk is re-applied after respawn and after rejoin (ownership is checked on the server, never trusted from the client).

Subscriptions (`GetUserSubscriptionStatusAsync`) cannot be mocked through the proxy's defaults; add a `productInfo`-style override in a project test or report them as not tested.

## Checked by reading

- Product ids and prices in code match the Creator Hub. The kit cannot read live prices for unpublished places; compare by hand or ask the developer.
- Prompts are raised only from deliberate player actions, and purchase UI follows `PolicyService` restrictions (paid random items, regional limits).
- Paid currency is saved before the acknowledgement, never only at leave.

## Severity

Charging without granting, granting twice, and losing a paid item are P0. A wrong amount is P1. A prompt that fails to open is P2 unless it blocks the only way to progress.
