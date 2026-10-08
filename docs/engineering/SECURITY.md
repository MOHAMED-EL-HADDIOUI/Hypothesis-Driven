# Security model

Trust boundaries: anonymous network > authenticated principal > role-checked
mutation > ledger/journal writes. Task payloads, bids, results, MCP args, WS
frames, headers, prompts, provider responses, and judge outputs are all
untrusted input.

## Implemented

- API-key auth (sha256-hashed, `amk_` prefixed, TTL, revocation), roles
  operator/researcher/agent/readonly/admin, least privilege per route.
- Agent identity binding: `agent_id` comes from the verified principal, never
  from request bodies; cross-agent actions raise 403 (tested: spoof, escalation,
  expired/revoked keys, anonymous, MCP, WS close 4401).
- Persistent keys (`api_keys`, migration 0003); memory store for dev only.
- Per-principal token-bucket rate limits on mutations + WS (+ Redis variant
  for multi-worker); 1MB default body cap with 413.
- Judge blinding: 6 forbidden fields stripped + value scan; tainted results
  fail closed. Secrets scrubbed from logs via structlog processor (tested).
- Env-only credentials; redaction tests over exceptions/logs/events/manifests.
- Client-safe error envelope (no stacks/secrets); stable error taxonomy.

## Partially implemented

- Prompt-injection defense is structural (versioned templates, content slots,
  blinded judge) plus adversarial content tests; no runtime output firewall.
- Replay-attack protection via ledger idempotency keys + natural-key merges;
  no dedicated request-ID dedup table yet.

## Not implemented / accepted risk

- TLS termination (deploy concern, document in compose), WAF, formal pen-test.
- Secrets manager integration (env vars are the documented mechanism).
