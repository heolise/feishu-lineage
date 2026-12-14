import { Fragment, useEffect, useState } from 'react'
import { loadPreview } from '../api'
import type { SheetPreviewData } from '../types'

const ROW_LABEL: Record<string, string> = {
  title: '标题',
  subtitle: '副标题',
  header: '表头',
  data: '数据',
  total: '合计',
  note: '备注',
  empty: '空行',
}

export default function SheetPreview({ sheetTitle }: { sheetTitle: string }) {
  const [data, setData] = useState<SheetPreviewData | null>(null)
  const [error, setError] = useState('')

  useEffect(() => {
    if (!sheetTitle) {
      setData(null)
      return
    }
    let cancelled = false
    setError('')
    loadPreview(sheetTitle)
      .then((value) => {
        if (!cancelled) setData(value)
      })
      .catch((err) => {
        if (!cancelled) {
          setData(null)
          setError(err instanceof Error ? err.message : String(err))
        }
      })
    return () => {
      cancelled = true
    }
  }, [sheetTitle])

  if (error) return null
  if (!data) return null

  const columns = data.columns
  const range =
    data.data_start_row && data.data_end_row
      ? `数据 ${data.data_start_row}–${data.data_end_row}`
      : '没有识别到数据行'
  const headCount = data.head_count || 0

  return (
    <div className="sheet-preview">
      <div className="sheet-preview-head">
        <div>
          <div className="section-kicker">SHEET PREVIEW</div>
          <h3>数据预览</h3>
        </div>
        <div className="sheet-preview-meta">
          <span>表头第 {data.header_row} 行</span>
          <span>{range}</span>
          <span>
            显示 {data.rows.length} / 共 {data.row_count} 行
          </span>
        </div>
      </div>
      <div className="sheet-preview-scroll">
        <table>
          <thead>
            <tr>
              <th>行</th>
              <th>类型</th>
              {columns.map((column) => (
                <th key={column.letter}>
                  {column.letter} {column.name}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {data.rows.map((row, rowIndex) => (
              <Fragment key={row.row}>
                {data.omitted && headCount > 0 && rowIndex === headCount ? (
                  <tr className="preview-gap-row">
                    <td colSpan={columns.length + 2}>
                      中间省略 {data.omitted} 行
                    </td>
                  </tr>
                ) : null}
                <tr className={`preview-row ${row.type}`}>
                  <td className="preview-row-num">{row.row}</td>
                  <td>
                    <span className={`preview-type ${row.type}`}>
                      {ROW_LABEL[row.type] || row.type}
                    </span>
                  </td>
                  {columns.map((column, index) => {
                    const cell = row.cells[index]
                    const text = cell?.formula || cell?.value || ''
                    return (
                      <td key={column.letter} title={text}>
                        {text}
                      </td>
                    )
                  })}
                </tr>
              </Fragment>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  )
}
