export type Project = {
  id: number
  name: string
  description: string
  base_url: string | null
  created_at: string
  updated_at: string
}

export type ProjectInput = Pick<Project, 'name' | 'description' | 'base_url'>

export type Endpoint = {
  id: number
  project_id: number
  specification_id: number
  path: string
  method: string
  operation_id: string | null
  summary: string
  description: string
  tags: string[]
  parameters: Array<{ name: string; in: string; required: boolean; description: string; schema: Record<string, unknown>; example?: unknown }>
  request_body: Record<string, unknown> | null
  responses: Record<string, { description: string; headers: Record<string, unknown>; content: Record<string, unknown> }>
  security: Array<Record<string, unknown>>
  deprecated: boolean
}

export type SpecificationImport = {
  id: number
  project_id: number
  title: string
  api_version: string
  format: string
  source_name: string | null
  imported_at: string
  endpoint_count: number
  warnings: string[]
}

export type TestCase = {
  id: number
  project_id: number
  endpoint_id: number | null
  name: string
  description: string
  category: string
  method: string
  endpoint: string
  headers: Record<string, string>
  query_parameters: Record<string, string>
  request_body: unknown
  expected_status: number
  expected_schema: Record<string, unknown> | null
  assertions: Array<Record<string, unknown>>
  priority: string
  requires_approval: boolean
  approved: boolean
  mutation_confirmed: boolean
  created_at: string
  updated_at: string
}

export type TestResult = {
  id: number
  test_case_id: number
  status: 'passed' | 'failed' | 'error'
  expected_status: number
  actual_status: number | null
  response_time_ms: number
  request: Record<string, unknown>
  response_headers: Record<string, string>
  response_body: unknown
  schema_valid: boolean | null
  assertion_results: Array<Record<string, unknown>>
  message: string
  created_at: string
}

export type TestRun = {
  id: number
  project_id: number
  status: 'completed' | 'error'
  total: number
  passed: number
  failed: number
  errors: number
  average_response_ms: number
  started_at: string
  completed_at: string | null
  results: TestResult[]
}

export type TestRunSummary = Omit<TestRun, 'results'>

export type Defect = {
  id: number
  project_id: number
  test_case_id: number
  test_run_id: number
  test_result_id: number
  title: string
  severity: 'critical' | 'high' | 'medium' | 'low'
  state: 'open' | 'resolved'
  method: string
  endpoint: string
  expected_behavior: string
  actual_behavior: string
  summary: string
  reproduction_steps: string[]
  evidence: {
    request: Record<string, unknown>
    actual_status: number | null
    response_headers: Record<string, string>
    response_body: unknown
    response_time_ms: number
    schema_valid: boolean | null
    assertion_results: Array<Record<string, unknown>>
  }
  recommendation: string
  confidence: number
  confirmed: boolean
  created_at: string
  updated_at: string
}
