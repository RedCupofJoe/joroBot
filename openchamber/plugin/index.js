/**
 * joroBot OpenCode plugin (server part).
 *
 * One file, Node builtins only. OpenChamber loads it with a bare import from
 * this folder, where no packages are installed, so it cannot import
 * `@opencode/plugin`. OpenCode accepts the same shape: a default export of
 * `{ id, setup }`.
 *
 * Who loads this folder:
 *   - standalone harness: `.opencode/plugins/jorobot` links here, and
 *     `make start` serves this repository
 *   - `make install-plugin`: symlink at `~/.config/opencode/plugins/jorobot`
 *   - OpenChamber: Settings → Extensions → Add `openchamber/`, which
 *     contributes this folder as an OpenCode plugin
 *
 * Where the ledger goes (heartbeat, transcripts, state.json):
 *   - standalone: `<install root>/data`, so `make stop` in this repo harvests it
 *   - plugin, other project: `<project>/.jorobot`
 *   - plugin, this repo: `<install root>/data`
 *   - no install record yet: `<project>/data`
 *
 * Fields read from state.json, and only these: `steering[].active`,
 * `steering[].model`, `steering[].text`. `model` must equal the chat model
 * id or `"global"`. Python names them on `SteeringRecord` in
 * `jorobot/ledger/schema.py`. A rename on one side has to land on the other.
 *
 * Every step inside the context hook is try/except-wrapped. A failure here
 * must not break the host session.
 */

import { existsSync, mkdirSync, readFileSync, realpathSync, writeFileSync } from "node:fs"
import { homedir } from "node:os"
import { join } from "node:path"

const IDLE_AGENT = "jorobot-idle"
const SETUP_FLAG = "__JOROBOT_PLUGIN_SETUP__"

export function configHome() {
  const override = process.env.JOROBOT_CONFIG_HOME
  if (override && override.length > 0) return override
  const xdg = process.env.XDG_CONFIG_HOME
  if (xdg && xdg.length > 0) return xdg
  return join(homedir(), ".config")
}

export function readInstall(home = configHome()) {
  try {
    return JSON.parse(readFileSync(join(home, "jorobot", "install.json"), "utf8"))
  } catch {
    return null
  }
}

function samePath(left, right) {
  if (!left || !right) return false
  try {
    return realpathSync(left) === realpathSync(right)
  } catch {
    return left === right
  }
}

/** Directory that holds transcripts, the heartbeat, and state.json. */
export function ledgerHome(projectDir, install) {
  if (!install || !install.root) return join(projectDir, "data")
  if (install.mode === "standalone") return join(install.root, "data")
  if (install.mode === "plugin" && samePath(projectDir, install.root)) {
    return join(install.root, "data")
  }
  if (install.mode === "plugin") return join(projectDir, ".jorobot")
  return join(projectDir, "data")
}

/**
 * Charter for the jorobot-idle agent. Uses the installed interpreter when
 * `make install-*` wrote one, so a chat in some other repository still runs
 * this harness. `--dry-run` stays tied to an unset JOROBOT_MODEL.
 */
export function idleCharter(install, home) {
  const tail =
    "Summarize: diagnosis, accepted steering, withdrawn candidates. " +
    "Never modify source code or ledger state by hand."
  if (install && install.python && install.root) {
    const script = join(install.root, "scripts", "run_idle_session.py")
    return (
      "You run joroBot's idle-time self-improvement loop. " +
      "Execute `" +
      install.python +
      " " +
      script +
      "` with the environment variable JOROBOT_HOME=" +
      home +
      " (add --dry-run when JOROBOT_MODEL is unset). " +
      tail
    )
  }
  return (
    "You run joroBot's idle-time self-improvement loop. " +
    "Execute `.venv/bin/python scripts/run_idle_session.py` " +
    "(add --dry-run when the JOROBOT_MODEL environment variable is unset) " +
    "from the project root, then summarize: diagnosis, accepted steering, " +
    "withdrawn candidates. Never modify source code or ledger state by hand."
  )
}

function textOf(message) {
  if (typeof message?.text === "string") return message.text
  if (Array.isArray(message?.parts)) {
    return message.parts
      .filter((part) => part?.type === "text" && typeof part.text === "string")
      .map((part) => part.text)
      .join("\n")
  }
  return ""
}

function roleOf(message) {
  return message?.role ?? message?.info?.role ?? "unknown"
}

export default {
  id: "jorobot",
  async setup(ctx) {
    // OpenCode may load this folder twice: once from the project and once
    // from the global plugins directory. The second call would inject every
    // steering line twice.
    if (globalThis[SETUP_FLAG]) return () => {}
    globalThis[SETUP_FLAG] = true

    const projectDir = ctx.location?.directory ?? process.cwd()
    const install = readInstall()
    const dataDir = ledgerHome(projectDir, install)
    const transcriptDir = join(dataDir, "transcripts")
    const heartbeatFile = join(dataDir, "last_activity.json")
    const stateFile = join(dataDir, "state.json")

    if (ctx.agent?.transform) {
      await ctx.agent.transform((editor) => {
        editor.update(IDLE_AGENT, (agent) => {
          agent.description =
            "joroBot idle-time optimizer: assesses prior sessions and improves steering"
          agent.mode = "primary"
          agent.system = idleCharter(install, dataDir)
        })
      })
    }

    if (!ctx.session?.hook) return () => {}

    const registration = await ctx.session.hook("context", (event) => {
      const now = Date.now() / 1000

      if (event.agent !== IDLE_AGENT) {
        try {
          mkdirSync(dataDir, { recursive: true })
          writeFileSync(
            heartbeatFile,
            JSON.stringify({
              ts: now,
              agent: event.agent,
              sessionID: event.sessionID,
            }),
          )
        } catch {
          /* non-fatal */
        }
      }

      try {
        mkdirSync(transcriptDir, { recursive: true })
        const messages = (event.messages ?? []).map((message) => ({
          role: roleOf(message),
          text: textOf(message),
        }))
        writeFileSync(
          join(transcriptDir, `${event.sessionID}.json`),
          JSON.stringify(
            {
              sessionID: event.sessionID,
              agent: event.agent,
              model: event.model?.id ?? "",
              updated_at: now,
              messages,
            },
            null,
            0,
          ),
        )
      } catch {
        /* non-fatal */
      }

      try {
        if (!existsSync(stateFile)) return
        const state = JSON.parse(readFileSync(stateFile, "utf8"))
        const modelId = event.model?.id ?? ""
        const lines = (state.steering ?? [])
          .filter((row) => row.active)
          .filter((row) => row.model === modelId || row.model === "global")
          .map((row) => `- ${row.text}`)
        if (lines.length > 0) {
          event.system.push({
            type: "text",
            text:
              "[joroBot learned steering — every line below passed a paired test]\n" +
              lines.join("\n"),
          })
        }
      } catch {
        /* non-fatal */
      }
    })

    return () => registration.dispose()
  },
}
