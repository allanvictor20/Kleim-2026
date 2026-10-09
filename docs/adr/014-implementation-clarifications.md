# ADR-014: Implementation clarifications for M0–M11

- **Status:** Accepted
- **Date:** 2026-10-09
- **Related:** SDD v1.1; Database Design and ERD; API Specification; Implementation Plan M0–M11; ADR-007, ADR-009, ADR-012

## Context

Building modules M0–M11 from the design documents surfaced small gaps: flows that the SDD specifies but the database design gives no storage for, transitions that the specified flows need but the state tables omit, and the question of how to keep `openapi.yaml` in step with the code. Each gap needed a decision before code could be written. None of them changes the architecture; this ADR records them in one place so the documents can be updated in their next revision.

## Decision

### Data model additions

| Addition | Why |
| --- | --- |
| `push_tokens` (user, token, platform) and `notification_settings` (`mute_push`) | `POST /me/push-tokens` and the push channel of the SDD §18 matrix need storage; non-critical push respects the mute. |
| `kyc_documents jsonb` and `kyc_status` on `stores` and `rider_profiles` | "KYC columns on profiles" (Implementation Plan M10) without a separate document table. Values: `not_submitted`, `submitted`, `verified`. |
| `orders`: `discount_funded_by`, `seller_reminded`, `distance_m` | Ledger needs who funds a discount; the 3-minute seller reminder must fire once; distance is kept for rider pay and analytics. |
| `order_items`: `product_id`, `image_url_snapshot`, `outcome`, `returned_quantity`, `return_reason` | Try-at-door outcomes per item (SDD §4.4), reviews of kept items, and order screens that survive product edits. |
| `support_tickets` (`type`, `status`, `assigned_to`, `resolution`, `refund_id`) and `reviews` (`status` visible or hidden, unique per order and product) | M10 tickets with refund decisions and review moderation. |
| `interaction_events.position` | SDD §16.4 requires the ranking position shown, for later learning-to-rank. |
| Append-only trigger (`kleim_forbid_change()`) on `audit_logs` and `ledger_entries` | Enforces immutability in the database, not only in code. |

### Behaviour and storage choices

- **Refresh tokens** live in Redis (token family + `jti`, 30-day TTL), rotated on every refresh; reuse of an old token revokes the whole family. Web clients also receive the refresh token as an httpOnly `SameSite=Lax` cookie.
- **Order event streams** use one Redis Stream per order (`order:{id}:events`) and per store, so SSE clients resume with `Last-Event-ID` across API instances. Rider offers and locations use Redis pub/sub over the rider WebSocket.
- **Handover codes** are stored as `nonce$sha256`. The plaintext is re-derived with HMAC(secret, delivery | kind | nonce) when it must be shown to the giving party, so no plaintext is stored. Wrong attempts are counted in Redis; five lock the code (`CODE_LOCKED`) and raise an operations exception. Operations reissue a code by changing the nonce (audited).
- **Delivery transitions** added to SDD §12.2: `PARTIALLY_DELIVERED → RETURNING`, `FAILED → EN_ROUTE` (ops re-attempt), `FAILED → RETURNING` (ops return), and `ACCEPTED`/`AT_PICKUP → UNASSIGNED` (ops reassignment before pickup).
- **Paying for an order**: `POST /orders/{id}/pay` takes `{method: mtn | airtel | cod}`; choosing `cod` while `AWAITING_PAYMENT` moves the order to `CONFIRMED → PREPARING`.
- **Exceptions queue** (M10) is derived on request from live state (expired, stuck, no rider, failed delivery, payment stuck, COD overdue, locked codes, repeated rejections). Dismissing one writes an `exception.dismiss` audit row; no extra table.
- **Configuration** changes are new `fee_configs` versions with `effective_from` (never in the past); orders keep the values in force when they were placed.
- **Popularity** (M11) is a time-decayed score (7-day half-life) recomputed hourly into Redis, not a column. Missed-promise and stock-reminder notifications are de-duplicated with Redis keys.
- **Ranking** (M11): signed-out visitors are ranked on popularity, proximity and occasion as SDD §16.3 says; store reliability and stock freshness apply to everyone because they protect customers, not personalise.
- **Reliability score** (M11): over 30 days, `100 × (0.50·acceptance + 0.20·speed + 0.15·(1 − stock rejections) + 0.15·(1 − expiries))`, with a prior of three quick acceptances so a new store is not sunk by one bad day.
- **Arrives-today labels** are per product (stock freshness is per product): `today 5:40 pm` only when every SDD §17 check passes; otherwise `later today …`, `tomorrow` or a weekday.

### The API contract is generated from code

`docs/api/openapi.yaml` is exported from the FastAPI app (`python -m app.scripts.export_openapi`) and `tests/test_contract.py` fails on drift. Paths in the file are relative to the server URL `/api/v1`, errors use the SDD §15.1 shape, and operation IDs are the handler names. Contract review still happens first: the schemas and router signatures are written and reviewed before the bodies (CONTRIBUTING §2).

## Consequences

- Positive: every gap has one recorded answer; the contract cannot silently diverge from the code; immutability of money and audit records is enforced by the database.
- Negative: some state lives only in Redis (refresh tokens, code attempts, popularity, notification de-duplication). Losing Redis signs users out and resets those counters, which is acceptable for the MVP; Redis persistence should be enabled in production.
- Follow-up: fold these additions into the next revision of the Database Design and the SDD state tables.

## Alternatives considered

| Option | Why not chosen |
| --- | --- |
| Refresh-token table in PostgreSQL | Extra writes on every refresh; Redis TTLs fit rotation and revocation naturally |
| Redis pub/sub for order SSE | No replay, so reconnecting clients miss events |
| Hand-maintained `openapi.yaml` | Drifts from the code; generation plus a drift test keeps one source of truth |
| A table for dismissed exceptions | The audit log already records who dismissed what and why |
