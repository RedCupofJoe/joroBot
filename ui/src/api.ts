import type {
  AdapterRow,
  ChatMessage,
  ExperimentRow,
  HistoryView,
  LedgerView,
  MemoryRow,
  OverviewView,
  ResourceView,
  RuntimeView,
} from "./types"

export async function getLedger(): Promise<LedgerView> {
  const response = await fetch("/api/ledger")
  if (!response.ok) throw new Error(`ledger ${response.status}`)
  return response.json()
}

async function readJson<T>(path: string, signal?: AbortSignal): Promise<T> {
  const response = await fetch(path, { signal })
  if (!response.ok) throw new Error(`${path} ${response.status}`)
  return response.json()
}

export function getOverview(signal?: AbortSignal): Promise<OverviewView> {
  return readJson("/api/overview", signal)
}

export function getMemory(query: string, memoryClass: string, signal?: AbortSignal): Promise<{ rows: MemoryRow[] }> {
  const params = new URLSearchParams({ q: query, class: memoryClass, limit: "20" })
  return readJson(`/api/memory?${params.toString()}`, signal)
}

export function getExperiments(signal?: AbortSignal): Promise<{ rows: ExperimentRow[] }> {
  return readJson("/api/experiments?limit=20", signal)
}

export function getAdapters(signal?: AbortSignal): Promise<{ rows: AdapterRow[] }> {
  return readJson("/api/adapters", signal)
}

export function getHistory(signal?: AbortSignal): Promise<HistoryView> {
  return readJson("/api/history", signal)
}

export function getResources(signal?: AbortSignal): Promise<ResourceView> {
  return readJson("/api/resources", signal)
}

async function postJson(path: string, body: unknown): Promise<void> {
  const response = await fetch(path, {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify(body),
  })
  if (!response.ok) throw new Error(await response.text())
}

export function decideExperiment(id: string, decision: "approve" | "reject"): Promise<void> {
  return postJson("/api/experiments/decide", { id, decision })
}

export function cancelExperiments(): Promise<void> {
  return postJson("/api/experiments/cancel", {})
}

export function rollbackAdapter(model: string): Promise<void> {
  return postJson("/api/adapters/rollback", { model })
}

export function deleteMemoryRow(id: string): Promise<void> {
  return postJson("/api/memory/delete", { id })
}

export function markPrivate(id: string): Promise<void> {
  return postJson("/api/workspace/private", { id })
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

export async function sendPrompt(sessionId: string, text: string, signal?: AbortSignal): Promise<void> {
  const response = await fetch(`/api/opencode/session/${encodeURIComponent(sessionId)}/prompt`, {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify({ text }),
    signal,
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
    into.push({
      role: nextRole,
      text: record.text,
      id: typeof record.id === "string" ? record.id : undefined,
    })
  }
  for (const key of ["parts", "content", "messages", "info"]) {
    if (key in record) collectText(record[key], into, nextRole)
  }
}

export async function loadMessages(sessionId: string, signal?: AbortSignal): Promise<ChatMessage[]> {
  const response = await fetch(
    `/api/opencode/session/${encodeURIComponent(sessionId)}/message`,
    { signal },
  )
  if (!response.ok) throw new Error(await response.text())
  const body = await response.json()
  const into: ChatMessage[] = []
  collectText(body, into)
  return into
}
