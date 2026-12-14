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
  createFormulaRequestBatch,
  getFormulaRequest,
  submitFormula,
  uploadAttachment,
} from '../api'
import type {
  Analysis,
  FieldRef,
  FormulaResponse,
  Role,
} from '../types'
import { ROLE_COLOR, ROLE_LABEL } from '../theme'
import { serializeNode, tokenFor } from '../intent'
import WritePanel from './WritePanel'
import SheetPreview from './SheetPreview'

type RuleAttachment = {
  id: string
  kind: 'image' | 'file' | 'link'
  name: string
  mime?: string
  size?: number
  url?: string
  link?: string
  path?: string
  text?: string
  text_total_chars?: number
  text_truncated?: boolean
  uploading?: boolean
}

const MAX_ATTACHMENTS = 5
const ATTACHMENT_MAX_CHARS = 8000
const ATTACHMENT_TOTAL_CHARS = 16000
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

function letterToIndex(letter: string): number {
  let value = 0
  for (const ch of letter.toUpperCase()) {
    if (ch < 'A' || ch > 'Z') continue
    value = value * 26 + (ch.charCodeAt(0) - 64)
  }
  return value
}

function indexToLetter(index: number): string {
  let value = Math.max(1, index)
  let out = ''
  while (value > 0) {
    value -= 1
    out = String.fromCharCode(65 + (value % 26)) + out
    value = Math.floor(value / 26)
  }
  return out
}

function nextColumn(sheet: { columns: { letter: string }[] }): string {
  const last = (sheet.columns || []).reduce(
    (max, column) => Math.max(max, letterToIndex(column.letter || '')),
    0,
  )
  return indexToLetter(last + 1)
}

function computeAttachmentBudget(
  items: RuleAttachment[],
): Record<string, { kept: number; total: number; truncated: boolean }> {
  let remaining = ATTACHMENT_TOTAL_CHARS
  const stats: Record<string, { kept: number; total: number; truncated: boolean }> = {}
  for (const item of items) {
    if (item.kind !== 'file' || item.uploading) continue
    const text = item.text || ''
    const total = Math.max(text.length, item.text_total_chars || 0)
    if (!text) {
      stats[item.id] = { kept: 0, total, truncated: total > 0 }
      continue
    }
    const kept = Math.max(
      0,
      Math.min(text.length, ATTACHMENT_MAX_CHARS, remaining),
    )
    remaining -= kept
    stats[item.id] = {
      kept,
      total,
      truncated: Boolean(item.text_truncated) || kept < text.length,
    }
  }
  return stats
}

type FormulaTarget = {
  sheet: string
  column: string
  name?: string
  role?: Role
}

type BatchItem = {
  id: string
  target: FormulaTarget
  formulaRow: number
  status: 'pending' | 'completed' | 'invalid'
  result?: FormulaResponse
}

type WorkbenchDraft = {
  intent: string
  fields: FieldRef[]
  targets: FormulaTarget[]
  row: number
  targetSheet: string
  targetColumn: string
  attachments: RuleAttachment[]
  batch: BatchItem[]
  editorHtml: string
}

const DRAFT_PREFIX = 'feishu-lineage:draft:'

function readDraft(key: string): WorkbenchDraft | null {
  try {
    const raw = window.localStorage.getItem(`${DRAFT_PREFIX}${key}`)
    return raw ? (JSON.parse(raw) as WorkbenchDraft) : null
  } catch {
    return null
  }
}

export interface FormulaWorkbenchHandle {
  insertFieldToken: (field: FieldRef) => void
}

const FormulaWorkbench = forwardRef<
  FormulaWorkbenchHandle,
  {
    analysis: Analysis
    onFieldsChange: (fields: FieldRef[]) => void
    onTargetsChange?: (keys: string[]) => void
  }
>(function FormulaWorkbench(
  { analysis, onFieldsChange, onTargetsChange },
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
  const [targets, setTargets] = useState<FormulaTarget[]>([])
  const [row, setRow] = useState(2)
  const [intent, setIntent] = useState('')
  const [fields, setFields] = useState<FieldRef[]>([])
  const [batch, setBatch] = useState<BatchItem[]>([])
  const [submitting, setSubmitting] = useState(false)
  const [copied, setCopied] = useState('')
  const [manualId, setManualId] = useState('')
  const [manualOpen, setManualOpen] = useState(false)
  const [manualFormula, setManualFormula] = useState('')
  const [manualRule, setManualRule] = useState('')
  const [manualBusy, setManualBusy] = useState(false)
  const [manualError, setManualError] = useState('')
  const [attachments, setAttachments] = useState<RuleAttachment[]>([])
  const [previewAttachment, setPreviewAttachment] = useState('')
  const [attachmentError, setAttachmentError] = useState('')
  const [dragging, setDragging] = useState(false)
  const [menuOpen, setMenuOpen] = useState(false)
  const [linkOpen, setLinkOpen] = useState(false)
  const [linkValue, setLinkValue] = useState('')
  const [linkError, setLinkError] = useState('')
  const analysisKey = `${analysis.spreadsheet.token || analysis.spreadsheet.title || 'workbook'}:${analysis.generated_at || ''}`
  const restoringRef = useRef(false)

  const editorRef = useRef<HTMLDivElement>(null)
  const fileInputRef = useRef<HTMLInputElement>(null)
  const savedRange = useRef<Range | null>(null)
  const attachmentsRef = useRef<RuleAttachment[]>([])
  attachmentsRef.current = attachments
  const batchRef = useRef<BatchItem[]>([])
  batchRef.current = batch
  const targetSheetRef = useRef<string | undefined>(undefined)
  const onFieldsChangeRef = useRef(onFieldsChange)
  onFieldsChangeRef.current = onFieldsChange
  const onTargetsChangeRef = useRef(onTargetsChange)
  onTargetsChangeRef.current = onTargetsChange
  const lastFieldsKey = useRef('')

  useEffect(() => {
    restoringRef.current = true
    if (editorRef.current) editorRef.current.innerHTML = ''
    onFieldsChangeRef.current([])
    setBatch([])
    setIntent('')
    setFields([])
    setAttachments([])
    setPreviewAttachment('')
    setManualOpen(false)
    setManualError('')
    setManualFormula('')
    setManualRule('')
    setManualId('')
    setSubmitting(false)
    setCopied('')
    setAttachmentError('')

    const saved = readDraft(analysisKey)
    let restoredTargets = (saved?.targets || []).filter((target) =>
      sheets.some((sheet) => sheet.title === target.sheet),
    )
    if (!restoredTargets.length && sheets[0]) {
      restoredTargets = [
        {
          sheet: sheets[0].title,
          column: nextColumn(sheets[0]),
        },
      ]
    }
    const first = restoredTargets[0]
    if (first) {
      setTargetSheet(first.sheet)
      setTargetColumn(first.column)
      const sheet = sheets.find((item) => item.title === first.sheet)
      setRow(
        saved?.row && saved.row > (sheet?.header_row || 1)
          ? saved.row
          : (sheet?.header_row || 1) + 1,
      )
    }
    setTargets(restoredTargets)
    setIntent(saved?.intent || '')
    setFields(saved?.fields || [])
    onFieldsChangeRef.current(saved?.fields || [])
    setAttachments(
      (saved?.attachments || []).map((item) => ({
        ...item,
        url: undefined,
        uploading: false,
      })),
    )
    setBatch(saved?.batch || [])

    const html = saved?.editorHtml || ''
    window.setTimeout(() => {
      if (editorRef.current) editorRef.current.innerHTML = html
      restoringRef.current = false
    }, 0)
  }, [analysisKey])

  useEffect(() => {
    if (restoringRef.current) return
    const timer = window.setTimeout(() => {
      if (restoringRef.current) return
      const draft: WorkbenchDraft = {
        intent,
        fields,
        targets,
        row,
        targetSheet,
        targetColumn,
        attachments: attachments.map((item) => ({
          ...item,
          url: undefined,
        })),
        batch,
        editorHtml: editorRef.current?.innerHTML || '',
      }
      try {
        window.localStorage.setItem(
          `${DRAFT_PREFIX}${analysisKey}`,
          JSON.stringify(draft),
        )
      } catch {
        // Ignore storage quota/private-mode failures.
      }
    }, 300)
    return () => window.clearTimeout(timer)
  }, [
    analysisKey,
    intent,
    fields,
    targets,
    row,
    targetSheet,
    targetColumn,
    attachments,
    batch,
  ])

  useEffect(() => {
    onTargetsChangeRef.current?.(
      targets.map((target) => `${target.sheet}!${target.column}`),
    )
  }, [targets])

  const hasPending = batch.some((item) => item.status === 'pending')
  const pendingItems = batch.filter((item) => item.status === 'pending')
  const hasUploading = attachments.some((item) => item.uploading)
  const loading = submitting || hasPending || hasUploading

  useEffect(() => {
    if (manualId && pendingItems.some((item) => item.id === manualId)) {
      return
    }
    setManualId(pendingItems[0]?.id || '')
  }, [batch, manualId, pendingItems])

  useEffect(() => {
    if (!hasPending) return
    let cancelled = false
    const started = Date.now()
    const timer = window.setInterval(async () => {
      const pending = batchRef.current.filter(
        (item) => item.status === 'pending' && item.id,
      )
      if (!pending.length) {
        window.clearInterval(timer)
        return
      }

      const updates = await Promise.all(
        pending.map(async (item) => {
          try {
            const record = await getFormulaRequest(item.id)
            return { id: item.id, record }
          } catch {
            return { id: item.id, record: null }
          }
        }),
      )
      if (cancelled) return

      const timedOut = Date.now() - started > 180000
      setBatch((prev) =>
        prev.map((item) => {
          const update = updates.find((x) => x.id === item.id)
          if (!update) return item
          const record = update.record
          if (record?.status === 'completed') {
            return {
              ...item,
              status: 'completed',
              result: {
                ok: true,
                formula: record.formula,
                rule_summary: record.rule_summary,
                explanation: record.explanation,
                trials: record.trials,
                assumptions: record.assumptions,
                warnings: record.warnings,
              },
            }
          }
          if (record?.status === 'invalid') {
            return {
              ...item,
              status: 'invalid',
              result: {
                ok: false,
                error:
                  (record.errors?.length
                    ? record.errors.join('；')
                    : record.error) || '公式校验失败',
                formula: record.formula,
                warnings: record.warnings,
              },
            }
          }
          if (timedOut) {
            return {
              ...item,
              status: 'invalid',
              result: {
                ok: false,
                error:
                  '等待 Agent 超时。请确认 MCP server 已连接，或手动回写。',
              },
            }
          }
          return item
        }),
      )
    }, 1000)
    return () => {
      cancelled = true
      window.clearInterval(timer)
    }
  }, [hasPending])

  useEffect(() => {
    if (batch.some((item) => item.status === 'completed')) {
      setAttachmentError('')
    }
  }, [batch])

  useEffect(
    () => () => {
      attachmentsRef.current.forEach((item) => {
        if (item.url) URL.revokeObjectURL(item.url)
      })
    },
    [],
  )

  targetSheetRef.current = targetSheet || undefined
  const targetLabel = (target: FormulaTarget) =>
    `${target.sheet}!${target.column}${target.name ? ` ${target.name}` : ''}`
  const sourceTargets = targets.some((target) => target.role === 'source')
  const builderOption = options.find(
    (item) => item.sheet === targetSheet && item.column === targetColumn,
  )
  const builderLocked = !!builderOption
  const canAddTarget =
    !!targetSheet &&
    /^[A-Za-z]{1,3}$/.test(targetColumn) &&
    !targets.some(
      (target) =>
        target.sheet === targetSheet && target.column === targetColumn,
    )

  function addTarget() {
    const column = targetColumn.trim().toUpperCase()
    if (!targetSheet || !/^[A-Za-z]{1,3}$/.test(column)) return
    if (
      targets.some(
        (target) => target.sheet === targetSheet && target.column === column,
      )
    ) {
      return
    }
    const option = options.find(
      (item) => item.sheet === targetSheet && item.column === column,
    )
    setTargets((prev) => [
      ...prev,
      {
        sheet: targetSheet,
        column,
        name: option?.name,
        role: option?.role,
      },
    ])
  }

  function removeTarget(sheet: string, column: string) {
    const next = targets.filter(
      (target) => !(target.sheet === sheet && target.column === column),
    )
    setTargets(next)

    if (sheet === targetSheet && column === targetColumn) {
      const fallback = next[0]
      if (fallback) {
        setTargetSheet(fallback.sheet)
        setTargetColumn(fallback.column)
        const data = sheets.find((item) => item.title === fallback.sheet)
        setRow((data?.header_row || 1) + 1)
      } else {
        const data = sheets.find((item) => item.title === targetSheet)
        setTargetColumn(data ? nextColumn(data) : '')
      }
    }
  }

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

  async function uploadOne(
    localId: string,
    file: File,
  ) {
    try {
      const uploaded = await uploadAttachment(file)
      setAttachments((prev) =>
        prev.map((item) =>
          item.id === localId
            ? {
                ...item,
                id: uploaded.id,
                kind: uploaded.kind,
                mime: uploaded.mime || item.mime,
                size: uploaded.size || item.size,
                path: uploaded.path,
                text: uploaded.text,
                text_total_chars: uploaded.text_total_chars,
                text_truncated: uploaded.text_truncated,
                uploading: false,
              }
            : item,
        ),
      )
    } catch (err) {
      setAttachments((prev) => {
        const item = prev.find((entry) => entry.id === localId)
        if (item?.url) URL.revokeObjectURL(item.url)
        return prev.filter((entry) => entry.id !== localId)
      })
      setAttachmentError(
        err instanceof Error ? err.message : String(err),
      )
    }
  }

  function addFiles(files: File[]) {
    if (!files.length) return
    const room = MAX_ATTACHMENTS - attachments.length
    if (room <= 0) {
      setAttachmentError('最多 5 个附件')
      return
    }

    const accepted: { attachment: RuleAttachment; file: File }[] = []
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
        file,
        attachment: {
          id: `${Date.now()}-${Math.random().toString(36).slice(2)}`,
          kind: isImage ? 'image' : 'file',
          name: file.name,
          mime: file.type || undefined,
          size: file.size,
          url: isImage ? URL.createObjectURL(file) : undefined,
          uploading: true,
        },
      })
    }

    if (files.length > room) error = '最多 5 个附件'
    if (error) setAttachmentError(error)
    if (accepted.length) {
      setAttachments((prev) => [
        ...prev,
        ...accepted.map((entry) => entry.attachment),
      ])
      accepted.forEach((entry) => {
        void uploadOne(entry.attachment.id, entry.file)
      })
    }
  }

  function removeAttachment(id: string) {
    const item = attachments.find((entry) => entry.id === id)
    if (item?.url) URL.revokeObjectURL(item.url)
    setAttachments((prev) => prev.filter((entry) => entry.id !== id))
    if (previewAttachment === id) setPreviewAttachment('')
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
      targets.length > 0 &&
      intent.trim() &&
      !loading &&
      !hasUploading
    ) {
      e.preventDefault()
      void handleGenerate()
    }
  }

  async function handleGenerate() {
    if (!targets.length || !intent.trim() || submitting || hasUploading) {
      return
    }
    setSubmitting(true)
    setCopied('')
    setAttachmentError('')
    setManualOpen(false)
    setManualError('')
    setManualFormula('')
    setManualRule('')
    setBatch([])

    const requestAttachments = attachments
      .filter((item) => !item.uploading && (item.id || item.link))
      .map((item) => ({
        id: item.kind === 'link' ? undefined : item.id,
        kind: item.kind,
        name: item.name,
        mime: item.mime,
        size: item.size,
        path: item.path,
        link: item.link,
        text: item.text,
        text_total_chars: item.text_total_chars,
        text_truncated: item.text_truncated,
      }))

    if (targets.length > 1) {
      try {
        const created = await createFormulaRequestBatch({
          targets: targets.map((target) => ({
            sheet: target.sheet,
            column: target.column,
            name: target.name,
            row,
          })),
          fields,
          intent: intent.trim(),
          attachments: requestAttachments,
        })
        const ids = new Map(
          created.requests.map((request) => [
            `${request.target.sheet}!${request.target.column}`,
            request.id,
          ]),
        )
        const items: BatchItem[] = targets.map((target, index) => {
          const id = ids.get(`${target.sheet}!${target.column}`)
          if (id) {
            return { id, target, formulaRow: row, status: 'pending' }
          }
          return {
            id: `error-${Date.now()}-${index}`,
            target,
            formulaRow: row,
            status: 'invalid',
            result: { ok: false, error: '批量请求未返回该目标' },
          }
        })
        setBatch(items)
      } catch (err) {
        const message = err instanceof Error ? err.message : String(err)
        setBatch(
          targets.map((target, index) => ({
            id: `error-${Date.now()}-${index}`,
            target,
            formulaRow: row,
            status: 'invalid',
            result: { ok: false, error: message },
          })),
        )
      }
      setSubmitting(false)
      return
    }

    const results = await Promise.allSettled(
      targets.map(async (target) => ({
        target,
        created: await createFormulaRequest({
          target: {
            sheet: target.sheet,
            column: target.column,
            name: target.name,
            row,
          },
          fields,
          intent: intent.trim(),
          attachments: requestAttachments,
        }),
      })),
    )

    const items: BatchItem[] = results.map((result, index) => {
      const target = targets[index]
      if (result.status === 'fulfilled') {
        return {
          id: result.value.created.id,
          target,
          formulaRow: row,
          status: 'pending',
        }
      }
      return {
        id: `error-${Date.now()}-${index}`,
        target,
        formulaRow: row,
        status: 'invalid',
        result: {
          ok: false,
          error:
            result.reason instanceof Error
              ? result.reason.message
              : String(result.reason),
        },
      }
    })
    setBatch(items)
    setSubmitting(false)
  }

  async function submitManual() {
    const item = batch.find(
      (entry) => entry.id === manualId && entry.status === 'pending',
    )
    if (!item || !manualFormula.trim()) return
    setManualBusy(true)
    setManualError('')
    try {
      const res = (await submitFormula(item.id, {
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
      setBatch((prev) =>
        prev.map((entry) =>
          entry.id === item.id
            ? {
                ...entry,
                status: res.ok ? 'completed' : 'invalid',
                result: res.ok
                  ? {
                      ok: true,
                      formula: res.formula,
                      explanation: res.explanation,
                      assumptions: res.assumptions,
                      warnings: res.warnings,
                    }
                  : {
                      ok: false,
                      error:
                        (res.errors?.length
                          ? res.errors.join('；')
                          : res.error) || '公式校验失败',
                      formula: res.formula,
                      warnings: res.warnings,
                    },
              }
            : entry,
        ),
      )
      setManualFormula('')
      setManualRule('')
      setManualOpen(false)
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

  const attachmentBudget = computeAttachmentBudget(attachments)

  function attachmentMeta(item: RuleAttachment): string {
    if (item.kind === 'link') return '仅链接'
    if (item.uploading) return '解析中…'
    if (item.kind === 'image') return '图片'
    const stat = attachmentBudget[item.id]
    if (item.text || (stat && stat.total > 0)) {
      const kept = stat?.kept ?? item.text?.length ?? 0
      const truncated = stat?.truncated ?? Boolean(item.text_truncated)
      if (truncated && kept === 0) return '未发送 · 已截断'
      return `${kept} 字${truncated ? ' · 已截断' : ''}`
    }
    return '未提取文本'
  }

  function attachmentTitle(item: RuleAttachment): string {
    if (item.kind === 'link') {
      return '只传递链接，不读取链接里的文档内容'
    }
    if (item.uploading) return `${item.name}（正在解析）`
    if (item.kind === 'image') {
      return `${item.name}（图片会按本地路径交给 Agent 识别）`
    }
    const stat = attachmentBudget[item.id]
    if (item.text || (stat && stat.total > 0)) {
      const kept = stat?.kept ?? item.text?.length ?? 0
      const total = stat?.total ?? item.text?.length ?? 0
      if (stat?.truncated) {
        return `${item.name}（发送 ${kept} / 共 ${total} 字，已截断；完整文档在本地，路径随请求提供给 Agent）`
      }
      return `${item.name}（已提取 ${total} 字，随请求发送给 Agent）`
    }
    return `${item.name}（这个格式没有提取到文本，只传递文件信息）`
  }

  const previewItem =
    attachments.find((item) => item.id === previewAttachment) || null
  const previewStat = previewItem
    ? attachmentBudget[previewItem.id]
    : undefined
  const previewSent = previewItem?.text
    ? previewStat?.kept ?? previewItem.text.length
    : 0
  const previewSentText = previewItem?.text
    ? previewItem.text.slice(0, previewSent)
    : ''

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
                const sheet = sheets.find((item) => item.title === title)
                setTargetColumn(sheet ? nextColumn(sheet) : '')
                setRow((sheet?.header_row || 1) + 1)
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
              aria-label="示例行"
            />
          </div>
        </div>
        <div className="target-add-row">
          <button
            type="button"
            className="btn ghost btn-sm"
            onClick={addTarget}
            disabled={!canAddTarget}
          >
            添加目标
          </button>
        </div>
        {builderLocked ? (
          <p className="target-warning">
            已有列在当前版本不可写回；可以生成公式，但请新建空列写入。
          </p>
        ) : null}
        <div className="target-list">
          {targets.map((target) => {
            const writable =
              !target.role || target.role === 'empty'
            return (
              <span
                className={`target-chip${writable ? ' writable' : ' locked'}`}
                key={`${target.sheet}!${target.column}`}
                title={targetLabel(target)}
              >
                <span className="target-chip-name">{targetLabel(target)}</span>
                <span className="target-chip-role">
                  {writable
                    ? '可写'
                    : `${ROLE_LABEL[target.role as Role]} · 不可写`}
                </span>
                <button
                  type="button"
                  className="target-chip-x"
                  onClick={() => removeTarget(target.sheet, target.column)}
                  aria-label={`移除目标 ${targetLabel(target)}`}
                >
                  ×
                </button>
              </span>
            )
          })}
        </div>
        {sourceTargets ? (
          <p className="target-warning">
            源数据列包含人工录入，当前版本不可写回；请新建空列写入。
          </p>
        ) : null}

        <SheetPreview sheetTitle={targetSheet} />
      </div>

      <div className="chat-thread">
        {pendingItems.length ? (
          <div className="agent-output">
            <div className="agent-output-head">
              <span className="agent-output-kicker">AGENT OUTPUT</span>
              <span className="agent-output-status">
                {pendingItems.length} 个等待回写
              </span>
            </div>
            <div className="agent-output-actions">
              <select
                value={manualId}
                onChange={(e) => setManualId(e.target.value)}
                aria-label="选择回写目标"
              >
                {pendingItems.map((item) => (
                  <option key={item.id} value={item.id}>
                    {targetLabel(item.target)}
                  </option>
                ))}
              </select>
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

        {batch.map((item) => (
          <div className="batch-card" key={item.id} data-request-id={item.id}>
            <div className="batch-card-head">
              <span className="batch-card-target">
                {targetLabel(item.target)}
              </span>
              <span className={`batch-card-status ${item.status}`}>
                {item.status === 'pending'
                  ? '等待回写'
                  : item.status === 'completed'
                    ? '完成'
                    : '校验失败'}
              </span>
            </div>
            {item.result?.ok ? (
              <>
                <div className="rule-summary">
                  <div className="section-kicker">RULE SUMMARY</div>
                  <p>
                    {item.result.rule_summary ||
                      item.result.explanation ||
                      'Agent 未返回规则总结'}
                  </p>
                </div>
                {item.result.formula ? (
                  <div className="formula-box">
                    <code>{item.result.formula}</code>
                    <button
                      className="btn ghost"
                      onClick={() =>
                        copy(item.result?.formula, '公式已复制')
                      }
                    >
                      复制
                    </button>
                  </div>
                ) : null}
                {item.result.rule_summary &&
                item.result.explanation &&
                item.result.rule_summary !== item.result.explanation ? (
                  <div className="formula-explain">
                    <strong>公式解释</strong>
                    <p>{item.result.explanation}</p>
                  </div>
                ) : null}
                {item.result.trials?.length ? (
                  <div className="trials">
                    <strong>试算</strong>
                    <ul>
                      {item.result.trials.map((trial, index) => (
                        <li key={index}>
                          第 {trial.row ?? '?'} 行：
                          {trial.inputs
                            ? Object.entries(trial.inputs)
                                .map(([key, value]) => `${key}=${value}`)
                                .join('，')
                            : ''}
                          {' → '}
                          {String(trial.result ?? '')}
                        </li>
                      ))}
                    </ul>
                  </div>
                ) : null}
                {item.result.assumptions?.length ? (
                  <div className="notes">
                    <strong>假设</strong>
                    <ul>
                      {item.result.assumptions.map((x, i) => (
                        <li key={i}>{x}</li>
                      ))}
                    </ul>
                  </div>
                ) : null}
                {item.result.warnings?.length ? (
                  <div className="notes">
                    <strong>注意</strong>
                    <ul>
                      {item.result.warnings.map((x, i) => (
                        <li key={i}>{x}</li>
                      ))}
                    </ul>
                  </div>
                ) : null}
                {item.result.formula ? (
                  <WritePanel
                    target={item.target}
                    formula={item.result.formula}
                    formulaRow={item.formulaRow}
                  />
                ) : null}
              </>
            ) : item.result ? (
              <div className="error">
                {item.result.error || '生成失败'}
                {item.result.formula
                  ? `\n\n模型生成的公式：\n${item.result.formula}`
                  : ''}
                {item.result.warnings?.length
                  ? `\n\n注意：\n${item.result.warnings.join('\n')}`
                  : ''}
              </div>
            ) : (
              <div className="batch-card-pending">等待 Agent 回写…</div>
            )}
          </div>
        ))}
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
                title={attachmentTitle(item)}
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
                <span className="attachment-meta">{attachmentMeta(item)}</span>
                {item.text ? (
                  <button
                    type="button"
                    className="attachment-preview-btn"
                    onClick={() =>
                      setPreviewAttachment(
                        previewAttachment === item.id ? '' : item.id,
                      )
                    }
                  >
                    {previewAttachment === item.id ? '收起' : '内容'}
                  </button>
                ) : null}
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

        {attachments.some((item) => item.kind === 'link') ? (
          <p className="attachment-note">
            飞书链接只作为 URL 传给 Agent，不会自动读取链接里的文档内容。
          </p>
        ) : null}

        {previewItem?.text ? (
          <div className="attachment-preview">
            <div className="attachment-preview-head">
              <strong>{previewItem.name}</strong>
              <span>
                {previewStat?.truncated
                  ? `发送 ${previewSent} / 原 ${previewStat.total} 字 · 已截断`
                  : `${previewSent} 字 · 随请求发送给 Agent`}
              </span>
              <button
                type="button"
                className="link-btn"
                onClick={() => setPreviewAttachment('')}
              >
                收起
              </button>
            </div>
            <pre>
              {previewSent > 0
                ? previewSentText.slice(0, 2000)
                : `（未发送文本，完整文档在本地：${previewItem.path || ''}）`}
              {previewSent > 2000 ? '\n…' : ''}
            </pre>
            {previewStat?.truncated ? (
              <p className="attachment-note">
                已按预算截断：单文件最多 8000 字，总计最多 16000 字；完整文档保存在本地，路径会随请求提供给 Agent。
              </p>
            ) : previewSent > 2000 ? (
              <p className="attachment-note">这里只预览前 2000 字。</p>
            ) : null}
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
            data-placeholder="用大白话描述你想要的公式，例如：金额大于 1000 写“大单”，否则写“小单”"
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
            <button
              type="button"
              className="send-btn"
              onClick={handleGenerate}
              disabled={loading || !intent.trim() || targets.length === 0}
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
