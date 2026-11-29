import { useEffect, useState, type FormEvent, type ReactNode } from 'react'
import {
  Activity, ArrowRight, Check, CheckCircle2, CircleAlert, Code2, Copy,
  Database, FileCode2, LoaderCircle, Network, Play, ShieldCheck, Sparkles,
  Table2, Terminal, Workflow, Zap,
} from 'lucide-react'
import './App.css'

const API_BASE = (import.meta.env.VITE_API_BASE_URL || '').replace(/\/$/, '')

type TraceEvent = { agent: string; event: string; [key: string]: unknown }
type AnalyzeResponse = {
  status: string
  workflow_completed: boolean
  workflow_success: boolean
  question: string
  analysis: { summary: string | null; findings: string[]; limitations: string[]; follow_up_query: string }
  sql: { submitted: string | null; executed: string | null; has_explicit_limit: boolean | null; applied_row_limit: number | null }
  data: { columns: string[]; rows: Array<Record<string, unknown>>; row_count: number; preview_truncated: boolean }
  verification: {
    approved: boolean
    model_approved: boolean
    deterministic_evidence_check: boolean
    sql_limit_provenance_valid: boolean
    aggregate_count_contract_valid: boolean
    unsupported_claims: string[]
    missing_evidence: string[]
    notes: string
  }
  agent_trace: TraceEvent[]
}
type Phase = 'idle' | 'running' | 'completed' | 'warning' | 'error'
type Tab = 'results' | 'sql' | 'trace'
type ApiState = 'checking' | 'online' | 'offline'

const examples = [
  'How many order records are currently in the business.orders table?',
  'Compare net merchandise sales between Q2 and Q3 2026.',
  'Which customer segment had the largest sales decline in Q3 2026?',
]

function formatCell(value: unknown): string {
  if (value === null || value === undefined) return '—'
  if (typeof value === 'number') return new Intl.NumberFormat('en-US', { maximumFractionDigits: 2 }).format(value)
  if (typeof value === 'boolean') return value ? 'Yes' : 'No'
  if (typeof value === 'object') return JSON.stringify(value)
  return String(value)
}

function traceDetails(item: TraceEvent): string {
  return Object.entries(item)
    .filter(([key]) => key !== 'agent' && key !== 'event')
    .map(([key, value]) => `${key.replaceAll('_', ' ')}: ${formatCell(value)}`)
    .join(' · ')
}

function basicAuthHeader(username: string, password: string): string {
  const bytes = new TextEncoder().encode(`${username}:${password}`)
  let binary = ""
  for (const byte of bytes) binary += String.fromCharCode(byte)
  return `Basic ${btoa(binary)}`
}

function App() {
  const [authReady, setAuthReady] = useState(false)
  const [authRequired, setAuthRequired] = useState(false)
  const [authenticated, setAuthenticated] = useState(false)
  const [username, setUsername] = useState("")
  const [password, setPassword] = useState("")
  const [authError, setAuthError] = useState("")
  const [authBusy, setAuthBusy] = useState(false)

  useEffect(() => {
    let cancelled = false
    async function checkAuthentication() {
      try {
        const healthResponse = await fetch(`${API_BASE}/api/v1/health`)
        if (!healthResponse.ok) throw new Error("API health check failed.")
        const response = await fetch(`${API_BASE}/api/v1/auth/status`)
        if (!response.ok) throw new Error("Authentication status is unavailable.")
        const status = await response.json() as { auth_required?: boolean }
        if (cancelled) return
        const required = status.auth_required === true
        setAuthRequired(required)
        setAuthenticated(!required)
      } catch {
        if (!cancelled) {
          setAuthError("Cannot connect to the authentication service.")
        }
      } finally {
        if (!cancelled) setAuthReady(true)
      }
    }
    void checkAuthentication()
    return () => { cancelled = true }
  }, [])

  async function submitLogin(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (!username.trim() || !password || authBusy) return
    setAuthBusy(true)
    setAuthError("")
    try {
      const response = await fetch(`${API_BASE}/api/v1/auth/login`, {
        method: "POST",
        headers: { Authorization: basicAuthHeader(username.trim(), password) },
      })
      const body: unknown = await response.json().catch(() => null)
      if (!response.ok) {
        const detail = body && typeof body === "object" && "detail" in body
          && typeof body.detail === "string"
          ? body.detail
          : `Sign-in failed with HTTP ${response.status}.`
        throw new Error(detail)
      }
      setAuthenticated(true)
    } catch (error) {
      setAuthError(error instanceof Error ? error.message : "Sign-in failed.")
    } finally {
      setAuthBusy(false)
    }
  }

  function signOut() {
    setAuthenticated(false)
    setUsername("")
    setPassword("")
    setAuthError("")
  }

  if (!authReady) {
    return <main className="auth-loading">Connecting to Mosaic Analyst…</main>
  }

  if (authError === "Cannot connect to the authentication service.") {
    return (
      <main className="auth-screen">
        <section className="auth-card">
          <div className="auth-mark"><Network size={23} /></div>
          <h1>Connection unavailable.</h1>
          <p>{authError}</p>
          <button className="run-button auth-submit" onClick={() => window.location.reload()}>
            Retry connection
          </button>
        </section>
      </main>
    )
  }

  if (authRequired && !authenticated) {
    return (
      <main className="auth-screen">
        <section className="auth-card" aria-labelledby="auth-title">
          <div className="auth-mark"><Network size={23} /></div>
          <div className="eyebrow">SELF-HOSTED MULTI-AGENT ANALYST</div>
          <h1 id="auth-title">Welcome back.</h1>
          <p>Sign in to access the Mosaic Analyst workspace.</p>
          <form onSubmit={submitLogin}>
            <label htmlFor="auth-username">Username</label>
            <input
              id="auth-username"
              autoComplete="username"
              value={username}
              onChange={(event) => setUsername(event.target.value)}
              required
            />
            <label htmlFor="auth-password">Password</label>
            <input
              id="auth-password"
              type="password"
              autoComplete="current-password"
              value={password}
              onChange={(event) => setPassword(event.target.value)}
              required
            />
            {authError && <p className="auth-error" role="alert">{authError}</p>}
            <button className="run-button auth-submit" type="submit" disabled={authBusy}>
              {authBusy ? <LoaderCircle className="spin" size={16} /> : <ShieldCheck size={16} />}
              {authBusy ? "Signing in…" : "Sign in"}
            </button>
          </form>
          <div className="auth-footnote">Protected access · Self-hosted runtime</div>
        </section>
      </main>
    )
  }

  return (
    <AnalystWorkspace
      authRequired={authRequired}
      authUsername={username}
      authPassword={password}
      onSignOut={signOut}
    />
  )
}

function AnalystWorkspace({
  authRequired,
  authUsername,
  authPassword,
  onSignOut,
}: {
  authRequired: boolean
  authUsername: string
  authPassword: string
  onSignOut: () => void
}) {
  const [question, setQuestion] = useState('')
  const [forceGeneralSql, setForceGeneralSql] = useState(false)
  const [phase, setPhase] = useState<Phase>('idle')
  const [apiState, setApiState] = useState<ApiState>('checking')
  const [result, setResult] = useState<AnalyzeResponse | null>(null)
  const [error, setError] = useState('')
  const [activeTab, setActiveTab] = useState<Tab>('results')
  const [copied, setCopied] = useState('')

  useEffect(() => {
    const checkApi = async () => {
      try {
        const response = await fetch(`${API_BASE}/api/v1/health`)
        setApiState(response.ok ? 'online' : 'offline')
      } catch {
        setApiState('offline')
      }
    }
    void checkApi()
    const timer = window.setInterval(() => void checkApi(), 15000)
    return () => window.clearInterval(timer)
  }, [])

  async function submitQuestion(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const cleaned = question.trim()
    if (cleaned.length < 8 || phase === 'running') return

    setPhase('running')
    setError('')
    setResult(null)
    setActiveTab('results')

    const controller = new AbortController()
    const timeout = window.setTimeout(() => controller.abort(), 270000)

    try {
      const response = await fetch(`${API_BASE}/api/v1/analyze`, {
        method: 'POST',
        headers: {
          "Content-Type": "application/json",
          ...(authRequired
            ? { Authorization: basicAuthHeader(authUsername, authPassword) }
            : {}),
        },
        body: JSON.stringify({ question: cleaned, force_general_sql: forceGeneralSql }),
        signal: controller.signal,
      })
      const body: unknown = await response.json().catch(() => null)

      if (!response.ok) {
        const detail = body && typeof body === 'object' && 'detail' in body && typeof body.detail === 'string'
          ? body.detail
          : `Analysis request failed with HTTP ${response.status}.`
        throw new Error(detail)
      }

      const payload = body as AnalyzeResponse
      if (!payload || !payload.analysis || !payload.data || !payload.verification || !Array.isArray(payload.agent_trace)) {
        throw new Error('The API returned an unexpected response shape.')
      }
      setResult(payload)
      setPhase(payload.workflow_success ? 'completed' : 'warning')
      setApiState('online')
    } catch (caught) {
      const message = caught instanceof DOMException && caught.name === 'AbortError'
        ? 'The request exceeded the four-and-a-half-minute browser timeout. Check the API server before retrying.'
        : caught instanceof Error ? caught.message : 'An unexpected error occurred.'
      setError(message)
      setPhase('error')
    } finally {
      window.clearTimeout(timeout)
    }
  }

  async function copySql(key: string, value: string | null) {
    if (!value) return
    try {
      await navigator.clipboard.writeText(value)
      setCopied(key)
    } catch {
      setCopied('unavailable')
    }
  }

  const busy = phase === 'running'
  const verified = result?.workflow_success === true && result.verification.approved === true

  return (
    <div className="app-shell">
      <aside className="sidebar">
        <a className="brand" href="#workspace" aria-label="Mosaic analyst workspace">
          <span className="brand-mark"><Network size={21} /></span>
          <span className="brand-name">mosaic<span>.</span></span>
        </a>
        <div className="sidebar-label">WORKSPACE</div>
        <a className="nav-item active" href="#workspace"><Database size={17} /><span>Analyst workspace</span></a>
        <button className="nav-item" type="button" disabled={!result} onClick={() => {
          setActiveTab('trace')
          document.getElementById('results')?.scrollIntoView({ behavior: 'smooth' })
        }}>
          <Workflow size={17} /><span>Execution trace</span>
        </button>
        <div className="sidebar-spacer" />
        <div className="runtime-card">
          <div className="runtime-icon"><Zap size={16} /></div>
          <div><strong>Self-hosted runtime</strong><span>Local model · private data</span></div>
          <span className="runtime-dot" />
        </div>
        <div className="sidebar-footer"><span className="footer-line" /><span>BUILT FOR EVIDENCE-LED ANALYSIS</span></div>
      </aside>

      <main className="main-view" id="workspace">
        <header className="topbar">
          <div className="breadcrumb"><span>WORKSPACE</span><b>/</b> NEW ANALYSIS</div>
          <div className="topbar-right">
            <span className={`api-pill ${apiState}`}><span className="status-dot" />{apiState === 'checking' ? 'Checking API' : apiState === 'online' ? 'API connected' : 'API unavailable'}</span>
            <span className="runtime-pill"><Activity size={14} /> LOCAL INFERENCE</span>
            {authRequired && (
              <button className="signout-button" type="button" onClick={onSignOut}>
                Sign out
              </button>
            )}
          </div>
        </header>

        <div className="page-content">
          <section className="intro">
            <div className="eyebrow"><Sparkles size={14} /> MULTI-AGENT DATA ANALYST</div>
            <h1>Ask your data<br /><span>better questions.</span></h1>
            <p className="intro-copy">Explore your business data with a coordinated team of AI agents. Get traceable SQL, grounded findings, and independent verification.</p>
          </section>

          <section className="composer-card" aria-label="Ask a data question">
            <div className="composer-topline">
              <div className="composer-title"><span className="composer-icon"><Database size={17} /></span> New analysis</div>
              <span className="private-label"><ShieldCheck size={13} /> SELF-HOSTED</span>
            </div>
            <form onSubmit={submitQuestion}>
              <label className="sr-only" htmlFor="question">Your data question</label>
              <textarea id="question" value={question} onChange={(event) => setQuestion(event.target.value)}
                placeholder="Ask a question about orders, revenue, customers, or product performance..."
                rows={3} maxLength={2000} disabled={busy} />
              <div className="composer-bottom">
                <div className="composer-controls">
                  <span className="character-count">{question.length.toLocaleString()} / 2,000 characters</span>
                  <div className="mode-control">
                    <span className="mode-label">SQL MODE</span>
                    <div className="mode-switch" role="group" aria-label="SQL execution mode">
                      <button
                        className={!forceGeneralSql ? 'mode-option active' : 'mode-option'}
                        type="button"
                        aria-pressed={!forceGeneralSql}
                        disabled={busy}
                        onClick={() => setForceGeneralSql(false)}
                      >
                        Automatic
                      </button>
                      <button
                        className={forceGeneralSql ? 'mode-option active' : 'mode-option'}
                        type="button"
                        aria-pressed={forceGeneralSql}
                        disabled={busy}
                        onClick={() => setForceGeneralSql(true)}
                      >
                        General SQL
                      </button>
                    </div>
                  </div>
                </div>
                <button className="run-button" type="submit" disabled={busy || question.trim().length < 8}>
                  {busy ? <LoaderCircle className="spin" size={16} /> : <Play size={15} fill="currentColor" />}
                  {busy ? 'Running analysis' : 'Run analysis'}
                  {!busy && <ArrowRight size={15} />}
                </button>
              </div>
            </form>
          </section>

          {phase === 'idle' && !result && (
            <section className="examples">
              <div className="section-kicker">START WITH A QUESTION</div>
              <div className="example-grid">
                {examples.map((example, index) => (
                  <button className="example-card" key={example} onClick={() => setQuestion(example)} type="button">
                    <span className="example-number">0{index + 1}</span><span>{example}</span><ArrowRight size={15} />
                  </button>
                ))}
              </div>
            </section>
          )}

          {busy && (
            <section className="progress-card" aria-live="polite">
              <div className="progress-icon"><LoaderCircle className="spin" size={21} /></div>
              <div><strong>Agents are working on your question</strong><p>The workflow is planning, researching the schema, executing read-only SQL, analyzing results, and verifying evidence. This can take a little while with local inference.</p></div>
              <span className="running-tag">IN PROGRESS</span>
            </section>
          )}

          {phase === 'error' && (
            <div className="error-card" role="alert"><CircleAlert size={19} /><div><strong>Analysis could not be completed</strong><p>{error}</p></div></div>
          )}

          {result && (
            <section className="results-section" id="results">
              <div className="results-heading">
                <div><div className="section-kicker">ANALYSIS RESPONSE</div><h2>Results &amp; evidence</h2><p className="result-question">“{result.question}”</p></div>
                <div className={`verification-pill ${verified ? 'verified' : 'unverified'}`}>
                  {verified ? <CheckCircle2 size={16} /> : <CircleAlert size={16} />}
                  {verified ? 'Verified result' : result.workflow_completed ? 'Not verified' : 'Incomplete workflow'}
                </div>
              </div>

              <div className="tab-bar" role="tablist" aria-label="Analysis views">
                <button className={activeTab === 'results' ? 'tab active' : 'tab'} onClick={() => setActiveTab('results')} role="tab" aria-selected={activeTab === 'results'} type="button"><Table2 size={15} /> Results</button>
                <button className={activeTab === 'sql' ? 'tab active' : 'tab'} onClick={() => setActiveTab('sql')} role="tab" aria-selected={activeTab === 'sql'} type="button"><Code2 size={15} /> SQL</button>
                <button className={activeTab === 'trace' ? 'tab active' : 'tab'} onClick={() => setActiveTab('trace')} role="tab" aria-selected={activeTab === 'trace'} type="button"><Workflow size={15} /> Agent trace <span className="tab-count">{result.agent_trace.length}</span></button>
              </div>

              {activeTab === 'results' && (
                <div className="tab-content">
                  <article className="summary-card">
                    <div className="card-heading"><Sparkles size={16} /> BUSINESS SUMMARY</div>
                    <p className="summary-text">{result.analysis.summary || 'No summary was returned.'}</p>
                    <div className="finding-grid">
                      <div><div className="mini-heading">KEY FINDINGS</div>
                        {result.analysis.findings.length ? <ul className="plain-list findings-list">{result.analysis.findings.map((finding, index) => <li key={`${index}-${finding}`}><Check size={14} />{finding}</li>)}</ul> : <p className="muted-copy">No findings returned.</p>}
                      </div>
                      <div><div className="mini-heading">LIMITATIONS</div>
                        {result.analysis.limitations.length ? <ul className="plain-list limitations-list">{result.analysis.limitations.map((item, index) => <li key={`${index}-${item}`}>{item}</li>)}</ul> : <p className="muted-copy">No limitations reported.</p>}
                      </div>
                    </div>
                  </article>

                  <article className="data-card">
                    <div className="data-card-heading">
                      <div><div className="card-heading"><Database size={16} /> QUERY RESULT</div><h3>Returned data</h3></div>
                      <span className="row-count">{result.data.row_count} {result.data.row_count === 1 ? 'row' : 'rows'} returned</span>
                    </div>
                    {result.data.preview_truncated && <p className="preview-note">Showing the first {result.data.rows.length} rows of the result.</p>}
                    <div className="table-wrap">
                      {result.data.rows.length > 0 ? (
                        <table>
                          <thead><tr>{result.data.columns.map((column) => <th key={column}>{column.replaceAll('_', ' ')}</th>)}</tr></thead>
                          <tbody>{result.data.rows.map((row, index) => <tr key={index}>{result.data.columns.map((column) => <td key={column}>{formatCell(row[column])}</td>)}</tr>)}</tbody>
                        </table>
                      ) : <div className="empty-table">The query returned no rows.</div>}
                    </div>
                  </article>

                  <article className={`verification-card ${verified ? 'good' : 'caution'}`}>
                    {verified ? <ShieldCheck size={20} /> : <CircleAlert size={20} />}
                    <div>
                      <strong>{verified ? 'Evidence checks passed' : 'Verification requires attention'}</strong>
                      <p>{result.verification.notes || 'No verifier notes were returned.'}</p>
                      <div className="verification-stats">
                        <span>{result.verification.deterministic_evidence_check ? 'Deterministic check passed' : 'Deterministic check not passed'}</span>
                        <span>{result.verification.model_approved ? 'Independent model review approved' : 'Independent model review not approved'}</span>
                        <span>{result.verification.sql_limit_provenance_valid ? 'SQL provenance validated' : 'SQL provenance not validated'}</span>
                        {result.verification.aggregate_count_contract_valid && <span>Unfiltered COUNT(*) contract validated</span>}
                        <span>{result.verification.unsupported_claims.length} unsupported claims</span>
                        <span>{result.verification.missing_evidence.length} missing evidence items</span>
                      </div>
                    </div>
                  </article>
                </div>
              )}

              {activeTab === 'sql' && (
                <div className="tab-content sql-stack">
                  <SqlPanel title="Submitted SQL" icon={<FileCode2 size={16} />} value={result.sql.submitted} onCopy={() => void copySql('submitted', result.sql.submitted)} copied={copied === 'submitted'} />
                  <SqlPanel title="Executed SQL" icon={<Terminal size={16} />} value={result.sql.executed} onCopy={() => void copySql('executed', result.sql.executed)} copied={copied === 'executed'} />
                  <div className="sql-meta">
                    <span>Explicit LIMIT: <strong>{result.sql.has_explicit_limit === null ? 'Unknown' : result.sql.has_explicit_limit ? 'Yes' : 'No'}</strong></span>
                    <span>Executor row cap: <strong>{result.sql.applied_row_limit ?? 'Not reported'}</strong></span>
                  </div>
                  {copied === 'unavailable' && <p className="muted-copy">Clipboard access was unavailable in this browser context.</p>}
                </div>
              )}

              {activeTab === 'trace' && (
                <div className="tab-content trace-card">
                  <div className="card-heading"><Workflow size={16} /> WORKFLOW EXECUTION</div>
                  <div className="trace-list">
                    {result.agent_trace.map((item, index) => (
                      <div className="trace-item" key={`${index}-${item.agent}-${item.event}`}>
                        <div className="trace-marker"><span>{String(index + 1).padStart(2, '0')}</span></div>
                        <div className="trace-body">
                          <div className="trace-title"><strong>{item.agent.replaceAll('_', ' ')}</strong><span>{item.event.replaceAll('_', ' ')}{item.event === 'verified' && <ShieldCheck className="trace-status-icon" size={12} />}{item.event === 'completed' && <CheckCircle2 className="trace-status-icon" size={12} />}</span></div>
                          {traceDetails(item) && <p>{traceDetails(item)}</p>}
                        </div>
                      </div>
                    ))}
                  </div>
                </div>
              )}
            </section>
          )}

          <footer className="page-footer">
            <span>MOSAIC <b>·</b> SELF-HOSTED MULTI-AGENT ANALYST</span>
            <span>READ-ONLY SQL <b>·</b> EVIDENCE-FIRST OUTPUT</span>
          </footer>
        </div>
      </main>
    </div>
  )
}

function SqlPanel({ title, icon, value, onCopy, copied }: {
  title: string
  icon: ReactNode
  value: string | null
  onCopy: () => void
  copied: boolean
}) {
  return (
    <article className="sql-panel">
      <div className="sql-panel-heading"><span>{icon}{title}</span><button type="button" onClick={onCopy} disabled={!value}><Copy size={14} />{copied ? 'Copied' : 'Copy SQL'}</button></div>
      <pre><code>{value || 'No SQL was returned.'}</code></pre>
    </article>
  )
}

export default App
