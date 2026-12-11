import type { Analysis, FormulaRequest, FormulaResponse } from './types'

export async function loadAnalysis(): Promise<Analysis> {
  const res = await fetch('/api/analysis')
  if (!res.ok) {
    const body = await res.json().catch(() => ({}))
    throw new Error(body.detail || `加载分析数据失败：${res.status}`)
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
  if (!res.ok && !data.error) {
    data.ok = false
    data.error = `请求失败：${res.status}`
  }
  return data
}
