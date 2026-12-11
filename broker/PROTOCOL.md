# Cube-GPT local request manager

Build with `python broker/build_broker.py --output <path>/company-broker.exe`.
The result uses the Windows .NET Framework 4 runtime and no downloaded dependencies.

Start with:

```
company-broker.exe --profile <company-data-directory> --provider <https-base-url> --model <default-model-id> --session <private-session-file> --owner-pid <startup-process-id>
```

The profile directory is the directory containing the legacy
`openai-api-key.dpapi`, rather than its nested CLI home. The provider base URL is
the configured upstream base, for example `https://api.openai.com/v1`.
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

`api-keys.dpapi` contains an atomically replaced, CurrentUser-DPAPI encrypted
library. Names, assignments, object ownership identifiers, and secrets are
encrypted together. Links in storage paths are rejected. Corrupt, unprotectable,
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

`--import-legacy` is an explicit compatibility operation for the old launcher's
Change API key action. Pass it only after an explicit credential replacement; it
updates the default model's Primary. Ordinary launches must not overwrite the
library from the retained legacy file. Both `openai-api-key.dpapi` and the older
`xingchi-key.dpapi` filename are supported, preferring the former if both exist.

## Administration contract

All administration uses JSON `POST /admin`. Each request has `op` and optionally
`model` (the configured default is used when omitted).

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

Discover is an isolated `/models` call using the selected saved credential and
returns `{models:[...],credentialValid:true,canListModels:true,modelExecutionVerified:false}`.
A 403 model-list failure does not claim that model execution is denied.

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

Remote response/file IDs are tracked by hashed identifier and credential revision
inside encrypted storage. Known state is pinned to its creating credential.
Ownership is saved before a remote identifier is exposed in JSON or SSE. Failure
to save it stops that response without replaying accepted execution. Non-stream
JSON is buffered up to 64 MiB to enforce this boundary; SSE remains incremental.
Gzip and deflate provider responses are decoded before ownership inspection.
Unknown legacy remote state is conservatively pinned to its initial credential.
State belonging to a deleted or replaced credential returns an actionable error.
Required state is never silently omitted to enable a key switch.

## Isolated protocol tests

Run `python -m unittest discover -s broker -p test_broker.py -v` on Windows.
Tests launch the real compiled manager, a local HTTP fixture provider, and an
isolated temporary profile. `--test-upstream-http` permits HTTP only for a
loopback fixture; production requires HTTPS. `--test-recovery-seconds` is honored
only with that fixture switch. No real provider requests or personal credentials
are used. These tests do not prove live-provider permissions, independent key
capacity, or a particular provider's concurrency error format.
