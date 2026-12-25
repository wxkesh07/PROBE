import { useEffect, useMemo, useState } from 'react'
import { Activity, ArrowUpRight, Braces, Bug, CircleAlert, FolderKanban, Play, RefreshCw, ShieldCheck } from 'lucide-react'
import { api } from '../services/api'
import type { Project, TestRunSummary } from '../types'

type DashboardRun = TestRunSummary & { project: Project }
type DefectFilters = { state?: 'all' | 'open' | 'resolved'; severity?: 'all' | 'critical' | 'high' | 'medium' | 'low'; confirmation?: 'all' | 'confirmed' | 'suspected' }
type Metrics = { endpoints: number; runs: DashboardRun[]; totalDefects: number; openDefects: number; resolvedDefects: number; severities: Record<'critical' | 'high' | 'medium' | 'low', number>; confirmedDefects: number; suspectedDefects: number }

export default function DashboardScreen({ projects, refreshKey, onRefresh, onOpenRunner, onOpenDefects, onCreateProject }: { projects: Project[]; refreshKey: number; onRefresh: () => void; onOpenRunner: (project: Project) => void; onOpenDefects: (filters: DefectFilters) => void; onCreateProject: () => void }) {
  const [metrics, setMetrics] = useState<Metrics>({ endpoints: 0, runs: [], totalDefects: 0, openDefects: 0, resolvedDefects: 0, severities: { critical: 0, high: 0, medium: 0, low: 0 }, confirmedDefects: 0, suspectedDefects: 0 })
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')

  useEffect(() => {
    let cancelled = false
    setLoading(true)
    setError('')
    Promise.all(projects.map(async project => {
      const [endpoints, runs, defects] = await Promise.all([api.listEndpoints(project.id), api.listRuns(project.id), api.listDefects(project.id)])
      return { project, endpoints: endpoints.length, runs: runs.map(run => ({ ...run, project })), defects, totalDefects: defects.length, openDefects: defects.filter(defect => defect.state === 'open').length, resolvedDefects: defects.filter(defect => defect.state === 'resolved').length }
    })).then(items => {
      if (cancelled) return
      const defects = items.flatMap(item => item.defects)
      setMetrics({ endpoints: items.reduce((sum, item) => sum + item.endpoints, 0), runs: items.flatMap(item => item.runs).sort((a, b) => b.started_at.localeCompare(a.started_at)), totalDefects: defects.length, openDefects: items.reduce((sum, item) => sum + item.openDefects, 0), resolvedDefects: items.reduce((sum, item) => sum + item.resolvedDefects, 0), severities: { critical: defects.filter(item => item.severity === 'critical').length, high: defects.filter(item => item.severity === 'high').length, medium: defects.filter(item => item.severity === 'medium').length, low: defects.filter(item => item.severity === 'low').length }, confirmedDefects: defects.filter(item => item.confirmed).length, suspectedDefects: defects.filter(item => !item.confirmed).length })
    }).catch(cause => { if (!cancelled) setError(cause instanceof Error ? cause.message : 'Unable to load dashboard metrics') })
      .finally(() => { if (!cancelled) setLoading(false) })
    return () => { cancelled = true }
  }, [projects, refreshKey])

  useEffect(() => {
    const timer = window.setInterval(onRefresh, 30_000)
    return () => window.clearInterval(timer)
  }, [onRefresh])

  const totals = useMemo(() => {
    const executed = metrics.runs.reduce((sum, run) => sum + run.total, 0)
    const passed = metrics.runs.reduce((sum, run) => sum + run.passed, 0)
    return { executed, passed, failed: metrics.runs.reduce((sum, run) => sum + run.failed, 0), errors: metrics.runs.reduce((sum, run) => sum + run.errors, 0), passRate: executed ? Math.round(passed / executed * 100) : null }
  }, [metrics.runs])

  const chartRuns = [...metrics.runs].slice(0, 8).reverse()
  const chartMax = Math.max(1, ...chartRuns.map(run => run.total))
  if (projects.length === 0 && !loading) return <div className="screen-empty dashboard-empty"><FolderKanban size={22} /><h2>Your workspace is ready</h2><p>Create a project to start importing APIs and measuring test activity.</p></div>

  return <div className="screen-page dashboard-screen">
    <header className="screen-heading"><div><div className="eyebrow">WORKSPACE OVERVIEW</div><h1>Dashboard</h1><p>Live totals from your projects, imported endpoints, and persisted test runs.</p></div><div className="screen-actions"><button className="secondary-button" onClick={onRefresh} disabled={loading}><RefreshCw size={13} className={loading ? 'refresh-spinning' : ''} />{loading ? 'Refreshing…' : 'Refresh metrics'}</button><button className="primary-button" onClick={onCreateProject}><FolderKanban size={14} />New project</button></div></header>
    {error && <div className="error-banner" role="alert"><CircleAlert size={14} />{error}</div>}
    <section className="runner-metrics dashboard-metrics"><div><small>Total projects</small><strong>{loading ? '—' : projects.length}</strong><span><FolderKanban size={13} /> saved locally</span></div><div><small>Endpoints analyzed</small><strong>{loading ? '—' : metrics.endpoints}</strong><span><Braces size={13} /> imported from specifications</span></div><div><small>Tests executed</small><strong>{loading ? '—' : totals.executed}</strong><span><Activity size={13} /> across {metrics.runs.length} persisted runs</span></div><div><small>Test pass rate</small><strong>{loading ? '—' : totals.passRate === null ? '—' : `${totals.passRate}%`}</strong><span><ShieldCheck size={13} /> {totals.passed} passed · {totals.failed + totals.errors} failed/errors</span></div><button className="dashboard-metric-link" onClick={() => onOpenDefects({ state: 'all' })}><small>Total defects</small><strong>{loading ? '—' : metrics.totalDefects}</strong><span><Bug size={13} /> persisted reports</span></button><button className="dashboard-metric-link" onClick={() => onOpenDefects({ state: 'open' })}><small>Open defects</small><strong>{loading ? '—' : metrics.openDefects}</strong><span><CircleAlert size={13} /> unresolved reports</span></button><button className="dashboard-metric-link" onClick={() => onOpenDefects({ state: 'resolved' })}><small>Resolved defects</small><strong>{loading ? '—' : metrics.resolvedDefects}</strong><span><ShieldCheck size={13} /> closed reports</span></button>{(['critical', 'high', 'medium', 'low'] as const).map(severity => <button className="dashboard-metric-link" key={severity} onClick={() => onOpenDefects({ state: 'all', severity })}><small>{severity[0].toUpperCase() + severity.slice(1)} severity</small><strong>{loading ? '—' : metrics.severities[severity]}</strong><span><Bug size={13} /> defects</span></button>)}<button className="dashboard-metric-link" onClick={() => onOpenDefects({ state: 'all', confirmation: 'confirmed' })}><small>Confirmed</small><strong>{loading ? '—' : metrics.confirmedDefects}</strong><span><ShieldCheck size={13} /> evidence backed</span></button><button className="dashboard-metric-link" onClick={() => onOpenDefects({ state: 'all', confirmation: 'suspected' })}><small>Suspected</small><strong>{loading ? '—' : metrics.suspectedDefects}</strong><span><CircleAlert size={13} /> needs review</span></button></section>
    <div className="dashboard-grid"><section className="screen-panel dashboard-chart"><div className="screen-panel-heading"><div><h2>Recent test executions</h2><p>Most recent persisted runs, grouped by run result.</p></div><span className="dashboard-legend"><i className="legend-pass" />Passed <i className="legend-fail" />Failed / errors</span></div>{chartRuns.length ? <div className="dashboard-bars">{chartRuns.map(run => <div className="dashboard-bar-group" key={run.id} title={`${run.project.name} · Run #${run.id}: ${run.passed} passed, ${run.failed} failed, ${run.errors} errors`}><div className="dashboard-bar-stack"><i className="bar-passed" style={{ height: `${run.passed / chartMax * 100}%` }} /><i className="bar-failed" style={{ height: `${(run.failed + run.errors) / chartMax * 100}%` }} /></div><small>#{run.id}</small><span>{run.project.name}</span></div>)}</div> : <div className="screen-empty small-empty"><Activity size={18} /><p>{loading ? 'Loading saved runs…' : 'No test runs have been recorded yet.'}</p></div>}<div className="dashboard-chart-foot"><span>{totals.passed} passed</span><span>{totals.failed} failed</span><span>{totals.errors} errors</span></div></section>
      <section className="screen-panel dashboard-activity"><div className="screen-panel-heading"><div><h2>Recent activity</h2><p>Latest saved test runs across projects.</p></div></div>{metrics.runs.length ? metrics.runs.slice(0, 6).map(run => <button className="dashboard-activity-row" key={run.id} onClick={() => onOpenRunner(run.project)}><span className={`activity-status ${run.failed || run.errors ? 'has-failure' : 'all-passed'}`}><Play size={12} /></span><span className="activity-copy"><strong>{run.project.name} · Run #{run.id}</strong><small>{new Date(run.started_at).toLocaleString()}</small></span><span className="activity-counts"><b>{run.passed} pass</b><i>{run.failed + run.errors} issue</i><small>{run.total} total</small></span><ArrowUpRight size={13} /></button>) : <div className="screen-empty small-empty"><p>{loading ? 'Loading activity…' : 'Run history will appear here after the first test execution.'}</p></div>}</section></div>
    <section className="screen-panel dashboard-projects"><div className="screen-panel-heading"><div><h2>Projects</h2><p>Project activity is derived from saved test runs.</p></div></div>{projects.length ? <div className="dashboard-project-list">{projects.map(project => { const projectRuns = metrics.runs.filter(run => run.project.id === project.id); const projectTests = projectRuns.reduce((sum, run) => sum + run.total, 0); return <button key={project.id} onClick={() => onOpenRunner(project)} aria-label={`Open Test Runner for ${project.name}`}><span className="dashboard-project-icon"><FolderKanban size={15} /></span><span><strong>{project.name}</strong><small>{project.description || project.base_url || 'No description'}</small></span><span className="project-metric"><b>{projectRuns.length}</b><small>runs</small></span><span className="project-metric"><b>{projectTests}</b><small>tests</small></span><ArrowUpRight size={14} /></button> })}</div> : <div className="screen-empty small-empty"><p>No projects created yet.</p></div>}</section>
  </div>
}
