# Security

Phase 1 controls. The console stays on loopback unless a remote bind is
explicitly configured. Candidate code does not run on the host.

## Console

`JOROBOT_HOST` defaults to `127.0.0.1`. Any other address is refused unless
all of these are set:

- `JOROBOT_ALLOW_REMOTE=1`
- `JOROBOT_CONSOLE_TOKEN`
- `JOROBOT_TLS_CERT` and `JOROBOT_TLS_KEY` pointing at existing files

A remote bind requires that token on every request (`Authorization: Bearer`
or `X-Jorobot-Token`) and wraps the socket in TLS. Loopback requests do not
use the token. `POST`, `PUT`, `PATCH`, and `DELETE` also require an `Origin`
for this console.

Responses send a Content-Security-Policy, `nosniff`, `no-referrer`, and
`X-Frame-Options: DENY`. Error bodies are short (`rejected`, `upstream
unavailable`) and do not include the OpenCode password. Request bodies are
capped at 1_000_000 bytes. Upstream responses are capped at 1_048_576 bytes.
Eight requests may be in flight. Each request has a 20 second deadline.

The OpenCode proxy allows only the workspace calls:

- `GET /api/opencode/session`
- `POST /api/opencode/session`
- `GET /api/opencode/session/<id>/message`
- `POST /api/opencode/session/<id>/prompt`

Paths are normalized before forwarding. The upstream must be loopback. A
redirect is not followed, so the password is not sent to another host. The
OpenCode child itself binds `127.0.0.1`, even when the console bind is
different.

The password file must have no group or other permission bits. `write_password`
forces mode `0600` and checks the result. `read_password` returns nothing
when the existing file is looser than that.

`ledger.sqlite` is the only authoritative ledger. `state.json` is a projection
marked `"writable": false`. The plugin reads it and does not write it. A
failed integrity check quarantines the database file and imports the projection.

When `ui/dist` is missing, the console serves an embedded page. It does not
load a CDN and it does not run `npm`.

## Candidate execution

`grade_submission` uses `PodmanSandboxExecutor` unless the caller passes
`FakeSandboxExecutor`. The container is `--network=none`, `--read-only`,
`--cap-drop=ALL`, `--user 65534:65534`, with memory, CPU, and pid limits.
The image is `JOROBOT_SANDBOX_IMAGE` (default `jorobot-sandbox:local`).
JoroBot does not pull it. If Podman or the image is missing, the grade is
`crash` / `sandbox unavailable`.

The fake executor is for the fake backend and the test suite
(`JOROBOT_SANDBOX=fake` in `tests/conftest.py`). It is not used when Podman
fails.

## Learning authorization

These environment variables default to off. They are read in `JoroConfig`.
A model reply cannot set them.

| Variable | What it allows |
|---|---|
| `JOROBOT_ALLOW_TRANSCRIPTS` | Plugin snapshots and harvest of those snapshots |
| `JOROBOT_ALLOW_MEMORY` | Active production steering |
| `JOROBOT_ALLOW_API_EVAL` | External API idle sessions and the live-chat judge |
| `JOROBOT_ALLOW_MODEL_MODIFICATION` | Weight-edit trials |
| `JOROBOT_ALLOW_PROMOTION` | Activating an accepted edit or steering line |
| `JOROBOT_ALLOW_SYNTHETIC` | Synthetic practice generation |
| `JOROBOT_ALLOW_BACKGROUND` | `run_if_idle` |

A plugin may also read `<data>/permissions.json` for
`{"transcripts": true}`. That file is operator configuration.

`--dry-run` and `JOROBOT_MODEL=fake` write `<home>/simulation/` and store
model id `simulation:fake`. Promotion refuses those rows. The console labels
them simulated and does not count them as active production steering. The
plugin does not inject them.
