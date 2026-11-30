import { useEffect, useState } from "react"
import {
  Button,
  Card,
  CardBody,
  CardTitle,
  EmptyState,
  EmptyStateBody,
  Label,
  Masthead,
  MastheadBrand,
  MastheadMain,
  MastheadToggle,
  Nav,
  NavItem,
  NavList,
  Page,
  PageSection,
  PageToggleButton,
  PageSidebar,
  PageSidebarBody,
  TextArea,
  Title,
} from "@patternfly/react-core"
import { createSession, getLedger, getRuntime, listSessions, loadMessages, sendPrompt } from "./api"
import type { ChatMessage, LedgerView, RuntimeView } from "./types"

type View = "overview" | "ledger" | "workspace"

const emptyLedger: LedgerView = {
  sessions: 0,
  failures: 0,
  diagnoses: 0,
  steering: [],
  edits: [],
  latest_summary: "",
}

export function App() {
  const [view, setView] = useState<View>("overview")
  const [ledger, setLedger] = useState<LedgerView>(emptyLedger)
  const [runtime, setRuntime] = useState<RuntimeView>({ opencode: false, opencode_url: "" })
  const [error, setError] = useState("")

  useEffect(() => {
    let stopped = false
    async function load() {
      try {
        const next = await getLedger()
        if (!stopped) setLedger(next)
      } catch (exc) {
        if (!stopped) setError(exc instanceof Error ? exc.message : String(exc))
      }
      for (let attempt = 0; attempt < 8 && !stopped; attempt += 1) {
        try {
          const next = await getRuntime()
          if (!stopped) setRuntime(next)
          if (next.opencode) return
        } catch {
          // OpenCode is still starting. The next attempt updates the label.
        }
        await new Promise((resolve) => setTimeout(resolve, 1000))
      }
    }
    void load()
    return () => {
      stopped = true
    }
  }, [])

  return (
    <Page
      isManagedSidebar
      defaultManagedSidebarIsOpen
      masthead={
        <Masthead>
          <MastheadMain>
            <MastheadToggle>
              <PageToggleButton isHamburgerButton aria-label="Navigation" />
            </MastheadToggle>
            <MastheadBrand>
              <span className="jorobot-brand">
                <img src="/jorobot-logo.png" alt="" />
                <span className="jorobot-wordmark">
                  <strong>JOROBOT</strong>
                  <span>Resilient Intelligence</span>
                </span>
              </span>
            </MastheadBrand>
          </MastheadMain>
        </Masthead>
      }
      sidebar={
        <PageSidebar>
          <PageSidebarBody>
            <Nav>
              <NavList>
                <NavItem itemId="overview" isActive={view === "overview"} preventDefault onClick={() => setView("overview")}>
                  Overview
                </NavItem>
                <NavItem itemId="ledger" isActive={view === "ledger"} preventDefault onClick={() => setView("ledger")}>
                  Ledger
                </NavItem>
                <NavItem itemId="workspace" isActive={view === "workspace"} preventDefault onClick={() => setView("workspace")}>
                  Workspace
                </NavItem>
              </NavList>
            </Nav>
          </PageSidebarBody>
        </PageSidebar>
      }
    >
      <PageSection>
        {error ? <p>{error}</p> : null}
        {view === "overview" ? <Overview ledger={ledger} runtime={runtime} /> : null}
        {view === "ledger" ? <Ledger ledger={ledger} /> : null}
        {view === "workspace" ? <Workspace runtime={runtime} /> : null}
      </PageSection>
    </Page>
  )
}

function Overview({ ledger, runtime }: { ledger: LedgerView; runtime: RuntimeView }) {
  const active = ledger.steering.filter((row) => row.active).length
  return (
    <div style={{ display: "grid", gap: "1rem" }}>
      <section className="jorobot-hero">
        <img src="/jorobot-logo.png" alt="JoroBot" />
        <div>
          <p className="jorobot-kicker">Self-contained harness</p>
          <Title headingLevel="h1" size="2xl">
            Assisted learning across sessions
          </Title>
          <p>
            PatternFly shell for this OpenChamber derivative. OpenCode runs the coding
            agent. Idle evaluation writes only the steering and edits a paired test accepts.
          </p>
          <Label color={runtime.opencode ? "green" : "yellow"}>{runtime.opencode ? "OpenCode connected" : "OpenCode offline"}</Label>
        </div>
      </section>
      <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(12rem, 1fr))", gap: "1rem" }}>
        <Stat title="Active steering" value={String(active)} />
        <Stat title="Sessions" value={String(ledger.sessions)} />
        <Stat title="Failures" value={String(ledger.failures)} />
        <Stat title="Edits" value={String(ledger.edits.length)} />
      </div>
      <Card>
        <CardTitle>Latest diagnosis</CardTitle>
        <CardBody>{ledger.latest_summary || "No idle evaluation has been recorded yet."}</CardBody>
      </Card>
    </div>
  )
}

function Stat({ title, value }: { title: string; value: string }) {
  return (
    <Card>
      <CardTitle>{title}</CardTitle>
      <CardBody>
        <div className="jorobot-stat">{value}</div>
      </CardBody>
    </Card>
  )
}

function Ledger({ ledger }: { ledger: LedgerView }) {
  return (
    <div style={{ display: "grid", gap: "1rem" }}>
      <Title headingLevel="h2">Ledger</Title>
      <Card>
        <CardTitle>Steering</CardTitle>
        <CardBody>
          {ledger.steering.length === 0 ? (
            <EmptyState>
              <EmptyStateBody>No steering lines yet. They appear after a paired test accepts one.</EmptyStateBody>
            </EmptyState>
          ) : (
            ledger.steering.map((row) => (
              <p key={row.id}>
                <Label color={row.active ? "green" : "grey"}>{row.active ? "active" : "withdrawn"}</Label>{" "}
                <Label color="yellow">{row.model}</Label> {row.text}
              </p>
            ))
          )}
        </CardBody>
      </Card>
      <Card>
        <CardTitle>Weight edits</CardTitle>
        <CardBody>
          {ledger.edits.length === 0 ? (
            <EmptyState>
              <EmptyStateBody>No weight edits recorded.</EmptyStateBody>
            </EmptyState>
          ) : (
            ledger.edits.map((row) => (
              <p key={row.id}>
                <Label color="yellow">{row.status}</Label> {row.target || row.id}
                {row.reason ? ` — ${row.reason}` : ""}
              </p>
            ))
          )}
        </CardBody>
      </Card>
    </div>
  )
}

function Workspace({ runtime }: { runtime: RuntimeView }) {
  const [sessions, setSessions] = useState<Array<{ id: string; title: string }>>([])
  const [sessionId, setSessionId] = useState("")
  const [messages, setMessages] = useState<ChatMessage[]>([])
  const [draft, setDraft] = useState("")
  const [note, setNote] = useState("")

  async function refresh(id = sessionId) {
    const rows = await listSessions()
    setSessions(rows)
    if (id) setMessages(await loadMessages(id))
  }

  useEffect(() => {
    if (!runtime.opencode) return
    refresh().catch((exc: Error) => setNote(exc.message))
  }, [runtime.opencode])

  if (!runtime.opencode) {
    return (
      <EmptyState>
        <Title headingLevel="h2">Workspace</Title>
        <EmptyStateBody>
          The OpenCode server is not running yet. Start the harness and this PatternFly
          workspace will talk to it.
        </EmptyStateBody>
      </EmptyState>
    )
  }

  return (
    <div style={{ display: "grid", gap: "1rem" }}>
      <div style={{ display: "flex", gap: "0.5rem", flexWrap: "wrap" }}>
        <Button
          variant="primary"
          onClick={() => {
            createSession()
              .then(async (id) => {
                setSessionId(id)
                await refresh(id)
              })
              .catch((exc: Error) => setNote(exc.message))
          }}
        >
          New session
        </Button>
        {runtime.opencode_url ? (
          <a className="pf-v6-c-button pf-m-secondary" href={runtime.opencode_url} target="_blank" rel="noreferrer">
            OpenCode web
          </a>
        ) : null}
      </div>
      <div style={{ display: "flex", gap: "0.5rem", flexWrap: "wrap" }}>
        {sessions.map((session) => (
          <Button
            key={session.id}
            variant={session.id === sessionId ? "primary" : "tertiary"}
            onClick={() => {
              setSessionId(session.id)
              loadMessages(session.id).then(setMessages).catch((exc: Error) => setNote(exc.message))
            }}
          >
            {session.title || session.id}
          </Button>
        ))}
      </div>
      <Card>
        <CardTitle>Session</CardTitle>
        <CardBody>
          <div className="jorobot-thread">
            {messages.length === 0 ? <p>No messages in this session yet.</p> : null}
            {messages.map((message, index) => (
              <div key={`${message.role}-${index}`} className={`jorobot-bubble ${message.role === "user" ? "user" : "assistant"}`}>
                <div className="jorobot-role">{message.role}</div>
                <div>{message.text}</div>
              </div>
            ))}
          </div>
          <TextArea
            value={draft}
            onChange={(_event, value) => setDraft(value)}
            aria-label="Message"
            placeholder="Ask the coding agent"
            rows={4}
          />
          <div style={{ marginTop: "0.75rem" }}>
            <Button
              variant="primary"
              isDisabled={!sessionId || !draft.trim()}
              onClick={() => {
                const text = draft.trim()
                setDraft("")
                setMessages((current) => [...current, { role: "user", text }])
                sendPrompt(sessionId, text)
                  .then(() => loadMessages(sessionId))
                  .then(setMessages)
                  .catch((exc: Error) => setNote(exc.message))
              }}
            >
              Send
            </Button>
          </div>
          {note ? <p>{note}</p> : null}
        </CardBody>
      </Card>
    </div>
  )
}
