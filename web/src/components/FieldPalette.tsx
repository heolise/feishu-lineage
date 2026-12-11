import type { Analysis, FieldRef, Role } from '../types'
import { ROLE_COLOR, ROLE_LABEL, sheetColor } from '../theme'

export default function FieldPalette({
  analysis,
  selected,
  onPick,
}: {
  analysis: Analysis
  selected: Set<string>
  onPick: (field: FieldRef) => void
}) {
  const sheets = [...analysis.sheets].sort(
    (a, b) =>
      (a.cross_sheet_edges || []).length -
      (b.cross_sheet_edges || []).length,
  )

  return (
    <aside className="panel palette">
      <div className="panel-head">
        <div className="section-kicker">FIELDS</div>
        <h2>字段库</h2>
        <p>点字段插入输入框并选中</p>
      </div>

      {sheets.map((sheet, sheetIndex) => {
        const cols = sheet.columns.filter((c) => c.role !== 'empty')
        return (
          <section key={sheet.title} className="palette-sheet">
            <div className="palette-sheet-title">
              <span className="palette-sheet-name">
                <i
                  className="sheet-dot"
                  style={{ background: sheetColor(sheetIndex) }}
                />
                {sheet.title}
              </span>
              <span className="muted">{cols.length} 列</span>
            </div>
            <div className="palette-fields">
              {cols.map((col) => {
                const key = `${sheet.title}!${col.letter}`
                const active = selected.has(key)
                return (
                  <button
                    key={key}
                    className={`field-btn${active ? ' on' : ''}`}
                    onClick={() =>
                      onPick({
                        sheet: sheet.title,
                        column: col.letter,
                        name: col.name,
                        role: col.role as Role,
                      })
                    }
                    title={`${sheet.title}!${col.letter} ${col.name}`}
                  >
                    <span
                      className="dot"
                      style={{ background: ROLE_COLOR[col.role as Role] }}
                    />
                    <span className="field-btn-letter">{col.letter}</span>
                    <span className="field-btn-name">{col.name}</span>
                    <span className="field-btn-role">
                      {ROLE_LABEL[col.role as Role]}
                    </span>
                  </button>
                )
              })}
            </div>
          </section>
        )
      })}
    </aside>
  )
}
