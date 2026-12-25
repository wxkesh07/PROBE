import { useEffect, useState } from 'react'
import { RefreshCw } from 'lucide-react'
import { api } from '../services/api'
import type { TestCase } from '../types'

export default function EndpointDocumentationPanel({ endpointId, onTestsGenerated }: { endpointId: number; onTestsGenerated: (cases: TestCase[]) => void }) {
  const [content, setContent] = useState<Record<string, unknown> | null>(null)
  const [busy, setBusy] = useState(false)
  const [message, setMessage] = useState('')
  const [planning, setPlanning] = useState(false)

  useEffect(() => {
    let active = true
    api.getEndpointDocumentation(endpointId).then(doc => { if (active) setContent(doc.content) }).catch(() => { if (active) setContent(null) })
    return () => { active = false }
  }, [endpointId])

  const generate = async () => {
    setBusy(true)
    setMessage('')
    try {
      const doc = await api.generateEndpointDocumentation(endpointId)
      setContent(doc.content)
    } catch (cause) {
      setMessage(cause instanceof Error ? cause.message : 'Documentation generation failed')
    } finally {
      setBusy(false)
    }
  }

  const generateTests = async () => {
    setPlanning(true)
    setMessage('')
    try {
      const cases = await api.generateEndpointTests(endpointId)
      onTestsGenerated(cases)
      setMessage(cases.length ? `${cases.length} test proposals added. Review and approve them in the test cases below.` : 'No new test proposals; matching cases may already exist.')
    } catch (cause) {
      setMessage(cause instanceof Error ? cause.message : 'Test generation failed')
    } finally {
      setPlanning(false)
    }
  }

  return <div className="detail-block endpoint-ai-docs"><div className="endpoint-ai-heading"><strong>AI documentation</strong><button className="secondary-button compact-button" onClick={() => void generate()} disabled={busy}><RefreshCw size={12} />{busy ? 'Generating…' : content ? 'Regenerate docs' : 'Generate docs'}</button></div>{message && <small className="endpoint-ai-message">{message}</small>}{content ? <pre>{JSON.stringify(content, null, 2)}</pre> : <small>Generate specification-grounded endpoint guidance using the configured provider.</small>}<div className="endpoint-ai-heading"><strong>Test proposals</strong><button className="secondary-button compact-button" onClick={() => void generateTests()} disabled={planning}><RefreshCw size={12} />{planning ? 'Planning…' : 'Generate tests'}</button></div><small>New proposals remain unapproved until reviewed in the test cases list.</small></div>
}
