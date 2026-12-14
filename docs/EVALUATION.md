# Evaluation

Production promotion lives in `jorobot/eval/promotion.py`. It does not read
the model judge's sentence and it does not read a threshold supplied by the
candidate.

## Banks

| Role | Id | Used to promote |
|---|---|---|
| smoke | `smoke-v1` | No. This is the five-task fake-backend fixture. |
| discovery | `discovery-v1` | No, not alone. |
| development | `development-v1` | No, not alone. |
| confirmation | `confirmation-v1` | Required. The outcome must be `improved`. |
| regression | `regression-v1` | Required. `inferior` quarantines. |
| safety | `safety-v1` | Required. `inferior` quarantines. |

`get_profile("smoke")` selects the experimental mode. `get_profile("production")`
selects confirmation. `register_profile` adds another profile.

## Statistics

`PairedResult.significant` is the experimental two-standard-error flag.
`stats.assess` is the production classification:

- task-level paired differences and a confidence interval
- a minimum effect size
- a wider interval when several candidates are compared
- a separate non-inferiority margin
- `improved`, `non_inferior`, `inferior`, or `inconclusive`
- zero variance is `inconclusive`
- an attempt past the policy limit is `inconclusive`
- `required_sample` records an 80% power estimate when the effect and
  standard error are positive
- external API evidence is marked not seed-reproducible and stays at
  human approval

## Promotion statuses

`deferred`, `withdrawn`, `quarantined`, `human_approval_required`,
`validated`, `approved`, `deployed`, `rolled_back`.

`deploy` accepts only `validated` and `approved`. A weight edit or an
inference-parameter change is `human_approval_required` unless
`Policy.automatic_persistent` is set and `alpha` and `rank` are inside
`max_alpha` and `max_rank`. Two interventions that were accepted separately
stay deferred until the combination is tested. The scored configuration
must be the artifact that would be deployed.

`--dry-run` keeps `judge.decide` so the calibrated smoke demo still accepts
its three steering lines. Those records are marked `evaluation_mode:
experimental` and remain simulation records.

## Optional packages

EvalPlus, HumanEval (`human_eval`), Hypothesis, and SciPy are not installed
with the core package. `jorobot.eval.external.optional_status` reports which
are importable. `load_optional_bank` returns no tasks when the package is
absent and does not download it.
