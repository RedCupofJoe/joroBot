export type SteeringRow = {
  id: string
  model: string
  text: string
  active: boolean
}

export type EditRow = {
  id: string
  model: string
  status: string
  target: string
  reason: string
}

export type LedgerView = {
  sessions: number
  failures: number
  diagnoses: number
  steering: SteeringRow[]
  edits: EditRow[]
  latest_summary: string
}

export type RuntimeView = {
  opencode: boolean
  opencode_url: string
}

export type ChatMessage = {
  role: string
  text: string
}
