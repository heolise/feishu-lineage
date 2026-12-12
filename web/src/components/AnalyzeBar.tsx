import { useState } from 'react'
import { analyzeSheet } from '../api'
import type { Analysis } from '../types'

export default function AnalyzeBar({
  onAnalyzed,
}: {
  onAnalyzed: (analysis: Analysis) => void
}) {
  const [url, setUrl] = useState('')
  const [sheets, setSheets] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')

  async function run() {
    if (!url.trim()) return
    setBusy(true)
    setError('')
    try {
      const analysis = await analyzeSheet(
        url.trim(),
        sheets.trim() || undefined,
      )
      onAnalyzed(analysis)
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err))
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="analyze-bar">
      <input
        value={url}
        onChange={(e) => setUrl(e.target.value)}
        placeholder="粘贴飞书表格链接，例如 https://xxx.feishu.cn/sheets/..."
        aria-label="飞书表格链接"
      />
      <input
        value={sheets}
        onChange={(e) => setSheets(e.target.value)}
        placeholder="指定 sheet（可选，逗号分隔）"
        aria-label="指定 sheet"
      />
      <button
        className="btn primary"
        onClick={run}
        disabled={busy || !url.trim()}
      >
        {busy ? '分析中…' : '分析'}
      </button>
      {error ? <span className="analyze-error">{error}</span> : null}
    </div>
  )
}
