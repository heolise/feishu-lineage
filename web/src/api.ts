import type {
  Analysis,
  FormulaRequest,
  FormulaRequestCreated,
  FormulaRequestRecord,
  FreshnessResult,
  SheetListResponse,
  SheetPreviewData,
  WriteApplyResult,
  WriteAuditEntry,
  WriteCheck,
  WriteHistoryItem,
  WritePlan,
  WriteUndoResult,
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

export async function checkFreshness(): Promise<FreshnessResult> {
  const res = await fetch('/api/analysis/freshness', { cache: 'no-store' })
  const body = await res.json().catch(() => ({}))
  if (!res.ok) {
    throw new Error(detailText(body.detail) || `检查更新失败：${res.status}`)
  }
  return body as FreshnessResult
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

export async function loadPreview(sheet: string): Promise<SheetPreviewData> {
  const res = await fetch(`/api/preview?sheet=${encodeURIComponent(sheet)}`)
  const body = await res.json().catch(() => ({}))
  if (!res.ok) {
    throw new Error(detailText(body.detail) || `加载预览失败：${res.status}`)
  }
  return body as SheetPreviewData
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

export async function createFormulaRequestBatch(payload: {
  targets: { sheet: string; column: string; name?: string; row?: number }[]
  fields: FormulaRequest['fields']
  intent: string
  attachments?: FormulaRequest['attachments']
}): Promise<{
  ok: boolean
  batch_id: string
  context_id: string
  requests: {
    id: string
    status: string
    target: { sheet: string; column: string; name?: string; row?: number }
  }[]
}> {
  const res = await fetch('/api/formula/requests/batch', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  })
  const body = await res.json().catch(() => ({}))
  if (!res.ok) {
    throw new Error(detailText(body.detail) || `创建请求失败：${res.status}`)
  }
  return body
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

export async function checkWrite(target: {
  sheet: string
  column: string
  name?: string
}): Promise<WriteCheck> {
  const res = await fetch('/api/write/check', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ target }),
  })
  const body = await res.json().catch(() => ({}))
  if (!res.ok) {
    throw new Error(detailText(body.detail) || `检查写入失败：${res.status}`)
  }
  return body as WriteCheck
}

export async function planWrite(payload: {
  target: { sheet: string; column: string; name?: string }
  formula: string
  formula_row: number
  start_row: number
  end_row: number
  header?: string
}): Promise<WritePlan> {
  const res = await fetch('/api/write/plan', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  })
  const body = await res.json().catch(() => ({}))
  if (!res.ok) {
    throw new Error(detailText(body.detail) || `生成写入计划失败：${res.status}`)
  }
  return body as WritePlan
}

export async function applyWrite(
  planId: string,
  token: string,
  confirmed: boolean,
  confirmation: string,
): Promise<WriteApplyResult> {
  const res = await fetch('/api/write/apply', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      plan_id: planId,
      token,
      confirmed,
      confirmation,
    }),
  })
  const body = await res.json().catch(() => ({}))
  if (!res.ok) {
    throw new Error(detailText(body.detail) || `写入失败：${res.status}`)
  }
  return body as WriteApplyResult
}

export async function uploadAttachment(file: File): Promise<{
  id: string
  kind: 'image' | 'file'
  name: string
  mime?: string
  size?: number
  path?: string
  text?: string
  text_total_chars?: number
  text_truncated?: boolean
}> {
  const body = new FormData()
  body.append('file', file)
  const res = await fetch('/api/uploads', {
    method: 'POST',
    body,
  })
  const data = await res.json().catch(() => ({}))
  if (!res.ok) {
    throw new Error(detailText(data.detail) || `上传失败：${res.status}`)
  }
  return data
}


export async function undoWrite(
  planId: string,
  token: string,
  confirmed = true,
): Promise<WriteUndoResult> {
  const res = await fetch('/api/write/undo', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ plan_id: planId, token, confirmed }),
  })
  const body = await res.json().catch(() => ({}))
  if (!res.ok) {
    throw new Error(detailText(body.detail) || `撤销失败：${res.status}`)
  }
  return body as WriteUndoResult
}

export async function loadWriteAudit(limit = 20): Promise<WriteAuditEntry[]> {
  const res = await fetch(`/api/write/audit?limit=${limit}`, {
    cache: 'no-store',
  })
  const body = await res.json().catch(() => ({}))
  if (!res.ok) {
    throw new Error(detailText(body.detail) || `读取审计失败：${res.status}`)
  }
  return (body.entries || []) as WriteAuditEntry[]
}


export async function loadWriteHistory(
  limit = 50,
): Promise<WriteHistoryItem[]> {
  const res = await fetch(`/api/write/history?limit=${limit}`, {
    cache: 'no-store',
  })
  const body = await res.json().catch(() => ({}))
  if (!res.ok) {
    throw new Error(detailText(body.detail) || `读取写入历史失败：${res.status}`)
  }
  return (body.entries || []) as WriteHistoryItem[]
}
