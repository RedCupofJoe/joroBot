
<p align="center">
  <img src="assets/jorobot-logo.png" width="300">
</p>

<h1 align="center">JoroBot</h1>
<p align="center"><strong>Resilient Intelligence</strong></p>

---

An agentic harness for **assisted self-improvement across sessions**. During idle
time, JoroBot assesses the successes and failures of previous sessions, proposes
steering prompts and rank-1 weight edits, validates them with paired tests, and
commits only what the evidence supports. Learning is kept per-model in a
federated LoRA store; the failure diagnoses and steering memory live in a
model-agnostic LangGraph ledger that survives model swaps.

Grounded in [*Language Models Can Rewrite Their Own Weights*](https://arxiv.org/abs/2611.21885).

## Architecture

Two clocks share one ledger. While someone is chatting, the OpenChamber plugin records activity and transcripts and injects steering lines that already passed a paired test. When the harness has been quiet, one idle session reads that ledger, tries improvements, and writes back only what the test supports. Swapping models creates a new LoRA directory and leaves the ledger in place.

```mermaid
flowchart TB
  subgraph chatTime [Chat time]
    Person[Person] --> OpenChamber[OpenChamber chat]
    OpenChamber --> Plugin["plugin: openchamber/plugin/index.js"]
    Plugin -->|write transcript| Transcripts["data/transcripts"]
    Plugin -->|write heartbeat| Heartbeat["data/last_activity.json"]
    Plugin -->|read active steering| Ledger
    Plugin -->|append to system prompt| OpenChamber
  end

  subgraph idleTime [Idle time]
    Heartbeat --> Gate{quiet long enough?}
    Gate -->|no| Skip[scheduled run returns]
    Gate -->|yes| Session["scripts/run_idle_session.py"]
    Session --> Graph["jorobot/ledger/state.py"]
  end

  subgraph loop [One idle session, in order]
    direction LR
    Ingest["1 ingest"] --> Diagnose["2 diagnose"]
    Diagnose --> Propose["3 propose"]
    Propose --> Test["4 test"]
    Test --> Commit["5 commit"]
  end

  Graph --> Ingest
  Ingest --> Transcripts
  Ingest --> Endpoint
  Diagnose --> Endpoint
  Test --> Endpoint
  Test --> Paired["jorobot/eval/paired.py"]
  Commit --> Gate2{paired test accepts?}
  Gate2 -->|steering line| Ledger
  Gate2 -->|rank-1 edit| LoRA
  Gate2 -->|withdraw and keep the numbers| Ledger

  subgraph memory [Shared by every model]
    Ledger["Ledger: data/state.json and data/ledger.jsonl"]
  end

  subgraph weights [One directory per model]
    LoRA["data/lora_store/model: model.json, serving/, edit_id/"]
  end

  subgraph backends [jorobot/endpoint]
    Endpoint{which backend?}
    Endpoint --> API["api: OpenAI-compatible chats"]
    Endpoint --> Local["local: hidden states, seeds, LoRA"]
    Endpoint --> Fake["fake: offline demo"]
  end

  Local --- LoRA
```

How to read the picture:

| Box | File | What a change here affects |
|---|---|---|
| Plugin | `openchamber/plugin/index.js` | Live chats. It must not throw. It reads `state["steering"]` where `active` is true and `model` matches the chat. |
| Ledger | `jorobot/ledger/schema.py`, `store.py` | The only memory that survives a model swap. Do not hand-edit `data/state.json`. |
| Idle loop | `jorobot/idle/nodes.py`, `session.py` | Order is fixed: ingest, diagnose, propose, test, commit. Nodes share a `ctx` dict; the keys are documented on each function. |
| LangGraph | `jorobot/ledger/state.py` | Runs that order. The inner node wrapper stays unannotated. |
| Paired test | `jorobot/eval/paired.py`, `idle/judge.py` | The accept/reject gate. The model's one-line note cannot flip it. |
| Endpoints | `jorobot/endpoint/` | `fake` and `api` cannot hot-swap a LoRA. Weight edits stay `needs_local_backend` there. |
| LoRA store | `jorobot/rewriter/adapter_io.py`, `delta.py` | Per-model files. Rank above `lora_rank_max` withdraws the edit. Embeddings, norms, and `lm_head` are refused. |

The long-form contract, including the rank-1 formula and the store layout, is [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

## Install

`make install` checks the machine first. OpenCode on `PATH`, an OpenCode
config file, or an OpenCode or OpenChamber app means JoroBot registers as a
plugin. When none of those are present, it installs this repository as the
self-contained harness. Provider accounts and the model you chat with stay
in OpenCode either way: `opencode auth login`, then `/models` (or `/connect`
and `/models` inside the chat).

```bash
make install          # chooses plugin or the self-contained harness
make install-plugin   # force the plugin
make install-standalone
make start
make stop
```

The harness serves a PatternFly console at <http://127.0.0.1:4747>. The
console uses the logo palette: black field, gunmetal structure, bright yellow
marks.

![Overview](docs/images/console-overview.png)

Overview shows active steering, session counts, and the latest diagnosis.

![Ledger](docs/images/console-ledger.png)

Ledger lists steering lines and weight edits with the decision recorded for each one.

![Workspace](docs/images/console-workspace.png)

Workspace is a coding session. Prompts are proxied to OpenCode.

OpenCode, the coding agent, listens on the next port
(`JOROBOT_OPENCODE_PORT`, default 4748) and the console proxies session
calls to it. Plugin installs keep the OpenCode or OpenChamber UI you
already use. `make ui` builds the React app; `make start` builds it when
`ui/dist` is missing and `npm` is on `PATH`. The OpenCode v2 CLI has to be
on `PATH` for the agent
([install OpenCode](https://opencode.ai/docs)). `JOROBOT_HOST` and
`JOROBOT_PORT` change the console address. `make status` prints the pid
and URL.

`make stop` runs one idle evaluation (`scripts/run_idle_session.py`) while
that server is still up, then sends SIGTERM and waits for the process to
exit. The evaluation always runs, so a chat that just finished is included.
With `JOROBOT_MODEL` unset, the evaluation uses the fake backend. Set
`JOROBOT_MODEL` to the model you want assessed before stopping. The ledger
stays in `data/`; stop appends that evaluation.

`make install-plugin` registers `openchamber/plugin` for every OpenCode
project and prints the folder to add in OpenChamber (Settings → Extensions).
Each project's ledger is stored in that project's `.jorobot/` directory.
`make uninstall-plugin` removes the OpenCode link and leaves provider
settings where they are.

Local weight edits use the `local` extra:

```bash
.venv/bin/pip install -e '.[local]'
```

## Quickstart

```bash
python -m venv .venv && .venv/bin/pip install -e '.[dev,ledger]'

# one idle-time self-improvement session, fully offline (fake backend)
.venv/bin/python scripts/run_idle_session.py --dry-run --reset

# inspect what the harness learned
.venv/bin/python scripts/show_ledger.py

# tests
.venv/bin/python -m pytest tests/ -q
```

Weights-on-disk diagnosis and LoRA hot-swap use torch (BSD-3) and
transformers/peft (Apache-2.0):

```bash
.venv/bin/pip install -e '.[local]'
JOROBOT_MODEL=local:Qwen/Qwen2.5-0.5B-Instruct \
  .venv/bin/python scripts/run_idle_session.py
```

`JOROBOT_MODEL` plus `JOROBOT_API_BASE_URL` points serving at any
OpenAI-compatible API. A new model gets its own directory under
`data/lora_store/`. Diagnoses, steering, and edit history stay in the
shared ledger.
See [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).
