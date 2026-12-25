import { useEffect, useMemo, useState } from 'react'
import { Activity, BarChart3, Braces, CheckCircle2, Download, FileCode2, FileJson2, FileSpreadsheet, FileText } from 'lucide-react'
import { api } from '../services/api'
import type { Defect, Project, TestCase, TestRunSummary } from '../types'

type Props = { projects: Project[]; initialProjectId?: number; onProjectChange: (project: Project) => void }
type Format = 'json' | 'csv' | 'markdown' | 'html'

const formats: Array<{ value: Format; label: string; description: string; extension: string; Icon: typeof FileJson2 }> = [
  { value: 'json', label: 'JSON', description: 'Structured project, run, result, and defect data.', extension: '.json', Icon: FileJson2 },
  { value: 'csv', label: 'CSV', description: 'One row per executed case, ready for spreadsheet analysis.', extension: '.csv', Icon: FileSpreadsheet },
  { value: 'markdown', label: 'Markdown', description: 'Readable summary and test/defect tables.', extension: '.md', Icon: FileText },
  { value: 'html', label: 'Printable HTML', description: 'Standalone report with evidence sections and print styles.', extension: '.html', Icon: FileCode2 },
]

export default function ReportsScreen({ projects, initialProjectId, onProjectChange }: Props) {
  const [projectId, setProjectId] = useState<number | undefined>(initialProjectId ?? projects[0]?.id)
  const [runs, setRuns] = useState<TestRunSummary[]>([])
  const [cases, setCases] = useState<TestCase[]>([])
  const [defects, setDefects] = useState<Defect[]>([])
  const [runScope, setRunScope] = useState('all')
  const [loading, setLoading] = useState(false)
  const [downloading, setDownloading] = useState<Format | null>(null)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')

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
    setLoading(true)
    setError('')
    Promise.all([api.listRuns(projectId), api.listTests(projectId), api.listDefects(projectId)])
      .then(([runItems, caseItems, defectItems]) => {
        if (cancelled) return
        setRuns(runItems)
        setCases(caseItems)
        setDefects(defectItems)
        setRunScope('all')
      })
      .catch(cause => { if (!cancelled) setError(cause instanceof Error ? cause.message : 'Unable to load report data') })
      .finally(() => { if (!cancelled) setLoading(false) })
    return () => { cancelled = true }
  }, [projectId, projects, onProjectChange])

  const selectedRun = runScope === 'all' ? null : runs.find(run => run.id === Number(runScope)) ?? null
  const summary = useMemo(() => {
    const scopeRuns = selectedRun ? [selectedRun] : runs
    const executed = scopeRuns.reduce((sum, run) => sum + run.total, 0)
    const responseTotal = scopeRuns.reduce((sum, run) => sum + run.average_response_ms * run.total, 0)
    const relevantRunIds = new Set(scopeRuns.map(run => run.id))
    const scopeDefects = defects.filter(defect => relevantRunIds.has(defect.test_run_id))
    return {
      runs: scopeRuns.length,
      executed,
      passed: scopeRuns.reduce((sum, run) => sum + run.passed, 0),
      failed: scopeRuns.reduce((sum, run) => sum + run.failed, 0),
      errors: scopeRuns.reduce((sum, run) => sum + run.errors, 0),
      average: executed ? responseTotal / executed : 0,
      defects: selectedRun ? scopeDefects.length : defects.length,
    }
  }, [runs, defects, selectedRun])

  const download = async (format: Format) => {
    if (!projectId) return
    setDownloading(format)
    setError('')
    setNotice('')
    try {
      const exported = await api.downloadReport(projectId, format, selectedRun?.id)
      const url = URL.createObjectURL(exported.blob)
      const anchor = document.createElement('a')
      anchor.href = url
      anchor.download = exported.filename
      document.body.appendChild(anchor)
      anchor.click()
      anchor.remove()
      window.setTimeout(() => URL.revokeObjectURL(url), 0)
      setNotice(`${exported.filename} downloaded`)
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'Unable to export report')
    } finally {
      setDownloading(null)
    }
  }

  if (projects.length === 0) return <div className="screen-empty"><BarChart3 size={22} /><h2>No projects yet</h2><p>Create a project and import a specification before exporting reports.</p></div>

  return <div className="screen-page reports-screen">
    <header className="screen-heading"><div><div className="eyebrow">PERSISTED PROJECT DATA</div><h1>Reports</h1><p>Export real project history, test evidence, and defect records. Choose all history or one saved run.</p></div><div className="screen-actions"><select aria-label="Project" value={projectId} onChange={event => setProjectId(Number(event.target.value))}>{projects.map(project => <option key={project.id} value={project.id}>{project.name}</option>)}</select><select aria-label="Report scope" value={runScope} onChange={event => setRunScope(event.target.value)}><option value="all">All project history</option>{runs.map(run => <option key={run.id} value={run.id}>Run #{run.id} · {new Date(run.started_at).toLocaleString()}</option>)}</select></div></header>
    {error && <div className="error-banner" role="alert">{error}</div>}{notice && <div className="report-notice" role="status"><CheckCircle2 size={14} />{notice}</div>}
    <section className="runner-metrics report-metrics"><div><small>Runs in scope</small><strong>{loading ? '—' : summary.runs}</strong></div><div><small>Executed tests</small><strong>{loading ? '—' : summary.executed}</strong></div><div><small>Passed / failed / errors</small><strong>{loading ? '—' : `${summary.passed} / ${summary.failed} / ${summary.errors}`}</strong></div><div><small>Avg response time</small><strong>{loading ? '—' : `${summary.average.toFixed(1)} ms`}</strong></div></section>
    <section className="screen-panel export-panel"><div className="screen-panel-heading"><div><h2>Export report</h2><p>{selectedRun ? `Scope: persisted run #${selectedRun.id}` : 'Scope: all saved runs and project defects'}</p></div><span className="report-count"><BugCount count={summary.defects} />{summary.defects} defects</span></div><div className="export-grid">{formats.map(({ value, label, description, extension, Icon }) => <article className="export-card" key={value}><div className="export-icon"><Icon size={18} /></div><div className="export-copy"><h3>{label}</h3><p>{description}</p><small>Download {extension}</small></div><button className="secondary-button export-button" disabled={loading || downloading !== null} onClick={() => void download(value)}><Download size={13} />{downloading === value ? 'Building…' : 'Export'}</button></article>)}</div></section>
    <section className="screen-panel report-source-panel"><div className="screen-panel-heading"><div><h2>Included records</h2><p>Exports are assembled from SQLite when requested; no report data is fabricated.</p></div></div><div className="report-source-list"><div><Braces size={15} /><span><strong>{cases.length}</strong> test cases</span><small>Approval state, request plan, expected status, schema, and assertions</small></div><div><ActivityIcon /><span><strong>{runs.length}</strong> persisted runs</span><small>Saved response status, timing, schema validation, assertion results, and messages</small></div><div><FileCode2 size={15} /><span><strong>{defects.length}</strong> defect records</span><small>Severity, expected/actual behavior, recommendations, and evidence links</small></div></div></section>
    <p className="report-safety-note">Credential-shaped fields are redacted. Raw imported specification text is omitted; only its title, version, format, source filename, and endpoint count are included.</p>
  </div>
}

function BugCount({ count }: { count: number }) {
  return <span className="bug-count-dot" aria-hidden="true">{count > 0 ? '!' : '✓'}</span>
}

function ActivityIcon() {
  return <Activity size={15} />
}
