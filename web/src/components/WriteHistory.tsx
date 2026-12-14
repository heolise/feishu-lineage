import { useEffect, useState } from 'react'
import { loadWriteHistory, undoWrite } from '../api'
import type { WriteHistoryItem } from '../types'

function status(item: WriteHistoryItem): string {
  if (item.undone_at) return '已撤销'
  if (item.expired) return '已过期'
  return '可撤销'
}

export default function WriteHistory({
  open,
  onClose,
}: {
  open: boolean
  onClose: () => void
}) {
  const [items, setItems] = useState<WriteHistoryItem[]>([])
  const [loading, setLoading] = useState(false)
  const [undoing, setUndoing] = useState('')
  const [error, setError] = useState('')

  async function refresh() {
    setLoading(true)
    setError('')
    try {
      setItems(await loadWriteHistory())
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err))
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    if (open) void refresh()
  }, [open])

  async function undo(item: WriteHistoryItem) {
    setUndoing(item.plan_id)
    setError('')
    try {
      const result = await undoWrite(item.plan_id, item.token, true)
      if (!result.ok) {
        setError(result.error || '撤销失败')
      }
      await refresh()
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err))
    } finally {
      setUndoing('')
    }
  }

  if (!open) return null

  return (
    <div className="write-history-backdrop" onClick={onClose}>
      <div
        className="write-history"
        onClick={(event) => event.stopPropagation()}
      >
        <div className="write-history-head">
          <div>
            <div className="section-kicker">WRITE HISTORY</div>
            <h2>写入历史</h2>
          </div>
          <div className="write-history-actions">
            <button
              type="button"
              className="btn ghost btn-sm"
              onClick={refresh}
              disabled={loading}
            >
              {loading ? '刷新中…' : '刷新'}
            </button>
            <button
              type="button"
              className="btn ghost btn-sm"
              onClick={onClose}
            >
              关闭
            </button>
          </div>
        </div>

        {error ? <div className="write-error">{error}</div> : null}

        {items.length ? (
          <div className="write-history-list">
            {items.map((item) => (
              <div className="write-history-item" key={item.plan_id}>
                <div className="write-history-main">
                  <div className="write-history-target">
                    {item.target?.sheet}!{item.target?.column}{' '}
                    {item.target?.header || ''}
                  </div>
                  <div className="write-history-meta">
                    {item.start_row}–{item.end_row} · {item.count} 行 ·{' '}
                    {item.applied_at || ''}
                  </div>
                </div>
                <span
                  className={`write-history-status${
                    item.undone_at
                      ? ' undone'
                      : item.expired
                        ? ' expired'
                        : ' active'
                  }`}
                >
                  {status(item)}
                </span>
                <div className="write-history-actions">
                  {!item.undone_at && !item.expired ? (
                    <button
                      type="button"
                      className="btn ghost btn-sm"
                      onClick={() => undo(item)}
                      disabled={undoing === item.plan_id}
                    >
                      {undoing === item.plan_id ? '撤销中…' : '撤销'}
                    </button>
                  ) : null}
                  {!item.expired ? (
                    <>
                      <a
                        className="btn ghost btn-sm"
                        href={`/api/write/backup/${item.plan_id}?token=${encodeURIComponent(
                          item.token,
                        )}&format=csv`}
                        download
                      >
                        CSV
                      </a>
                      <a
                        className="btn ghost btn-sm"
                        href={`/api/write/backup/${item.plan_id}?token=${encodeURIComponent(
                          item.token,
                        )}&format=xlsx`}
                        download
                      >
                        Excel
                      </a>
                    </>
                  ) : null}
                </div>
              </div>
            ))}
          </div>
        ) : !loading ? (
          <div className="write-muted">暂无写入记录</div>
        ) : null}
      </div>
    </div>
  )
}
