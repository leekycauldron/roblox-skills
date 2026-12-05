# Client-server security review

Run `QA.remotes()` to inventory RemoteEvents and RemoteFunctions and collect static findings in `qa/out/remote_audit.json`. Open the server handler for each remote that can change game state and verify the constraints against the implementation.

- Validate argument types, sizes, ranges, and instance ancestry before using client-supplied data.
- Check that the player is allowed to access the action and the referenced game object.
- Derive prices, rewards, damage, and progression from server-owned state.
- Apply rate limits before expensive work. Keep state checks and updates atomic across yields.
- Make one-time claims and receipt handling idempotent. Use reviewed persistence and purchase mocks for functional tests in Studio.

Record the handler location, the affected state, and the proposed fix. A static warning identifies an area to review. The release report records this audit separately from executed gameplay coverage.
