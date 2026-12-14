import type { ChatMessage, LedgerView, RuntimeView } from "./types"

export async function getLedger(): Promise<LedgerView> {
  const response = await fetch("/api/ledger")
  if (!response.ok) throw new Error(`ledger ${response.status}`)
  return response.json()
}

export async function getRuntime(): Promise<RuntimeView> {
  const response = await fetch("/api/runtime")
  if (!response.ok) throw new Error(`runtime ${response.status}`)
  return response.json()
}

export async function listSessions(): Promise<Array<{ id: string; title: string }>> {
  const response = await fetch("/api/opencode/session?limit=20")
  if (!response.ok) throw new Error(await response.text())
  const body = await response.json()
  const rows = Array.isArray(body) ? body : body.sessions ?? body.items ?? body.data ?? []
  return rows.map((row: Record<string, unknown>) => ({
    id: String(row.id ?? ""),
    title: String(row.title ?? row.id ?? "session"),
  }))
}

export async function createSession(): Promise<string> {
  const response = await fetch("/api/opencode/session", {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: "{}",
  })
  if (!response.ok) throw new Error(await response.text())
  const body = await response.json()
  return String(body.id ?? "")
}

export async function sendPrompt(sessionId: string, text: string): Promise<void> {
  const response = await fetch(`/api/opencode/session/${encodeURIComponent(sessionId)}/prompt`, {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify({ text }),
  })
  if (!response.ok) throw new Error(await response.text())
}

function collectText(value: unknown, into: ChatMessage[], role = "assistant"): void {
  if (!value || typeof value !== "object") return
  if (Array.isArray(value)) {
    value.forEach((item) => collectText(item, into, role))
    return
  }
  const record = value as Record<string, unknown>
  const nextRole = typeof record.role === "string" ? record.role : role
  if (typeof record.text === "string" && record.text.trim()) {
    into.push({ role: nextRole, text: record.text })
  }
  for (const key of ["parts", "content", "messages", "info"]) {
    if (key in record) collectText(record[key], into, nextRole)
  }
}

export async function loadMessages(sessionId: string): Promise<ChatMessage[]> {
  const response = await fetch(
    `/api/opencode/session/${encodeURIComponent(sessionId)}/message`,
  )
  if (!response.ok) throw new Error(await response.text())
  const body = await response.json()
  const into: ChatMessage[] = []
  collectText(body, into)
  return into
}
