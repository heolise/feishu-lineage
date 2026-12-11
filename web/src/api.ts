import type { Analysis, FormulaRequest, FormulaResponse } from './types'

function detailText(detail: unknown): string | undefined {
  if (detail == null) return undefined
  if (typeof detail === 'string') return detail
  if (Array.isArray(detail)) {
    return detail
      .map((item) => {
        if (typeof item === 'string') return item
        if (item && typeof item === 'object' && 'msg' in item) {
          return String((item as { msg?: unknown }).msg ?? item)
        }
        return JSON.stringify(item)
      })
      .join('；')
  }
  if (typeof detail === 'object' && 'msg' in (detail as object)) {
    return String((detail as { msg?: unknown }).msg ?? detail)
  }
  return String(detail)
}

export async function loadAnalysis(): Promise<Analysis> {
  const res = await fetch('/api/analysis')
  if (!res.ok) {
    const body = await res.json().catch(() => ({}))
    throw new Error(
      detailText(body.detail) || `加载分析数据失败：${res.status}`,
    )
  }
  return res.json()
}

export async function generateFormula(req: FormulaRequest): Promise<FormulaResponse> {
  const res = await fetch('/api/formula/generate', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(req),
  })
  const data = (await res.json().catch(() => ({
    ok: false,
    error: '后端返回的不是 JSON',
  }))) as FormulaResponse
  if (!res.ok) {
    data.ok = false
    data.error =
      data.error || detailText(data.detail) || `请求失败：${res.status}`
  }
  return data
}
