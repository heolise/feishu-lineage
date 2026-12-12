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

export default function App() {
  const [analysis, setAnalysis] = useState<Analysis | null>(null)
  const [error, setError] = useState('')
  const [selectedFields, setSelectedFields] = useState<FieldRef[]>([])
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
            先确认后端已启动（<code>python start_web.py</code>），并且{' '}
            <code>work/analysis.json</code> 已生成。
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
          <p className="muted">work/analysis.json</p>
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
            <span> · 分析时间 {analysis.generated_at}</span>
          </p>
        </div>

        <div className="masthead-side">
          <span className="stage-pill">阶段 2 · 本地运行</span>
        </div>
      </header>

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
                <p>一行一个公式列：左边是输入字段，右边是目标列；紫色 = 跨 sheet。</p>
              </div>
            </div>
            <RecipeLineage analysis={analysis} selected={selectedKeys} />
          </section>

          <FormulaWorkbench
            ref={workbenchRef}
            analysis={analysis}
            onFieldsChange={setSelectedFields}
          />
        </main>
      </div>

      <footer>
        本地工作台 · 公式由本机 Claude CLI 生成 · 不写回飞书
      </footer>
    </div>
  )
}
