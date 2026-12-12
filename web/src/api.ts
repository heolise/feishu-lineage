import type {
  Analysis,
  FormulaRequest,
  FormulaRequestCreated,
  FormulaRequestRecord,
  SheetListResponse,
} from './types'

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

export async function listSheets(url: string): Promise<SheetListResponse> {
  const res = await fetch('/api/sheets', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ url }),
  })
  const body = await res.json().catch(() => ({}))
  if (!res.ok) {
    throw new Error(detailText(body.detail) || `获取 sheet 失败：${res.status}`)
  }
  return body as SheetListResponse
}

export async function analyzeSheet(
  url: string,
  sheets?: string,
): Promise<Analysis> {
  const res = await fetch('/api/analyze', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ url, sheets: sheets || null }),
  })
  const body = await res.json().catch(() => ({}))
  if (!res.ok) {
    throw new Error(detailText(body.detail) || `分析失败：${res.status}`)
  }
  return body.analysis as Analysis
}

export async function createFormulaRequest(
  req: FormulaRequest,
): Promise<FormulaRequestCreated> {
  const res = await fetch('/api/formula/requests', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(req),
  })
  const body = await res.json().catch(() => ({}))
  if (!res.ok) {
    throw new Error(detailText(body.detail) || `创建请求失败：${res.status}`)
  }
  return body as FormulaRequestCreated
}

export async function getFormulaRequest(
  id: string,
): Promise<FormulaRequestRecord> {
  const res = await fetch(`/api/formula/requests/${id}`)
  const body = await res.json().catch(() => ({}))
  if (!res.ok) {
    throw new Error(detailText(body.detail) || `读取请求失败：${res.status}`)
  }
  return body as FormulaRequestRecord
}

export async function submitFormula(
  id: string,
  payload: {
    formula: string
    explanation?: string
    assumptions?: string[]
    warnings?: string[]
  },
): Promise<unknown> {
  const res = await fetch(`/api/formula/requests/${id}/submit`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  })
  const body = await res.json().catch(() => ({}))
  if (!res.ok) {
    throw new Error(detailText(body.detail) || `提交失败：${res.status}`)
  }
  return body
}
