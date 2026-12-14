import { useEffect, useState } from 'react'
import { analyzeSheet, checkFreshness } from '../api'
import { formatTimestamp } from '../format'
import type { Analysis, FreshnessResult } from '../types'

const STALE_AFTER_SECONDS = 6 * 60 * 60

function parseAge(generatedAt?: string): number | null {
  if (!generatedAt) return null
  const time = Date.parse(generatedAt)
  if (Number.isNaN(time)) return null
  return Math.max(0, Math.floor((Date.now() - time) / 1000))
}

function humanAge(seconds?: number | null): string {
  if (seconds == null) return '未知时间'
  if (seconds < 60) return '刚刚'
  const minutes = Math.floor(seconds / 60)
  if (minutes < 60) return `${minutes} 分钟前`
  const hours = Math.floor(minutes / 60)
  if (hours < 24) return `${hours} 小时前`
  return `${Math.floor(hours / 24)} 天前`
}

function checkedTime(value?: string): string {
  if (!value) return ''
  const time = new Date(value)
  if (Number.isNaN(time.getTime())) return ''
  return time.toLocaleTimeString('zh-CN', {
    hour: '2-digit',
    minute: '2-digit',
  })
}

export default function FreshnessBar({
  analysis,
  onAnalyzed,
}: {
  analysis: Analysis
  onAnalyzed: (next: Analysis) => void
}) {
  const [result, setResult] = useState<FreshnessResult | null>(null)
  const [checking, setChecking] = useState(false)
  const [reanalyzing, setReanalyzing] = useState(false)
  const [error, setError] = useState('')

  useEffect(() => {
    setResult(null)
    setError('')
    setChecking(false)
    setReanalyzing(false)
  }, [analysis.generated_at])

  const age = parseAge(analysis.generated_at)
  const stale = age != null && age > STALE_AFTER_SECONDS
  const busy = checking || reanalyzing

  async function runCheck() {
    setChecking(true)
    setError('')
    try {
      setResult(await checkFreshness())
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err))
    } finally {
      setChecking(false)
    }
  }

  async function reanalyze() {
    const url = analysis.spreadsheet.url
    if (!url) {
      setError('分析数据缺少表格链接，请在下方重新分析')
      return
    }
    setReanalyzing(true)
    setError('')
    try {
      const titles = analysis.sheets
        .map((sheet) => sheet.title)
        .filter(Boolean)
      const next = await analyzeSheet(url, titles.length ? titles.join(',') : undefined)
      onAnalyzed(next)
      setResult(null)
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err))
    } finally {
      setReanalyzing(false)
    }
  }

  const issues = result?.ok ? result.issues || [] : []
  const warnings = result?.ok ? result.warnings || [] : []

  let tone = stale ? 'warn' : 'calm'
  let title = `分析生成于 ${humanAge(age)}`
  let detail = '生成或修改表格后，建议先检查更新。检查只读取表头，不会改动表格。'

  if (checking) {
    tone = 'calm'
    title = '正在检查表结构…'
    detail = '只读取 sheet 和表头，不会修改表格。'
  } else if (result?.ok && result.changed) {
    tone = 'changed'
    title = '表结构已变化'
    detail = '分析结果可能不再准确，建议重新分析后再生成或写回公式。'
  } else if (result?.ok && warnings.length) {
    tone = 'warn'
    title = '部分 sheet 无法检查'
    detail = `检查于 ${checkedTime(result.checked_at)}，未发现表头变化；无法读取的部分见下方提示。`
  } else if (result?.ok) {
    tone = 'ok'
    title = '表结构与分析一致'
    detail = `检查于 ${checkedTime(result.checked_at)}。仅校验表头；数据内容变化仍需重新分析。`
  } else if (result && !result.ok) {
    tone = 'changed'
    title = '暂时无法检查'
    detail = result.error || '无法读取当前表格信息。'
  } else if (stale) {
    title = '分析可能已过期'
    detail = `分析生成于 ${humanAge(age)}，表格可能已经变化。先检查更新，或直接重新分析。`
  }

  return (
    <section className={`freshness ${tone}`}>
      <div className="freshness-main">
        <span className="freshness-dot" aria-hidden="true" />
        <div className="freshness-copy">
          <div className="freshness-title">
            <strong>{title}</strong>
            {result?.ok ? (
              <span className="freshness-meta">
                分析时间 {formatTimestamp(analysis.generated_at)}
              </span>
            ) : null}
          </div>
          <p>{detail}</p>
        </div>
      </div>

      <div className="freshness-actions">
        <button
          type="button"
          className="btn ghost btn-sm"
          onClick={runCheck}
          disabled={busy}
        >
          {checking ? '检查中…' : '检查更新'}
        </button>
        <button
          type="button"
          className="btn primary btn-sm"
          onClick={reanalyze}
          disabled={busy}
        >
          {reanalyzing ? '分析中…' : '重新分析'}
        </button>
      </div>

      {issues.length ? (
        <ul className="freshness-issues">
          {issues.map((issue, index) => (
            <li key={`${issue.sheet}-${issue.kind}-${index}`}>
              <span>{issue.sheet}</span>
              {issue.detail}
            </li>
          ))}
        </ul>
      ) : null}

      {warnings.length ? (
        <ul className="freshness-warnings">
          {warnings.map((warning, index) => (
            <li key={`${warning}-${index}`}>{warning}</li>
          ))}
        </ul>
      ) : null}

      {error ? <p className="freshness-error">{error}</p> : null}
    </section>
  )
}
