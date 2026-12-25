import type { Defect, Endpoint, Project, ProjectInput, SpecificationImport, TestCase, TestRun, TestRunSummary } from '../types'

const apiBase = import.meta.env.VITE_API_BASE_URL ?? 'http://127.0.0.1:8000'

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`${apiBase}${path}`, {
    ...init,
    headers: { 'Content-Type': 'application/json', ...init?.headers },
  })
  if (!response.ok) {
    const body = await response.json().catch(() => null) as { detail?: unknown } | null
    const detail = typeof body?.detail === 'string' ? body.detail : `Request failed (${response.status})`
    throw new Error(detail)
  }
  if (response.status === 204) return undefined as T
  return response.json() as Promise<T>
}

export const api = {
  listProjects: () => request<Project[]>('/api/projects'),
  createProject: (input: ProjectInput) => request<Project>('/api/projects', { method: 'POST', body: JSON.stringify(input) }),
  updateProject: (id: number, input: Partial<ProjectInput>) => request<Project>(`/api/projects/${id}`, { method: 'PATCH', body: JSON.stringify(input) }),
  deleteProject: (id: number) => request<void>(`/api/projects/${id}`, { method: 'DELETE' }),
  health: () => request<{ status: string }>('/api/health'),
  listEndpoints: (projectId: number) => request<Endpoint[]>(`/api/projects/${projectId}/endpoints`),
  importSpecification: (projectId: number, content: string, sourceName?: string) => request<SpecificationImport>('/api/specifications/import', {
    method: 'POST',
    body: JSON.stringify({ project_id: projectId, content, source_name: sourceName ?? null }),
  }),
  listTests: (projectId: number) => request<TestCase[]>(`/api/projects/${projectId}/tests`),
  seedDemoTests: (projectId: number) => request<TestCase[]>(`/api/projects/${projectId}/tests/demo-defects`, { method: 'POST' }),
  approveTest: (testId: number, confirmMutation: boolean) => request<TestCase>(`/api/tests/${testId}/approve`, { method: 'POST', body: JSON.stringify({ confirm_mutation: confirmMutation }) }),
  runTests: (projectId: number, testCaseIds: number[]) => request<TestRun>('/api/test-runs', { method: 'POST', body: JSON.stringify({ project_id: projectId, test_case_ids: testCaseIds }) }),
  listRuns: (projectId: number) => request<TestRunSummary[]>(`/api/projects/${projectId}/test-runs`),
  getRun: (runId: number) => request<TestRun>(`/api/test-runs/${runId}`),
  getEndpointDocumentation: (endpointId: number) => request<{ id: number; endpoint_id: number; content: Record<string, unknown>; created_at: string; updated_at: string }>(`/api/endpoints/${endpointId}/documentation`),
  generateEndpointDocumentation: (endpointId: number) => request<{ id: number; endpoint_id: number; content: Record<string, unknown>; created_at: string; updated_at: string }>(`/api/endpoints/${endpointId}/documentation`, { method: 'POST' }),
  generateEndpointTests: (endpointId: number) => request<TestCase[]>(`/api/endpoints/${endpointId}/generate-tests`, { method: 'POST' }),
  startAgentSession: (projectId: number) => request<AgentSession>(`/api/agent/projects/${projectId}/sessions`, { method: 'POST' }),
  getAgentSession: (sessionId: number) => request<AgentSession>(`/api/agent/sessions/${sessionId}`),
  listDefects: (projectId: number, filters?: { severity?: string; state?: string; confirmed?: boolean }) => {
    const params = new URLSearchParams()
    if (filters?.severity) params.set('severity', filters.severity)
    if (filters?.state) params.set('state', filters.state)
    if (filters?.confirmed !== undefined) params.set('confirmed', String(filters.confirmed))
    const query = params.toString()
    return request<Defect[]>(`/api/projects/${projectId}/defects${query ? `?${query}` : ''}`)
  },
  updateDefect: (defectId: number, state: 'open' | 'resolved') => request<Defect>(`/api/defects/${defectId}`, { method: 'PATCH', body: JSON.stringify({ state }) }),
  downloadReport: async (projectId: number, format: 'json' | 'csv' | 'markdown' | 'html', runId?: number) => {
    const params = runId ? `?run_id=${runId}` : ''
    const response = await fetch(`${apiBase}/api/projects/${projectId}/reports/${format}${params}`)
    if (!response.ok) {
      const body = await response.json().catch(() => null) as { detail?: unknown } | null
      throw new Error(typeof body?.detail === 'string' ? body.detail : `Export failed (${response.status})`)
    }
    const disposition = response.headers.get('content-disposition') ?? ''
    const filename = disposition.match(/filename="?([^";]+)"?/i)?.[1] ?? `probe-report.${format}`
    return { blob: await response.blob(), filename }
  },
}

export type AgentSession = {
  id: number
  project_id: number
  state: string
  status: string
  error: string | null
  created_at: string
  updated_at: string
  logs: Array<{ id: number; state: string; status: string; summary: string; duration_ms: number | null; created_at: string }>
}
