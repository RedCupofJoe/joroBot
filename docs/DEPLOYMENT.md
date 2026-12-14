# Deployment

JoroBot is one application with logical profiles. `make start` and `make stop`
do not install dependencies. `make install`, `make install-plugin`, and
`make install-standalone` create the virtualenv and then register a mode.
`make ui` installs the console from `ui/package-lock.json` when that file is
present.

## Profiles

| Profile | What it adds | Python extra |
|---|---|---|
| CORE | Learning package and the fake-backend simulation | `ledger` |
| PLUGIN | CORE plus `openchamber/plugin` | `ledger` |
| STANDALONE | CORE plus the PatternFly console | `ledger` |
| LOCAL | Local weights and PEFT adapters | `ledger`, `local` |
| RESEARCH | Optional statistical extras | `ledger`, `research` |

`research` currently lists SciPy. EvalPlus, HumanEval, Hypothesis, Optuna, and
vLLM are detected at runtime and are not installed by the extra.

## Platforms

The test suite for this tree was run on Fedora Linux with CPython 3.14. Rootless
Podman and optional systemd user units are available on that system. The
Containerfile and `deploy/quadlet/jorobot.container` are optional. Plugin-mode
learning does not use them. The application image does not contain model weights,
and the grading sandbox is a separate image.

Windows and macOS are not claimed as tested here. The Python code uses
`pathlib`. macOS can use the `brew install anomalyco/tap/opencode-v2` line
printed by the installer, and `JOROBOT_DEVICE=mps` is accepted by the local
backend when that extra is installed. This repository does not automate a
Windows OpenCode install, Podman, or systemd.

## SDK

`jorobot.sdk.JoroSDK` submits experience, retrieves memory, diagnoses with the
shared intervention policy, schedules `scheduled_cycle`, reads ledger evidence,
and rolls back a deployment only when `allow_promotion` is set.
