import { Fragment, useEffect, useMemo, useRef, useState } from 'react'
import { loadAnalysis } from './api'
import type { Analysis, FieldRef } from './types'
import { ROLE_COLOR, sheetColor } from './theme'
import FieldPalette from './components/FieldPalette'
import RecipeLineage from './components/RecipeLineage'
import FormulaWorkbench, {
  type FormulaWorkbenchHandle,
} from './components/FormulaWorkbench'
import AnalyzeBar from './components/AnalyzeBar'
import FreshnessBar from './components/FreshnessBar'
import WriteHistory from './components/WriteHistory'
import { formatTimestamp } from './format'

export default function App() {
  const [analysis, setAnalysis] = useState<Analysis | null>(null)
  const [error, setError] = useState('')
  const [selectedFields, setSelectedFields] = useState<FieldRef[]>([])
  const [targetKeys, setTargetKeys] = useState<string[]>([])
  const [historyOpen, setHistoryOpen] = useState(false)
  const workbenchRef = useRef<FormulaWorkbenchHandle>(null)

  useEffect(() => {
    loadAnalysis()
      .then(setAnalysis)
      .catch((err) => setError(err instanceof Error ? err.message : String(err)))
  }, [])

  const selectedKeys = useMemo(
    () => new Set(selectedFields.map((f) => `${f.sheet}!${f.column}`)),
    [selectedFields],
  )

  const activeTargets = useMemo(() => {
    if (!analysis) return []
    return targetKeys
      .map((targetKey) => {
        const [sheetTitle, column] = targetKey.split('!')
        if (!sheetTitle || !column) return null
        const sheet = analysis.sheets.find((s) => s.title === sheetTitle)
        if (!sheet) return null
        const col = sheet.columns.find((c) => c.letter === column)
        return {
          sheet: sheet.title,
          column,
          name: col?.name || '',
        }
      })
      .filter(
        (
          target,
        ): target is {
          sheet: string
          column: string
          name: string
        } => target !== null,
      )
  }, [analysis, targetKeys])

  const orderedSheets = useMemo(() => {
    if (!analysis) return []
    return [...analysis.sheets].sort(
      (a, b) =>
        (a.cross_sheet_edges || []).length -
        (b.cross_sheet_edges || []).length,
    )
  }, [analysis])

  function pickField(field: FieldRef) {
    workbenchRef.current?.insertFieldToken(field)
  }

  function handleAnalyzed(next: Analysis) {
    setAnalysis(next)
    setError('')
    setSelectedFields([])
    setTargetKeys([])
  }

  function hasCross(from: string, to: string) {
    return (analysis?.global.sheet_edges || []).some(
      (e) =>
        e.from_sheet === from &&
        e.to_sheet === to &&
        e.from_sheet !== e.to_sheet,
    )
  }

  if (error) {
    return (
      <div className="page">
        <AnalyzeBar onAnalyzed={handleAnalyzed} />
        <div className="panel empty-state">
          <div className="section-kicker">CONNECTION ERROR</div>
          <h1>加载失败</h1>
          <p>{error}</p>
          <p className="muted">
            先确认 <code>feishu-lineage ui</code> 已启动，并且 analysis
            已生成；也可以在顶部粘贴飞书链接直接分析。
          </p>
        </div>
      </div>
    )
  }

  if (!analysis) {
    return (
      <div className="page">
        <div className="panel empty-state">
          <div className="section-kicker">LOADING</div>
          <h1>正在读取血缘数据…</h1>
        </div>
      </div>
    )
  }

  return (
    <div className="page">
      <header className="masthead">
        <div className="masthead-main">
          <div className="eyebrow">FEISHU / LINEAGE WORKBENCH</div>
          <h1>
            {analysis.spreadsheet.title || '飞书表格'}
            <span>数据血缘工作台</span>
          </h1>
          <p className="sub">
            {analysis.spreadsheet.url ? (
              <a
                href={analysis.spreadsheet.url}
                target="_blank"
                rel="noreferrer"
              >
                {analysis.spreadsheet.url}
              </a>
            ) : null}
            <span> · 分析时间 {formatTimestamp(analysis.generated_at)}</span>
          </p>
        </div>

        <div className="masthead-side">
          <button
            type="button"
            className="btn ghost btn-sm"
            onClick={() => setHistoryOpen(true)}
          >
            写入历史
          </button>
          <span className="stage-pill">本地运行</span>
        </div>
      </header>

      <FreshnessBar analysis={analysis} onAnalyzed={handleAnalyzed} />

      <AnalyzeBar onAnalyzed={handleAnalyzed} />

      <div className="insight-bar">
        <div className="insight-group">
          <span className="insight-kicker">颜色标注</span>
          <div className="legend-lg">
            <span className="legend-item">
              <i
                className="legend-dot"
                style={{ background: ROLE_COLOR.source }}
              />
              源数据
            </span>
            <span className="legend-item">
              <i
                className="legend-dot"
                style={{ background: ROLE_COLOR.formula }}
              />
              公式
            </span>
            <span className="legend-item">
              <i
                className="legend-dot"
                style={{ background: ROLE_COLOR.mixed }}
              />
              混合
            </span>
            <span className="legend-item">
              <i className="legend-edge" />
              跨 sheet
            </span>
          </div>
        </div>

        <span className="insight-divider" />

        <div className="insight-group">
          <span className="insight-kicker">工作表</span>
          <div className="sheet-list-lg">
            {orderedSheets.map((sheet, index) => (
              <Fragment key={sheet.title}>
                <span className="sheet-chip-lg">
                  <i
                    className="sheet-dot"
                    style={{ background: sheetColor(index) }}
                  />
                  {sheet.title}
                  <span className="sheet-count">
                    {sheet.columns.filter((c) => c.role !== 'empty').length} 列
                  </span>
                </span>
                {index < orderedSheets.length - 1 ? (
                  hasCross(sheet.title, orderedSheets[index + 1].title) ? (
                    <span className="sheet-flow-arrow">跨 sheet</span>
                  ) : (
                    <span className="sheet-flow-sep">·</span>
                  )
                ) : null}
              </Fragment>
            ))}
          </div>
        </div>
      </div>

      <div className="layout">
        <FieldPalette
          analysis={analysis}
          selected={selectedKeys}
          onPick={pickField}
        />

        <main className="main-col">
          <section className="panel graph-panel">
            <div className="panel-head graph-head">
              <div>
                <div className="section-kicker">LINEAGE RECIPES</div>
                <h2>血缘配方</h2>
              </div>
              {activeTargets.length ? (
                <div className="graph-target">
                  <span className="section-kicker">CURRENT TARGET</span>
                  <span
                    className="graph-target-pill"
                    title={activeTargets
                      .map((target) => `${target.sheet}!${target.column}`)
                      .join('、')}
                  >
                    {activeTargets.length === 1
                      ? `${activeTargets[0].sheet}!${activeTargets[0].column}${
                          activeTargets[0].name
                            ? ` ${activeTargets[0].name}`
                            : ''
                        }`
                      : `${activeTargets.length} 个目标`}
                  </span>
                </div>
              ) : null}
            </div>
            <RecipeLineage
              analysis={analysis}
              selected={selectedKeys}
              activeTargetKeys={new Set(targetKeys)}
            />
          </section>

          <FormulaWorkbench
            ref={workbenchRef}
            analysis={analysis}
            onFieldsChange={setSelectedFields}
            onTargetsChange={setTargetKeys}
          />
        </main>
      </div>

      <WriteHistory
        open={historyOpen}
        onClose={() => setHistoryOpen(false)}
      />
    </div>
  )
}
