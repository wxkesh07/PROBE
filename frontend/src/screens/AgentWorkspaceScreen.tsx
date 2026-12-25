import { useEffect, useState } from 'react'
import { Activity, ArrowUpRight, Bot, CircleAlert, Play, ShieldCheck } from 'lucide-react'
import { api, type AgentSession } from '../services/api'
import type { Project, TestCase } from '../types'

export default function AgentWorkspaceScreen({ projects, initialProjectId, onProjectChange, onOpenRunner }: { projects: Project[]; initialProjectId?: number; onProjectChange: (project: Project) => void; onOpenRunner: (project: Project) => void }) {
  const [projectId, setProjectId] = useState<number | undefined>(initialProjectId ?? projects[0]?.id)
  const [agent, setAgent] = useState<AgentSession | null>(null)
  const [cases, setCases] = useState<TestCase[]>([])
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')

  useEffect(() => { if (initialProjectId) setProjectId(initialProjectId) }, [initialProjectId])
  useEffect(() => { if (!projectId && projects[0]) setProjectId(projects[0].id) }, [projectId, projects])
  useEffect(() => { const project = projects.find(item => item.id === projectId); if (project) onProjectChange(project) }, [projectId, projects, onProjectChange])

  useEffect(() => {
    if (!agent || agent.status !== 'running') return
    let stopped = false
    const timer = window.setInterval(() => {
      api.getAgentSession(agent.id).then(current => {
        if (stopped) return
        setAgent(current)
        if (current.status !== 'running' && current.project_id) void api.listTests(current.project_id).then(setCases).catch(() => undefined)
      }).catch(cause => { if (!stopped) setError(cause instanceof Error ? cause.message : 'Unable to refresh agent session') })
    }, 1200)
    return () => { stopped = true; window.clearInterval(timer) }
  }, [agent?.id, agent?.status])

  const start = async () => {
    if (!projectId) return
    setBusy(true); setError(''); setAgent(null); setCases([])
    try { setAgent(await api.startAgentSession(projectId)) }
    catch (cause) { setError(cause instanceof Error ? cause.message : 'Unable to start agent session') }
    finally { setBusy(false) }
  }

  const project = projects.find(item => item.id === projectId)
  const pending = cases.filter(item => !item.approved)
  if (!projects.length) return <div className="screen-empty"><Bot size={22} /><h2>No projects yet</h2><p>Create a project and import a specification before running agent analysis.</p></div>

  return <div className="screen-page agent-workspace"><header className="screen-heading"><div><div className="eyebrow">CONTROLLED AGENT WORKFLOW</div><h1>AI Workspace</h1><p>Generate endpoint documentation and test proposals from an imported specification. Proposed requests wait for your approval.</p></div><div className="screen-actions"><select aria-label="Project" value={projectId} onChange={event => setProjectId(Number(event.target.value))}>{projects.map(item => <option value={item.id} key={item.id}>{item.name}</option>)}</select><button className="primary-button" onClick={() => void start()} disabled={busy || !projectId || !agent && !project}><Play size={14} />{busy ? 'Starting…' : 'Analyze project'}</button></div></header>
    {error && <div className="error-banner" role="alert"><CircleAlert size={14} />{error}</div>}
    <div className="agent-status-row"><div className="agent-state-icon"><Bot size={18} /></div><div className="agent-status-copy"><strong>{agent ? agent.status.replaceAll('_', ' ') : 'Ready to analyze'}</strong><small>{agent ? `Session #${agent.id} · ${agent.state.replaceAll('_', ' ')}` : 'Select a project with an imported API specification.'}</small></div><span className={`agent-status-pill ${agent?.status ?? 'idle'}`}>{agent?.status ?? 'idle'}</span></div>
    {agent?.error && <div className="error-banner"><span>{agent.error}</span></div>}
    <div className="agent-workspace-grid"><section className="screen-panel"><div className="screen-panel-heading"><div><h2>Activity timeline</h2><p>Persisted workflow actions and outcomes.</p></div><Activity size={15} /></div>{agent?.logs.length ? <div className="agent-timeline">{agent.logs.map(log => <article key={log.id} className="agent-log"><span className={`agent-log-mark ${log.status}`} /> <div><strong>{log.state.replaceAll('_', ' ')}</strong><p>{log.summary}</p></div><small>{log.duration_ms === null ? log.status : `${log.duration_ms.toFixed(1)} ms`}</small></article>)}</div> : <div className="screen-empty small-empty"><p>Agent actions will appear here after analysis starts.</p></div>}</section>
      <section className="screen-panel"><div className="screen-panel-heading"><div><h2>Review queue</h2><p>Generated test cases remain unapproved.</p></div><span className="report-count">{pending.length} pending</span></div>{pending.length ? <div className="agent-proposals">{pending.map(test => <article key={test.id}><div><span className={`method-pill method-${test.method.toLowerCase()}`}>{test.method}</span><code>{test.endpoint}</code></div><strong>{test.name}</strong><p>{test.description}</p><small>Expected HTTP {test.expected_status} · {test.category} · {test.priority}</small></article>)}</div> : <div className="screen-empty small-empty"><ShieldCheck size={18} /><p>{agent?.status === 'awaiting_approval' ? 'No new proposals were generated.' : 'Pending cases appear after an agent session completes.'}</p></div>}{agent?.status === 'awaiting_approval' && <button className="secondary-button agent-review-button" onClick={() => project && onOpenRunner(project)}>Review and approve in Test Runner <ArrowUpRight size={13} /></button>}</section></div>
  </div>
}
