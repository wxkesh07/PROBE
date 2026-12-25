import { useState } from 'react'
import { Download, FileCode2, FileJson2, FileSpreadsheet, FileText } from 'lucide-react'
import { api } from '../services/api'

type Format = 'json' | 'csv' | 'markdown' | 'html'
const formats: Array<{ value: Format; label: string; Icon: typeof FileJson2 }> = [
  { value: 'json', label: 'JSON', Icon: FileJson2 },
  { value: 'csv', label: 'CSV', Icon: FileSpreadsheet },
  { value: 'markdown', label: 'Markdown', Icon: FileText },
  { value: 'html', label: 'Printable HTML', Icon: FileCode2 },
]

export default function ReportExportActions({ projectId, runId, scopeLabel }: { projectId?: number; runId?: number; scopeLabel: string }) {
  const [downloading, setDownloading] = useState<Format | null>(null)
  const [message, setMessage] = useState('')

  const download = async (format: Format) => {
    if (!projectId) return
    setDownloading(format)
    setMessage('')
    try {
      const report = await api.downloadReport(projectId, format, runId)
      const url = URL.createObjectURL(report.blob)
      const anchor = document.createElement('a')
      anchor.href = url
      anchor.download = report.filename
      document.body.appendChild(anchor)
      anchor.click()
      anchor.remove()
      window.setTimeout(() => URL.revokeObjectURL(url), 0)
      setMessage(`${report.filename} downloaded`)
    } catch (cause) {
      setMessage(cause instanceof Error ? cause.message : 'Unable to export report')
    } finally {
      setDownloading(null)
    }
  }

  return <div className="inline-report-export" aria-label="Report exports">
    <span>{scopeLabel}</span>
    {formats.map(({ value, label, Icon }) => <button key={value} className="secondary-button compact-button" title={`Export ${label}`} aria-label={`Export ${label}`} disabled={!projectId || downloading !== null} onClick={() => void download(value)}><Icon size={12} />{downloading === value ? 'Building…' : label}</button>)}
    {message && <span className="inline-export-message" role="status"><Download size={11} />{message}</span>}
  </div>
}
