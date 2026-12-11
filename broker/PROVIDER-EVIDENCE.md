# Provider error evidence and verification limits

Inspected on 2026-12-11. No credentials or personal conversations were used for
this public-source investigation.

The public page at <https://api.xingchiapi.com> loads
`/assets/index-BfEp4nu_.js`. That asset contains Sub2API locale/auth storage
identifiers and links to `github.com/Wei-Shaw/sub2api`. This establishes a source
family, not the exact revision deployed by the provider.

Pinned upstream source revision:
`b87e267281b2be14ae63535719a7eae2e24a28b1`.

* [concurrency_error_response.go](https://github.com/Wei-Shaw/sub2api/blob/b87e267281b2be14ae63535719a7eae2e24a28b1/backend/internal/handler/concurrency_error_response.go)
  defines HTTP 429, error type `rate_limit_error`, and codes
  `gateway_concurrency_limit` and `gateway_queue_full`. The same concurrency
  code is used for both user and upstream-account slots. Error prose mentions
  the slot type; the manager does not classify capacity scope by that prose.
* [gateway_handler_responses.go](https://github.com/Wei-Shaw/sub2api/blob/b87e267281b2be14ae63535719a7eae2e24a28b1/backend/internal/handler/gateway_handler_responses.go)
  acquires the user slot with `subject.UserID` and `subject.Concurrency`, then
  an upstream-account slot. These are not independent per-API-key limits.
* [api_key_auth.go](https://github.com/Wei-Shaw/sub2api/blob/b87e267281b2be14ae63535719a7eae2e24a28b1/backend/internal/server/middleware/api_key_auth.go)
  derives the user identity from the authenticated key internally. Its public
  `/v1/usage` path skips billing enforcement and is suitable for nonbillable
  credential/usage checks, but does not export this identity in the inspected
  middleware.
* [gateway_handler.go](https://github.com/Wei-Shaw/sub2api/blob/b87e267281b2be14ae63535719a7eae2e24a28b1/backend/internal/handler/gateway_handler.go)
  implements `/v1/usage` with quota, balance, usage and model statistics. The
  inspected response does not expose a user/account concurrency-domain ID.

The adapter for `api.xingchiapi.com` recognizes the two structured codes with a
conservative shared endpoint cooldown. This prevents premature retries against
keys whose capacity independence has not been established. It does not establish
that adding keys bypasses a user/account slot limit. A provider-specific rule
with narrower scope requires documented or live-verified scope evidence.

After the shared cooldown expires, a logical request tries its next enabled,
not-yet-rejected Fallback before retrying the rejected Primary. Thus it can recover
if capacity has become available through that credential, while honoring a
possibly shared limit and without asserting independent capacity. Attempt history
belongs to the request; new requests prefer Primary again when eligible.

The actual provider's deployed error format, capacity scope, and a successful
live Primary-to-Fallback recovery remain separate release checks. Public source
family recognition and local protocol fixtures do not satisfy those checks.

OpenAI rate-limit scope and errors are documented at:

* <https://developers.openai.com/api/docs/guides/rate-limits>
* <https://developers.openai.com/api/docs/guides/error-codes>

Known OpenAI `rate_limit_exceeded` and `slow_down` errors receive a conservative
endpoint cooldown. Billing and exhausted credit errors do not trigger rotation.
