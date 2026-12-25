import { useEffect, useMemo, useState } from 'react'
import { ArrowUpRight, Bug, CheckCircle2, CircleDot, Filter, RotateCcw } from 'lucide-react'
import { api } from '../services/api'
import ReportExportActions from '../components/ReportExportActions'
import type { Defect, Project } from '../types'

type Props = {
  projects: Project[]
  initialProjectId?: number
  initialState?: 'all' | 'open' | 'resolved'
  initialSeverity?: 'all' | 'critical' | 'high' | 'medium' | 'low'
  initialConfirmation?: 'all' | 'confirmed' | 'suspected'
  onProjectChange: (project: Project) => void
  onOpenEvidence: (defect: Defect) => void
  onDefectUpdate?: () => void
  onFilterChange?: () => void
}

export default function DefectReportsScreen({ projects, initialProjectId, initialState, initialSeverity, initialConfirmation, onProjectChange, onOpenEvidence, onDefectUpdate, onFilterChange }: Props) {
  const [projectId, setProjectId] = useState<number | undefined>(initialProjectId ?? projects[0]?.id)
  const [defects, setDefects] = useState<Defect[]>([])
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')
  const [search, setSearch] = useState('')
  const [severity, setSeverity] = useState<string>(initialSeverity ?? 'all')
  const [state, setState] = useState<string>(initialState ?? 'open')
  const [confirmation, setConfirmation] = useState<string>(initialConfirmation ?? 'all')

  useEffect(() => {
    if (initialProjectId) setProjectId(initialProjectId)
  }, [initialProjectId])

  useEffect(() => {
    if (initialState) setState(initialState)
  }, [initialState])

  useEffect(() => {
    if (initialSeverity) setSeverity(initialSeverity)
  }, [initialSeverity])

  useEffect(() => {
    if (initialConfirmation) setConfirmation(initialConfirmation)
  }, [initialConfirmation])

  useEffect(() => {
    if (!projectId && projects[0]) setProjectId(projects[0].id)
  }, [projectId, projects])

  useEffect(() => {
    if (!projectId) return
    const project = projects.find(item => item.id === projectId)
    if (project) onProjectChange(project)
    let cancelled = false
    setLoading(true)
    setError('')
    api.listDefects(projectId, {
      severity: severity === 'all' ? undefined : severity,
      confirmed: confirmation === 'all' ? undefined : confirmation === 'confirmed',
    }).then(items => { if (!cancelled) setDefects(items) })
      .catch(cause => { if (!cancelled) setError(cause instanceof Error ? cause.message : 'Unable to load defect reports') })
      .finally(() => { if (!cancelled) setLoading(false) })
    return () => { cancelled = true }
  }, [projectId, projects, onProjectChange, severity, state, confirmation])

  const filtered = useMemo(() => defects.filter(defect => (state === 'all' || defect.state === state) && `${defect.title} ${defect.endpoint} ${defect.expected_behavior} ${defect.actual_behavior}`.toLowerCase().includes(search.toLowerCase())), [defects, search, state])

  const toggleState = async (defect: Defect) => {
    try {
      await api.updateDefect(defect.id, defect.state === 'open' ? 'resolved' : 'open')
      onDefectUpdate?.()
      if (projectId) setDefects(await api.listDefects(projectId, {
        severity: severity === 'all' ? undefined : severity,
        confirmed: confirmation === 'all' ? undefined : confirmation === 'confirmed',
      }))
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'Unable to update defect state')
    }
  }

  if (projects.length === 0) return <div className="screen-empty"><Bug size={22} /><h2>No projects yet</h2><p>Defect reports are created from failed test evidence in a project.</p></div>

  return <div className="screen-page">
    <header className="screen-heading"><div><div className="eyebrow">EVIDENCE-BASED FINDINGS</div><h1>Defect Reports</h1><p>Confirmed failures created from persisted test results. Each report links to its exact request and response evidence.</p></div><div className="screen-actions"><select aria-label="Project" value={projectId} onChange={event => setProjectId(Number(event.target.value))}>{projects.map(project => <option key={project.id} value={project.id}>{project.name}</option>)}</select></div></header>
    <ReportExportActions projectId={projectId} scopeLabel="Export all project history and defects" />
    {error && <div className="error-banner" role="alert">{error}</div>}
    <section className="runner-metrics defect-metrics"><div><small>Visible reports</small><strong>{filtered.length}</strong></div><div><small>Confirmed</small><strong>{defects.filter(item => item.confirmed).length}</strong></div><div><small>Open</small><strong>{defects.filter(item => item.state === 'open').length}</strong></div><div><small>Resolved</small><strong>{defects.filter(item => item.state === 'resolved').length}</strong></div></section>
    <section className="screen-panel"><div className="screen-panel-heading"><div><h2>Findings</h2><p>Severity, lifecycle state, and confidence filters use persisted defect records.</p></div><Filter size={16} className="filter-icon" /></div><div className="filter-bar defect-filter-bar"><input placeholder="Search title, endpoint, or evidence summary" aria-label="Search defects" value={search} onChange={event => { setSearch(event.target.value); onFilterChange?.() }} /><select aria-label="Filter severity" value={severity} onChange={event => { setSeverity(event.target.value); onFilterChange?.() }}><option value="all">All severities</option><option value="critical">Critical</option><option value="high">High</option><option value="medium">Medium</option><option value="low">Low</option></select><select aria-label="Filter state" value={state} onChange={event => { setState(event.target.value); onFilterChange?.() }}><option value="all">Open and resolved</option><option value="open">Open</option><option value="resolved">Resolved</option></select><select aria-label="Filter confidence" value={confirmation} onChange={event => { setConfirmation(event.target.value); onFilterChange?.() }}><option value="all">Confirmed and suspected</option><option value="confirmed">Confirmed only</option><option value="suspected">Suspected only</option></select></div>
      {loading ? <div className="screen-empty small-empty"><div className="loader" /><p>Loading persisted defect reports…</p></div> : filtered.length === 0 ? <div className="screen-empty"><CheckCircle2 size={22} /><h2>No matching defects</h2><p>{defects.length ? 'Try adjusting the filters.' : 'Run approved tests to create evidence-backed defect reports.'}</p></div> : <div className="defect-list">{filtered.map(defect => <article className={`defect-card severity-${defect.severity}`} key={defect.id}><header className="defect-card-heading"><div className="defect-title-group"><span className={`severity-pill ${defect.severity}`}>{defect.severity}</span><div><h3>{defect.title}</h3><div className="defect-endpoint"><span className={`method-pill method-${defect.method.toLowerCase()}`}>{defect.method}</span><code>{defect.endpoint}</code></div></div></div><div className="defect-meta"><span className={`defect-state ${defect.state}`}>{defect.state === 'open' ? <CircleDot size={12} /> : <CheckCircle2 size={12} />}{defect.state}</span><span>{defect.confirmed ? 'Confirmed' : 'Suspected'} · {Math.round(defect.confidence * 100)}% confidence</span></div></header><div className="defect-comparison"><div><small>EXPECTED</small><p>{defect.expected_behavior}</p></div><div><small>ACTUAL</small><p>{defect.actual_behavior}</p></div></div><p className="defect-recommendation"><strong>Suggested action</strong>{defect.recommendation}</p><div className="defect-evidence-line"><span>Run #{defect.test_run_id} · Result #{defect.test_result_id}</span><span>HTTP {defect.evidence.actual_status ?? 'No response'} · {defect.evidence.response_time_ms.toFixed(1)} ms · schema {defect.evidence.schema_valid === null ? 'not checked' : defect.evidence.schema_valid ? 'valid' : 'invalid'}</span></div><footer className="defect-card-actions"><button className="secondary-button compact-button" onClick={() => onOpenEvidence(defect)}><ArrowUpRight size={13} />Open test evidence</button><button className="text-button state-action" onClick={() => void toggleState(defect)}>{defect.state === 'open' ? 'Mark resolved' : <><RotateCcw size={12} />Reopen</>}</button></footer></article>)}</div>}
    </section>
  </div>
}
