# JoroBot implementation tracker

Status of [JOROBOT_IMPLEMENTATION_V2_1.md](JOROBOT_IMPLEMENTATION_V2_1.md).
Phase 9 is complete. There is no further phase in the v2.1 plan.

The reviewed upgrade is in the working tree as an uncommitted merge.
Nothing has been pushed.

## Revision inspection

| Item | Value |
|---|---|
| Checked out branch | `main` at `cc734f8` (merge of pull request 1) |
| Tree before this work | identical to `b364e01` |
| Reviewed pull request | [mettetsystems/joroBot#2](https://github.com/mettetsystems/joroBot/pull/2) |
| Reviewed revision | `d1d5f948f3c9215f6a8d6980e1f5e0f7d58ce4f0` |
| Development repository `RedCupofJoe/joroBot` `main` | same commit, still the latest |
| Uncommitted user file preserved | `docs/JOROBOT_IMPLEMENTATION_V2_1.md` |
| How the upgrade was applied | `git merge --no-commit --no-ff origin/pr-2` |

`main` had no content that pull request 2 lacked. The only commit on
`main` and not on the pull request is the empty merge commit `cc734f8`.
The merge applied cleanly. It is staged and not committed.

Pull request 2 adds the standalone PatternFly console, the install-mode
chooser, the OpenCode/OpenChamber plugin in `openchamber/plugin/index.js`,
and the tests for those paths. It does not change `pyproject.toml`.

## Phase status

| Phase | State |
|---|---|
| 0 Stabilize the upgraded repository | Baseline recorded below. Acceptance met with the gaps named here. |
| 1 Security and evidence integrity | Implemented. Acceptance met with the unverified container run named below. |
| 2 Shared runtime identity and persistent learning | Implemented. Acceptance met. Live OpenCode multi-project hosting was not run. |
| 3 Scientific evaluation engine | Implemented. Acceptance met. Optional EvalPlus, HumanEval, Hypothesis, and SciPy are not installed. |
| 4 Cognitive memory | Implemented. Acceptance met. Embeddings were not added. |
| 5 Adaptive intervention engine | Implemented. Acceptance met. Research-level training and surgery stay unselected. |
| 6 Efficient model engineering | Implemented. Acceptance met. A live Transformers or vLLM deploy was not run. |
| 7 Artificial sleep cycle and scheduler | Implemented. Acceptance met. A systemd timer was not enabled on this machine. |
| 8 PatternFly console extensions | Implemented on the existing PatternFly console. Acceptance met. A live OpenCode session was not available. |
| 9 Research, packaging, and portability | Implemented. Acceptance met. The container image was not built and the research extra was not installed. |

## Phase 0 results

Environment: Fedora, CPython 3.14.10, Node 24.22.3, npm 11.19.1.
Podman and Docker are installed. `opencode` is not on `PATH`.
PyTorch is not installed. No GPU check was run.

### Tests

```text
.venv/bin/python -m pytest tests/ -q
50 passed, 1 skipped in 1.59s
```

There are 51 test functions. `AGENTS.md` says 51. The skip is
`tests/test_local_backend.py`: `could not import 'torch'`. That test
belongs to the optional `local` extra and was not installed for this
baseline. No test failed.

Install-mode coverage in `tests/test_install.py` uses temporary config
homes. Those tests passed:

- automatic detection chooses the plugin when a host is present, and the
  harness when none is
- forced plugin install writes a symlink and does not change `opencode.json`
- forced standalone install does not register a global plugin
- uninstall removes only this plugin's symlink and refuses a different one
- a real directory at the plugin path is left in place

`tests/test_console.py` and `tests/test_appctl.py` passed. They cover the
ledger API, static-path escape, the missing-UI page, the PatternFly start
command, and shutdown ordering (evaluation before signal; a failed
evaluation still stops the process; no server means no evaluation).

### Frontend

Built from the committed lockfile:

```text
cd ui && npm ci && npm run build
```

`tsc --noEmit` succeeded. Vite 6.4.6 built 849 modules in 661 ms.

| Artifact | Size | Gzip |
|---|---|---|
| `ui/dist/assets/index-*.js` | 264.18 kB | 84.50 kB |
| `ui/dist/assets/index-*.css` | 683.74 kB | 60.99 kB |

`ui/dist`, `ui/node_modules`, and `.venv` are gitignored. `make ui` still
runs `npm install` rather than `npm ci`. The baseline build used `npm ci`.

### Runtime checks

Checked without writing `~/.config`. That directory has no `opencode/`
tree and no `~/.config/jorobot/install.json`.

| Check | Result |
|---|---|
| Repo plugin link `.opencode/plugins/jorobot` | symlink to `openchamber/plugin`; `index.js` resolves |
| Plugin load | Node imported `openchamber/plugin/index.js`; `id` is `jorobot` |
| Duplicate registration | A second `setup()` in the same process returned without a second agent transform or session hook |
| Console process | `scripts/serve_harness.py` on `127.0.0.1:4763` with `JOROBOT_HOME=/tmp/jorobot-phase0-console` |
| Ledger API | `GET /api/ledger` returned the empty-ledger view |
| Runtime API | `GET /api/runtime` returned `opencode: false` and an empty URL |
| Built UI | `GET /` served `ui/dist` and did not reference the CDN |
| Missing UI | In-process server with no `ui/dist` served `FALLBACK_HTML`, which loads PatternFly from `cdn.jsdelivr.net` |
| OpenCode proxy | `GET /api/opencode/session` against a closed port returned 502 |
| Password file | created at mode `0600` under the temporary home |
| Password exposure | the password was absent from `/`, `/api/ledger`, and `/api/runtime` |
| Shutdown evaluation | `JOROBOT_HOME=/tmp/jorobot-phase0-ledger .venv/bin/python scripts/run_idle_session.py --dry-run` exited 0 |

Dry-run ledger (fake backend, LangGraph available):

```text
pipeline: ingest -> diagnose -> propose -> test -> commit
accepted steering: repetition, token_cut, wrong (delta=+0.800 > 2.0×SE=0.400)
weight edit: needs_local_backend
```

That matches the calibrated fake-backend narrative in `AGENTS.md`.

### Dependencies changed by the upgrade

Python dependencies are unchanged. The console adds the npm packages in
`ui/package-lock.json` (`react`, `react-dom`, `@patternfly/react-core`,
`@patternfly/react-icons`, and the Vite/TypeScript toolchain). The plugin
uses Node builtins only.

### Performance observations

| Work | Observation |
|---|---|
| Python suite | 1.59 s |
| Frontend production build | 661 ms transform and emit |
| Fake idle session | 824 ms, five practice tasks |
| Console request path | ledger, runtime, and index responded on loopback with no extra process |

No before/after numbers exist for plugin dispatch or ledger queries.
Those targets stay provisional until Phase 1 and later work measures them.

### Security observations

Recorded, not changed in this phase:

- Default bind is `127.0.0.1`. `JOROBOT_HOST` can still select another address. There is no authentication, origin check, CSRF check, CSP, or response-header set beyond `Content-Type`, `Content-Length`, and `Cache-Control: no-store` on JSON.
- The OpenCode proxy accepts any `GET` or `POST` under `/api/opencode` and appends the remainder to the upstream `/api` path. Body size is capped at 1_000_000 bytes. Redirects are not explicitly refused. The browser does not receive the password; the server adds `Authorization` itself.
- `write_password` creates the file with mode `0600`. This run observed that mode on a newly created file. There is no test that an existing file keeps a safe mode.
- When `ui/dist` is missing, the fallback page depends on `cdn.jsdelivr.net`. `scripts/serve_harness.py` runs `npm install` and `npm run build` at startup when npm is present and `ui/dist` is missing.
- Duplicate plugin protection is one `globalThis` flag for the process. A second project in that same process would also be skipped.
- The learning ledger is still a JSON snapshot plus JSONL. Simulation records are model-scoped (`fake` steering is not injected into other models) and are not in a separate store.

### Not executed

| Item | Why |
|---|---|
| OpenCode child process | `opencode` is not installed |
| Live coding-workspace session | same |
| Provider login and `/models` | left to OpenCode; no provider config was read or written |
| Local-weight paired test | `torch` is not installed |
| Global plugin install | refused for this baseline; unit tests used temporary homes |
| `make start` / `make stop` against the default port 4747 | the console script was exercised on port 4763 instead, so the user's environment was not claimed |

## Phase 0 acceptance

| Criterion | Status |
|---|---|
| Existing suite passes, or failures are documented | Met. 50 passed, 1 skipped, 0 failed. |
| Frontend builds from the lockfile | Met with `npm ci`. |
| Both deployment modes verified | Met in temporary-home tests. A live OpenCode or OpenChamber host was not present. |
| Provider settings unchanged | Met. Installer tests keep a sentinel `opencode.json`. This machine has no OpenCode config. |
| Existing learning behavior preserved | Met. The fake idle session still accepts the three steering lines and withholds the weight edit. |

## Phase 1 results

No new Python or npm dependencies. `make ui` now runs `npm ci` when `ui/package-lock.json` is present.

### Tests and build

```text
.venv/bin/python -m pytest tests/ -q
65 passed, 1 skipped in 2.62s
```

The skip is still `tests/test_local_backend.py` (`torch` is not installed). There are 66 test functions. `AGENTS.md` records that count.

`cd ui && npm run build` succeeded (`tsc --noEmit` and Vite, 660 ms). The production JavaScript bundle is 264.41 kB. The CSS bundle is 683.74 kB, under the 1_048_576 byte response cap.

### What changed

- The console binds loopback unless `JOROBOT_ALLOW_REMOTE=1`, a console token, and TLS certificate files are all present. Remote mode requires the token and wraps the socket in TLS. State-changing requests require a matching `Origin`. Responses carry a Content-Security-Policy and the other headers in `docs/SECURITY.md`.
- The OpenCode proxy allows the four workspace calls only. Redirects are refused. The password file is ignored unless it is owner-only, and `write_password` forces mode `0600`. The OpenCode child binds `127.0.0.1`.
- `grade_submission` uses `PodmanSandboxExecutor`. The fake executor is selected for the fake backend and, in this suite, by `tests/conftest.py`. A missing image returns `sandbox unavailable` and does not run the candidate on the host.
- `--dry-run` and `model=fake` write `<home>/simulation/` with model id `simulation:fake`. Promotion refuses those rows. The console shows them as simulated and does not count them as active production steering. The plugin does not inject them.
- Ledger ids come from `secrets.token_hex`. `save_state` rejects a duplicate id.
- `JOROBOT_ALLOW_TRANSCRIPTS`, `JOROBOT_ALLOW_MEMORY`, `JOROBOT_ALLOW_API_EVAL`, `JOROBOT_ALLOW_MODEL_MODIFICATION`, `JOROBOT_ALLOW_PROMOTION`, `JOROBOT_ALLOW_SYNTHETIC`, and `JOROBOT_ALLOW_BACKGROUND` default off.
- The fallback page no longer loads a CDN. Startup does not run npm.

### Checked in the browser

The console on `127.0.0.1:4765` served a temporary ledger with one production steering line and one simulated line. The overview showed **Active steering 1**, **Simulated 1**, and the production diagnosis. The process was then stopped. Ports 4765 and 4766 are free.

### Performance

The suite took 2.62 s. The frontend rebuild took 660 ms. A dry-run idle session still finishes in about a second. No new always-on process was added.

### Security

Details are in `docs/SECURITY.md`. The model cannot set the learning flags. Simulation rows cannot be promoted. The proxy does not forward the OpenCode password across a redirect.

### Not verified

| Item | Why |
|---|---|
| A Podman container actually grading a submission | `podman version` succeeds. Image `jorobot-sandbox:local` is not present, and this phase does not pull one. The argv and the missing-image path are tested. |
| Remote TLS serving | `resolve_console_bind` requires the token and certificate files. A live TLS listener was not started. |
| OpenCode child and a live coding session | `opencode` is still not installed |
| Local-weight paired test | `torch` is not installed |

## Phase 1 acceptance

| Criterion | Status |
|---|---|
| Unauthorized console requests are rejected | Met. Missing `Origin` on `POST` is 403. Unlisted proxy paths are 403. Non-loopback bind is refused without the remote configuration. |
| Proxy access is restricted | Met. Four workspace routes. Redirects are not followed. |
| Generated code runs only in an approved sandbox | Met for the selection rule. A live container run was not executed. |
| Simulated evidence cannot reach production | Met. Dry-run of model `served-model` wrote only `simulation/state.json` with `simulation:fake`. |
| Offline startup does not need the network when dependencies are installed | Met. Startup does not call npm. The fallback page has no CDN URL. |
| Existing coding workflows remain functional | The workspace proxy routes are unchanged. A live OpenCode session was not available to click through. |

## Phase 2 results

No new dependencies. SQLite is the Python standard library. The frontend was not changed, so it was not rebuilt.

### Tests

```text
.venv/bin/python -m pytest tests/ -q
74 passed, 1 skipped in 2.74s
```

The skip is still the local-weights test. There are 75 test functions. `AGENTS.md` records that count. The Phase 2 file `tests/test_phase2.py` finished in 0.21 s before the recovery case was added.

### What changed

- `jorobot/runtime.py` and `ledgerHome` in the plugin resolve the same data directory. `JOROBOT_HOME` wins. The standalone repository uses `<root>/data`. Any other project uses `<project>/.jorobot`. A simulation manifest appends `simulation`. The manifest records schema version, installation id, deployment mode, roots, project id, interpreter, learning environment, model identity, and policy profile.
- Plugin registration is a map keyed by project and host. A duplicate load does not add a second hook. Dispose drops that entry so a later load can register again. A changed model or data directory replaces the old registration. A missing install record still resolves a project `data/` directory.
- `ledger.sqlite` is the ledger. It uses WAL, foreign keys, a schema version, indexes, transactions, and a 5 second busy timeout. `state.json` is rewritten as a projection with `"writable": false`. The first import copies the previous snapshot to `state.json.pre-sqlite`. A corrupt database file is renamed aside and the projection is imported again. `ledger.jsonl` remains an export of audit events.
- Harvest stores a revision per session and a content hash per message. An unchanged transcript is not classified again. A new message in an existing session is. `jorobot-idle` transcripts are skipped.
- Adapter compatibility compares revision, checkpoint fingerprint, tokenizer, architecture, chat template, and quantization. A shared display name with an empty revision does not match. `deployed.json` is replaced atomically. A promotion journal entry of `started` without `committed` restores the previous pointer.

### Performance

The full suite took 2.74 s, about the same as Phase 1. Opening the database is part of save and load. No extra process was added.

### Security

The plugin still only reads the steering projection. Editing `state.json` does not change the next load while `ledger.sqlite` is intact. Simulation sessions keep a separate database under `simulation/`. Learning flags are unchanged and still default off.

### Not verified

| Item | Why |
|---|---|
| Two projects inside a real OpenCode process | `opencode` is not installed. The lifecycle test drives the plugin module directly. |
| A checkpoint fingerprint from a loaded model | `torch` is not installed. Identity comparison is tested with explicit records. |

## Phase 2 acceptance

| Criterion | Status |
|---|---|
| Both deployment modes resolve the same project state | Met. Python and the plugin return the same paths for the shared cases, including `JOROBOT_HOME`. |
| Multi-project plugin isolation | Met in one Node process: two projects and two hosts register separately, and a duplicate load does not. |
| Existing data migrates safely | Met. The original snapshot remains in `state.json.pre-sqlite`. |
| New messages in an existing conversation are harvested | Met. A second message is ingested; a repeated harvest of the same file is not. |
| Duplicate ingestion is prevented | Met. The second harvest of an unchanged transcript adds no failures. |
| Interrupted artifact promotion can be recovered | Met. A journal that stops after `started` restores the previous deployment pointer. |

## Phase 3 results

No required dependencies were added. EvalPlus, HumanEval, Hypothesis, and SciPy stay optional and were not installed. The frontend was not changed.

### Tests

```text
.venv/bin/python -m pytest tests/ -q
83 passed, 1 skipped in 2.73s
```

The skip is still the local-weights test. There are 84 test functions. `AGENTS.md` records that count. `tests/test_phase3.py` covers bank separation and the promotion statuses.

### What changed

- Versioned discovery, development, confirmation, regression, and safety banks are separate from the five-task smoke fixture. Profiles are registered by name. The production profile does not include smoke.
- `stats.assess` adds task-level differences, a confidence interval, a minimum effect, Bonferroni widening, a non-inferiority margin, an explicit inconclusive outcome, a repeated-testing limit, and an 80% power sample-size note. Zero variance stays inconclusive even when `PairedResult.significant` is true.
- A frozen configuration records model revision, adapters, steering, inference parameters, retrieval, tool permissions, and workflow. Promotion requires that digest to match the artifact.
- `promote` is deterministic. Discovery evidence is deferred. Regression or safety inferiority quarantines. A passing confirmation with clean regression and safety validates steering. Weight changes require human approval unless `Policy.automatic_persistent` allows a bounded alpha and rank. A requested alpha on the evidence is ignored and recorded. `reevaluate` scores a previously accepted record again.
- `--dry-run` still uses `judge.decide`. The fake-backend demo is unchanged.

### Performance

The full suite took 2.73 s. The new tests do not run the idle session. No extra process was added.

### Security

The model judge remains commentary. Promotion does not read candidate-supplied thresholds. Simulation records stay on the experimental path and are still excluded from production activation.

### Not verified

| Item | Why |
|---|---|
| EvalPlus, HumanEval, and Hypothesis executing tasks | Those packages are not installed. The loader reports them unavailable. |
| SciPy p-values | SciPy is not installed. Intervals use a fixed t table. |
| A production idle session across all five banks | The idle loop still scores the smoke fixture, and that evidence cannot promote. |

## Phase 3 acceptance

| Criterion | Status |
|---|---|
| Discovery evidence alone cannot promote | Met. Status is `deferred`, and `deploy` refuses it. |
| Regression and safety failures block promotion | Met. An inferior result is `quarantined`. |
| Evaluation results retain complete provenance | Met. The decision records policy, bank outcomes, intervals, and configuration digests. |
| Fake-backend demonstrations remain functional | Met. The dry-run test still accepts the three smoke steering lines. |
| Previously accepted interventions can be reevaluated | Met. An old accepted discovery record is `deferred` under the new policy. |

## Phase 4 results

No new dependencies. FTS5 is the SQLite build already used by CPython. Embeddings were not added.

### Tests

```text
.venv/bin/python -m pytest tests/ -q
89 passed, 1 skipped in 2.80s
```

The skip is still the local-weights test. There are 90 test functions. `AGENTS.md` records that count. `tests/test_phase4.py` covers retrieval, isolation, deduplication, redaction, deletion, expiration, quota, and skipped proposals.

### What changed

- Episodic, semantic, procedural, metacognitive, experimental, and parametric memories are rows in `ledger.sqlite`, indexed by project, class, model scope, and dedup key. FTS5 searches content and applicability.
- A row stores outcome, provenance, confidence, applicability, contradiction, expiration, and retention. Search hides expired and redacted rows. Purge deletes an expired row only after its retention hold has passed.
- Successful experiences are ordinary rows with `outcome=success`. A failed or rejected experiment with the same dedup key is not inserted twice and blocks another proposal until `new_evidence` is set.
- An empty model scope is visible after a model swap and only inside the same project. `render_context` labels recalls as untrusted and does not use the steering banner.
- The idle commit stores accepted steering as episodic and procedural memory, accepted weight edits as parametric memory, and withdrawn candidates as experimental memory.

### Performance

The full suite took 2.80 s. Search is one indexed query plus an FTS5 match. No extra process or vector index was added.

### Security

Retrieved text is marked `trust=untrusted` and `system_policy=false`. The plugin still injects only paired-test steering from the ledger projection. Project ids are required on read, delete, and redact.

### Not verified

| Item | Why |
|---|---|
| Embedding retrieval | No embedding dependency. FTS5 is the search path. |
| Memory across two live OpenCode projects | `opencode` is not installed. Isolation is tested with two data directories. |

## Phase 4 acceptance

| Criterion | Status |
|---|---|
| Successful experiences can be retrieved and reused | Met. An episodic success is returned by FTS search for a later model in the same project. |
| Memory is project-isolated | Met. A second data directory does not see the first project's rows, and cannot delete them. |
| Memory can be searched and deleted | Met. Search, redact, export, and delete are covered. |
| Experimental evidence prevents redundant learning work | Met. A stored rejection blocks the same steering class until new evidence is declared. |
| No mandatory vector database | Met. The only store is the existing SQLite file. |

## Phase 5 results

No new dependencies. The frontend was not changed.

### Tests

```text
.venv/bin/python -m pytest tests/ -q
95 passed, 1 skipped in 2.28s
```

The skip is still the local-weights test. There are 96 test functions. `AGENTS.md` records that count.

### What changed

- Thirty failure classes sit in six families: model, knowledge, infrastructure, configuration, permission, and resource. The five grader labels stay in the model family.
- `select` ranks retrieval, scoped steering, inference parameters, tool selection, workflow, reversible activation, and rank-1 edits. The score uses confidence, usefulness, benefit, reversibility, cost, level, and risk. Plugin and standalone pass the same function; the mode label does not change the ranking.
- A stored successful experience outranks a new steering line. Steering text is task-scoped, capped, and dropped when it duplicates or contradicts a line already kept.
- Environmental failures do not produce a weight edit, even in the experimental demo mode. A model failure in that mode still proposes the calibrated steering lines and one deferred rank-1 edit.
- A model hypothesis must name a registered mechanism and a task applicability. Raw modification code is refused. LoRA training and model surgery stay unselected unless research is explicitly allowed.

### Performance

The full suite took 2.28 s. Selection is a small in-memory ranking. No extra process was added.

### Security

The promoter is unchanged and is not called by the selector. Permission and infrastructure failures cannot choose a weight edit. Candidate code is not accepted as an intervention payload.

### Not verified

| Item | Why |
|---|---|
| Applying an inference, tool, or workflow change to a live OpenCode session | Those interventions are proposed and recorded. The idle loop still only paired-tests steering and rank-1 edits. |
| Research training | It remains unselected. |

## Phase 5 acceptance

| Criterion | Status |
|---|---|
| The learning engine selects among multiple intervention types | Met. Retrieval, steering, inference, workflow, and rank-1 are distinct kinds, and retrieval wins when a success is already stored. |
| Environmental failures do not automatically cause model edits | Met. An endpoint-down diagnosis with a contrast direction produces no edit. |
| Steering is scoped, bounded, and reversible | Met. Each line names a failure class, the budget drops extras, and steering is marked reversible. |
| Both deployment modes consume the same intervention policy | Met. Plugin and standalone rankings match. |
| The evaluator and governance engine remain independent | Met. Selection does not call `promote` or `judge.decide`. |

## Phase 6 results

No required dependencies were added. Optuna and vLLM stay optional and were not installed. The frontend was not changed.

### Tests

```text
.venv/bin/python -m pytest tests/ -q
101 passed, 1 skipped in 2.80s
```

The skip is still the local-weights test. There are 102 test functions. `AGENTS.md` records that count.

### What changed

- Matched trajectories are reduced to per-layer means and last-token vectors as they are read. The contrast records the seeds and is labeled correlation until a hook result marks it causal. A held-out alignment check is separate from the fit.
- An activation hook is added for one request and removed when the request scope exits, including after an exception.
- Rank-1 updates are `B = -alpha u` and `A = u^T W`. They match the dense delta. Consolidation uses a reduced QR and `svd_compress` on the small matrix, which still rejects ranks above the cap. The factor path records a smaller intermediate size than a dense `out × in` matrix.
- Alpha is chosen on a fixed development grid. The confirmation score is stored and does not pick the winner.
- A checkpoint file can be written once. Deployment checks adapter compatibility, refuses an untested composition, and refuses success when the production model id differs from the adapter target. A failed deploy restores the previous pointer.

### Performance

The full suite took 2.80 s. For a 256×256 rank-2 update the factor workspace is smaller than one dense matrix. No model weights were loaded.

### Security

The base checkpoint is not rewritten. Incompatible identities and a mismatched production model do not become the deployed pointer. Research training remains unselected.

### Not verified

| Item | Why |
|---|---|
| Transformers weight load and PEFT write | `torch` is not installed. `materialize_rank1` calls the direct factors; the skipped local-backend test still covers the loaded model. |
| vLLM serving | The package is not installed. Availability is reported and is not treated as deployment. |
| Optuna search | The package is not installed. The deterministic grid is the search that runs. |

## Phase 6 acceptance

| Criterion | Status |
|---|---|
| Optimized factorization matches the dense reference within tolerance | Met. Direct factors and the QR consolidation match the dense product. |
| Peak memory usage is demonstrably reduced | Met for the intermediate byte count of the factor workspace versus one dense matrix. A resident-set trace of a loaded model was not taken. |
| Candidate activation is reversible | Met. The hook is gone after the request scope closes, and a later forward matches the original input. |
| Incompatible adapters cannot be deployed | Met. A revision mismatch raises before the pointer changes. |
| Original checkpoints remain immutable | Met. A second write of the checkpoint file is refused. |
| Rollback works after deployment failure | Met. A production-model mismatch restores the previous pointer. |

## Phase 7 results

No new dependencies. Optional systemd units are files under `deploy/systemd/` and were not enabled. The frontend was not changed.

### Tests

```text
.venv/bin/python -m pytest tests/ -q
107 passed, 1 skipped in 2.80s
```

The skip is still the local-weights test. There are 108 test functions. `AGENTS.md` records that count.

### What changed

- The sleep cycle runs WAKE, LIGHT_SLEEP, DEEP_SLEEP, DREAMING, VALIDATION, and CONSOLIDATION in that order. `python -m jorobot.idle` is the scheduler entry. The idle agent charter tells the agent to run the existing script and not invent another command.
- Active requests are an explicit set. The cycle defers while the count is above zero. A lease file stops a second cycle. A dead owner's checkpoint resumes after the last finished stage. Cancel and a zero runtime budget stop between stages and leave the checkpoint.
- CPU, single-GPU, and dual-GPU profiles assign memory to CPU and, for two GPUs, experiments and validation to different devices with no cross-GPU transfer. The CPU profile remains the default.
- Dreaming emits synthetic examples only when `JOROBOT_ALLOW_SYNTHETIC` is set. Validation drops those examples because their provenance is synthetic discovery.
- Shutdown learning remains on and is skipped when `JOROBOT_SHUTDOWN_LEARNING=0`.

### Performance

The full suite took 2.80 s. A cycle with a stub experiment runner does not load a model. No extra always-on process was started.

### Security

Background cycles still require `JOROBOT_ALLOW_BACKGROUND`. Synthetic text cannot satisfy confirmation. The lease is mode `0600`.

### Not verified

| Item | Why |
|---|---|
| A live OpenCode request blocking a cycle | `opencode` is not installed. The deferral is tested through the request file. |
| systemd user timer | The unit files are present and were not started. |
| A real dual-GPU assignment | No GPU workload was launched. The plan is the assignment record. |

## Phase 7 acceptance

| Criterion | Status |
|---|---|
| Learning does not materially interfere with active user requests | Met. An open request defers the cycle before any stage. |
| Resource budgets are enforced | Met. A zero-second budget stops before the first stage and writes a checkpoint. CPU work stays on CPU. |
| No duplicate learning cycles execute | Met. A held lease returns `duplicate`. |
| Interrupted jobs recover | Met. A dead owner resumes after the last completed stage. |
| CPU-only operation remains available | Met. The default profile runs the cycle without a GPU device. |

## Phase 8 results

No new frontend dependencies. The existing React, TypeScript, PatternFly 6, and Vite app gained pages. The production bundle is 281.48 kB of JavaScript and 711.89 kB of CSS.

### Tests

```text
.venv/bin/python -m pytest tests/ -q
110 passed, 1 skipped in 3.81s
```

The skip is still the local-weights test. There are 111 test functions. `AGENTS.md` records that count. `cd ui && npm run build` succeeded.

### What changed

- Overview shows deployment mode, project, model, sleep-cycle state, last evaluation, deployed adapter, resources, recent interventions, and outstanding validation. Simulated rows stay labeled and are not counted as active production steering.
- Workspace keeps the draft when a send fails, clears messages before a session switch, cancels an in-flight send, and can mark a session private so harvest skips it.
- Memory search is limited to 20 rows, shows provenance, confidence, project, model scope, and retention, and deletes through an authorized POST.
- Experiments list the ledger fields that exist and show unavailable for resource and evidence fields that were not recorded. Approve and reject write an operator decision. Cancel asks the cycle to stop. Neither path raises resource limits.
- Adapters show identity fields and roll back through the deployment journal.
- History prints a measured accuracy when the ledger has one and prints unavailable for metrics that were not measured.
- Resource settings are read from the process configuration. A posted storage quota cannot exceed that cap, and authorization flags are not writable from the browser.

### Browser check

On `127.0.0.1:4767` the overview showed standalone mode, model `served-model`, sleep cycle unavailable, and the simulated steering line. History showed targeted accuracy `0.4` and unavailable for the unmeasured series. Memory showed the episodic success as untrusted. Experiments showed `edit-1` as `human_approval_required`. The server was then stopped.

### Not verified

| Item | Why |
|---|---|
| A live OpenCode coding session | `opencode` is not installed, so send, cancel, and session switching against a real agent were not clicked through. |
| Plugin users without the frontend | The plugin package was not changed to require the UI. No separate plugin install was run. |

## Phase 8 acceptance

| Criterion | Status |
|---|---|
| The console reflects real backend learning state | Met. Overview, history, memory, and experiments read the seeded ledger. |
| Learning evidence is inspectable | Met. Experiment status and memory provenance are on the page. Missing evidence is unavailable. |
| Simulated data is clearly identified | Met. The overview label and the simulated steering row say simulated. |
| Authorized users can approve or reject interventions | Met. The decide route requires an Origin header and records the decision. |
| Rollback is available | Met. The adapter rollback route uses the deployment journal. The seeded ledger had no deployed adapter to click. |
| Plugin-only users are not required to install the frontend | Met. The plugin still loads without the console bundle. |
| Frontend performance remains bounded as history grows | Met. List routes cap at 50 rows and the browser asks for 20. Full transcripts are not loaded. |

## Phase 9 results

SciPy is listed in the optional `research` extra and was not installed. The frontend was not changed. The container image was not built.

### Tests

```text
.venv/bin/python -m pytest tests/ -q
114 passed, 1 skipped in 3.32s
```

The skip is still the local-weights test. There are 115 test functions. `AGENTS.md` records that count.

### What changed

- `jorobot.sdk.JoroSDK` submits experience and outcomes, retrieves memory, diagnoses through the shared taxonomy and selector, schedules the existing sleep cycle, reads ledger evidence, and rolls back a deployment only when promotion is authorized.
- Profiles CORE, PLUGIN, STANDALONE, LOCAL, and RESEARCH map to one package. `make install-core` installs the Python package and does not start the console. Existing `make install`, `make start`, and `make stop` are unchanged. `make start` still does not install dependencies.
- `Containerfile` and `deploy/quadlet/jorobot.container` are optional. The image definition does not copy model weights. Plugin learning does not use the container. The grading sandbox remains a separate image.
- `run_comparison` runs groups A–F on the five-task smoke fixture and one CPU seed. Steering is measured against the static fake answers. Rank-1 and combined weight groups are unavailable. Capability retention is null. The record says the run is not evidence that learning improved.
- Platform notes are in `docs/DEPLOYMENT.md`. The suite ran on Fedora. Windows and macOS were not executed.

### Performance

The full suite took 3.32 s. The six-group comparison grades the smoke bank twice with the in-process fake executor. No image pull and no SciPy install were performed.

### Security

SDK rollback raises when `allow_promotion` is off. Scheduling still requires `JOROBOT_ALLOW_BACKGROUND`. The container file does not embed weights or the grading sandbox.

### Not verified

| Item | Why |
|---|---|
| Building or running the container | That would pull a base image. The file was checked, not built. |
| SciPy, EvalPlus, and the other research packages | They were not installed. |
| Windows and macOS | The suite ran on Fedora only. |

## Phase 9 acceptance

| Criterion | Status |
|---|---|
| External applications can use the existing services | Met. The SDK delegates to memory, selection, the sleep cycle, the ledger, and deployment rollback. |
| Profiles are one application | Met. They select extras and directories. They do not fork the package. |
| Containers are optional and weight-free | Met as file definitions. The image was not built. |
| The six-group comparison does not claim a learning improvement | Met. Rank-1 groups are unavailable, retention is null, and the interpretation says it is not evidence. |

The v2.1 plan has no phase after this one. Uncommitted work remains until it is committed.
