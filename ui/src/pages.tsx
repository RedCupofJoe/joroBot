import { useEffect, useState } from "react"
import {
  Button,
  Card,
  CardBody,
  CardTitle,
  EmptyState,
  EmptyStateBody,
  Form,
  FormGroup,
  Label,
  TextInput,
  Title,
} from "@patternfly/react-core"
import {
  cancelExperiments,
  decideExperiment,
  deleteMemoryRow,
  getAdapters,
  getExperiments,
  getHistory,
  getMemory,
  getOverview,
  getResources,
  rollbackAdapter,
} from "./api"
import type { AdapterRow, ExperimentRow, HistoryView, MemoryRow, OverviewView, ResourceView } from "./types"

function unavailable(value: string | number | null | undefined): string {
  if (value === null || value === undefined || value === "") return "unavailable"
  return String(value)
}

export function OverviewPage() {
  const [data, setData] = useState<OverviewView | null>(null)
  const [error, setError] = useState("")
  useEffect(() => {
    const controller = new AbortController()
    getOverview(controller.signal).then(setData).catch((exc: Error) => setError(exc.message))
    return () => controller.abort()
  }, [])
  if (error) return <p role="alert">{error}</p>
  if (!data) return <p>Loading overview…</p>
  return (
    <div style={{ display: "grid", gap: "1rem" }}>
      <Title headingLevel="h2">Learning status</Title>
      {data.simulated_present ? <Label color="orange">Simulated results are included below</Label> : null}
      <Card>
        <CardBody>
          <p>Deployment: {unavailable(data.deployment_mode)}</p>
          <p>Project: {unavailable(data.project_id)}</p>
          <p>Model: {unavailable(data.model)}</p>
          <p>Learning: {unavailable(data.learning_status)}</p>
          <p>Sleep cycle: {unavailable(data.sleep_cycle)}</p>
          <p>Last evaluation: {unavailable(data.last_evaluation)}</p>
          <p>Deployed adapter: {unavailable(data.deployed_adapter)}</p>
          <p>Resources: {unavailable(data.resources?.experiments)}</p>
        </CardBody>
      </Card>
      <Card>
        <CardTitle>Recent interventions</CardTitle>
        <CardBody>
          {data.interventions.length === 0 ? <p>No interventions recorded.</p> : null}
          {data.interventions.map((item) => (
            <p key={`${item.kind}-${item.id}`}>
              <Label color={item.simulated ? "orange" : "blue"}>{item.simulated ? "simulated" : item.status}</Label>{" "}
              {item.summary}
            </p>
          ))}
        </CardBody>
      </Card>
      <Card>
        <CardTitle>Outstanding validation</CardTitle>
        <CardBody>
          {data.validation_outstanding.length === 0 ? <p>None recorded.</p> : data.validation_outstanding.join(", ")}
        </CardBody>
      </Card>
    </div>
  )
}

export function MemoryPage() {
  const [query, setQuery] = useState("")
  const [memoryClass, setMemoryClass] = useState("")
  const [rows, setRows] = useState<MemoryRow[]>([])
  const [error, setError] = useState("")
  async function load(nextQuery = query, nextClass = memoryClass) {
    const controller = new AbortController()
    const page = await getMemory(nextQuery, nextClass, controller.signal)
    setRows(page.rows)
  }
  useEffect(() => {
    load().catch((exc: Error) => setError(exc.message))
  }, [])
  return (
    <div style={{ display: "grid", gap: "1rem" }}>
      <Title headingLevel="h2">Memory</Title>
      <Form
        onSubmit={(event) => {
          event.preventDefault()
          load().catch((exc: Error) => setError(exc.message))
        }}
      >
        <FormGroup label="Search" fieldId="memory-search">
          <TextInput id="memory-search" value={query} onChange={(_event, value) => setQuery(value)} aria-label="Search memory" />
        </FormGroup>
        <FormGroup label="Type" fieldId="memory-class">
          <TextInput id="memory-class" value={memoryClass} onChange={(_event, value) => setMemoryClass(value)} aria-label="Memory type" />
        </FormGroup>
        <Button type="submit" variant="primary">Search</Button>
      </Form>
      {error ? <p role="alert">{error}</p> : null}
      {rows.length === 0 ? <EmptyState><EmptyStateBody>No matching memory.</EmptyStateBody></EmptyState> : null}
      {rows.map((row) => (
        <Card key={row.id}>
          <CardTitle>
            <Label color="yellow">{row.memory_class}</Label> {row.trust}
          </CardTitle>
          <CardBody>
            <p>{row.content}</p>
            <p>Confidence: {unavailable(row.confidence)} · Project: {row.project_id}</p>
            <p>Model scope: {row.model_scope} · Retention: {row.retention}</p>
            <p>Provenance: {JSON.stringify(row.provenance)}</p>
            <Button
              variant="danger"
              onClick={() => {
                deleteMemoryRow(row.id)
                  .then(() => load())
                  .catch((exc: Error) => setError(exc.message))
              }}
            >
              Delete
            </Button>
          </CardBody>
        </Card>
      ))}
    </div>
  )
}

export function ExperimentPage() {
  const [rows, setRows] = useState<ExperimentRow[]>([])
  const [error, setError] = useState("")
  function reload() {
    return getExperiments().then((page) => setRows(page.rows))
  }
  useEffect(() => {
    const controller = new AbortController()
    getExperiments(controller.signal).then((page) => setRows(page.rows)).catch((exc: Error) => setError(exc.message))
    return () => controller.abort()
  }, [])
  return (
    <div style={{ display: "grid", gap: "1rem" }}>
      <Title headingLevel="h2">Experiments</Title>
      <Button variant="secondary" onClick={() => cancelExperiments().catch((exc: Error) => setError(exc.message))}>
        Cancel learning cycle
      </Button>
      {error ? <p role="alert">{error}</p> : null}
      {rows.length === 0 ? <p>No experiments recorded.</p> : null}
      {rows.map((row) => (
        <Card key={row.id}>
          <CardTitle>
            {row.id} {row.simulated ? <Label color="orange">simulated</Label> : null}
          </CardTitle>
          <CardBody>
            <p>Trigger: {unavailable(row.trigger)}</p>
            <p>Hypothesis: {unavailable(row.hypothesis)}</p>
            <p>Intervention: {row.intervention} · Model: {unavailable(row.model)}</p>
            <p>Baseline revision: {unavailable(row.baseline_revision)}</p>
            <p>Status: {unavailable(row.evaluation_status)} · Promotion: {unavailable(row.promotion)}</p>
            <p>Resources: {unavailable(row.resources)}</p>
            <p>Evidence: {row.evidence ? "recorded" : "unavailable"}</p>
            <p>Rejection: {unavailable(row.rejection_reason)}</p>
            <p>Approval: {unavailable(row.approval)}</p>
            <Button variant="primary" onClick={() => decideExperiment(row.id, "approve").then(reload).catch((exc: Error) => setError(exc.message))}>
              Approve
            </Button>{" "}
            <Button variant="secondary" onClick={() => decideExperiment(row.id, "reject").then(reload).catch((exc: Error) => setError(exc.message))}>
              Reject
            </Button>
          </CardBody>
        </Card>
      ))}
    </div>
  )
}

export function AdapterPage() {
  const [rows, setRows] = useState<AdapterRow[]>([])
  const [error, setError] = useState("")
  function reload() {
    return getAdapters().then((page) => setRows(page.rows))
  }
  useEffect(() => {
    reload().catch((exc: Error) => setError(exc.message))
  }, [])
  return (
    <div style={{ display: "grid", gap: "1rem" }}>
      <Title headingLevel="h2">Adapters</Title>
      {error ? <p role="alert">{error}</p> : null}
      {rows.length === 0 ? <p>No adapters recorded.</p> : null}
      {rows.map((row) => (
        <Card key={row.model}>
          <CardTitle>
            {row.model} {row.simulated ? <Label color="orange">simulated</Label> : null}
          </CardTitle>
          <CardBody>
            <p>Revision: {unavailable(row.revision)}</p>
            <p>Lineage: {unavailable(row.lineage)}</p>
            <p>Rank: {unavailable(row.rank)}</p>
            <p>Evidence: {unavailable(row.evidence)}</p>
            <p>Deployment: {row.deployment}</p>
            <p>Compatibility: {unavailable(row.compatibility)}</p>
            <p>Parent revision: {unavailable(row.parent_revision)}</p>
            <Button
              variant="secondary"
              isDisabled={!row.rollback_available}
              onClick={() => rollbackAdapter(row.model).then(reload).catch((exc: Error) => setError(exc.message))}
            >
              Roll back
            </Button>
          </CardBody>
        </Card>
      ))}
    </div>
  )
}

export function HistoryPage() {
  const [data, setData] = useState<HistoryView | null>(null)
  useEffect(() => {
    const controller = new AbortController()
    getHistory(controller.signal).then(setData)
    return () => controller.abort()
  }, [])
  if (!data) return <p>Loading history…</p>
  const fields: Array<[string, string]> = [
    ["Targeted accuracy", unavailable(data.targeted_accuracy)],
    ["Capability retention", unavailable(data.capability_retention)],
    ["Acceptance rate", unavailable(data.acceptance_rate)],
    ["Learning compute", unavailable(data.learning_compute)],
    ["Adapter rank", unavailable(data.adapter_rank)],
    ["Regression frequency", unavailable(data.regression_frequency)],
    ["Rollback frequency", unavailable(data.rollback_frequency)],
    ["Improvement", data.improvement ? data.improvement.join(", ") : "unavailable"],
  ]
  return (
    <div style={{ display: "grid", gap: "1rem" }}>
      <Title headingLevel="h2">Learning history</Title>
      <Card>
        <CardBody>
          {fields.map(([label, value]) => (
            <p key={label}>{label}: {value}</p>
          ))}
        </CardBody>
      </Card>
    </div>
  )
}

export function ResourcesPage() {
  const [data, setData] = useState<ResourceView | null>(null)
  useEffect(() => {
    const controller = new AbortController()
    getResources(controller.signal).then(setData)
    return () => controller.abort()
  }, [])
  if (!data) return <p>Loading resources…</p>
  const fields: Array<[string, string]> = [
    ["Learning window", unavailable(data.learning_window)],
    ["Idle minutes", unavailable(data.idle_minutes)],
    ["Maximum model calls", unavailable(data.max_model_calls)],
    ["Token budget", unavailable(data.token_budget)],
    ["CPU", data.cpu ? "yes" : "no"],
    ["GPU assignment", unavailable(data.gpu_assignment)],
    ["GPU memory", unavailable(data.gpu_memory)],
    ["Concurrent experiments", unavailable(data.concurrent_experiments)],
    ["Maximum runtime", unavailable(data.max_runtime_s)],
    ["Storage quota", unavailable(data.storage_quota)],
    ["Profile", data.profile],
    ["Memory authorization", data.allow_memory ? "on" : "off"],
    ["Model modification", data.allow_model_modification ? "on" : "off"],
    ["Promotion", data.allow_promotion ? "on" : "off"],
  ]
  return (
    <div style={{ display: "grid", gap: "1rem" }}>
      <Title headingLevel="h2">Resources</Title>
      <Card>
        <CardBody>
          {fields.map(([label, value]) => (
            <p key={label}>{label}: {value}</p>
          ))}
        </CardBody>
      </Card>
    </div>
  )
}
