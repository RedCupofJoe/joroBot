# AGENTS.md — context for agents working on JoroBot

JoroBot is an agentic harness for **assisted self-improvement across
sessions**, grounded in [Language Models Can Rewrite Their Own Weights](https://arxiv.org/abs/2611.21885)
("self-rewriting"). During idle time it assesses prior sessions' successes and
failures, proposes interventions (steering prompts + rank-1 weight edits),
validates them with paired tests, and commits only what the evidence supports.
Full design: `docs/ARCHITECTURE.md`.

## Non-negotiables

1. **Withdraw by default.** Production promotion is `eval/promotion.py`.
   Discovery or the five-task smoke fixture cannot promote. Regression and
   safety failures quarantine. Weight edits need human approval unless
   `Policy.automatic_persistent` is set and the change stays inside its
   bounds. The paper's two-standard-error rule remains `judge.decide` and
   is only the experimental smoke-test mode. A candidate cannot change
   these thresholds.
2. **Seeds are sacred.** Paired tests require identical seeds on both sides.
   Any generation path that cannot take a seed cannot participate in testing.
3. **Evidence travels with decisions.** Every accepted/withdrawn record keeps
   its paired-test numbers and reason in the ledger. Never commit without one.
4. **No whole-tensor rescales, no embed/norm/lm_head edits** (paper Sec. 2.3).
   A rank-1 edit is stored as factors `B = -alpha u` and `A = u^T W`.
   Merged adapters are compressed with a reduced QR and a small SVD.
   `svd_compress` still rejects a result above `lora_rank_max`.

## Map

```
jorobot/
  ledger/      SQLite ledger, six memory classes, JSON projection for the plugin
  endpoint/    hybrid backends: api (serving) · local (transformers+PEFT) · fake (offline)
  eval/        banks · paired assessment · promotion policy · grader · smoke fixture
  rewriter/    contrast vectors · rank-1 Δ + SVD compression · PEFT LoRA store
  idle/        ingest → diagnose → select intervention → test → commit · judge · scheduler
  harness/     capture + OpenChamber harvest + process control (opencode.py, server.py, console.py)
openchamber/plugin/index.js         OpenCode/OpenChamber plugin (linked from .opencode/plugins/jorobot)
ui/                                  PatternFly console for the self-contained harness
scripts/run_idle_session.py          one idle session (--dry-run = fake backend)
scripts/show_ledger.py               inspect decisions, active steering, edits
docs/ARCHITECTURE.md                 design
```

## Commands

```bash
make install                                      # plugin if OpenCode or OpenChamber is installed, else the harness
make install-plugin                             # force the plugin
make install-standalone                         # force the self-contained harness
make ui                                           # build the PatternFly console
make start                                        # PatternFly console; OpenCode on the next port
make stop                                         # idle evaluation, then shut it down
.venv/bin/python -m pytest tests/ -q              # tests (115, must stay green)
.venv/bin/python scripts/run_idle_session.py --dry-run   # offline end-to-end demo
.venv/bin/python scripts/show_ledger.py           # what the harness learned
```

## Decisions made (do not relitigate without cause)

- **Hybrid backend** (2026-11-29): any OpenAI-compatible API serves chats;
  idle-time diagnosis requires local weights (hidden states + per-request
  seeds + adapter hot-swap are API-exclusive).
- **Coding-task evals first**: objective test-passing grades power the paired
  test. Live chats add a model-judge label only when the mechanical
  repetition classifier did not already fire, and only on a real endpoint.
- **LangGraph runs a session, the ledger remembers** (2026-11-29): the idle
  loop is a LangGraph `StateGraph` when installed. Cross-model memory is the
  JSON ledger plus one LoRA directory per model, not a graph checkpoint.

## Known gotchas

- **LangGraph + annotations**: never annotate the inner node wrapper in
  `ledger/state.py::_run_langgraph`. Under `from __future__ import
  annotations`, a stringified TypedDict hint makes langgraph degrade the
  node's input schema to `{}` (silent state loss, KeyError downstream).
- **Fake backend is calibrated**: `fib` passes; `palindrome` loops;
  `word_stats` token-cuts; `clamp`/`slugify` finish but are wrong — all
  fixed by steering. Changing task bank or fake answers breaks the demo
  narrative and possibly the significance math (m=5 tasks).
- `data/` is runtime state (ledger, transcripts, LoRA store) and gitignored;
  never hand-edit `state.json` — mutate via ledger APIs so the audit log and
  snapshot stay consistent.
- `make stop` runs `scripts/run_idle_session.py` to completion before it
  signals the OpenChamber process. Shutdown always evaluates and leaves the
  existing ledger in place. The 15-minute idle gate stays on the scheduled task.
- Dry-run and `model=fake` write `home/simulation/` with model id
  `simulation:fake`. They do not activate steering for a real model.
  `JOROBOT_ALLOW_TRANSCRIPTS`, `JOROBOT_ALLOW_MEMORY`, `JOROBOT_ALLOW_API_EVAL`,
  `JOROBOT_ALLOW_MODEL_MODIFICATION`, `JOROBOT_ALLOW_PROMOTION`,
  `JOROBOT_ALLOW_SYNTHETIC`, and `JOROBOT_ALLOW_BACKGROUND` default off.
  Model output cannot turn them on.
- The grader does not run candidate code on the host. Production uses
  Podman (`JOROBOT_SANDBOX=podman`, image `JOROBOT_SANDBOX_IMAGE`, default
  `jorobot-sandbox:local`, never pulled). Tests set `JOROBOT_SANDBOX=fake`.

## OpenChamber integration

- Plugin `openchamber/plugin/index.js` auto-loads from
  `.opencode/plugins/jorobot` (standalone) and from
  `~/.config/opencode/plugins/jorobot` after `make install-plugin`. On every model
  dispatch it: writes the activity heartbeat (skipping the `jorobot-idle`
  agent), snapshots the transcript (`data/transcripts` for the standalone
  harness, `<project>/.jorobot/transcripts` in plugin mode),
  and injects active model-scoped steering lines from the ledger into the
  system prompt. All three steps are try/except-wrapped — keep it that way;
  the plugin must never break host sessions.
- `jorobot-idle` agent (registered by the plugin) runs scheduled idle
  sessions; an OpenChamber scheduled task triggers it. Steering records are
  scoped to the model they were validated on: records from the fake backend
  never inject into real chats.

## Local weights

`pip install -e '.[local]'` (torch BSD-3; transformers, peft, safetensors,
accelerate Apache-2.0). Then `JOROBOT_MODEL=local:<hf-id>`. Default device is
CPU so paired-test seeds reproduce; `JOROBOT_DEVICE=cuda` or `mps` moves the
model. API and fake sessions still record weight edits as
`needs_local_backend`. Embeddings, norms, and `lm_head` are refused.
