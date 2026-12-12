import {
  forwardRef,
  useEffect,
  useImperativeHandle,
  useMemo,
  useRef,
  useState,
} from 'react'
import type { ClipboardEvent, MouseEvent } from 'react'
import { createFormulaRequest, getFormulaRequest } from '../api'
import type {
  Analysis,
  FieldRef,
  FormulaRequest,
  FormulaResponse,
  Role,
} from '../types'
import { ROLE_COLOR, ROLE_LABEL } from '../theme'
import { serializeNode, tokenFor } from '../intent'

export interface FormulaWorkbenchHandle {
  insertFieldToken: (field: FieldRef) => void
}

const FormulaWorkbench = forwardRef<
  FormulaWorkbenchHandle,
  {
    analysis: Analysis
    onFieldsChange: (fields: FieldRef[]) => void
  }
>(function FormulaWorkbench({ analysis, onFieldsChange }, ref) {
  const sheets = useMemo(
    () =>
      [...analysis.sheets].sort(
        (a, b) =>
          (a.cross_sheet_edges || []).length -
          (b.cross_sheet_edges || []).length,
      ),
    [analysis],
  )

  const options = useMemo(
    () =>
      sheets.flatMap((sheet) =>
        sheet.columns
          .filter((c) => c.role !== 'empty')
          .map((col) => ({
            key: `${sheet.title}!${col.letter}`,
            sheet: sheet.title,
            column: col.letter,
            name: col.name,
            role: col.role as Role,
          })),
      ),
    [sheets],
  )

  const [targetKey, setTargetKey] = useState('')
  const [row, setRow] = useState(2)
  const [intent, setIntent] = useState('')
  const [fields, setFields] = useState<FieldRef[]>([])
  const [result, setResult] = useState<FormulaResponse | null>(null)
  const [loading, setLoading] = useState(false)
  const [copied, setCopied] = useState('')
  const [requestId, setRequestId] = useState('')
  const [pendingPrompt, setPendingPrompt] = useState('')

  const editorRef = useRef<HTMLDivElement>(null)
  const savedRange = useRef<Range | null>(null)
  const targetSheetRef = useRef<string | undefined>(undefined)
  const onFieldsChangeRef = useRef(onFieldsChange)
  onFieldsChangeRef.current = onFieldsChange
  const lastFieldsKey = useRef('')

  useEffect(() => {
    if (targetKey) return
    const preferred =
      options.find((o) => o.role === 'formula' || o.role === 'mixed') ||
      options[0]
    if (preferred) setTargetKey(preferred.key)
  }, [options, targetKey])

  useEffect(() => {
    if (!requestId) return
    let cancelled = false
    const started = Date.now()
    const timer = window.setInterval(async () => {
      try {
        const record = await getFormulaRequest(requestId)
        if (cancelled) return
        if (record.status === 'completed') {
          setResult({
            ok: true,
            formula: record.formula,
            explanation: record.explanation,
            assumptions: record.assumptions,
            warnings: record.warnings,
            prompt: record.prompt || pendingPrompt,
          })
          setLoading(false)
          window.clearInterval(timer)
        } else if (record.status === 'invalid') {
          setResult({
            ok: false,
            error:
              (record.errors?.length
                ? record.errors.join('；')
                : record.error) || '公式校验失败',
            formula: record.formula,
            warnings: record.warnings,
            prompt: record.prompt || pendingPrompt,
          })
          setLoading(false)
          window.clearInterval(timer)
        } else if (Date.now() - started > 180000) {
          setResult({
            ok: false,
            error:
              '等待 Agent 超时。请确认 MCP server 已连接，或复制请求手动处理。',
            prompt: record.prompt || pendingPrompt,
          })
          setLoading(false)
          window.clearInterval(timer)
        }
      } catch (err) {
        if (cancelled) return
        setResult({
          ok: false,
          error: err instanceof Error ? err.message : String(err),
        })
        setLoading(false)
        window.clearInterval(timer)
      }
    }, 1000)
    return () => {
      cancelled = true
      window.clearInterval(timer)
    }
  }, [requestId, pendingPrompt])

  const target = options.find((o) => o.key === targetKey)
  targetSheetRef.current = target?.sheet

  function syncEditor() {
    const editor = editorRef.current
    if (!editor) return

    const text = serializeNode(editor)
      .replace(/\n{3,}/g, '\n\n')
      .trim()
    setIntent(text)

    const seen = new Set<string>()
    const next: FieldRef[] = []
    editor.querySelectorAll<HTMLElement>('.intent-token').forEach((el) => {
      const sheet = el.dataset.sheet || ''
      const column = el.dataset.column || ''
      const key = `${sheet}!${column}`
      if (!sheet || !column || seen.has(key)) return
      seen.add(key)
      next.push({
        sheet,
        column,
        name: el.dataset.name || undefined,
        role: el.dataset.role as Role,
      })
    })

    const key = next.map((f) => `${f.sheet}!${f.column}`).join('|')
    if (key !== lastFieldsKey.current) {
      lastFieldsKey.current = key
      setFields(next)
      onFieldsChangeRef.current(next)
    }
  }

  function rememberRange() {
    const editor = editorRef.current
    const sel = window.getSelection()
    if (!editor || !sel || sel.rangeCount === 0) return
    const range = sel.getRangeAt(0)
    if (editor.contains(range.commonAncestorContainer)) {
      savedRange.current = range.cloneRange()
    }
  }

  function makeChip(field: FieldRef): HTMLSpanElement {
    const color = ROLE_COLOR[field.role || 'source']
    const cross =
      !!targetSheetRef.current && field.sheet !== targetSheetRef.current
    const token = tokenFor(field)

    const chip = document.createElement('span')
    chip.className = `intent-token${cross ? ' cross' : ''}`
    chip.contentEditable = 'false'
    chip.dataset.sheet = field.sheet
    chip.dataset.column = field.column
    chip.dataset.name = field.name || ''
    chip.dataset.role = field.role || 'source'
    chip.dataset.token = token
    if (!cross) {
      chip.style.borderColor = `${color}55`
      chip.style.background = `${color}0d`
    }

    const dot = document.createElement('i')
    dot.className = 'intent-token-dot'
    dot.style.background = color

    const text = document.createElement('span')
    text.textContent = token

    const remove = document.createElement('button')
    remove.type = 'button'
    remove.className = 'intent-token-x'
    remove.textContent = '×'
    remove.title = '移除字段'

    chip.append(dot, text, remove)
    return chip
  }

  function insertFieldToken(field: FieldRef) {
    const editor = editorRef.current
    if (!editor) return
    editor.focus()

    const sel = window.getSelection()
    if (!sel) return

    let range = savedRange.current
    if (!range || !editor.contains(range.commonAncestorContainer)) {
      range = document.createRange()
      range.selectNodeContents(editor)
      range.collapse(false)
    }
    sel.removeAllRanges()
    sel.addRange(range)

    const active = sel.getRangeAt(0)
    active.deleteContents()

    const chip = makeChip(field)
    const space = document.createTextNode(' ')
    active.insertNode(space)
    active.insertNode(chip)

    const after = document.createRange()
    after.setStartAfter(space)
    after.collapse(true)
    sel.removeAllRanges()
    sel.addRange(after)
    savedRange.current = after.cloneRange()

    syncEditor()
  }

  useImperativeHandle(ref, () => ({ insertFieldToken }), [])

  function handleEditorClick(e: MouseEvent<HTMLDivElement>) {
    const targetEl = e.target as HTMLElement
    if (targetEl.closest('.intent-token-x')) {
      e.preventDefault()
      e.stopPropagation()
      const chip = targetEl.closest('.intent-token')
      if (chip) {
        const nextSibling = chip.nextSibling
        chip.remove()
        if (
          nextSibling &&
          nextSibling.nodeType === Node.TEXT_NODE &&
          nextSibling.textContent === ' '
        ) {
          nextSibling.remove()
        }
        syncEditor()
        editorRef.current?.focus()
      }
      return
    }
    rememberRange()
  }

  function handlePaste(e: ClipboardEvent<HTMLDivElement>) {
    e.preventDefault()
    const text = e.clipboardData.getData('text/plain')
    const editor = editorRef.current
    if (!text || !editor) return

    const sel = window.getSelection()
    if (!sel || sel.rangeCount === 0) return
    const range = sel.getRangeAt(0)
    if (!editor.contains(range.commonAncestorContainer)) return

    range.deleteContents()
    const node = document.createTextNode(text)
    range.insertNode(node)
    range.setStartAfter(node)
    range.collapse(true)
    sel.removeAllRanges()
    sel.addRange(range)
    savedRange.current = range.cloneRange()
    syncEditor()
  }

  async function handleGenerate() {
    if (!target || !intent.trim()) return
    setLoading(true)
    setResult(null)
    setCopied('')
    setPendingPrompt('')
    setRequestId('')

    const req: FormulaRequest = {
      target: {
        sheet: target.sheet,
        column: target.column,
        name: target.name,
        row,
      },
      fields,
      intent: intent.trim(),
    }

    try {
      const created = await createFormulaRequest(req)
      setPendingPrompt(created.prompt || '')
      setRequestId(created.id)
    } catch (err) {
      setResult({
        ok: false,
        error: err instanceof Error ? err.message : String(err),
      })
      setLoading(false)
    }
  }

  async function copy(text: string | undefined, label: string) {
    if (!text) return
    await navigator.clipboard.writeText(text)
    setCopied(label)
    window.setTimeout(() => setCopied(''), 1600)
  }

  return (
    <section className="panel workbench">
      <div className="panel-head">
        <div className="section-kicker">COMPOSE</div>
        <h2>公式工作台</h2>
        <p>选目标列、点左侧字段、说一句想要什么，直接生成</p>
      </div>

      <div className="workbench-body">
        <div className="form-grid">
          <div>
            <label>目标列</label>
            <select
              value={targetKey}
              onChange={(e) => setTargetKey(e.target.value)}
            >
              {sheets.map((sheet) => (
                <optgroup key={sheet.title} label={sheet.title}>
                  {sheet.columns
                    .filter((c) => c.role !== 'empty')
                    .map((col) => (
                      <option
                        key={`${sheet.title}!${col.letter}`}
                        value={`${sheet.title}!${col.letter}`}
                      >
                        {sheet.title}!{col.letter} {col.name}（
                        {ROLE_LABEL[col.role as Role]}）
                      </option>
                    ))}
                </optgroup>
              ))}
            </select>
          </div>
          <div>
            <label>示例行</label>
            <input
              type="number"
              min={1}
              value={row}
              onChange={(e) => setRow(Number(e.target.value) || 2)}
            />
          </div>
        </div>

        <div>
          <label>意图（点左侧字段插入，不用手打列名）</label>
          <div className="intent-editor-wrap">
            <div
              ref={editorRef}
              className="intent-editor"
              contentEditable
              role="textbox"
              aria-multiline="true"
              aria-label="公式意图"
              onInput={syncEditor}
              onClick={handleEditorClick}
              onKeyUp={rememberRange}
              onMouseUp={rememberRange}
              onBlur={rememberRange}
              onPaste={handlePaste}
              suppressContentEditableWarning
            />
            {!intent.trim() && fields.length === 0 ? (
              <span className="intent-placeholder">
                点左侧字段插入，例如 [订单!C 金额]；也可以直接写业务意图
              </span>
            ) : null}
          </div>
        </div>

        <div className="actions">
          <button
            className="btn primary"
            onClick={handleGenerate}
            disabled={loading || !intent.trim() || !target}
          >
            {loading ? '等待 Agent…' : '提交给 Agent'}
          </button>
          {pendingPrompt || result?.prompt ? (
            <button
              className="btn ghost"
              onClick={() =>
                copy(pendingPrompt || result?.prompt, '请求已复制')
              }
            >
              复制请求
            </button>
          ) : null}
          {copied ? <span className="toast">{copied}</span> : null}
        </div>
        <p className="agent-note">
          请求会进入本地队列，由已连接的 MCP Agent 读取并回写；也可以复制请求手动处理。
        </p>
      </div>

      {result ? (
        <div className="result">
          {result.ok ? (
            <>
              <div className="formula-box">
                <code>{result.formula}</code>
                <button
                  className="btn ghost"
                  onClick={() => copy(result.formula, '公式已复制')}
                >
                  复制
                </button>
              </div>
              {result.explanation ? (
                <p className="explain">{result.explanation}</p>
              ) : null}
              {result.assumptions?.length ? (
                <div className="notes">
                  <strong>假设</strong>
                  <ul>
                    {result.assumptions.map((x, i) => (
                      <li key={i}>{x}</li>
                    ))}
                  </ul>
                </div>
              ) : null}
              {result.warnings?.length ? (
                <div className="notes">
                  <strong>注意</strong>
                  <ul>
                    {result.warnings.map((x, i) => (
                      <li key={i}>{x}</li>
                    ))}
                  </ul>
                </div>
              ) : null}
            </>
          ) : (
            <div className="error">
              {result.error || '生成失败'}
              {result.formula
                ? `\n\n模型生成的公式：\n${result.formula}`
                : ''}
              {result.warnings?.length
                ? `\n\n注意：\n${result.warnings.join('\n')}`
                : ''}
              {result.raw ? `\n\n原始返回：\n${result.raw}` : null}
            </div>
          )}
        </div>
      ) : null}
    </section>
  )
})

export default FormulaWorkbench
