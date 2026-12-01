# Just Eat Italia — experimental local MCP

> **Status: research prototype.** Public restaurant discovery and menu extraction are best-effort and not live-verified from this workspace. The cart is a **LOCAL DRAFT**: it is NOT synchronized with Just Eat. No real purchase/checkout automation is implemented, and no payment is ever initiated.

## Setup (Ubuntu, zsh)

```bash
cd justeat_mcp
uv sync --extra dev
uv run pytest -q
uv run justeat-mcp
```

The MCP server uses **stdio**. Configure your MCP host with `uv`, argument `--directory /absolute/path/to/justeat_mcp run justeat-mcp`. If necessary, pass `JE_COOKIE_FILE=/absolute/path/to/justeat_mcp/.secrets/cookies.json` and `TRAWL_URL=http://127.0.0.1:8191` as environment variables. Do not send cookie values as tool arguments or expose the stdio process to untrusted clients.

## Local auth configuration

Save your cookies as a **JSON object mapping cookie names to strings**, including `je-at` and `je-rt` if present. Do not paste credentials into source code or share real authentication tokens. Example shape (placeholder values only):

```json
{
  "je-at": "<your-access-token>",
  "je-rt": "<your-refresh-token>",
  "je-auser": "<your-anonymous-id>",
  "activeAddress": "%7B%7D"
}
```

Values are passed to `httpx` as cookies (the library builds HTTP headers internally). JSON stays the **sole private configuration format**. The curl comparison creates a *temporary* Netscape jar from JSON under `.artifacts/`, without modifying your source file.

```bash
install -d -m 700 .secrets
umask 077
cp cookies.example.json .secrets/cookies.json
nano .secrets/cookies.json
chmod 600 .secrets/cookies.json
export JE_COOKIE_FILE="$PWD/.secrets/cookies.json"
```

Avoid pasting secrets into shell commands, chat messages, Git or remote logs. The MCP `connection_status` tool lists **only cookie names**, never values. The configured JSON cookie file is **not used for anonymous catalog requests**; it is reserved for an authenticated adapter once real customer/cart API calls have been mapped and validated. This is intentional.

## Two curl tests with and without cookies

```bash
export JE_COOKIE_FILE="$PWD/.secrets/cookies.json"
./scripts/compare_curl.sh 'https://www.justeat.it/area/34125-trieste'
```

The script performs two curl requests and prints sanitized status/size/hash/challenge indications. Raw responses and a derived curl jar are stored under `.artifacts/`, permissions 700 and ignored by Git. **Do not share raw HTML, raw headers, or the cookie jar.** Different body hashes are not proof of login: compare an **account-only page** on your own browser if needed, and confirm whether it shows YOUR logged-in account. The script restricts URL host to www.justeat.it.

For TRAWL connectivity (existing local TRAWL installation):

```bash
curl -sS http://127.0.0.1:8191/health | jq
curl -sS -X POST http://127.0.0.1:8191/v1 \
  -H 'Content-Type: application/json' \
  -d '{"cmd":"request.get","url":"https://www.justeat.it/area/34125-trieste","maxTimeout":60000}' \
  | jq '{status, httpStatus: .solution.status, responseSize: (.solution.response | length)}'
```

TRAWL may use its own browser/cookies; this is **not** equivalent to a logged-in Just Eat session. `TRAWL_URL` is only used as fallback for PUBLIC pages on a detected anti-bot challenge. TRAWL also exposes `POST /sessions`, session-specific scraping, `/sessions/:id/eval`, and `/sessions/:id/cookies` to preserve an isolated browser context when necessary. Do not upload secrets to shared TRAWL instances.

## Determine how the real basket works: local HAR analysis

On your own browser, with your own Just Eat account:

1. Open Firefox DevTools → **Network**, enable **Persist Logs** and filter Fetch/XHR. Log in normally.
2. Open the Trieste restaurant list, visit a restaurant, inspect products, choose variants, add ONE low-cost item to the real basket and remove it again. **Do not confirm an order or pay.**
3. Export HAR **locally**, then run `uv run python scripts/har_summary.py your-recording.har`.
4. Identify requests used for list/menu/basket and record method, host/path, resource identifiers and HTTP status; compare replay with and without your private cookies locally.
5. HAR contains tokens, personal details, addresses and potentially payment metadata: **do not share the raw file**. Only share the sanitized `har_summary.py` output, and redact any customer-identifying paths before sharing it.

When native basket routes, CSRF tokens, required headers, option selections and state transitions have been verified, implement a separate `BasketAdapter` using these real endpoints. Keep `GET` catalog requests separate from all basket mutations. Do not substitute guessed `/api/cart` routes.

## MCP tools implemented

- `connection_status`: cookie names and local configuration (not a login test)
- `search_restaurants`: scan the public Trieste listing, optionally filter by restaurant name
- `restaurant_menu`: read public structured HTML/JSON; might return an empty result if the page uses React Flight/private APIs
- `search_menu`: search recognized menu records
- `select_restaurant`: choose a restaurant and clear the local draft
- `add_to_draft_cart`, `remove_from_draft_cart`, `view_draft_cart`, `clear_draft_cart`: ONLY local draft actions
- `checkout_handoff`: browser link and a warning that draft items **must be re-entered manually**; no external purchase

The parser and examples are illustrative, not a claim that Just Eat exposes stable publicly documented APIs. Address-specific availability, modifier requirements, delivery costs and discounts are not yet integrated.

## Safety decisions

- Only HTTPS `justeat.it`/`www.justeat.it` URLs are accepted by the HTTP adapter. Redirects to foreign origins are rejected.
- Requests are serialized with a minimum 1.5-second gap. No bulk crawling.
- Auth cookie values are only read from a private file, and never included in MCP outputs or TRAWL public fallback requests.
- Product IDs in the draft are derived from extracted records. No verified Just Eat product or variation IDs exist yet.
- A final MCP confirmation must not initiate an order: confirmation and payment happen in the user's own browser until an independently verified checkout adapter and explicit human approval flow exist.

## Further work

Define and test `RestaurantAdapter`, `MenuAdapter`, `BasketAdapter` independently with redacted fixtures captured from the real browser. Basket state needs synchronization with Just Eat (including address, service availability, options, price, totals, promo, CSRF and anti-fraud checks). Any network-mutating order submission must require a distinct explicit confirmation and a payment handoff. Inspect applicable site terms before automating transactions.

## Codex integration (example)

Copy/edit the contents of `codex_config.example.toml` into `~/.codex/config.toml` (do **not** overwrite your existing configuration). Replace `/home/bwian/Projects/justeat_mcp` with your actual extracted project directory. Verify with `codex mcp list`. `JE_COOKIE_FILE` is optional until the authenticated adapter is implemented. `TRAWL_URL` is optional and used only when a public page is challenged.
