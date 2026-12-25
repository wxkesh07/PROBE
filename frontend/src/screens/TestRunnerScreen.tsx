import { useEffect, useMemo, useState } from 'react'
import { Activity, Check, ChevronRight, CircleAlert, FileClock, Play, ShieldCheck } from 'lucide-react'
import ReportExportActions from '../components/ReportExportActions'
import { api } from '../services/api'
import type { Project, TestCase, TestRun, TestRunSummary } from '../types'

type Props = {
  projects: Project[]
  initialProjectId?: number
  focusRunId?: number
  focusResultId?: number
  onProjectChange: (project: Project) => void
  onRunComplete?: () => void
}

export default function TestRunnerScreen({ projects, initialProjectId, focusRunId, focusResultId, onProjectChange, onRunComplete }: Props) {
  const [projectId, setProjectId] = useState<number | undefined>(initialProjectId ?? projects[0]?.id)
  const [cases, setCases] = useState<TestCase[]>([])
  const [runs, setRuns] = useState<TestRunSummary[]>([])
  const [activeRun, setActiveRun] = useState<TestRun | null>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [search, setSearch] = useState('')
  const [methodFilter, setMethodFilter] = useState('all')
  const [categoryFilter, setCategoryFilter] = useState('all')
  const [approvalFilter, setApprovalFilter] = useState('all')
  const [resultFilter, setResultFilter] = useState('all')

  useEffect(() => {
    if (initialProjectId) setProjectId(initialProjectId)
  }, [initialProjectId])

  useEffect(() => {
    if (!projectId && projects[0]) setProjectId(projects[0].id)
  }, [projectId, projects])

  useEffect(() => {
    if (!projectId) return
    const project = projects.find(item => item.id === projectId)
    if (project) onProjectChange(project)
    let cancelled = false
    const load = async () => {
      setError('')
      try {
        const [caseItems, runItems] = await Promise.all([api.listTests(projectId), api.listRuns(projectId)])
        if (cancelled) return
        setCases(caseItems)
        setRuns(runItems)
        const targetRunId = focusRunId ?? runItems[0]?.id
        setActiveRun(targetRunId ? await api.getRun(targetRunId) : null)
      } catch (cause) {
        if (!cancelled) setError(cause instanceof Error ? cause.message : 'Unable to load persisted tests')
      }
    }
    void load()
    return () => { cancelled = true }
  }, [projectId, projects, onProjectChange, focusRunId])

  useEffect(() => {
    if (!focusResultId) return
    const timer = window.setTimeout(() => {
      const element = document.getElementById(`test-result-${focusResultId}`)
      if (element instanceof HTMLDetailsElement) element.open = true
      element?.scrollIntoView({ behavior: 'smooth', block: 'center' })
    }, 150)
    return () => window.clearTimeout(timer)
  }, [focusResultId, activeRun])

  const resultByCase = useMemo(() => new Map((activeRun?.results ?? []).map(item => [item.test_case_id, item.status])), [activeRun])
  const filteredCases = cases.filter(item => {
    const result = resultByCase.get(item.id) ?? 'not_run'
    return `${item.name} ${item.endpoint} ${item.description}`.toLowerCase().includes(search.toLowerCase())
      && (methodFilter === 'all' || item.method === methodFilter)
      && (categoryFilter === 'all' || item.category === categoryFilter)
      && (approvalFilter === 'all' || (approvalFilter === 'approved' ? item.approved : !item.approved))
      && (resultFilter === 'all' || result === resultFilter)
  })

  const refresh = async () => {
    if (!projectId) return
    setError('')
    try {
      const [caseItems, runItems] = await Promise.all([api.listTests(projectId), api.listRuns(projectId)])
      setCases(caseItems)
      setRuns(runItems)
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'Unable to refresh test history')
    }
  }

  const seedDemo = async () => {
    if (!projectId) return
    setBusy(true)
    setError('')
    try {
      setCases(await api.seedDemoTests(projectId))
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'Unable to add demo checks')
    } finally {
      setBusy(false)
    }
  }

  const approve = async (testCase: TestCase) => {
    const mutates = ['POST', 'PUT', 'PATCH', 'DELETE'].includes(testCase.method)
    const confirmMutation = mutates && window.confirm(`Confirm this ${testCase.method} request may change API data?`)
    if (mutates && !confirmMutation) return
    try {
      await api.approveTest(testCase.id, confirmMutation)
      await refresh()
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'Unable to approve test')
    }
  }

  const runApproved = async () => {
    if (!projectId) return
    const ids = cases.filter(item => item.approved && (!['POST', 'PUT', 'PATCH', 'DELETE'].includes(item.method) || item.mutation_confirmed)).map(item => item.id)
    if (!ids.length) {
      setError('Approve at least one test before execution.')
      return
    }
    setBusy(true)
    setError('')
    try {
      const run = await api.runTests(projectId, ids)
      setActiveRun(run)
      setRuns(await api.listRuns(projectId))
      setCases(await api.listTests(projectId))
      onRunComplete?.()
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'Test run failed')
    } finally {
      setBusy(false)
    }
  }

  const openRun = async (run: TestRunSummary) => {
    setError('')
    try {
      setActiveRun(await api.getRun(run.id))
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'Unable to open persisted run')
    }
  }

  if (projects.length === 0) return <div className="screen-empty"><FileClock size={22} /><h2>No projects yet</h2><p>Create a project and import a specification to use the test runner.</p></div>

  return <div className="screen-page">
    <header className="screen-heading"><div><div className="eyebrow">EXECUTION WORKSPACE</div><h1>Test Runner</h1><p>Review approved cases, execute against the configured local target, and inspect saved evidence.</p></div><div className="screen-actions"><select aria-label="Project" value={projectId} onChange={event => setProjectId(Number(event.target.value))}>{projects.map(project => <option key={project.id} value={project.id}>{project.name}</option>)}</select><button className="secondary-button" onClick={() => void seedDemo()} disabled={busy}>Add demo checks</button><button className="primary-button" onClick={() => void runApproved()} disabled={busy || !cases.some(item => item.approved)}><Play size={14} />{busy ? 'Working…' : 'Run approved'}</button></div></header>
    {error && <div className="error-banner" role="alert">{error}</div>}
    <ReportExportActions projectId={projectId} runId={activeRun?.id} scopeLabel={activeRun ? `Export run #${activeRun.id}` : 'Export all project history'} />
    <section className="runner-metrics"><div><small>Test cases</small><strong>{cases.length}</strong></div><div><small>Awaiting approval</small><strong>{cases.filter(item => !item.approved).length}</strong></div><div><small>Persisted runs</small><strong>{runs.length}</strong></div><div><small>Latest pass rate</small><strong>{activeRun?.total ? `${Math.round(activeRun.passed / activeRun.total * 100)}%` : '—'}</strong></div></section>
    <section className="screen-panel"><div className="screen-panel-heading"><div><h2>Test cases</h2><p>Filters apply to the selected persisted run’s result status.</p></div></div><div className="filter-bar"><input placeholder="Search tests or endpoints" aria-label="Search tests" value={search} onChange={event => setSearch(event.target.value)} /><select aria-label="Filter method" value={methodFilter} onChange={event => setMethodFilter(event.target.value)}><option value="all">All methods</option>{['GET', 'POST', 'PUT', 'PATCH', 'DELETE'].map(method => <option key={method}>{method}</option>)}</select><select aria-label="Filter category" value={categoryFilter} onChange={event => setCategoryFilter(event.target.value)}><option value="all">All categories</option>{[...new Set(cases.map(item => item.category))].map(category => <option key={category}>{category}</option>)}</select><select aria-label="Filter approval" value={approvalFilter} onChange={event => setApprovalFilter(event.target.value)}><option value="all">All approval states</option><option value="pending">Awaiting approval</option><option value="approved">Approved</option></select><select aria-label="Filter result" value={resultFilter} onChange={event => setResultFilter(event.target.value)}><option value="all">All results</option><option value="not_run">Not in selected run</option><option value="passed">Passed</option><option value="failed">Failed</option><option value="error">Error</option></select></div>
      <div className="runner-table-head"><span>TEST</span><span>METHOD / ENDPOINT</span><span>EXPECTED</span><span>APPROVAL</span><span>RESULT</span><span /></div>
      {filteredCases.length === 0 ? <div className="screen-empty small-empty"><CircleAlert size={18} /><p>{cases.length ? 'No test cases match these filters.' : 'No tests yet. Import the demo spec and add its defect checks, or create test cases through the API.'}</p></div> : filteredCases.map(testCase => <article className="runner-table-row" key={testCase.id}><div className="runner-case-name"><strong>{testCase.name}</strong><small>{testCase.category} · {testCase.priority}</small></div><div className="runner-path"><span className={`method-pill method-${testCase.method.toLowerCase()}`}>{testCase.method}</span><code>{testCase.endpoint}</code></div><span className="status-code">HTTP {testCase.expected_status}</span><span className={`approval-state ${testCase.approved ? 'approved' : 'pending'}`}>{testCase.approved ? testCase.mutation_confirmed ? 'Write approved' : 'Approved' : 'Pending'}</span><span className={`table-result ${resultByCase.get(testCase.id) ?? 'not_run'}`}>{(resultByCase.get(testCase.id) ?? 'not run').replace('_', ' ')}</span>{!testCase.approved && <button className="secondary-button compact-button" onClick={() => void approve(testCase)}><Check size={12} />Approve</button>}</article>)}
    </section>
    <div className="runner-lower-grid"><section className="screen-panel history-panel"><div className="screen-panel-heading"><div><h2>Run history</h2><p>Select a saved run to inspect its evidence.</p></div></div>{runs.length === 0 ? <div className="screen-empty small-empty"><p>No persisted runs for this project.</p></div> : runs.map(run => <button key={run.id} className={`history-row ${activeRun?.id === run.id ? 'selected' : ''}`} onClick={() => void openRun(run)}><span className="history-icon"><Activity size={15} /></span><span className="history-copy"><strong>Run #{run.id}</strong><small>{new Date(run.started_at).toLocaleString()}</small></span><span className="history-score"><b>{run.passed} pass</b><i>{run.failed} fail</i><small>{run.total} total</small></span><ChevronRight size={14} /></button>)}</section>
      <section className="screen-panel evidence-panel"><div className="screen-panel-heading"><div><h2>{activeRun ? `Run #${activeRun.id} evidence` : 'Response evidence'}</h2><p>{activeRun ? `${activeRun.total} tests · ${activeRun.average_response_ms.toFixed(1)} ms average` : 'Choose a persisted run from history.'}</p></div></div>{!activeRun ? <div className="screen-empty small-empty"><ShieldCheck size={18} /><p>Request and response evidence will appear here after selecting a run.</p></div> : activeRun.results.map(result => <details id={`test-result-${result.id}`} className="saved-evidence" key={result.id}><summary><span className={`result-indicator ${result.status}`}>{result.status.toUpperCase()}</span><strong>{cases.find(item => item.id === result.test_case_id)?.name ?? `Test ${result.test_case_id}`}</strong><span>HTTP {result.actual_status ?? '—'} · {result.response_time_ms.toFixed(1)} ms</span></summary><p>{result.message}</p><div className="evidence-grid"><div><strong>Request (credentials redacted)</strong><pre>{JSON.stringify(result.request, null, 2)}</pre></div><div><strong>Actual response</strong><pre>{JSON.stringify({ headers: result.response_headers, body: result.response_body, schema_valid: result.schema_valid, assertions: result.assertion_results }, null, 2)}</pre></div></div></details>)}</section></div>
  </div>
}
