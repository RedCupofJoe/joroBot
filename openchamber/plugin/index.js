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
 * Fields read from state.json: `steering[].active`, `steering[].model`,
 * `steering[].text`, `steering[].simulated`. `model` must equal the chat
 * model id or `"global"`. Rows marked simulated, or whose model is `fake`
 * or `simulation:*`, are not injected. Transcript snapshots are written
 * only when `JOROBOT_ALLOW_TRANSCRIPTS` is set or `permissions.json` has
 * `transcripts: true`. Python names the steering fields on `SteeringRecord`
 * in `jorobot/ledger/schema.py`. A rename on one side has to land on the other.
 *
 * Every step inside the context hook is try/except-wrapped. A failure here
 * must not break the host session.
 */

import { createHash } from "node:crypto"
import { existsSync, mkdirSync, readFileSync, realpathSync, writeFileSync } from "node:fs"
import { homedir } from "node:os"
import { join } from "node:path"

const IDLE_AGENT = "jorobot-idle"
const registrations = new Map()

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

/**
 * Directory that holds transcripts, the ledger projection, and runtime.json.
 * Same rules as ``jorobot.runtime.ledger_home``. ``JOROBOT_HOME`` wins.
 * Standalone data stays on the install root. Any other project uses
 * ``.jorobot`` so unrelated projects do not share a ledger.
 */
export function ledgerHome(projectDir, install, env = process.env) {
  const override = (env.JOROBOT_HOME || "").trim()
  if (override) {
    if (override.startsWith("/") || /^[A-Za-z]:[\\/]/.test(override)) return override
    return join(projectDir, override)
  }
  if (!install || !install.root) return join(projectDir, "data")
  if (install.mode === "standalone" && samePath(projectDir, install.root)) {
    return join(install.root, "data")
  }
  if (install.mode === "standalone") return join(projectDir, ".jorobot")
  if (install.mode === "plugin" && samePath(projectDir, install.root)) {
    return join(install.root, "data")
  }
  if (install.mode === "plugin") return join(projectDir, ".jorobot")
  return join(projectDir, "data")
}

export function registrationKey(projectDir, hostId = "opencode") {
  return `${projectDir}\0${hostId}`
}

export function activeRegistrationCount() {
  return registrations.size
}

function fingerprintOf(dataDir, install) {
  return JSON.stringify({
    dataDir,
    mode: install?.mode ?? "",
    root: install?.root ?? "",
    model: process.env.JOROBOT_MODEL ?? "",
  })
}

function releaseRegistration(entry) {
  entry.refs -= 1
  if (entry.refs <= 0) entry.close()
}

/**
 * Charter for the jorobot-idle agent. Uses the installed interpreter when
 * `make install-*` wrote one, so a chat in some other repository still runs
 * this harness. `--dry-run` stays tied to an unset JOROBOT_MODEL.
 */
export function idleCharter(install, home) {
  const tail =
    "Run only that command. Do not invent a different learning command. " +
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

function envEnabled(name) {
  const value = (process.env[name] || "").trim().toLowerCase()
  return value === "1" || value === "true" || value === "yes"
}

function readPermissions(dataDir) {
  try {
    return JSON.parse(readFileSync(join(dataDir, "permissions.json"), "utf8"))
  } catch {
    return {}
  }
}

function transcriptsAllowed(dataDir) {
  if (envEnabled("JOROBOT_ALLOW_TRANSCRIPTS")) return true
  return readPermissions(dataDir).transcripts === true
}

function isSimulated(row) {
  if (!row || row.simulated === true) return true
  const model = String(row.model || "")
  return model === "fake" || model.startsWith("simulation:")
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

function messageRecord(sessionId, message, index) {
  const role = roleOf(message)
  const text = textOf(message)
  const hosted = typeof message?.id === "string" && message.id ? message.id : ""
  const id = hosted
    ? hosted
    : "m_" +
      createHash("sha256")
        .update(`${sessionId}:${index}:${role}:${text}`)
        .digest("hex")
        .slice(0, 16)
  return {
    id,
    role,
    text,
    completion: text ? "complete" : "incomplete",
    outcome: typeof message?.outcome === "string" ? message.outcome : "",
    feedback: typeof message?.feedback === "string" ? message.feedback : "",
    tool: message?.tool ?? null,
    usage: message?.usage ?? message?.tokens ?? null,
  }
}

export default {
  id: "jorobot",
  async setup(ctx) {
    // Registration is per project and host. A second load of the same pair
    // reuses the hook. A different project in this process gets its own.
    // A changed data directory or model disposes the old registration first.
    const projectDir = ctx.location?.directory ?? process.cwd()
    const hostId = ctx.host?.id ?? "opencode"
    const key = registrationKey(projectDir, hostId)
    const install = readInstall()
    const dataDir = ledgerHome(projectDir, install)
    const fingerprint = fingerprintOf(dataDir, install)
    const existing = registrations.get(key)
    if (existing && existing.fingerprint === fingerprint) {
      existing.refs += 1
      return () => releaseRegistration(existing)
    }
    if (existing) existing.close()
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

    let hookDispose = () => {}
    if (ctx.session?.hook) {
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

      if (transcriptsAllowed(dataDir)) {
        try {
          mkdirSync(transcriptDir, { recursive: true })
          const messages = (event.messages ?? []).map((message, index) =>
            messageRecord(event.sessionID, message, index),
          )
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
      }

      try {
        if (!existsSync(stateFile)) return
        const state = JSON.parse(readFileSync(stateFile, "utf8"))
        const modelId = event.model?.id ?? ""
        const lines = (state.steering ?? [])
          .filter((row) => row.active && !isSimulated(row))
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
      hookDispose = () => registration.dispose()
    }

    const entry = {
      fingerprint,
      refs: 1,
      close() {
        registrations.delete(key)
        try {
          hookDispose()
        } catch {
          /* non-fatal */
        }
      },
    }
    registrations.set(key, entry)
    return () => releaseRegistration(entry)
  },
}
