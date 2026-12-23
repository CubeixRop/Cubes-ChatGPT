# Cube-GPT local request manager

Build with `python broker/build_broker.py --output <path>/company-broker.exe`.
The result uses the Windows .NET Framework 4 runtime and no downloaded dependencies.

Start with:

```
company-broker.exe --profile <company-data-directory> --provider <https-base-url> [--model <default-model-id>] --session <private-session-file> --owner-pid <startup-process-id>
```

The profile directory is the directory containing the legacy
`openai-api-key.dpapi`, rather than its nested CLI home. The provider base URL is
the configured upstream base, for example `https://api.xingchiapi.com/v1`.
An existing profile may legitimately omit `model`. The manager then leaves model
selection to the bundled runtime and creates an assignment pool only when a real
model is supplied. It does not write or invent a default model. Responses and image
requests must identify a model if the profile has none. Model catalog reads and
model-less file operations use the saved credential library with remote-object
ownership restrictions instead of requiring a model pool.
The server binds only `127.0.0.1`, chooses a random free port, and writes:

```json
{"pid":123,"baseUrl":"http://127.0.0.1:12345/v1","adminUrl":"http://127.0.0.1:12345/admin","token":"random local session credential"}
```

The session file ACL permits the current Windows user and SYSTEM. The token is a
random, per-process local capability; it is not an upstream API key. Keep it in
native/preload code. Do not return it to the renderer. All HTTP requests require
`Authorization: Bearer <local token>` and the exact loopback Host header.
Browser Origin headers are rejected and no CORS access is provided.

The startup process can transfer lifecycle ownership to the app with authenticated
`POST /admin` and `{"op":"owner","pid":<app-pid>}` before exiting. The manager
exits when its owner exits. `{"op":"shutdown"}` stops a stale manager only after
the launcher has established that the company app is closed. Do not expose these
two lifecycle operations through the ordinary renderer bridge.

## Credential storage

In the 1.1.9 managed three-provider mode, each key carries its detected endpoint
and bounded catalog model ids. The library endpoint remains the original profile
identity so existing key revisions, assignments and remote ownership records are
preserved. A supported second endpoint is allowed on a key; changing the profile
identity or silently changing an existing key endpoint remains prohibited.

`add` and `replace` require `detectConsent: true` before catalog requests. Detection
uses the fixed Xingchi, jarvisai.to and sub.omniai.cc registries, concurrently, with
a seven-second overall bound per probe and no redirects. A successful `/models`
catalog is a match; 401/403 is rejection; transport/format/other status failures
make detection incomplete. Exactly one match plus definitive other rejections is
required before any library mutation. Replacement also rechecks the original key
revision and provider. No entered key or raw provider diagnostic is returned.
Catalogs cannot contain saved credentials and aggregate response/storage limits
are checked before commit. Test registry overrides require loopback test mode.

The managed `/models` and `/model-catalog` routes expose only the deduplicated
saved catalog ids. They do not append bundled model names. Explicit `discover`
refreshes only the named key at its own endpoint. Custom endpoints retain their
configured upstream catalog behavior. New native model pools initially inherit
only keys whose saved catalog lists that exact model; existing pools are kept.

Cross-provider recovery requires positively portable Responses input; known or
unknown remote ownership still pins the original key revision. Compaction and
unknown/hosted request forms remain on their original endpoint even when its
cooldown was established by an earlier request. Endpoint/model cooldown keys
include the provider endpoint. Profile organization/project/actor headers are
never forwarded to another provider; JarvisAI receives only its fixed actor
header. Provider-specific capacity codes require an audited adapter.

`api-keys.dpapi` contains an atomically replaced, CurrentUser-DPAPI encrypted
library. Names, assignments, legacy object ownership identifiers, and secrets are
encrypted together. New ownership records are separate CurrentUser-DPAPI files
under `remote-object-owners/`, addressed by a sharded SHA-256 filename. Each record
also binds its hashed identifier and provider endpoint inside the protected data.
Links in storage paths are rejected. Corrupt, unprotectable,
or provider-mismatched existing libraries are refused rather than overwritten.
Management changes commit only when encrypted storage succeeds; a failed write
returns a storage error and restores the previous in-memory library. Private
session and library files receive their restricted ACL at creation.

On the first run, the legacy PowerShell-compatible hexadecimal DPAPI credential
is migrated to Primary key for the existing model. New model pools initially
inherit that migrated assignment; an existing pool is never silently repaired or
promoted after an explicit removal. An initially empty installation makes the
first explicitly added key Primary. Later additions are Fallbacks, including after
all credentials have been deleted.

Migration records a fingerprint of the legacy encrypted file inside the protected
library. A retained 1.1.6 bootstrapper cannot pass a new broker switch, so ordinary
startup detects a later changed legacy file and updates the **original migrated
saved key**. This affects every model referencing that key, while leaving Primary,
Fallback, assignment order, enabled flags, and automatic-fallback settings alone.
An actual secret replacement creates a new credential revision, so ownership of
old remote state cannot silently transfer to the replacement.

An unchanged legacy file never overwrites an in-app replacement. A deleted
migrated key is not recreated. A credential already saved as another library entry
is not duplicated or silently chosen as Primary. These cases keep the existing
library and return a nonsecret status directing the user to Manage API keys. A
corrupt legacy file also leaves a valid library usable; a fresh installation can
open an empty manager to add a key. No legacy file is rewritten by this check.

Earlier 1.1.7 libraries without a recorded fingerprint establish a baseline
without importing a possibly stale file; a differing value produces a review
notice. `--import-legacy` remains an explicit import request using the same
original-key, duplicate, and deletion safeguards. Both `openai-api-key.dpapi` and
the older `xingchi-key.dpapi` filename are supported, preferring the former if both
exist. Fingerprints and migration metadata are not included in ordinary UI state.

## Administration contract

All administration uses JSON `POST /admin`. Each request has `op` and optionally
`model` (the configured default is used when omitted). Pool operations require a
real model. `discover`, `owner`, and `shutdown` do not require a model or create a
placeholder pool.

| Operation | Additional fields |
| --- | --- |
| state | model |
| add | name, key, model |
| rename | id, name |
| replace | id, key, confirm: true |
| assign | id, model |
| enable | id, model, enabled: boolean |
| primary | id, model |
| order | model, ids: complete ordered list of Fallback IDs |
| remove | id, model |
| delete | id, confirm: true |
| fallback | model, enabled: boolean |
| discover | id |
| cancel | requestId |
| retry | requestId (only a request stopped at its capacity deadline) |

State and mutation results are:

```json
{
  "keys":[{"id":"opaque-id","name":"Main","masked":"••••1234","models":["model-id"],"status":"Ready"}],
  "pool":{
    "model":"model-id","primaryId":"opaque-id","fallbackIds":[],
    "automaticFallback":true,"assignments":[{"id":"opaque-id","enabled":true}]
  },
  "requests":[{"requestId":"opaque-request","model":"model-id","status":"Waiting for capacity","keyId":null,"canCancel":true}],
  "status":"Ready"
}
```

`status` retains a nonsecret fallback notice for seven seconds. `keys[].status`
is specific to the selected model and assignment. `keys[].models` identifies the
scope affected by replacing or deleting the saved credential.

Discover is a `/models` call using only the explicitly selected saved credential and
returns `{models:[...],credentialValid:true,canListModels:true,modelExecutionVerified:false}`.
It participates in the same fair queue, cancellation, in-flight accounting, and
credential/endpoint cooldowns as ordinary requests. An explicit Check models action
may revalidate a credential marked Needs attention; successful listing clears its
authentication flag, while preserving model-specific permission failures. A 403
model-list failure does not mark a model assignment denied or claim that model
execution is denied.

Native `GET /models` and `GET /models/{id}` also operate independently of model
execution permissions and assignments. They prefer the configured default pool's
saved Primary when present, then the stable library order. Listing is metadata
access, so a disabled or removed model assignment does not prohibit checking that
saved credential's catalog. An authentication or listing-permission rejection is
returned without automatic credential rotation. Credential and endpoint cooldowns
still apply; a model-specific execution cooldown alone does not block listing.
When a recognized metadata rejection has model scope but no model identity, its
cooldown is conservatively widened to endpoint scope (or credential scope for a
credential-model rule).

Errors use `{error:{code,message}}` and an appropriate HTTP status. Error bodies
from upstream are not forwarded verbatim because they may echo credentials.
The HTTP parser rejects ambiguous framing and duplicate JSON member names. A
credential replaced during discovery is not marked invalid by an older result.

## Provider transport and recovery

The CLI uses the local base URL and local capability as its API credential.
Request-level credentials are selected by the manager. HTTP streaming responses
are relayed incrementally. This manager does not implement WebSocket upgrades;
the runtime must be configured and verified to use HTTP for this release.

Supported paths are responses, responses/compact, models, image generations and
edits, and file upload/read/delete. Provider redirects are never followed. Client
disconnect and explicit Cancel abort the current upstream request and remove any
capacity waiter. Accepted streams are never replayed or appended with a second
JSON error response.

OpenAI `rate_limit_exceeded` and `slow_down`, and Xingchi/Sub2API
`gateway_concurrency_limit` and `gateway_queue_full`, are recognized conservatively
with an endpoint-wide cooldown. See PROVIDER-EVIDENCE.md for scope evidence and
the separate live-provider gate. This does not establish independent capacity
between keys. Additional provider adapters require an explicitly audited
`--capacity-policy <file>` containing rules such as:

```json
[{"code":"documented_provider_capacity_code","scope":"credential"}]
```

Permitted scopes are `credential`, `model`, `credential-model`, and `endpoint`.
Project/account limits with no reliably distinct configured identity must use the
conservative endpoint scope. A rule is a provider behavior assertion and needs
documentation or verified evidence before shipping. The offline tests use
explicitly named fixture codes; they are not production-provider verification.

Only HTTP 429 plus a recognized structured code can trigger capacity recovery.
Unknown 429, quota, billing, authentication, permission, policy and ambiguous
network failures do not rotate credentials. Retry-After is honored without an
early retry. One 60-second recovery deadline covers all capacity attempts and
queue waiting; it never limits an accepted stream. Requests are scheduled in
arrival order among eligible requests while waiting; a cooling model does not
block unrelated available models. Each logical request remembers which keys
already rejected it: after a shared cooldown expires, it tries the next enabled
Fallback before retrying that rejected Primary. A new logical request prefers
Primary again. After every candidate rejects a recovery round, another round may
begin within the same original deadline. The manager counts in-flight work per credential;
it does not invent a provider concurrency quota from that count.

At the deadline, automatic attempts stop. The existing local HTTP request remains
pending with its original body and attachments while its client stays connected.
State exposes `canRetry:true`, `canCancel:true`, and an actionable message. The
in-app persistent notice offers Retry, Manage API keys, and Cancel. Only an explicit
Retry starts a new 60-second recovery period, queues the same provider request at
the back, and clears its rejected-attempt round; cooldowns are still honored.
It does not replay the entire chat turn. Disconnect or cancellation ends this
pending request rather than persisting its potentially private body to disk.

Remote response/file IDs are tracked by hashed identifier and credential revision
inside encrypted storage. Known state is pinned to its creating credential.
Ownership is saved before returning non-stream JSON, before forwarding the chunk
that completes an SSE event, or before a successful stream EOF. SSE remains
incremental, so an earlier chunk can contain part of an identifier before its
complete event is available for inspection. If saving fails, the manager closes
the response without a successful HTTP completion and never replays accepted
execution. An identifier whose ownership was not saved cannot authorize a later
request. Non-stream JSON is buffered up to 64 MiB to enforce its return boundary.
SSE ownership inspection assembles complete events from `data` fields, accepting
the optional single space after the colon, multiple fields, LF/CRLF/CR line endings,
and an initial UTF-8 BOM. Comments and other fields do not change the event data.
Bytes are forwarded unchanged after inspection; a final event at EOF is also
recorded before completing the downstream stream. Individual lines and assembled
event data are bounded at 64 MiB. Exceeding either bound explicitly stops the
accepted stream without a terminating chunk, rather than silently skipping its
ownership metadata or replaying the accepted request.
Gzip and deflate provider responses are decoded before ownership inspection.
Unknown legacy remote state is conservatively pinned to its initial credential.
State belonging to a deleted or replaced credential returns an actionable error.
Required state is never silently omitted to enable a key switch.
There is no fixed lifetime response-count quota. The memory cache is bounded;
evicted cache entries are read from their durable protected records when needed.
Legacy library ownership entries remain readable without requiring a bulk
migration. Ownership metadata uses disk space as remote objects accumulate;
actual storage failures stop the affected operation without replaying it. A
corrupt ownership record is an explicit error, never permission to guess another
credential. Deleting a key retains these hashed ownership tombstones.

## Isolated protocol tests

The native runtime reads `GET /v1/model-catalog` through its local capability.
Its destination is a fixed snapshot of the profile's explicit catalog URL, or
the provider's `/models` default. A native query is appended to the configured
query without replacing existing parameters. The route accepts no body or
destination URL and follows no redirects. It uses the selected provider
credential, preserving the native runtime's explicit cross-origin catalog
authentication behavior. Catalog errors do not invalidate generation credentials,
set provider cooldowns, or trigger automatic rotation. The manager's credential
validation still uses provider `/models` separately.

Startup transfers private catalog parameters in a temporary CurrentUser-DPAPI
file with CurrentUser/System access only. The launcher deletes it after startup
or startup failure. Its random path may enter arguments; the URI/query does not
enter process arguments, session metadata, UI snapshots, or diagnostics.

Native operations have no additional manager request/read timeout; the native
runtime's preserved stream idle setting controls inactivity. Existing native
disconnect and Cancel watchers abort blocked upstream operations and release
allocations. Explicit management credential probes retain a ten-minute network
bound, separate from the single capacity recovery deadline.

Run `python -m unittest discover -s broker -p test_broker.py -v` on Windows.
Tests launch the real compiled manager, a local HTTP fixture provider, and an
isolated temporary profile. `--test-upstream-http` permits HTTP only for a
loopback fixture; production requires HTTPS. `--test-recovery-seconds` is honored
only with that fixture switch. No real provider requests or personal credentials
are used. These tests do not prove live-provider permissions, independent key
capacity, or a particular provider's concurrency error format.

## Parallel generation allocation (1.1.9)

The per-model parallelKeys flag defaults false. Admin parallel accepts a Boolean enabled through the existing atomic save path. With parallelKeys and automaticFallback enabled, independent POST responses and image generation/edit requests choose the healthy eligible key with the lowest inflight count, with ordered candidates breaking ties. Invalid/model-denied Primary remains a visible error. Credential-bound references, compaction, listing, files, and discovery keep their ownership/ordered routing. Accepted work never changes key. Shared limits and endpoint cooldowns still apply.
