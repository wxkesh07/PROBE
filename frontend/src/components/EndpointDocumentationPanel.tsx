import { useEffect, useState } from 'react'
import { RefreshCw } from 'lucide-react'
import { api } from '../services/api'

export default function EndpointDocumentationPanel({ endpointId }: { endpointId: number }) {
  const [content, setContent] = useState<Record<string, unknown> | null>(null)
  const [busy, setBusy] = useState(false)
  const [message, setMessage] = useState('')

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

  return <div className="detail-block endpoint-ai-docs"><div className="endpoint-ai-heading"><strong>AI documentation</strong><button className="secondary-button compact-button" onClick={() => void generate()} disabled={busy}><RefreshCw size={12} />{busy ? 'Generating…' : content ? 'Regenerate' : 'Generate'}</button></div>{message && <small className="error-text">{message}</small>}{content ? <pre>{JSON.stringify(content, null, 2)}</pre> : <small>Generate specification-grounded endpoint guidance using the configured provider.</small>}</div>
}
