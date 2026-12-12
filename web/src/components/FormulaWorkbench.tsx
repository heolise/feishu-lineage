import {
  forwardRef,
  useEffect,
  useImperativeHandle,
  useMemo,
  useRef,
  useState,
} from 'react'
import type { ClipboardEvent, KeyboardEvent, MouseEvent } from 'react'
import {
  createFormulaRequest,
  getFormulaRequest,
  submitFormula,
} from '../api'
import type {
  Analysis,
  FieldRef,
  FormulaRequest,
  FormulaResponse,
  Role,
} from '../types'
import { ROLE_COLOR, ROLE_LABEL } from '../theme'
import { serializeNode, tokenFor } from '../intent'

type RuleAttachment = {
  id: string
  kind: 'image' | 'file' | 'link'
  name: string
  mime?: string
  size?: number
  url?: string
  link?: string
}

const MAX_ATTACHMENTS = 5
const MAX_FILE_BYTES = 20 * 1024 * 1024
const IMAGE_TYPES = new Set(['image/png', 'image/jpeg', 'image/webp'])
const BLOCKED_EXTENSIONS = new Set([
  'svg',
  'exe',
  'bat',
  'cmd',
  'sh',
  'ps1',
  'js',
  'html',
  'htm',
])

export interface FormulaWorkbenchHandle {
  insertFieldToken: (field: FieldRef) => void
}

const FormulaWorkbench = forwardRef<
  FormulaWorkbenchHandle,
  {
    analysis: Analysis
    onFieldsChange: (fields: FieldRef[]) => void
    onTargetChange?: (key: string) => void
  }
>(function FormulaWorkbench(
  { analysis, onFieldsChange, onTargetChange },
  ref,
) {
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

  const [targetSheet, setTargetSheet] = useState('')
  const [targetColumn, setTargetColumn] = useState('')
  const [row, setRow] = useState(2)
  const [intent, setIntent] = useState('')
  const [fields, setFields] = useState<FieldRef[]>([])
  const [result, setResult] = useState<FormulaResponse | null>(null)
  const [loading, setLoading] = useState(false)
  const [copied, setCopied] = useState('')
  const [requestId, setRequestId] = useState('')
  const [pendingPrompt, setPendingPrompt] = useState('')
  const [manualOpen, setManualOpen] = useState(false)
  const [manualFormula, setManualFormula] = useState('')
  const [manualRule, setManualRule] = useState('')
  const [manualBusy, setManualBusy] = useState(false)
  const [manualError, setManualError] = useState('')
  const [attachments, setAttachments] = useState<RuleAttachment[]>([])
  const [attachmentError, setAttachmentError] = useState('')
  const [dragging, setDragging] = useState(false)
  const [menuOpen, setMenuOpen] = useState(false)
  const [linkOpen, setLinkOpen] = useState(false)
  const [linkValue, setLinkValue] = useState('')
  const [linkError, setLinkError] = useState('')

  const editorRef = useRef<HTMLDivElement>(null)
  const fileInputRef = useRef<HTMLInputElement>(null)
  const outputRef = useRef<HTMLDivElement>(null)
  const resultRef = useRef<HTMLDivElement>(null)
  const savedRange = useRef<Range | null>(null)
  const attachmentsRef = useRef<RuleAttachment[]>([])
  attachmentsRef.current = attachments
  const targetSheetRef = useRef<string | undefined>(undefined)
  const onFieldsChangeRef = useRef(onFieldsChange)
  onFieldsChangeRef.current = onFieldsChange
  const onTargetChangeRef = useRef(onTargetChange)
  onTargetChangeRef.current = onTargetChange
  const lastFieldsKey = useRef('')

  useEffect(() => {
    if (sheets.some((sheet) => sheet.title === targetSheet)) return
    const preferred =
      options.find((o) => o.role === 'formula' || o.role === 'mixed') ||
      options[0]
    if (preferred) {
      setTargetSheet(preferred.sheet)
      setTargetColumn(preferred.column)
    }
  }, [options, sheets, targetSheet])

  useEffect(() => {
    if (targetSheet && targetColumn) {
      onTargetChangeRef.current?.(`${targetSheet}!${targetColumn}`)
    } else {
      onTargetChangeRef.current?.('')
    }
  }, [targetSheet, targetColumn])

  useEffect(() => {
    if (requestId && !result) {
      outputRef.current?.scrollIntoView({
        behavior: 'smooth',
        block: 'nearest',
      })
    }
  }, [requestId, result])

  useEffect(() => {
    if (result) {
      setAttachmentError('')
      resultRef.current?.scrollIntoView({
        behavior: 'smooth',
        block: 'nearest',
      })
    }
  }, [result])

  useEffect(
    () => () => {
      attachmentsRef.current.forEach((item) => {
        if (item.url) URL.revokeObjectURL(item.url)
      })
    },
    [],
  )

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

  const targetKey =
    targetSheet && targetColumn ? `${targetSheet}!${targetColumn}` : ''
  const target = options.find((o) => o.key === targetKey)
  const requestTarget =
    targetSheet && targetColumn
      ? {
          sheet: targetSheet,
          column: targetColumn,
          name: target?.name,
          row,
        }
      : null
  const sourceTarget = target?.role === 'source'
  targetSheetRef.current = targetSheet || undefined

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

  function addFiles(files: File[]) {
    if (!files.length) return
    const room = MAX_ATTACHMENTS - attachments.length
    if (room <= 0) {
      setAttachmentError('最多 5 个附件')
      return
    }

    const accepted: RuleAttachment[] = []
    let error = ''
    for (const file of files.slice(0, room)) {
      const ext = (file.name.split('.').pop() || '').toLowerCase()
      if (BLOCKED_EXTENSIONS.has(ext)) {
        error = '不支持可执行文件或 SVG'
        continue
      }
      if (file.size > MAX_FILE_BYTES) {
        error = '单个附件不能超过 20MB'
        continue
      }
      const isImage = IMAGE_TYPES.has(file.type)
      accepted.push({
        id: `${Date.now()}-${Math.random().toString(36).slice(2)}`,
        kind: isImage ? 'image' : 'file',
        name: file.name,
        mime: file.type || undefined,
        size: file.size,
        url: isImage ? URL.createObjectURL(file) : undefined,
      })
    }

    if (files.length > room) error = '最多 5 个附件'
    if (error) setAttachmentError(error)
    if (accepted.length) {
      setAttachments((prev) => [...prev, ...accepted])
    }
  }

  function removeAttachment(id: string) {
    const item = attachments.find((entry) => entry.id === id)
    if (item?.url) URL.revokeObjectURL(item.url)
    setAttachments((prev) => prev.filter((entry) => entry.id !== id))
    setAttachmentError('')
  }

  function addLink() {
    const value = linkValue.trim()
    if (!value) return

    let host = ''
    try {
      host = new URL(value).hostname.toLowerCase()
    } catch {
      setLinkError('请输入有效的飞书链接')
      return
    }

    if (
      !(
        host.endsWith('.feishu.cn') ||
        host === 'feishu.cn' ||
        host.endsWith('.larksuite.com') ||
        host === 'larksuite.com'
      )
    ) {
      setLinkError('只支持飞书链接')
      return
    }
    if (attachments.some((item) => item.link === value)) {
      setLinkError('这个链接已经添加了')
      return
    }
    if (attachments.length >= MAX_ATTACHMENTS) {
      setLinkError('最多 5 个附件')
      return
    }

    const name = value.replace(/^https?:\/\//, '').slice(0, 36)
    setAttachments((prev) => [
      ...prev,
      {
        id: `${Date.now()}-${Math.random().toString(36).slice(2)}`,
        kind: 'link',
        name,
        link: value,
      },
    ])
    setLinkValue('')
    setLinkError('')
    setLinkOpen(false)
  }

  function handlePaste(e: ClipboardEvent<HTMLDivElement>) {
    const files = Array.from(e.clipboardData.files)
    if (files.length) {
      e.preventDefault()
      addFiles(files)
      return
    }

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

  function handleEditorKeyDown(e: KeyboardEvent<HTMLDivElement>) {
    if (
      e.key === 'Enter' &&
      !e.shiftKey &&
      !e.nativeEvent.isComposing &&
      requestTarget &&
      intent.trim() &&
      !loading
    ) {
      e.preventDefault()
      void handleGenerate()
    }
  }

  async function handleGenerate() {
    if (!requestTarget || !intent.trim()) return
    setLoading(true)
    setResult(null)
    setCopied('')
    setAttachmentError('')
    setPendingPrompt('')
    setRequestId('')

    const req: FormulaRequest = {
      target: requestTarget,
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

  async function submitManual() {
    if (!requestId || !manualFormula.trim()) return
    setManualBusy(true)
    setManualError('')
    try {
      const res = (await submitFormula(requestId, {
        formula: manualFormula.trim(),
        explanation: manualRule.trim() || '手动回写',
      })) as {
        ok?: boolean
        formula?: string
        explanation?: string
        assumptions?: string[]
        warnings?: string[]
        errors?: string[]
        error?: string
      }
      if (res.ok) {
        setResult({
          ok: true,
          formula: res.formula,
          explanation: res.explanation,
          assumptions: res.assumptions,
          warnings: res.warnings,
        })
        setManualOpen(false)
      } else {
        setResult({
          ok: false,
          error:
            (res.errors?.length
              ? res.errors.join('；')
              : res.error) || '公式校验失败',
          formula: res.formula,
          warnings: res.warnings,
        })
      }
      setLoading(false)
    } catch (err) {
      setManualError(err instanceof Error ? err.message : String(err))
    } finally {
      setManualBusy(false)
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
      </div>

      <div className="workbench-body">
        <div className="form-grid form-grid-target">
          <div>
            <label>目标 sheet</label>
            <select
              value={targetSheet}
              onChange={(e) => {
                const title = e.target.value
                setTargetSheet(title)
                const first = options.find((o) => o.sheet === title)
                setTargetColumn(first?.column || '')
              }}
              aria-label="目标 sheet"
            >
              {sheets.map((sheet) => (
                <option key={sheet.title} value={sheet.title}>
                  {sheet.title}
                </option>
              ))}
            </select>
          </div>
          <div>
            <label>目标列</label>
            <input
              type="text"
              list="target-column-options"
              value={targetColumn}
              onChange={(e) =>
                setTargetColumn(
                  e.target.value
                    .replace(/[^A-Za-z]/g, '')
                    .toUpperCase()
                    .slice(0, 3),
                )
              }
              placeholder="如 C 或 H"
              maxLength={3}
              aria-label="目标列"
            />
            <datalist id="target-column-options">
              {options
                .filter((o) => o.sheet === targetSheet)
                .map((o) => (
                  <option key={o.key} value={o.column}>
                    {o.column} {o.name}（{ROLE_LABEL[o.role as Role]}）
                  </option>
                ))}
            </datalist>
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
        {sourceTarget ? (
          <p className="target-warning">会覆盖人工录入列</p>
        ) : null}

      </div>

      <div className="chat-thread">
      {requestId && !result ? (
        <div className="agent-output" ref={outputRef}>
          <div className="agent-output-head">
            <span className="agent-output-kicker">AGENT OUTPUT</span>
            <span className="agent-output-status">等待回写</span>
          </div>
          <div className="agent-output-actions">
            <button
              type="button"
              className="btn ghost"
              onClick={() => setManualOpen((value) => !value)}
            >
              {manualOpen ? '收起手动回写' : '手动粘贴公式'}
            </button>
          </div>
          {manualOpen ? (
            <div className="manual-submit">
              <textarea
                value={manualRule}
                onChange={(e) => setManualRule(e.target.value)}
                placeholder="粘贴规则总结"
                aria-label="手动规则总结"
              />
              <textarea
                value={manualFormula}
                onChange={(e) => setManualFormula(e.target.value)}
                placeholder="粘贴 Agent 返回的公式"
                aria-label="手动粘贴公式"
              />
              {manualError ? (
                <div className="manual-error">{manualError}</div>
              ) : null}
              <div>
                <button
                  type="button"
                  className="btn primary"
                  onClick={submitManual}
                  disabled={manualBusy || !manualFormula.trim()}
                >
                  {manualBusy ? '提交中…' : '显示结果'}
                </button>
              </div>
            </div>
          ) : null}
        </div>
      ) : null}

      {result ? (
        <div className="result" ref={resultRef}>
          {result.ok ? (
            <>
              <div className="rule-summary">
                <div className="section-kicker">RULE SUMMARY</div>
                <p>
                  {result.rule_summary ||
                    result.explanation ||
                    'Agent 未返回规则总结'}
                </p>
              </div>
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
      </div>

      <div
        className={`composer${dragging ? ' dragging' : ''}`}
        onDragOver={(e) => {
          if (Array.from(e.dataTransfer.types).includes('Files')) {
            e.preventDefault()
            setDragging(true)
          }
        }}
        onDragLeave={() => setDragging(false)}
        onDrop={(e) => {
          e.preventDefault()
          setDragging(false)
          if (e.dataTransfer.files.length) {
            addFiles(Array.from(e.dataTransfer.files))
          }
        }}
      >
        {linkOpen ? (
          <div className="composer-link">
            <input
              type="url"
              value={linkValue}
              onChange={(e) => {
                setLinkValue(e.target.value)
                setLinkError('')
              }}
              onKeyDown={(e) => {
                if (e.key === 'Enter') {
                  e.preventDefault()
                  addLink()
                }
              }}
              placeholder="粘贴飞书链接"
              aria-label="飞书链接"
            />
            <button
              type="button"
              className="btn primary btn-sm"
              onClick={addLink}
              disabled={!linkValue.trim()}
            >
              添加
            </button>
            <button
              type="button"
              className="btn ghost btn-sm"
              onClick={() => {
                setLinkOpen(false)
                setLinkValue('')
                setLinkError('')
              }}
            >
              取消
            </button>
            {linkError ? (
              <span className="attachment-error">{linkError}</span>
            ) : null}
          </div>
        ) : null}

        {attachments.length ? (
          <div className="composer-attachments">
            {attachments.map((item) => (
              <div
                className={`composer-attachment ${item.kind}`}
                key={item.id}
                title={item.name}
              >
                {item.kind === 'image' && item.url ? (
                  <img src={item.url} alt={item.name} />
                ) : (
                  <span className="attachment-badge">
                    {item.kind === 'link'
                      ? 'LINK'
                      : (item.name.split('.').pop() || 'FILE')
                          .toUpperCase()
                          .slice(0, 4)}
                  </span>
                )}
                <span className="attachment-name">{item.name}</span>
                <button
                  type="button"
                  className="attachment-x"
                  onClick={() => removeAttachment(item.id)}
                  aria-label={`移除 ${item.name}`}
                >
                  ×
                </button>
              </div>
            ))}
          </div>
        ) : null}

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
            onKeyDown={handleEditorKeyDown}
            onKeyUp={rememberRange}
            onMouseUp={rememberRange}
            onBlur={rememberRange}
            onPaste={handlePaste}
            suppressContentEditableWarning
          />
        </div>
        {attachmentError ? (
          <div className="attachment-error">{attachmentError}</div>
        ) : null}

        <div className="composer-bar">
          <div className="composer-tools">
            <button
              type="button"
              className="icon-btn"
              onClick={() => setMenuOpen((value) => !value)}
              aria-label="添加附件"
            >
              +
            </button>
            <input
              ref={fileInputRef}
              type="file"
              accept="image/png,image/jpeg,image/webp,.pdf,.doc,.docx,.xls,.xlsx,.csv,.txt,.md,.ppt,.pptx"
              multiple
              hidden
              onChange={(e) => {
                if (e.target.files) addFiles(Array.from(e.target.files))
                e.target.value = ''
              }}
            />
            {menuOpen ? (
              <div className="attach-menu">
                <button
                  type="button"
                  onClick={() => {
                    fileInputRef.current?.click()
                    setMenuOpen(false)
                  }}
                >
                  上传文件
                </button>
                <button
                  type="button"
                  onClick={() => {
                    setLinkOpen(true)
                    setMenuOpen(false)
                  }}
                >
                  飞书链接
                </button>
              </div>
            ) : null}
          </div>
          <div className="composer-actions">
            {copied ? <span className="toast">{copied}</span> : null}
            {pendingPrompt ? (
              <button
                type="button"
                className="btn ghost composer-copy"
                onClick={() => copy(pendingPrompt, '请求已复制')}
              >
                复制请求
              </button>
            ) : null}
            <button
              type="button"
              className="send-btn"
              onClick={handleGenerate}
              disabled={loading || !intent.trim() || !requestTarget}
              aria-label="提交给 Agent"
              title="提交给 Agent"
            >
              {loading ? '…' : '↑'}
            </button>
          </div>
        </div>
      </div>
    </section>
  )
})

export default FormulaWorkbench
