import { useCallback, useEffect, useRef, useState, type FormEvent } from 'react'
import { Activity, ArrowUpRight, Boxes, Braces, Bug, CircleHelp, Command, FileCode2, FolderKanban, Plus, Search, Settings2, ShieldCheck, Trash2, Upload, X, BarChart3, LayoutDashboard, Bot } from 'lucide-react'
import { api } from './services/api'
import DefectReportsScreen from './screens/DefectReportsScreen'
import TestRunnerScreen from './screens/TestRunnerScreen'
import ReportsScreen from './screens/ReportsScreen'
import DashboardScreen from './screens/DashboardScreen'
import EndpointDocumentationPanel from './components/EndpointDocumentationPanel'
import AgentWorkspaceScreen from './screens/AgentWorkspaceScreen'
import type { Defect, Endpoint, Project, ProjectInput, SpecificationImport, TestCase, TestRun } from './types'

const blankProject: ProjectInput = { name: '', description: '', base_url: '' }

export default function App() {
  const [projects, setProjects] = useState<Project[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [apiOnline, setApiOnline] = useState(false)
  const [modal, setModal] = useState<'create' | 'edit' | 'import' | null>(null)
  const [editing, setEditing] = useState<Project | null>(null)
  const [form, setForm] = useState<ProjectInput>(blankProject)
  const [saving, setSaving] = useState(false)
  const [query, setQuery] = useState('')
  const [selectedProject, setSelectedProject] = useState<Project | null>(null)
  const [endpoints, setEndpoints] = useState<Endpoint[]>([])
  const [selectedEndpoint, setSelectedEndpoint] = useState<Endpoint | null>(null)
  const [specContent, setSpecContent] = useState('')
  const [specFileName, setSpecFileName] = useState('')
  const [specResult, setSpecResult] = useState<SpecificationImport | null>(null)
  const [testCases, setTestCases] = useState<TestCase[]>([])
  const [testRun, setTestRun] = useState<TestRun | null>(null)
  const [runningTests, setRunningTests] = useState(false)
  const [dashboardRefreshKey, setDashboardRefreshKey] = useState(0)
  const [defectStateFilter, setDefectStateFilter] = useState<'all' | 'open' | 'resolved'>('open')
  const [defectSeverityFilter, setDefectSeverityFilter] = useState<'all' | 'critical' | 'high' | 'medium' | 'low'>('all')
  const [defectConfidenceFilter, setDefectConfidenceFilter] = useState<'all' | 'confirmed' | 'suspected'>('all')
  const [view, setView] = useState<'dashboard' | 'projects' | 'runner' | 'defects' | 'reports' | 'agent'>('dashboard')
  const previousView = useRef(view)
  const [focusEvidence, setFocusEvidence] = useState<{ runId: number; resultId: number } | null>(null)

  const load = useCallback(async () => {
    setError('')
    setLoading(true)
    try {
      const [items, health] = await Promise.all([api.listProjects(), api.health()])
      setProjects(items)
      setApiOnline(health.status === 'ok')
    } catch (err) {
      setApiOnline(false)
      setError(err instanceof Error ? err.message : 'Could not connect to PROBE API')
    } finally {
      setLoading(false)
    }
  }, [])

  const handleScreenProjectChange = useCallback((project: Project) => setSelectedProject(project), [])
  const refreshDashboard = useCallback(() => setDashboardRefreshKey(key => key + 1), [])
  const openDefectEvidence = useCallback((defect: Defect) => {
    setSelectedProject(projects.find(project => project.id === defect.project_id) ?? null)
    setFocusEvidence({ runId: defect.test_run_id, resultId: defect.test_result_id })
    setView('runner')
  }, [projects])

  useEffect(() => { void load() }, [load])

  useEffect(() => {
    if (previousView.current === 'defects' && view === 'dashboard') {
      setDashboardRefreshKey(key => key + 1)
    }
    previousView.current = view
  }, [view])

  const openCreate = () => { setEditing(null); setForm(blankProject); setModal('create') }
  const openEdit = (project: Project) => {
    setEditing(project)
    setForm({ name: project.name, description: project.description, base_url: project.base_url ?? '' })
    setModal('edit')
  }

  const selectProject = async (project: Project) => {
    setSelectedProject(project)
    setSelectedEndpoint(null)
    setError('')
    try {
      const [endpointItems, cases] = await Promise.all([api.listEndpoints(project.id), api.listTests(project.id)])
      setEndpoints(endpointItems)
      setTestCases(cases)
      setTestRun(null)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Unable to load endpoints')
    }
  }

  const openImport = () => {
    setSpecContent('')
    setSpecFileName('')
    setSpecResult(null)
    setModal('import')
  }

  const importSpec = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault()
    if (!selectedProject) return
    setSaving(true)
    setError('')
    try {
      const result = await api.importSpecification(selectedProject.id, specContent, specFileName || undefined)
      setSpecResult(result)
      setEndpoints(await api.listEndpoints(selectedProject.id))
      setTestCases(await api.listTests(selectedProject.id))
      setDashboardRefreshKey(key => key + 1)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Unable to import specification')
    } finally {
      setSaving(false)
    }
  }

  const seedDemoTests = async () => {
    if (!selectedProject) return
    setError('')
    try {
      setTestCases(await api.seedDemoTests(selectedProject.id))
      setTestRun(null)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Unable to add demo defect checks')
    }
  }

  const approveTest = async (testCase: TestCase) => {
    const mutates = ['POST', 'PUT', 'PATCH', 'DELETE'].includes(testCase.method)
    const confirmMutation = mutates && window.confirm(`Approve ${testCase.method} ${testCase.endpoint}? This request may create, modify, or delete API data.`)
    if (mutates && !confirmMutation) return
    try {
      await api.approveTest(testCase.id, confirmMutation)
      if (selectedProject) setTestCases(await api.listTests(selectedProject.id))
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Unable to approve test')
    }
  }

  const runApprovedTests = async () => {
    if (!selectedProject) return
    const approvedIds = testCases.filter(item => item.approved && (!['POST', 'PUT', 'PATCH', 'DELETE'].includes(item.method) || item.mutation_confirmed)).map(item => item.id)
    if (!approvedIds.length) {
      setError('Approve at least one test before running.')
      return
    }
    setRunningTests(true)
    setError('')
    try {
      setTestRun(await api.runTests(selectedProject.id, approvedIds))
      setDashboardRefreshKey(key => key + 1)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Test run failed to start')
    } finally {
      setRunningTests(false)
    }
  }

  const readSpecFile = async (file?: File) => {
    if (!file) return
    if (file.size > 2 * 1024 * 1024) {
      setError('Specification file must be 2 MiB or smaller')
      return
    }
    setError('')
    setSpecFileName(file.name)
    setSpecContent(await file.text())
  }

  const save = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault()
    setSaving(true)
    setError('')
    const payload = { ...form, base_url: form.base_url?.trim() || null }
    try {
      if (modal === 'edit' && editing) await api.updateProject(editing.id, payload)
      else await api.createProject(payload)
      setModal(null)
      await load()
      setDashboardRefreshKey(key => key + 1)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Unable to save project')
    } finally {
      setSaving(false)
    }
  }

  const remove = async (project: Project) => {
    if (!window.confirm(`Delete “${project.name}”? This cannot be undone.`)) return
    try {
      await api.deleteProject(project.id)
      if (selectedProject?.id === project.id) {
        setSelectedProject(null)
        setEndpoints([])
        setTestCases([])
        setTestRun(null)
      }
      await load()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Unable to delete project')
    }
  }

  const filtered = projects.filter(project => `${project.name} ${project.description}`.toLowerCase().includes(query.toLowerCase()))

  return (
    <div className="app-shell">
      <aside className="sidebar">
        <div className="brand"><div className="brand-mark"><Braces size={19} strokeWidth={2.4} /></div><span>PROBE</span><span className="brand-tag">BETA</span></div>
        <div className="workspace-switch"><div className="workspace-avatar">P</div><div className="workspace-copy"><strong>Personal workspace</strong><small>Local instance</small></div><Command size={15} className="muted" /></div>
        <div className="nav-label">WORKSPACE</div>
        <nav className="nav-list">
          <button className={`nav-item ${view === 'dashboard' ? 'active' : ''}`} onClick={() => setView('dashboard')}><LayoutDashboard size={16} />Dashboard</button>
          <button className={`nav-item ${view === 'projects' ? 'active' : ''}`} onClick={() => setView('projects')}><FolderKanban size={16} />Projects<span className="nav-count">{projects.length}</span></button>
          <button className={`nav-item ${view === 'agent' ? 'active' : ''}`} onClick={() => setView('agent')}><Bot size={16} />AI Workspace</button>
          <a className="nav-item disabled" href="#endpoints" aria-disabled="true"><Boxes size={16} />API Explorer</a>
          <button className={`nav-item ${view === 'runner' ? 'active' : ''}`} onClick={() => setView('runner')}><Activity size={16} />Test Runner</button>
          <button className={`nav-item ${view === 'defects' ? 'active' : ''}`} onClick={() => setView('defects')}><Bug size={16} />Defect Reports</button>
          <button className={`nav-item ${view === 'reports' ? 'active' : ''}`} onClick={() => setView('reports')}><BarChart3 size={16} />Reports</button>
        </nav>
        <div className="nav-label section-spaced">PREFERENCES</div>
        <nav className="nav-list"><a className="nav-item disabled" href="#settings" aria-disabled="true"><Settings2 size={16} />Settings</a></nav>
        <div className="sidebar-bottom"><div className="security-note"><ShieldCheck size={15} /><span>Local-first by design</span></div><button className="nav-item help-button"><CircleHelp size={16} />Documentation</button><div className="profile"><div className="profile-avatar">K</div><div><strong>Developer</strong><small>Local workspace</small></div><Settings2 size={15} className="muted" /></div></div>
      </aside>

      <main className="main-content">
        <header className="topbar"><div className="breadcrumbs"><span>Workspace</span><span className="crumb-divider">/</span><strong>{view === 'dashboard' ? 'Dashboard' : view === 'runner' ? 'Test Runner' : view === 'defects' ? 'Defect Reports' : view === 'reports' ? 'Reports' : view === 'agent' ? 'AI Workspace' : 'Projects'}</strong></div><div className="topbar-right"><div className={`connection ${apiOnline ? 'online' : 'offline'}`}><span className="status-dot" />{apiOnline ? 'API connected' : 'API offline'}</div><button className="icon-button" title="Refresh projects" onClick={() => void load()}><Activity size={16} /></button></div></header>
        <div className="page-wrap">
          {view === 'dashboard' ? <DashboardScreen projects={projects} refreshKey={dashboardRefreshKey} onRefresh={refreshDashboard} onOpenRunner={project => { setSelectedProject(project); setFocusEvidence(null); setView('runner') }} onOpenDefects={filters => { setDefectStateFilter(filters.state ?? 'all'); setDefectSeverityFilter(filters.severity ?? 'all'); setDefectConfidenceFilter(filters.confirmation ?? 'all'); setView('defects') }} onCreateProject={openCreate} /> : view === 'agent' ? <AgentWorkspaceScreen projects={projects} initialProjectId={selectedProject?.id} onProjectChange={handleScreenProjectChange} onOpenRunner={project => { setSelectedProject(project); setView('runner') }} /> : view === 'runner' ? <TestRunnerScreen projects={projects} initialProjectId={selectedProject?.id} focusRunId={focusEvidence?.runId} focusResultId={focusEvidence?.resultId} onProjectChange={handleScreenProjectChange} onRunComplete={refreshDashboard} /> : view === 'defects' ? <DefectReportsScreen projects={projects} initialProjectId={selectedProject?.id} initialState={defectStateFilter} initialSeverity={defectSeverityFilter} initialConfirmation={defectConfidenceFilter} onProjectChange={handleScreenProjectChange} onOpenEvidence={openDefectEvidence} onDefectUpdate={refreshDashboard} onFilterChange={refreshDashboard} /> : view === 'reports' ? <ReportsScreen projects={projects} initialProjectId={selectedProject?.id} onProjectChange={handleScreenProjectChange} /> : <>
          <section className="page-heading"><div><div className="eyebrow">WORKSPACE OVERVIEW</div><h1>Projects</h1><p>Manage your API specifications and testing workspaces.</p></div><button className="primary-button" onClick={openCreate}><Plus size={16} />New project</button></section>
          {error && <div className="error-banner" role="alert"><span>{error}</span><button className="text-button" onClick={() => void load()}>Retry</button></div>}
          <section className="stats-grid" aria-label="Project summary"><div className="stat-card"><div className="stat-top"><span>Total projects</span><FolderKanban size={16} /></div><strong>{loading ? '—' : projects.length}</strong><small>In this workspace</small></div><div className="stat-card"><div className="stat-top"><span>Endpoints analyzed</span><Braces size={16} /></div><strong>—</strong><small>Import a spec to begin</small></div><div className="stat-card"><div className="stat-top"><span>Tests executed</span><Activity size={16} /></div><strong>—</strong><small>No runs recorded yet</small></div><div className="stat-card"><div className="stat-top"><span>Service status</span><ShieldCheck size={16} /></div><strong className={`service-value ${apiOnline ? 'good' : 'bad'}`}>{apiOnline ? 'Ready' : 'Offline'}</strong><small>{apiOnline ? 'Backend responding' : 'Start the backend API'}</small></div></section>
          {selectedProject && <section className="endpoints-section"><div className="section-heading endpoint-heading"><div><div className="eyebrow">API SPECIFICATION</div><h2>{selectedProject.name}<span className="endpoint-total">{endpoints.length} endpoints</span></h2><p>Operations and request/response metadata extracted from the latest import.</p></div><div className="table-actions"><button className="secondary-button" onClick={() => void selectProject(selectedProject)}><Activity size={14} />Refresh endpoints</button><button className="primary-button" onClick={openImport}><Upload size={14} />Import specification</button></div></div>
            {endpoints.length === 0 ? <div className="empty-state compact-empty"><div className="empty-icon"><FileCode2 size={20} /></div><strong>No specification imported</strong><p>Paste OpenAPI JSON/YAML or choose a local specification file.</p><button className="secondary-button" onClick={openImport}><Upload size={14} />Import a specification</button></div> : <div className="endpoint-browser"><div className="endpoint-list">{endpoints.map(endpoint => <button key={endpoint.id} className={`endpoint-row ${selectedEndpoint?.id === endpoint.id ? 'chosen' : ''}`} onClick={() => setSelectedEndpoint(endpoint)}><span className={`method-pill method-${endpoint.method.toLowerCase()}`}>{endpoint.method}</span><span className="endpoint-path"><strong>{endpoint.path}</strong><small>{endpoint.summary || endpoint.operation_id || 'No description'}</small></span><span className="endpoint-tags">{endpoint.tags.slice(0, 2).join(', ')}</span></button>)}</div>{selectedEndpoint && <div className="endpoint-detail"><div className="detail-title"><span className={`method-pill method-${selectedEndpoint.method.toLowerCase()}`}>{selectedEndpoint.method}</span><h3>{selectedEndpoint.path}</h3></div><p>{selectedEndpoint.summary || 'No summary provided in specification.'}</p>{selectedEndpoint.description && <p>{selectedEndpoint.description}</p>}<div className="detail-block"><strong>Parameters</strong>{selectedEndpoint.parameters.length ? <pre>{JSON.stringify(selectedEndpoint.parameters, null, 2)}</pre> : <small>None declared</small>}</div><div className="detail-block"><strong>Request body</strong>{selectedEndpoint.request_body ? <pre>{JSON.stringify(selectedEndpoint.request_body, null, 2)}</pre> : <small>None declared</small>}</div><div className="detail-block"><strong>Responses</strong><pre>{JSON.stringify(selectedEndpoint.responses, null, 2)}</pre></div><div className="detail-block"><strong>Security</strong><pre>{JSON.stringify(selectedEndpoint.security, null, 2)}</pre></div><EndpointDocumentationPanel endpointId={selectedEndpoint.id} onTestsGenerated={generated => setTestCases(current => [...current, ...generated.filter(item => !current.some(existing => existing.id === item.id))])} /></div>}</div>}
          </section>}
          {selectedProject && endpoints.length > 0 && <section className="runner-section"><div className="section-heading runner-heading"><div><div className="eyebrow">APPROVED TEST RUNNER</div><h2>Test cases <span className="endpoint-total">{testCases.filter(item => item.approved).length}/{testCases.length} approved</span></h2><p>Review first. Write methods require a separate confirmation before dispatch.</p></div><div className="table-actions"><button className="secondary-button" onClick={() => void seedDemoTests()}>Add demo defect checks</button><button className="primary-button" onClick={() => void runApprovedTests()} disabled={runningTests || !testCases.some(item => item.approved)}><Activity size={14} />{runningTests ? 'Running…' : 'Run approved'}</button></div></div>
            {testCases.length === 0 ? <div className="runner-empty"><p>No test cases yet. Seed the five documented demo defect checks to start the full workflow.</p><button className="secondary-button" onClick={() => void seedDemoTests()}>Add demo defect checks</button></div> : <div className="case-list">{testCases.map(testCase => <article className="case-row" key={testCase.id}><span className={`method-pill method-${testCase.method.toLowerCase()}`}>{testCase.method}</span><div className="case-copy"><strong>{testCase.name}</strong><small>{testCase.endpoint} · expected HTTP {testCase.expected_status} · {testCase.category}</small></div><span className={`approval-state ${testCase.approved ? 'approved' : 'pending'}`}>{testCase.approved ? testCase.mutation_confirmed ? 'Approved · write confirmed' : 'Approved' : 'Awaiting approval'}</span>{!testCase.approved && <button className="secondary-button compact-button" onClick={() => void approveTest(testCase)}>Approve</button>}</article>)}</div>}
            {testRun && <div className="run-summary"><div className="run-summary-top"><div><strong>Run #{testRun.id}</strong><small>{new Date(testRun.started_at).toLocaleString()}</small></div><div className="run-counts"><span className="pass-count">{testRun.passed} passed</span><span className="fail-count">{testRun.failed} failed</span>{testRun.errors > 0 && <span>{testRun.errors} errors</span>}<span>{testRun.average_response_ms.toFixed(1)} ms avg</span></div></div>{testRun.results.map(result => { const test = testCases.find(item => item.id === result.test_case_id); return <details className="result-detail" key={result.id}><summary><span className={`result-indicator ${result.status}`}>{result.status.toUpperCase()}</span><strong>{test?.name ?? `Test ${result.test_case_id}`}</strong><span>HTTP {result.actual_status ?? '—'} · {result.response_time_ms.toFixed(1)} ms</span></summary><p>{result.message}</p><div className="evidence-grid"><div><strong>Request</strong><pre>{JSON.stringify(result.request, null, 2)}</pre></div><div><strong>Response</strong><pre>{JSON.stringify({ headers: result.response_headers, body: result.response_body, schema_valid: result.schema_valid }, null, 2)}</pre></div></div></details> })}</div>}
          </section>}
          <section className="projects-section" id="projects"><div className="section-heading"><div><h2>Your projects</h2><p>Specifications and test activity, organized by project.</p></div><div className="table-actions"><label className="search-box"><Search size={15} /><input aria-label="Search projects" placeholder="Search projects..." value={query} onChange={e => setQuery(e.target.value)} /><kbd>⌘ K</kbd></label><button className="secondary-button" onClick={() => void load()}><Activity size={14} />Refresh</button></div></div>
            <div className="project-table"><div className="table-header"><span>PROJECT</span><span>BASE URL</span><span>LAST UPDATED</span><span /></div>
              {loading ? <div className="empty-state"><div className="loader" /><p>Loading projects…</p></div> : filtered.length === 0 ? <div className="empty-state"><div className="empty-icon"><FileCode2 size={20} /></div><strong>{projects.length ? 'No matching projects' : 'Your workspace is ready'}</strong><p>{projects.length ? 'Try a different search.' : 'Create a project to import an API specification and start exploring.'}</p>{projects.length === 0 && <button className="secondary-button" onClick={openCreate}><Plus size={14} />Create your first project</button>}</div> : filtered.map(project => <article className={`project-row ${selectedProject?.id === project.id ? 'selected-project' : ''}`} key={project.id}><button className="project-name-cell" onClick={() => void selectProject(project)}><div className="project-icon"><Braces size={17} /></div><span><strong>{project.name}</strong><small>{project.description || 'Select to inspect endpoints'}</small></span></button><span className="url-cell">{project.base_url || <i>Not configured</i>}</span><span className="date-cell">{new Date(project.updated_at).toLocaleDateString(undefined, { month: 'short', day: 'numeric', year: 'numeric' })}</span><div className="row-actions"><button className="icon-button" title="Edit project" onClick={() => openEdit(project)}><ArrowUpRight size={15} /></button><button className="icon-button danger-hover" title="Delete project" onClick={() => void remove(project)}><Trash2 size={15} /></button></div></article>)}</div>
          </section>
          </>}
          <footer className="page-footer"><span>PROBE <span className="footer-version">v0.1.0</span></span><span>Built for deliberate API testing</span></footer>
        </div>
      </main>

      {modal && <div className="modal-backdrop" role="presentation" onMouseDown={e => { if (e.target === e.currentTarget) setModal(null) }}><section className={`modal ${modal === 'import' ? 'import-modal' : ''}`} role="dialog" aria-modal="true" aria-labelledby="modal-title"><div className="modal-heading"><div><div className="eyebrow">{modal === 'import' ? 'SPECIFICATION IMPORT' : 'PROJECT SETTINGS'}</div><h2 id="modal-title">{modal === 'create' ? 'Create project' : modal === 'edit' ? 'Edit project' : `Import into ${selectedProject?.name ?? 'project'}`}</h2></div><button className="icon-button" onClick={() => setModal(null)} aria-label="Close"><X size={17} /></button></div>{modal === 'import' ? <form onSubmit={importSpec}><label className="field-label">OpenAPI or Swagger document <span className="optional">JSON or YAML · max 2 MiB</span><textarea className="spec-editor" required rows={13} placeholder={'Paste an OpenAPI 3.x or Swagger 2.0 document here…'} value={specContent} onChange={e => { setSpecContent(e.target.value); setSpecResult(null) }} /></label><label className="file-picker"><Upload size={15} /><span>{specFileName || 'Choose a local .json, .yaml, or .yml file'}</span><input type="file" accept=".json,.yaml,.yml,application/json,application/yaml,text/yaml" onChange={e => void readSpecFile(e.target.files?.[0])} /></label>{specResult && <div className="import-result"><strong>Imported {specResult.title} · {specResult.endpoint_count} endpoints</strong><small>{specResult.format}{specResult.warnings.length ? ` · ${specResult.warnings.length} note(s)` : ''}</small>{specResult.warnings.map(warning => <small key={warning}>{warning}</small>)}</div>}<div className="modal-actions"><button type="button" className="secondary-button" onClick={() => setModal(null)}>Close</button><button className="primary-button" type="submit" disabled={saving || !specContent.trim()}>{saving ? 'Importing…' : 'Import specification'}</button></div></form> : <form onSubmit={save}><label className="field-label">Project name<input autoFocus required minLength={1} maxLength={120} placeholder="e.g. Customer API" value={form.name} onChange={e => setForm({ ...form, name: e.target.value })} /></label><label className="field-label">Description <span className="optional">Optional</span><textarea rows={3} maxLength={5000} placeholder="What does this API do?" value={form.description} onChange={e => setForm({ ...form, description: e.target.value })} /></label><label className="field-label">API base URL <span className="optional">Optional</span><input type="url" placeholder="http://127.0.0.1:8001" value={form.base_url ?? ''} onChange={e => setForm({ ...form, base_url: e.target.value })} /><small className="field-help">Execution targets will be checked by the backend before requests run.</small></label><div className="modal-actions"><button type="button" className="secondary-button" onClick={() => setModal(null)}>Cancel</button><button className="primary-button" type="submit" disabled={saving}>{saving ? 'Saving…' : modal === 'create' ? 'Create project' : 'Save changes'}</button></div></form>}</section></div>}
    </div>
  )
}
