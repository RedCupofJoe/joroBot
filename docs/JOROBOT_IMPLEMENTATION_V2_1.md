# JoroBot 2.1 — Revised Master Implementation Plan

## Resilient Intelligence

### 1. Engineering role

Act as a principal AI research scientist, senior machine learning engineer, senior software architect, application security engineer, performance engineer and full-stack software developer.

Your responsibility is to incrementally evolve JoroBot into a lightweight, secure, model-agnostic, evidence-governed continual-learning framework.

Use open-source technologies wherever practical.

Prioritize correctness, simplicity, modularity, performance, reversibility and scientific validity.

---

### 2. Authoritative repository baseline

Upstream repository:

https://github.com/mettetsystems/joroBot

Updated development repository:

https://github.com/RedCupofJoe/joroBot

Reviewed pull request:

https://github.com/mettetsystems/joroBot/pull/2

Reviewed revision:

d1d5f948f3c9215f6a8d6980e1f5e0f7d58ce4f0

The previous master specification remains the technical requirements reference.

This revised specification supersedes its architecture assumptions, implementation order and requirements that would duplicate functionality already introduced by the repository upgrade.

Before implementation, inspect the actual current Git revision. Do not assume the reviewed revision is still the latest.

Do not automatically merge, reset, rebase or push repository changes.

Preserve uncommitted user changes.

---

### 3. Existing functionality to preserve

The application already contains:

- Standalone deployment.
- OpenCode integration.
- OpenChamber integration.
- Globally installable plugin.
- Automatic installation-mode detection.
- Explicit plugin installation.
- Explicit standalone installation.
- Plugin uninstallation.
- React and TypeScript frontend.
- PatternFly 6 components.
- Vite frontend build.
- Overview console.
- Ledger console.
- Coding workspace.
- OpenCode session proxy.
- Project-specific plugin storage.
- Existing Python HTTP console server.
- Existing fake, API and local model backends.
- LangGraph-based idle learning.
- Rank-1 model editing.
- PEFT adapter integration.
- Paired statistical testing.
- Installer and console tests.

Do not replace these components without a documented technical reason.

Do not introduce another frontend framework.

Do not develop a second standalone UI.

Do not create a redundant API service when the existing Python console server can satisfy the requirement securely.

---

### 4. Product architecture

JoroBot shall have two primary deployment modes.

#### Mode A: Standalone

The existing JoroBot PatternFly console provides:

- Coding workspace.
- Application status.
- Model connectivity.
- Learning configuration.
- Memory inspection.
- Experiment tracking.
- Adapter management.
- Evidence inspection.
- Governance and rollback controls.

OpenCode continues to provide agentic coding functionality.

JoroBot shall not unnecessarily recreate OpenCode's coding-agent capabilities.

#### Mode B: Plugin

JoroBot integrates into existing OpenCode and OpenChamber environments.

The plugin provides:

- Experience capture.
- Model identification.
- User activity tracking.
- Contextual memory retrieval.
- Approved behavioral steering.
- Learning-status reporting.
- Project-scoped persistence.

The host application retains its existing user interface, model selection and provider authentication.

The plugin must remain lightweight and must not materially interfere with active coding sessions.

#### Shared learning core

Both deployment modes must consume the same:

- Runtime configuration.
- Identity model.
- Experience schema.
- Persistence implementation.
- Memory services.
- Diagnosis engine.
- Intervention registry.
- Experimentation engine.
- Evaluation engine.
- Promotion policies.
- Model adapter registry.
- Scheduler.

Do not fork the learning logic between deployment modes.

---

### 5. Lightweight technology constraints

Retain the existing stack unless a demonstrable limitation requires change.

Required or existing:

- Python standard library.
- NumPy.
- SQLite.
- Existing LangGraph integration.
- React.
- TypeScript.
- PatternFly.
- Vite.
- OpenCode.
- OpenChamber.

Optional:

- PyTorch.
- Transformers.
- PEFT.
- Safetensors.
- Accelerate.
- SciPy.
- Sentence Transformers.
- Optuna.
- vLLM.
- EvalPlus.
- Inspect AI.
- Prometheus.
- OpenTelemetry.

Prefer standard-library solutions for scheduling, configuration, storage, process management and logging.

Do not require Kubernetes, Redis, PostgreSQL, Kafka, Elasticsearch, distributed task queues or dedicated vector database services.

Do not add FastAPI simply because an HTTP interface is required. Evaluate whether the existing server can securely support the necessary functionality.

If the console is intended to become a remotely accessible production service, reassess the suitability of the standard-library HTTP server and document that decision.

Use optional extras for advanced capabilities.

---

# Phase 0 — Stabilize the upgraded repository

## Objective

Establish a verified baseline for the newly introduced standalone and plugin architectures.

Inspect:

- AGENTS.md
- README.md
- docs/ARCHITECTURE.md
- Makefile
- pyproject.toml
- jorobot/harness/install.py
- jorobot/harness/console.py
- jorobot/harness/server.py
- jorobot/harness/opencode.py
- openchamber/plugin/index.js
- openchamber/package.json
- scripts/install.py
- scripts/serve_harness.py
- ui/src/App.tsx
- ui/src/api.ts
- ui/src/types.ts
- ui/package.json
- ui/package-lock.json
- tests/

Run the existing Python test suite.

The reviewed AGENTS.md documents 51 tests. Verify the actual current test count rather than assuming this value is authoritative.

Build the frontend using the committed lockfile.

Validate:

- Automatic installation detection.
- Forced plugin installation.
- Forced standalone installation.
- Safe plugin uninstallation.
- OpenCode child-process startup.
- Console startup.
- Ledger API.
- Coding workspace connectivity.
- Plugin loading.
- Duplicate plugin registration protection.
- Shutdown evaluation.
- Missing frontend build behavior.

Create a consolidated baseline report.

Record all unavailable runtime requirements and tests that could not be executed.

Do not install global plugins or modify the user's real OpenCode configuration during automated tests.

Use temporary installation roots and configuration directories.

Acceptance criteria:

- Existing test suite passes or pre-existing failures are documented.
- Frontend builds successfully.
- Both deployment modes are verified with integration tests.
- Existing provider settings remain unchanged.
- Existing functionality is preserved.

---

# Phase 1 — Security and evidence integrity

## 1.1 Console security

Inspect the existing ConsoleServer and ConsoleHandler.

Restrict the application to localhost by default.

Explicitly reject unsafe external binding unless an approved authentication and transport-security configuration is present.

Implement:

- Host validation.
- Origin validation.
- CSRF protection where applicable.
- Console authentication when required.
- Authorization for state-changing operations.
- Request-body limits.
- Response-body limits.
- Request deadlines.
- Bounded concurrency.
- Content Security Policy.
- Secure response headers.
- Safe error messages.

Restrict the OpenCode proxy to approved HTTP methods and required endpoint patterns.

Do not permit arbitrary privileged OpenCode requests merely because they share the proxy prefix.

Validate normalized paths before forwarding.

Prevent upstream redirects from forwarding credentials to unintended destinations.

Never expose the OpenCode authentication password to the browser.

Test existing password-file permissions rather than relying exclusively on file-creation mode.

Bind the OpenCode child independently to loopback by default.

## 1.2 Generated-code sandbox

Replace unrestricted host subprocess execution with an isolated SandboxExecutor.

Implement:

- Rootless Podman executor.
- Deterministic fake executor for unit tests.

Require:

- Disabled networking by default.
- Non-root execution.
- Read-only filesystem.
- Restricted capabilities.
- Resource limits.
- Execution deadlines.
- Process cleanup.
- Bounded output.
- No host credentials.
- No container runtime socket.
- No unrestricted host mounts.

Keep trusted evaluation decisions outside the candidate execution boundary.

Validate the result schema and expected number of tests.

Reject empty, malformed or incomplete results.

Do not silently fall back to unrestricted host execution.

## 1.3 Simulation isolation

Verify the existing dry-run path.

Ensure fake-backend experiments cannot write active steering or deployable model artifacts under a real model identity.

Use separate simulation storage or an enforced simulation namespace.

Reject simulation evidence at every production promotion boundary.

Prevent simulated records from appearing as verified production improvements in the console.

## 1.4 Identifier integrity

Replace timestamp-only record identifiers with collision-resistant identifiers.

Enforce uniqueness in persistence.

Add concurrency tests.

## 1.5 Learning authorization

Require explicit configuration for:

- Transcript capture.
- Persistent memory.
- External API evaluation.
- Model modification.
- Automatic artifact promotion.
- Synthetic data generation.
- Background experimentation.

Learning permissions must remain independent of model-generated content.

## 1.6 Offline integrity

Remove the fallback console's external CDN dependency.

Use local assets or lightweight embedded CSS.

Replace automatic startup-time npm installation with explicit setup and build operations.

Use npm ci when the existing lockfile is available.

Prevent unapproved downloads during offline operation.

Acceptance criteria:

- Unauthorized console requests are rejected.
- Proxy access is appropriately restricted.
- Generated code executes only inside approved isolation.
- Simulated evidence cannot reach production.
- Offline startup does not require internet connectivity when dependencies are already installed.
- Existing coding workflows remain functional.

---

# Phase 2 — Shared runtime identity and persistent learning infrastructure

## 2.1 Unified runtime manifest

Create one versioned configuration contract shared between Python and JavaScript.

The manifest must contain:

- Schema version.
- Installation ID.
- Deployment mode.
- Installation root.
- Canonical project root.
- Project ID.
- Data directory.
- Runtime interpreter.
- Learning environment.
- Model identity.
- Policy profile.

Implement consistent precedence for environment variables, installation configuration and project configuration.

Both the Python learning engine and JavaScript plugin must resolve the same data location.

Support:

- Standalone data directory.
- Project-specific .jorobot directory.
- Explicit JOROBOT_HOME overrides.
- Temporary simulation environments.

Prevent accidental data sharing between unrelated projects.

## 2.2 Plugin lifecycle

Replace process-wide duplicate-registration assumptions with context-aware registration.

Scope registration to the canonical project and host context.

Support proper disposal and reinitialization.

Test:

- Duplicate loading of the same plugin.
- Multiple projects in one host process.
- Plugin unloading.
- Plugin reloading.
- Changed configuration.
- Missing installation records.

## 2.3 SQLite ledger

Replace JSON snapshot persistence with a transactional SQLite repository.

Use:

- WAL mode where appropriate.
- Schema versioning.
- Database migrations.
- Foreign-key constraints.
- Indexed queries.
- Transactions.
- Busy timeouts.
- Recovery procedures.

Keep large adapters and model artifacts in versioned filesystem storage.

Preserve JSON and JSONL exports.

Implement non-destructive migration of existing project ledgers.

Do not maintain two independent authoritative data stores.

During migration, provide a small atomic read-only compatibility projection if the JavaScript plugin still needs JSON-based steering access.

The SQLite database remains the authoritative source.

The plugin must not directly overwrite database-derived projections.

## 2.4 Incremental experience ingestion

Capture completed messages and outcomes.

Use stable message identifiers and revision identifiers.

Capture:

- Model identity.
- Project identity.
- Session identity.
- Message identity.
- Completion status.
- Outcome.
- User feedback.
- Tool outcome metadata.
- Resource usage.

Process only new or changed messages.

Do not repeatedly process entire historical transcripts.

Exclude internal learning activity from normal experience harvesting by default.

## 2.5 Model and artifact identity

Identify models using immutable revisions and checkpoint fingerprints where available.

Include tokenizer, architecture, chat-template and quantization compatibility information.

Do not identify adapter compatibility using a display name alone.

Create a versioned artifact registry.

Implement atomic deployment pointers, a recoverable promotion journal and rollback.

Acceptance criteria:

- Both deployment modes resolve identical project state.
- Multi-project plugin isolation is verified.
- Existing data migrates safely.
- New messages in existing conversations are harvested.
- Duplicate ingestion is prevented.
- Interrupted artifact promotion can be recovered.

---

# Phase 3 — Scientific evaluation engine

Implement this phase before expanding persistent model-editing autonomy.

## 3.1 Evaluation bank separation

Create versioned:

- Discovery bank.
- Development bank.
- Confirmation bank.
- Regression bank.
- Safety bank.

Retain the five-task fake-backend demonstration as a separate deterministic smoke-test fixture.

Do not use the demonstration bank as production evidence.

Implement extensible evaluation profiles.

Add optional EvalPlus, HumanEval and property-based testing integrations.

Keep heavyweight evaluation frameworks optional.

## 3.2 Statistical validation

Extend the existing paired evaluation engine with:

- Multiple independent tasks.
- Multiple seeds.
- Task-level paired differences.
- Appropriate confidence intervals.
- Minimum effect sizes.
- Multiple-comparison handling.
- Non-inferiority testing.
- Explicit inconclusive outcomes.
- Repeated-testing safeguards.

Do not automatically accept candidates because sample variance is zero.

Determine sample requirements through power analysis where feasible.

Record reproducibility limitations for external API models.

## 3.3 Complete-configuration testing

Evaluate the baseline and candidate against their complete configurations:

- Model revision.
- Active adapters.
- Active steering.
- Inference parameters.
- Retrieval policies.
- Tool permissions.
- Workflow configuration.

Test the exact serialized artifact intended for deployment.

Independently test combinations of individually accepted interventions before activation.

## 3.4 Promotion policy

Introduce a deterministic promotion service separate from model judgment.

Support:

- Validated.
- Withdrawn.
- Deferred.
- Quarantined.
- Human approval required.
- Approved.
- Deployed.
- Rolled back.

Persistent parameter changes require human approval by default unless an explicitly authorized bounded automatic policy exists.

No candidate may alter its own acceptance criteria.

Update AGENTS.md and architecture documentation when the stronger evaluation contract replaces the original two-standard-error heuristic.

Preserve the original research-inspired test as an explicitly named experimental mode if useful.

Acceptance criteria:

- Discovery evidence alone cannot promote an intervention.
- Regression and safety failures block promotion.
- Evaluation results retain complete provenance.
- Fake-backend demonstrations remain functional.
- Previously accepted interventions can be reevaluated under the improved policy.

---

# Phase 4 — Cognitive memory architecture

Implement the six memory classes defined in the original master specification:

1. Episodic.
2. Semantic.
3. Procedural.
4. Metacognitive.
5. Experimental.
6. Parametric.

Use one SQLite repository with appropriately indexed logical memory types.

Do not create six database services.

Begin with structured metadata and FTS5 retrieval.

Add optional local embeddings when measured retrieval performance justifies the dependency.

Implement:

- Experience outcome tracking.
- Provenance.
- Confidence.
- Applicability conditions.
- Project scope.
- Model scope.
- Deduplication.
- Contradiction tracking.
- Expiration.
- Retention.
- Export.
- Deletion.
- Redaction.
- Storage quotas.

Successful experiences must be first-class learning records.

Preserve failed hypotheses and rejected interventions.

Do not repeatedly perform equivalent failed experiments without new evidence.

Model-independent memory should survive model replacement.

Project-specific knowledge must not automatically leak into other projects.

Treat retrieved experiences as untrusted contextual information.

Never inject arbitrary transcript instructions as trusted system policy.

Acceptance criteria:

- Successful experiences can be retrieved and reused.
- Memory is project-isolated.
- Memory can be searched and deleted.
- Experimental evidence prevents redundant learning work.
- No mandatory vector database is required.

---

# Phase 5 — Adaptive intervention engine

Implement the original intervention hierarchy using a small common interface.

Initially prioritize:

Level 1: Experience retrieval.

Level 2: Contextual prompt steering.

Level 3: Inference parameter optimization.

Level 4: Tool-selection adaptation.

Level 5: Procedural and workflow adaptation.

Level 6: Reversible activation steering.

Level 7: Rank-1 weight modification.

Keep more invasive parameter-efficient training and model surgery as explicitly authorized optional research capabilities.

Implement the 30-class failure taxonomy described in the previous master specification.

Distinguish model deficiencies from infrastructure, configuration, knowledge, permission and resource problems.

Introduce a transparent rules-based intervention selection policy.

Rank interventions using:

- Evidence confidence.
- Historical usefulness.
- Estimated benefit.
- Resource cost.
- Reversibility.
- Invasiveness.
- Compatibility.
- Risk.

Replace globally accumulated steering with scoped and budgeted instructions.

Require task-specific applicability.

Prevent duplicate or contradictory steering.

Use structured model-generated hypotheses only through registered intervention mechanisms.

Do not permit arbitrary model-generated modification code.

Acceptance criteria:

- The learning engine selects among multiple intervention types.
- Environmental failures do not automatically cause model edits.
- Steering is scoped, bounded and reversible.
- Both deployment modes consume the same intervention policy.
- The evaluator and governance engine remain independent.

---

# Phase 6 — Efficient model engineering

Preserve the existing Transformers and PEFT implementations.

## 6.1 Matched activation analysis

Collect successful and unsuccessful generation trajectories from matched tasks.

Use multiple seeds.

Capture appropriate token positions and layers.

Normalize layer statistics.

Stream activation summaries to avoid storing unnecessary full tensors.

Validate contrast directions on independent data.

Distinguish correlation from causal intervention evidence.

## 6.2 Reversible activation intervention

Test temporary activation steering before persistent model modification.

Ensure hooks are request-scoped and reliably removed.

Evaluate targeted improvements and collateral regressions.

## 6.3 Direct rank-1 factors

For normalized direction u and strength alpha:

B = -alpha × u

A = transpose(u) × W

Delta_W = B × A

Avoid constructing a dense delta merely to rediscover rank one using full SVD.

For existing adapters, use the effective-weight factorization described in the original master specification.

Validate dimensions, orientation, finite values and nonzero vector norms.

## 6.4 Low-rank consolidation

Use concatenated factors, reduced QR decomposition and small-matrix SVD.

Verify numerical accuracy against a dense reference implementation.

Enforce rank limits and approximation tolerances.

Do not remove the existing mathematical safety checks.

Update AGENTS.md to describe the validated replacement for dense SVD-based rank verification.

## 6.5 Adaptive intervention strength

Use bounded deterministic parameter search initially.

Tune using development data.

Confirm using independent evaluation.

Keep Optuna optional.

## 6.6 Adapter registry and deployment

Preserve immutable foundational checkpoints.

Implement versioned adapters, verified compatibility and recovery.

Support:

- Transformers deployment.
- Optional compatible vLLM deployment.
- Deployment verification.
- Rollback.
- Modular adapter categories.
- Tested adapter composition.

Do not assume that OpenCode's selected model automatically uses the adapter created by the idle learning backend.

Verify the actual production model configuration before declaring deployment successful.

Acceptance criteria:

- Optimized factorization matches the dense reference within tolerance.
- Peak memory usage is demonstrably reduced.
- Candidate activation is reversible.
- Incompatible adapters cannot be deployed.
- Original checkpoints remain immutable.
- Rollback works after deployment failure.

---

# Phase 7 — Artificial sleep cycle and deterministic scheduler

Extend the existing five-node idle pipeline into a resource-aware learning lifecycle.

Support:

WAKE — capture authorized experience and apply approved memory.

LIGHT_SLEEP — process, classify, deduplicate and index experiences.

DEEP_SLEEP — execute controlled model experiments.

DREAMING — optionally generate validated synthetic practice.

VALIDATION — run independent confirmation, regression and safety checks.

CONSOLIDATION — persist evidence and promote approved interventions.

Implement explicit active-request tracking rather than relying solely on heartbeat timestamps.

Use deterministic scheduler code rather than requiring an agent to interpret a shell-command charter.

Prefer:

- Existing Python scheduler.
- Standard-library scheduling primitives.
- Optional systemd user timers.
- Supported OpenCode and OpenChamber lifecycle hooks.

Prevent duplicate experiments through leases and locking.

Implement cancellation, checkpointing and bounded shutdown.

Retain shutdown-time learning as a configurable compatibility mode.

Use CPU-only, single-GPU and heterogeneous dual-GPU resource profiles.

Do not require GPU hardware for memory processing, scheduling or non-parametric learning.

For heterogeneous GPUs, assign workloads independently and avoid unnecessary cross-GPU transfers.

Synthetic examples must retain provenance and receive independent verification.

Do not use synthetic discovery examples as independent confirmation evidence.

Acceptance criteria:

- Learning does not materially interfere with active user requests.
- Resource budgets are enforced.
- No duplicate learning cycles execute.
- Interrupted jobs recover.
- CPU-only operation remains available.

---

# Phase 8 — Extend the existing PatternFly console

Do not rebuild the frontend.

Retain:

- React.
- TypeScript.
- PatternFly 6.
- Vite.
- Existing brand assets.
- Black, gunmetal and bright-yellow visual identity.

Extend the existing interface incrementally.

## 8.1 Overview

Display:

- Deployment mode.
- Active project.
- Model identity.
- Learning status.
- Current sleep-cycle state.
- Last successful evaluation.
- Current deployed adapter.
- Resource availability.
- Recent interventions.
- Outstanding validation requirements.

Distinguish measured results from simulated results.

## 8.2 Workspace

Preserve OpenCode as the coding agent.

Improve:

- Message identity.
- Response completion handling.
- Request cancellation where supported.
- Session switching.
- Error recovery.
- Loading states.
- User feedback.
- Learning authorization.
- Private-session exclusions.

Prevent stale responses from one session appearing in another.

Do not silently lose failed user submissions.

## 8.3 Cognitive memory page

Provide:

- Search.
- Filtering by memory type.
- Provenance.
- Confidence.
- Project scope.
- Model scope.
- Retention status.
- Authorized export.
- Authorized deletion.

## 8.4 Experiment laboratory

Display:

- Experiment ID.
- Triggering experience.
- Hypothesis.
- Intervention type.
- Target model.
- Baseline revision.
- Evaluation status.
- Resource usage.
- Statistical evidence.
- Rejection reason.
- Promotion eligibility.

Support controlled cancellation.

Do not allow a browser request to bypass backend resource or authorization policies.

## 8.5 Model and adapter registry

Display:

- Model identity.
- Checkpoint revision.
- Adapter lineage.
- Adapter rank.
- Validation evidence.
- Deployment status.
- Compatibility.
- Parent revision.
- Rollback availability.

Expose approval and rollback controls through authenticated, authorized backend operations.

## 8.6 Learning history

Visualize:

- Targeted task accuracy.
- General capability retention.
- Experiment acceptance rate.
- Learning compute.
- Adapter rank growth.
- Regression frequency.
- Rollback frequency.
- Improvement over successive learning cycles.

Do not present unmeasured metrics as zero.

Display unavailable metrics as unavailable.

## 8.7 Resource management

Expose configuration for:

- Learning windows.
- Idle thresholds.
- Maximum model calls.
- Token budgets.
- CPU usage.
- GPU assignment.
- GPU memory limits.
- Concurrent experiments.
- Maximum runtime.
- Storage quota.

Use existing configuration services.

## 8.8 Frontend efficiency

Use typed API contracts.

Prefer PatternFly components already included in the project.

Avoid Redux or other global state-management libraries unless clearly required.

Use:

- React component state.
- Shared typed hooks.
- Bounded pagination.
- Conditional HTTP requests.
- Revision-based polling.
- Request cancellation.
- Lazy loading for infrequently accessed views.

Use server-sent events only when polling is demonstrably insufficient.

Do not load full transcripts, activation vectors or complete adapter histories into the browser.

Avoid introducing a heavyweight charting dependency unless needed.

## 8.9 Accessibility

Maintain keyboard navigation, readable contrast, semantic labels and accessible notifications.

Keep visual presentation consistent with existing JoroBot branding.

Acceptance criteria:

- The console reflects real backend learning state.
- Learning evidence is inspectable.
- Simulated data is clearly identified.
- Authorized users can approve or reject interventions.
- Rollback is available.
- Plugin-only users are not required to install the frontend.
- Frontend performance remains bounded as history grows.

---

# Phase 9 — Research, packaging and portability

## 9.1 Shared integration SDK

Expose a small Python SDK for external applications.

Support:

- Experience submission.
- Outcome submission.
- Memory retrieval.
- Diagnosis.
- Experiment scheduling.
- Evidence retrieval.
- Deployment inspection.
- Authorized rollback.

Use the existing runtime services.

Do not duplicate the learning engine.

Optional future integrations include Fedorean, Moby-AI and other agentic applications.

## 9.2 Installation profiles

Support logical installation profiles:

CORE — Python learning infrastructure and simulation.

PLUGIN — Core plus OpenCode/OpenChamber plugin.

STANDALONE — Core plus existing console.

LOCAL — Local model and adapter capabilities.

RESEARCH — Optional advanced evaluation and experimentation.

These are profiles of one application.

Avoid separately maintained product forks.

Use reproducible Python dependency management and the existing npm lockfile.

Preserve existing Makefile commands.

Separate dependency installation from routine startup.

Document Fedora Linux, Windows and macOS support accurately.

## 9.3 Container deployment

Provide optional OCI-compatible deployment.

Prefer rootless Podman on supported Linux systems.

Provide optional Quadlet service definitions.

Do not bundle foundational model weights into application images.

Keep evaluation sandboxes isolated from application services.

Do not require containerization for ordinary plugin-mode learning.

## 9.4 Research reproducibility

Implement the six-group research comparison from the previous specification:

A — Static model.

B — Experiential memory.

C — Prompt steering.

D — Rank-1 editing.

E — Combined learning.

F — Adaptive intervention selection.

Use equivalent workloads and documented compute budgets.

Measure statistical uncertainty and general capability retention.

Track software and hardware revisions.

Do not confuse successful implementation with proof that learning effectiveness has improved.

---

# Cross-cutting engineering requirements

## Performance

Preserve the previous specification's performance objectives as provisional targets.

Measure before and after changes.

Optimize:

- Plugin dispatch overhead.
- Console API latency.
- Frontend bundle size.
- Ledger query performance.
- Transcript processing.
- Idle CPU usage.
- GPU memory usage.
- Adapter computation.
- Experiment cost.

Do not require additional always-running services for basic operation.

## Security

Preserve all previously defined governance boundaries.

In particular:

- The model cannot expand its own permissions.
- The model cannot modify promotion criteria.
- The model cannot disable security policies.
- The model cannot deploy unvalidated artifacts.
- Routine learning cannot rewrite application source code.
- External data transfers require authorization.
- Private project data remains isolated.
- The original model checkpoint remains immutable.

## Testing

Extend the existing Python tests.

Add lightweight JavaScript and frontend tests.

Prefer existing development dependencies and Node's built-in test facilities where practical.

Implement integration coverage for standalone and plugin modes.

Add regression tests for:

- Console authentication.
- Proxy authorization.
- Credential isolation.
- Project isolation.
- Plugin lifecycle.
- Offline startup.
- Data-directory consistency.
- Simulation isolation.
- Transaction recovery.
- Incremental harvesting.
- Statistical promotion.
- Adapter compatibility.
- Rollback.
- Resource budgets.
- Session-switching race conditions.
- Cancellation.

Verify frontend compilation in CI.

Keep CPU-only CI independent of large models and GPUs.

Clearly mark hardware-dependent tests.

## Documentation

Update existing documentation before creating unnecessary new documents.

Maintain:

- docs/JOROBOT_MASTER_SPEC.md
- docs/JOROBOT_IMPLEMENTATION_V2_1.md
- docs/IMPLEMENTATION_TRACKER.md
- docs/ARCHITECTURE.md
- docs/ARCHITECTURE_DECISIONS.md
- docs/SECURITY.md
- docs/EVALUATION.md
- docs/PERFORMANCE.md
- docs/DEPLOYMENT.md

Add further documentation only when the corresponding component is implemented.

Resolve conflicts between AGENTS.md and the updated design through documented architecture decisions.

---

# Execution instructions

Begin with Phase 0.

Inspect the current checkout and compare it against the reviewed pull-request revision.

Identify:

- Completed work.
- Partially implemented work.
- Existing defects.
- Regressions.
- Newly introduced functionality.
- Remaining requirements.
- Architectural conflicts.

Update the implementation tracker before making broad modifications.

Implement one phase at a time.

At each phase boundary:

1. Run relevant tests.
2. Run the existing regression suite.
3. Build the frontend when affected.
4. Report actual results.
5. Document changed dependencies.
6. Record performance observations.
7. Document security considerations.
8. Record unverified functionality.
9. Update acceptance criteria.
10. Stop before beginning the next phase.

Never claim completion based solely on the presence of source files.

Do not automatically push changes.

Do not modify the upstream repository.

Do not replace existing working components merely to satisfy a proposed directory structure.

Prefer the simplest implementation that meets the requirements.

JoroBot's guiding philosophy remains:

Learn from experience.

Intervene minimally.

Validate independently.

Consolidate selectively.

Preserve resilience.

Make the learning engine portable, the user interface accessible and the implementation lightweight.
