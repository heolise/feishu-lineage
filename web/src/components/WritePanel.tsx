import { useState } from 'react'
import {
  applyWrite,
  backupWrite,
  checkWrite,
  loadWriteAudit,
  planWrite,
  undoWrite,
} from '../api'
import type {
  WriteApplyResult,
  WriteAuditEntry,
  WriteCheck,
  WritePlan,
} from '../types'

export default function WritePanel({
  target,
  formula,
  formulaRow,
}: {
  target: { sheet: string; column: string; name?: string }
  formula: string
  formulaRow: number
}) {
  const [open, setOpen] = useState(false)
  const [check, setCheck] = useState<WriteCheck | null>(null)
  const [checking, setChecking] = useState(false)
  const [startRow, setStartRow] = useState(formulaRow)
  const [endRow, setEndRow] = useState(formulaRow)
  const [newHeader, setNewHeader] = useState('')
  const [plan, setPlan] = useState<WritePlan | null>(null)
  const [confirmed, setConfirmed] = useState(false)
  const [confirmation, setConfirmation] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [result, setResult] = useState<WriteApplyResult | null>(null)
  const [undoBusy, setUndoBusy] = useState(false)
  const [undoMessage, setUndoMessage] = useState('')
  const [undone, setUndone] = useState(false)
  const [auditOpen, setAuditOpen] = useState(false)
  const [audit, setAudit] = useState<WriteAuditEntry[]>([])
  const expectedConfirmation = `${target.sheet}!${target.column}`

  async function toggle() {
    if (open) {
      setOpen(false)
      return
    }
    setOpen(true)
    setCheck(null)
    setPlan(null)
    setResult(null)
    setError('')
    setNewHeader('')
    setConfirmation('')
    setChecking(true)
    try {
      const value = await checkWrite(target)
      setCheck(value)
      setError(value.error || '')
      if (value.can_write) {
        setStartRow(value.data_start_row || formulaRow)
        setEndRow(value.data_end_row || formulaRow)
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err))
    } finally {
      setChecking(false)
    }
  }

  function resetPlan() {
    setPlan(null)
    setConfirmed(false)
    setConfirmation('')
    setResult(null)
  }

  async function preview() {
    if (!check?.can_write) return
    if (check.needs_header && !newHeader.trim()) return
    setBusy(true)
    setError('')
    resetPlan()
    try {
      const value = await planWrite({
        target,
        formula,
        formula_row: formulaRow,
        start_row: Number(startRow),
        end_row: Number(endRow),
        header: check.needs_header ? newHeader.trim() : undefined,
      })
      setPlan(value)
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err))
    } finally {
      setBusy(false)
    }
  }

  async function apply() {
    const expected = `${target.sheet}!${target.column}`
    if (!plan || !confirmed || confirmation.trim() !== expected) return
    setBusy(true)
    setError('')
    try {
      const value = await applyWrite(
        plan.plan_id,
        plan.token,
        true,
        confirmation.trim(),
      )
      setResult(value)
      if (!value.ok) {
        setError(value.error || '写入失败')
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err))
    } finally {
      setBusy(false)
    }
  }

  async function undo() {
    if (!plan || !result?.ok) return
    setUndoBusy(true)
    setUndoMessage('')
    try {
      const value = await undoWrite(plan.plan_id, plan.token, true)
      if (value.ok) {
        setUndone(true)
        setUndoMessage('已撤销本次写入')
      } else {
        setUndoMessage(value.error || '撤销失败')
      }
    } catch (err) {
      setUndoMessage(err instanceof Error ? err.message : String(err))
    } finally {
      setUndoBusy(false)
    }
  }

  async function downloadBackup() {
    if (!plan) return
    try {
      const value = await backupWrite(plan.plan_id, plan.token)
      const blob = new Blob([JSON.stringify(value, null, 2)], {
        type: 'application/json',
      })
      const url = URL.createObjectURL(blob)
      const anchor = document.createElement('a')
      anchor.href = url
      anchor.download = `write-backup-${plan.plan_id}.json`
      anchor.click()
      URL.revokeObjectURL(url)
    } catch (err) {
      setUndoMessage(err instanceof Error ? err.message : String(err))
    }
  }

  async function toggleAudit() {
    if (auditOpen) {
      setAuditOpen(false)
      return
    }
    setAuditOpen(true)
    try {
      setAudit(await loadWriteAudit(20))
    } catch (err) {
      setUndoMessage(err instanceof Error ? err.message : String(err))
    }
  }

  return (
    <div className="write-panel">
      <button
        type="button"
        className="btn ghost write-toggle"
        onClick={toggle}
      >
        {open ? '收起写入' : '写入飞书'}
      </button>

      {open ? (
        <div className="write-body">
          {checking ? <div className="write-muted">检查表头…</div> : null}

          {check && !check.can_write ? (
            <div className="write-error">{check.error || '目标列不可写入'}</div>
          ) : null}

          {check?.can_write ? (
            <>
              {check.needs_header ? (
                <div className="write-new-header">
                  <label>
                    新列表头
                    <input
                      value={newHeader}
                      onChange={(e) => {
                        setNewHeader(e.target.value)
                        resetPlan()
                      }}
                      placeholder="输入表头名称"
                    />
                  </label>
                  <span className="write-muted">
                    将写入第 {check.header_row} 行
                  </span>
                </div>
              ) : (
                <div className="write-meta">
                  表头：{check.header} · {check.sheet}!{check.column}
                </div>
              )}
              <div className="write-range">
                <label>
                  起始行
                  <input
                    type="number"
                    min={check.header_row + 1}
                    value={startRow}
                    onChange={(e) => {
                      setStartRow(Number(e.target.value))
                      resetPlan()
                    }}
                  />
                </label>
                <label>
                  结束行
                  <input
                    type="number"
                    min={check.header_row + 1}
                    value={endRow}
                    onChange={(e) => {
                      setEndRow(Number(e.target.value))
                      resetPlan()
                    }}
                  />
                </label>
                <button
                  type="button"
                  className="btn primary btn-sm"
                  onClick={preview}
                  disabled={
                    busy || (check.needs_header && !newHeader.trim())
                  }
                >
                  预览写入
                </button>
              </div>

              {plan ? (
                <div className="write-plan">
                  <div className="write-plan-summary">
                    {plan.target.sheet}!{plan.target.column} ·{' '}
                    {plan.range.start_row}–{plan.range.end_row} ·{' '}
                    {plan.range.count} 行
                  </div>
                  {plan.needs_header ? (
                    <div className="write-meta">
                      新建表头：{plan.target.header}
                    </div>
                  ) : null}
                  {plan.warnings.length ? (
                    <div className="write-warnings">
                      {plan.warnings.map((warning, index) => (
                        <div key={index}>{warning}</div>
                      ))}
                    </div>
                  ) : null}
                  <div className="write-samples">
                    {plan.samples.map((sample) => (
                      <div className="write-sample" key={sample.row}>
                        <span className="write-sample-row">
                          第 {sample.row} 行
                        </span>
                        <span className="write-sample-old">
                          {sample.old_formula || sample.old_value || '（空）'}
                        </span>
                        <span className="write-sample-arrow">→</span>
                        <code>{sample.new_formula}</code>
                      </div>
                    ))}
                  </div>
                  <label className="write-confirm-text">
                    输入 {expectedConfirmation} 确认
                    <input
                      value={confirmation}
                      onChange={(e) => setConfirmation(e.target.value)}
                      placeholder={expectedConfirmation}
                    />
                  </label>
                  <label className="write-confirm">
                    <input
                      type="checkbox"
                      checked={confirmed}
                      onChange={(e) => setConfirmed(e.target.checked)}
                    />
                    我确认覆盖以上范围
                  </label>
                  <button
                    type="button"
                    className="btn primary"
                    onClick={apply}
                    disabled={
                      !confirmed ||
                      confirmation.trim() !== expectedConfirmation ||
                      busy
                    }
                  >
                    {busy ? '写入中…' : '确认写入'}
                  </button>
                </div>
              ) : null}
            </>
          ) : null}

          {result ? (
            <div className={result.ok ? 'write-ok' : 'write-error'}>
              {result.ok
                ? `写入成功，回读通过（${result.count} 行）`
                : `写入失败：${result.error || '未知错误'}${
                    result.rolled_back ? '（已尝试回滚）' : ''
                  }`}
            </div>
          ) : null}
          {result?.ok ? (
            <div className="write-after">
              <div className="write-after-actions">
                <button
                  type="button"
                  className="btn ghost btn-sm"
                  onClick={undo}
                  disabled={undoBusy || undone}
                >
                  {undone ? '已撤销' : undoBusy ? '撤销中…' : '撤销本次写入'}
                </button>
                <button
                  type="button"
                  className="btn ghost btn-sm"
                  onClick={downloadBackup}
                >
                  下载备份
                </button>
                <button
                  type="button"
                  className="btn ghost btn-sm"
                  onClick={toggleAudit}
                >
                  {auditOpen ? '收起审计' : '查看审计'}
                </button>
              </div>
              {undoMessage ? (
                <div className="write-muted">{undoMessage}</div>
              ) : null}
              {auditOpen ? (
                <div className="write-audit">
                  {audit.length ? (
                    audit.map((entry, index) => (
                      <div key={`${entry.plan_id}-${index}`}>
                        {entry.at} · {entry.event} · {entry.sheet || ''}
                        {entry.column ? `!${entry.column}` : ''}
                        {entry.range ? ` · ${entry.range}` : ''}
                      </div>
                    ))
                  ) : (
                    <div className="write-muted">暂无审计记录</div>
                  )}
                </div>
              ) : null}
            </div>
          ) : null}
          {error && !result ? <div className="write-error">{error}</div> : null}
        </div>
      ) : null}
    </div>
  )
}
