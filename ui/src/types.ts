export type SteeringRow = {
  id: string
  model: string
  text: string
  active: boolean
  simulated?: boolean
}

export type EditRow = {
  id: string
  model: string
  status: string
  target: string
  reason: string
  simulated?: boolean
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
  id?: string
}

export type OverviewView = {
  deployment_mode: string
  project_id: string
  model: string
  learning_status: string
  sleep_cycle: string
  last_evaluation: string | null
  deployed_adapter: string | null
  resources: { experiments?: string; memory?: string }
  interventions: Array<{ kind: string; id: string; summary: string; simulated: boolean; status: string }>
  validation_outstanding: string[]
  simulated_present: boolean
}

export type MemoryRow = {
  id: string
  memory_class: string
  content: string
  provenance: Record<string, unknown>
  confidence: number
  project_id: string
  model_scope: string
  retention: string
  redacted: boolean
  trust: string
}

export type ExperimentRow = {
  id: string
  trigger: string
  hypothesis: string
  intervention: string
  model: string
  baseline_revision: string | null
  evaluation_status: string
  resources: string | null
  evidence: Record<string, unknown> | null
  rejection_reason: string
  promotion: string
  approval: string | null
  simulated: boolean
}

export type AdapterRow = {
  model: string
  revision: string | null
  lineage: string | null
  rank: number | null
  evidence: string | null
  deployment: string
  compatibility: string | null
  parent_revision: string | null
  rollback_available: boolean
  simulated: boolean
}

export type HistoryView = {
  targeted_accuracy: number | null
  capability_retention: number | null
  acceptance_rate: number | null
  learning_compute: number | null
  adapter_rank: number | null
  regression_frequency: number | null
  rollback_frequency: number | null
  improvement: number[] | null
}

export type ResourceView = {
  learning_window: string | null
  idle_minutes: number
  max_model_calls: number | null
  token_budget: number | null
  cpu: boolean
  gpu_assignment: string
  gpu_memory: string | null
  concurrent_experiments: number
  max_runtime_s: number | null
  storage_quota: number
  profile: string
  allow_memory: boolean
  allow_model_modification: boolean
  allow_promotion: boolean
}
