import { Fragment } from 'react'
import type { Analysis, Column, Sheet } from '../types'
import { ROLE_COLOR, ROLE_LABEL, sheetColor } from '../theme'

type LookupEntry = {
  sheet: string
  column: Column
  color: string
}

function RecipeRow({
  sheetTitle,
  col,
  color,
  lookup,
  selected,
  activeTargetKeys,
}: {
  sheetTitle: string
  col: Column
  color: string
  lookup: Map<string, LookupEntry>
  selected: Set<string>
  activeTargetKeys: Set<string>
}) {
  const deps = col.dependencies || []
  const dynamic = (col.patterns || []).some((p) => p.dynamic)
  const pattern = (col.patterns || [])[0]
  const formula = pattern?.example_formula || pattern?.formula || ''
  const targetKey = `${sheetTitle}!${col.letter}`
  const isTarget = activeTargetKeys.has(targetKey)

  return (
    <div className="recipe-row">
      <div className="recipe-inputs">
        {deps.length ? (
          deps.map((dep) => {
            const ref = lookup.get(`${dep.sheet}!${dep.column}`)
            const cross = dep.sheet !== sheetTitle
            const key = `${dep.sheet}!${dep.column}`
            return (
              <span
                key={key}
                className={`recipe-chip${cross ? ' cross' : ''}${
                  selected.has(key) ? ' selected' : ''
                }`}
              >
                <i
                  className="recipe-dot"
                  style={{
                    background: ref
                      ? ROLE_COLOR[ref.column.role]
                      : '#94a3b8',
                  }}
                />
                {cross ? `${dep.sheet}!` : ''}
                {dep.column} {ref?.column.name || ''}
              </span>
            )
          })
        ) : (
          <span className="recipe-warning">
            {dynamic
              ? '⚠ INDIRECT 动态引用，无法静态追踪'
              : '未解析到依赖'}
          </span>
        )}
      </div>

      <span
        className={`recipe-arrow${deps.length ? '' : ' warning'}`}
        aria-hidden="true"
      />

      <span
        className={`recipe-target${
          selected.has(targetKey) ? ' selected' : ''
        }${isTarget ? ' target-active' : ''}`}
        style={{ borderColor: isTarget ? 'var(--accent)' : `${color}55` }}
      >
        <span className="recipe-target-name" style={{ color }}>
          {col.letter} {col.name}
        </span>
        {isTarget ? <span className="recipe-target-flag">目标</span> : null}
        <span className={`recipe-role ${col.role}`}>
          {ROLE_LABEL[col.role]}
        </span>
        {dynamic ? <span className="recipe-dynamic">动态</span> : null}
      </span>

      <span className="recipe-formula-wrap">
        {formula ? (
          <code className="recipe-formula" title={formula}>
            {formula}
          </code>
        ) : null}
        {(col.patterns || []).length > 1 ? (
          <span className="recipe-more">多种写法</span>
        ) : null}
      </span>
    </div>
  )
}

function Lane({
  sheet,
  color,
  lookup,
  selected,
  activeTargetKeys,
}: {
  sheet: Sheet
  color: string
  lookup: Map<string, LookupEntry>
  selected: Set<string>
  activeTargetKeys: Set<string>
}) {
  const cols = sheet.columns
    .filter((c) => c.role !== 'empty')
    .sort((a, b) => a.letter.localeCompare(b.letter))
  const sources = cols.filter((c) => c.role === 'source')
  const targets = cols.filter((c) => c.role !== 'source')

  return (
    <section className="recipe-lane" style={{ borderLeftColor: color }}>
      <div className="recipe-lane-head">
        <i className="recipe-lane-dot" style={{ background: color }} />
        <h3>{sheet.title}</h3>
        <span className="recipe-lane-count">{cols.length} 列</span>
      </div>

      <div className="recipe-sources">
        <span className="recipe-sources-label">源数据</span>
        <div className="recipe-source-chips">
          {sources.length ? (
            sources.map((col) => {
              const key = `${sheet.title}!${col.letter}`
              return (
                <span
                  key={key}
                  className={`recipe-chip${
                    selected.has(key) ? ' selected' : ''
                  }`}
                >
                  <i
                    className="recipe-dot"
                    style={{ background: ROLE_COLOR.source }}
                  />
                  {col.letter} {col.name}
                </span>
              )
            })
          ) : (
            <span className="muted">无源数据列</span>
          )}
        </div>
      </div>

      <div className="recipe-rows">
        {targets.length ? (
          targets.map((col) => (
            <RecipeRow
              key={col.letter}
              sheetTitle={sheet.title}
              col={col}
              color={color}
              lookup={lookup}
              selected={selected}
              activeTargetKeys={activeTargetKeys}
            />
          ))
        ) : (
          <div className="muted">没有公式列</div>
        )}
      </div>
    </section>
  )
}

export default function RecipeLineage({
  analysis,
  selected,
  activeTargetKeys,
}: {
  analysis: Analysis
  selected: Set<string>
  activeTargetKeys: Set<string>
}) {
  const orderedSheets = [...analysis.sheets].sort(
    (a, b) =>
      (a.cross_sheet_edges || []).length -
      (b.cross_sheet_edges || []).length,
  )
  const colorIndexOf = new Map(orderedSheets.map((s, i) => [s.title, i]))

  const lookup = new Map<string, LookupEntry>()
  for (const sheet of orderedSheets) {
    for (const col of sheet.columns) {
      lookup.set(`${sheet.title}!${col.letter}`, {
        sheet: sheet.title,
        column: col,
        color: sheetColor(colorIndexOf.get(sheet.title) ?? 0),
      })
    }
  }

  const hasCross = (from: string, to: string) =>
    (analysis.global.sheet_edges || []).some(
      (e) =>
        e.from_sheet === from &&
        e.to_sheet === to &&
        e.from_sheet !== e.to_sheet,
    )

  return (
    <div className="recipe-view">
      <div className="recipe-overview">
        {orderedSheets.map((sheet, index) => (
          <Fragment key={sheet.title}>
            <span className="recipe-sheet-chip">
              <i
                className="sheet-dot"
                style={{ background: sheetColor(index) }}
              />
              <span className="recipe-sheet-name">{sheet.title}</span>
              <span className="recipe-sheet-count">
                {sheet.columns.filter((c) => c.role !== 'empty').length} 列
              </span>
            </span>
            {index < orderedSheets.length - 1 ? (
              hasCross(sheet.title, orderedSheets[index + 1].title) ? (
                <span className="recipe-sheet-arrow">跨 sheet</span>
              ) : (
                <span className="recipe-sheet-sep">·</span>
              )
            ) : null}
          </Fragment>
        ))}
      </div>

      {orderedSheets.map((sheet, index) => (
        <Lane
          key={sheet.title}
          sheet={sheet}
          color={sheetColor(index)}
          lookup={lookup}
          selected={selected}
          activeTargetKeys={activeTargetKeys}
        />
      ))}
    </div>
  )
}
