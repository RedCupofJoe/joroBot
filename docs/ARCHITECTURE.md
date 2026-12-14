# JoroBot Architecture

An agentic harness for **assisted self-improvement across sessions**, grounded in
*Language Models Can Rewrite Their Own Weights* (arXiv:2611.21885). During idle
time, JoroBot assesses the successes and failures of previous sessions, proposes
interventions — contrastive steering prompts and rank-1 weight edits — validates
them with paired tests, and commits only what the evidence supports.

## Design decisions (2026-11-29)

| Decision | Choice | Consequence |
|---|---|---|
| Backend | **Hybrid** | Any OpenAI-compatible API serves chats; idle-time diagnosis runs on local weights (hidden states + seeds + adapter swap are API-exclusive) |
| Eval domain | **Coding tasks** | Test-passing grades are objective; powers the paired test |
| MVP | **Running harness** | Idle loop, ledger, paired test, local LoRA, and chat judge are real. Task bank stays small |
| Session runner | **LangGraph (MIT)** | One idle session is a 5-node graph. Cross-model memory is the JSON ledger plus one LoRA directory per model |
| Local weights | **torch (BSD-3) + transformers/peft (Apache-2.0)** | Diagnosis, seeds, and adapter hot-swap. CPU is the default device so seeds reproduce |

## Components

The diagram that names every box and file is in the [README](../README.md#architecture). This section is the contract behind that picture.

- **Memory** — six classes (episodic, semantic, procedural, metacognitive,
  experimental, parametric) are rows in the same `ledger.sqlite`, searched
  with FTS5. Rows are project-scoped. An empty model scope survives a model
  swap inside that project and is not visible to another project. Recalled
  text is untrusted context. A failed experiment is stored and blocks an
  equivalent rerun until new evidence is supplied.
- **Ledger** — the portable knowledge, stored in `ledger.sqlite`. `state.json`
  is a read-only projection for the plugin and the console. The database
  survives a model swap: a new model gets a fresh LoRA directory, and the
  failure diagnoses, steering memory, and edit provenance carry over.
  Adapters stay on disk under `data/lora_store/`; the ledger does not store
  their tensors. A dry-run uses `<home>/simulation/` so it does not share
  the production database. Plugin projects use `<project>/.jorobot`; the
  standalone harness uses `<install root>/data` only for that repository.
- **Eval** — production promotion is separate from the model judge. The
  smoke profile is the five-task fake-backend fixture and cannot promote.
  A production profile scores discovery, development, confirmation,
  regression, and safety banks. Confirmation must improve, and regression
  and safety must not be inferior. Zero variance is inconclusive. Persistent
  parameter changes require human approval unless a bounded automatic policy
  is configured. `judge.decide` remains the experimental two-standard-error
  mode used by `--dry-run`.
- **Idle loop** — `ingest -> diagnose -> propose -> test -> commit`, one node
  per stage; runs as a real LangGraph `StateGraph` when installed, else a
  linear runner over the same node functions.
- **Worker/judge alternation** — during an idle session the model answers
  practice problems (worker). ``judge.decide`` accepts or withdraws.
  ``model_judge_note`` then asks the same model for one sentence, which is
  stored beside the decision and cannot change it.

## The idle-time session

1. **Ingest** — fold new OpenChamber snapshots into the ledger, then answer
   the practice tasks, grade, and classify failures
   (`token_cut`, `repetition`, `wrong`, `crash`, `timeout`).
2. **Diagnose** — aggregate practice failures plus failure classes harvested
   from prior chats. Chat classes can propose a candidate; only the practice
   bank, which has unit tests, can pass it. When hidden states are available,
   extract a contrast direction: mean-difference between paired failing and
   passing populations, per layer, keeping the layer with maximal separation
   (the paper's `diff_vec = length_mean - finished_mean`).
3. **Propose** — `idle/interventions.py` ranks a retrieval, a scoped steering
   line, an inference change, a tool restriction, a workflow step, a
   reversible activation hook, or a rank-1 edit. Environmental failures
   cannot select a weight edit. The smoke demo still proposes its steering
   lines and one deferred edit when a model failure produced a direction.
4. **Test** — paired test per candidate. Steering is a system-prompt suffix.
   A weight edit is materialized as a trial PEFT adapter (serving weights plus
   the new rank-1 delta) and the same problems are regenerated with the same
   seed. API and fake backends record `needs_local_backend` instead of guessing.
5. **Commit** — the paired test decides. The model then writes one qualitative
   sentence; that note cannot flip the decision. Accepted steering enters the
   ledger as active. An accepted delta is merged into
   `data/lora_store/<model>/serving/` and withdrawn if the merge would exceed
   `lora_rank_max`. Everything else is withdrawn *with its evidence recorded*.

## Why withdraw-by-default

The paper's model submitted 3 of 8 session edits (2 significant). A harness
that always accepts drifts into breakage. Every withdrawal is logged with its
paired-test numbers so future sessions learn from rejected candidates too.

## LoRA storage of edits

Edits in this method are low-rank by construction:

- rank-1 direction edits (`W - alpha*u(u^T W)`) are exactly `B=−alpha*u`,
  `A=u^T W`;
- row-sparse repairs (outlier clipping) have rank <= #rows touched;
- sessions stack additively: accepted edits sum, so a session history merges
  into one adapter whose rank grows additively.

A rank-1 edit is factored directly as `B = -alpha u` and `A = u^T W`.
Merged adapters concatenate those factors, take a reduced QR, and run
`svd_compress` on the small matrix. That check still refuses ranks above
`lora_rank_max`. Refused merges are withdrawn; the harness does not fall
through to a dense rescale. The base checkpoint file is write-once.
`rewriter.adapter_io.write_peft_adapter` writes a PEFT adapter with
`lora_alpha == r` so the served delta is exactly `B @ A`. The store layout is
`data/lora_store/<model>/<edit_id>/` (`provenance.json`, `direction.npy`,
`delta_factors.npz`) plus `serving/` for the adapter actually loaded.

## OpenChamber integration (live since 2026-11-30)

- **Plugin** (`openchamber/plugin/index.js`, linked from
  `.opencode/plugins/jorobot` for the standalone harness): one
  `context` hook on every model dispatch does three jobs — writes the
  activity heartbeat (skipping the `jorobot-idle` agent), snapshots the
  session transcript to `data/transcripts/<sessionID>.json`, and injects
  active model-scoped steering lines from the ledger into the system prompt.
  Every step is try/except-wrapped: the plugin must never break host
  sessions. Verified loading via `/api/plugin?location[directory]=...` (note
  the deepObject query style).
- **Install**: `make install` checks for an OpenCode CLI, an OpenCode
  config file, or an OpenCode or OpenChamber app. Any one of those selects
  the plugin. None of them selects the self-contained harness.
  `make install-plugin` symlinks the plugin into
  `~/.config/opencode/plugins/jorobot` and prints the `openchamber/` folder
  to add under OpenChamber Settings → Extensions. It does not read or write
  `opencode.json`. `make install` / `make install-standalone` is this
  repository as the harness. `make start` serves the PatternFly console
  and runs `opencode serve` beside it. Both modes leave provider login to
  `opencode auth login` and `/models`. Plugin-mode ledgers live in
  `<project>/.jorobot/`; the standalone ledger stays in `data/`.
- **Console**: `ui/` is a PatternFly 6 React app themed to the logo
  (black, gunmetal, bright yellow). `jorobot/harness/console.py` serves
  `ui/dist`, `GET /api/ledger`, and proxies `/api/opencode/*` to the
  OpenCode child. The browser does not receive the OpenCode password.
  Plugin installs do not replace the host UI.
- **Process**: `make install` creates `.venv` and installs the `dev` and
  `ledger` extras. `make start` runs `scripts/serve_harness.py` (default
  `127.0.0.1:4747`, override with `JOROBOT_HOST` and `JOROBOT_PORT`) and
  records that pid in `data/run/server.json`. OpenCode binds
  `JOROBOT_OPENCODE_PORT` (default, the console port plus one). `make stop`
  runs `scripts/run_idle_session.py` to completion while that server is
  still up, then sends SIGTERM and waits. The shutdown evaluation always
  runs. `JOROBOT_MODEL` unset or `fake` adds `--dry-run`. The scheduled
  task remains the path that waits for 15 quiet minutes.
- **Harvest** (`jorobot/harness/opencode.py`): the idle loop's ingest node
  converts new snapshots into SessionRecords. Repetition is mechanical.
  Other failure classes are a seeded model-judge label, skipped for the fake
  backend so the offline demo stays calibrated.
- **Sleep cycle**: `idle/cycle.py` runs wake, light sleep, deep sleep,
  dreaming, validation, and consolidation. An active request count blocks
  the cycle. A lease prevents a second cycle. CPU profiles keep memory
  work and the fake backend on CPU. Synthetic examples are discovery
  evidence and are dropped before validation. Shutdown learning stays
  available and turns off with `JOROBOT_SHUTDOWN_LEARNING=0`.
- **Scheduled trigger**: OpenChamber task `joroBot idle session`
  (`5eb3911f-79cf-4498-b77c-c2c454721c39`) runs the `jorobot-idle` agent on
  cron `0 */2 * * *` (America/New_York). The prompt uses
  `run_idle_session.py --if-idle 15`, so it no-ops unless the harness has
  been quiet for 15 minutes. Adjust cadence with schedule.update; the
  `jorobot-idle` agent (registered by the plugin) both charters the run and
  is the heartbeat-exclusion that makes idle detection possible.
- **Steering scoping**: records are scoped to the model they were validated
  on. A dry-run writes `home/simulation/` and stamps rows
  `simulation:fake`. Those rows are not injected into real chats. Production
  activation also requires `JOROBOT_ALLOW_MEMORY` and
  `JOROBOT_ALLOW_PROMOTION`. Set `JOROBOT_MODEL` to the serving model before
  a real idle session.

## What is real

- Local backend: seeded `generate`, per-block hidden states, rank-1 trial
  adapters, serving-adapter hot-swap. `JOROBOT_MODEL=local:<hf-id>`.
- PEFT writer and per-model LoRA directory (`model.json` on first connect,
  shared ledger left untouched).
- Paired test of weight edits, then merge-on-accept under `lora_rank_max`.
- Model judge note on every accept/withdraw that has a paired result.
- Live-chat grading: repetition is mechanical; other classes come from the
  model judge. The fake backend does not grade chats.

## Known trade-offs

- Candidate code runs in rootless Podman (`jorobot/eval/sandbox.py`). The fake executor is only for the fake backend and tests. A missing image is a crash grade; the grader does not fall back to a host subprocess.
- Practice/eval task banks are tiny; scale before drawing accuracy conclusions.
- Steering templates are generic; the diagnosis summary is where a
  model-written, session-specific proposal should replace them.
