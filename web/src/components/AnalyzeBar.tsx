import { useState } from 'react'
import { analyzeSheet, listSheets } from '../api'
import type { Analysis, SheetOption } from '../types'

export default function AnalyzeBar({
  onAnalyzed,
}: {
  onAnalyzed: (analysis: Analysis) => void
}) {
  const [url, setUrl] = useState('')
  const [available, setAvailable] = useState<SheetOption[]>([])
  const [selected, setSelected] = useState<Set<string>>(new Set())
  const [busy, setBusy] = useState(false)
  const [loadingSheets, setLoadingSheets] = useState(false)
  const [error, setError] = useState('')

  function changeUrl(value: string) {
    setUrl(value)
    if (available.length) {
      setAvailable([])
      setSelected(new Set())
    }
    setError('')
  }

  async function fetchSheets() {
    if (!url.trim()) return
    setLoadingSheets(true)
    setError('')
    try {
      const data = await listSheets(url.trim())
      setAvailable(data.sheets)
      setSelected(new Set(data.sheets.map((sheet) => sheet.title)))
    } catch (err) {
      setAvailable([])
      setSelected(new Set())
      setError(err instanceof Error ? err.message : String(err))
    } finally {
      setLoadingSheets(false)
    }
  }

  function toggle(title: string) {
    setSelected((prev) => {
      const next = new Set(prev)
      if (next.has(title)) next.delete(title)
      else next.add(title)
      return next
    })
  }

  async function run() {
    if (!url.trim()) return
    setBusy(true)
    setError('')
    try {
      const allTitles = available.map((sheet) => sheet.title)
      const chosen = allTitles.filter((title) => selected.has(title))
      const sheetArg =
        available.length > 0 &&
        chosen.length > 0 &&
        chosen.length < allTitles.length
          ? chosen.join(',')
          : undefined
      const analysis = await analyzeSheet(url.trim(), sheetArg)
      onAnalyzed(analysis)
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err))
    } finally {
      setBusy(false)
    }
  }

  return (
    <section className="data-source">
      <div className="data-source-copy">
        <div className="section-kicker">DATA SOURCE</div>
        <h2>选择飞书表格</h2>
      </div>

      <div className="data-source-form">
        <label className="data-source-field data-source-url">
          <span>飞书表格链接</span>
          <input
            type="url"
            value={url}
            onChange={(e) => changeUrl(e.target.value)}
            placeholder="https://xxx.feishu.cn/sheets/..."
            aria-label="飞书表格链接"
          />
        </label>
        <button
          type="button"
          className="btn ghost data-source-btn"
          onClick={fetchSheets}
          disabled={loadingSheets || !url.trim()}
        >
          {loadingSheets ? '获取中…' : '获取可选 sheet'}
        </button>
        <button
          type="button"
          className="btn primary data-source-btn"
          onClick={run}
          disabled={busy || !url.trim()}
        >
          {busy ? '分析中…' : '分析表格'}
        </button>

        {available.length ? (
          <div className="sheet-picker">
            <div className="sheet-picker-head">
              <span className="sheet-picker-title">可选 sheet</span>
              <span className="muted">
                {selected.size}/{available.length} 已选
              </span>
              <button
                type="button"
                className="link-btn"
                onClick={() =>
                  setSelected(new Set(available.map((sheet) => sheet.title)))
                }
              >
                全选
              </button>
              <button
                type="button"
                className="link-btn"
                onClick={() => setSelected(new Set())}
              >
                清空
              </button>
            </div>
            <div className="sheet-options">
              {available.map((sheet) => (
                <label
                  key={sheet.sheet_id || sheet.title}
                  className={`sheet-option${
                    selected.has(sheet.title) ? ' on' : ''
                  }`}
                >
                  <input
                    type="checkbox"
                    checked={selected.has(sheet.title)}
                    onChange={() => toggle(sheet.title)}
                  />
                  <span className="sheet-option-name">{sheet.title}</span>
                  {sheet.hidden ? (
                    <span className="sheet-option-tag">隐藏</span>
                  ) : null}
                  {sheet.row_count ? (
                    <span className="sheet-option-meta">
                      {sheet.row_count} 行
                    </span>
                  ) : null}
                </label>
              ))}
            </div>
          </div>
        ) : null}
      </div>

      {error ? <div className="data-source-error">{error}</div> : null}
    </section>
  )
}
