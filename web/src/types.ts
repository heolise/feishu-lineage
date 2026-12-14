export type Role = 'source' | 'formula' | 'mixed' | 'empty'

export interface ColumnDependency {
  sheet: string
  column: string
  count: number
}

export interface FormulaPattern {
  formula: string
  count: number
  example_cell: string
  example_formula: string
  sample_value?: string
  dependencies: { sheet: string; column: string }[]
  dynamic?: boolean
  external?: unknown[]
}

export interface Column {
  letter: string
  name: string
  role: Role
  non_empty: number
  formula_count: number
  formula_ratio: number
  sample_values: string[]
  patterns: FormulaPattern[]
  dependencies: ColumnDependency[]
}

export interface SheetEdge {
  from_sheet: string
  from_col: string
  from_name?: string
  to_sheet: string
  to_col: string
  count: number
}

export interface Sheet {
  sheet_id: string
  title: string
  header_row: number | null
  row_count: number
  column_count: number
  columns: Column[]
  edges: SheetEdge[]
  cross_sheet_edges: SheetEdge[]
  external_edges?: unknown[]
  warnings: string[]
}

export interface Analysis {
  spreadsheet: {
    title?: string
    url?: string
    token?: string
    fetched_at?: string
  }
  generated_at: string
  sheets: Sheet[]
  global: {
    role_counts: Record<string, number>
    sheet_edges: { from_sheet: string; to_sheet: string; count: number }[]
    external_refs: unknown[]
    cycles: unknown[]
    warnings: string[]
  }
}

export interface FieldRef {
  sheet: string
  column: string
  name?: string
  role?: Role
}

export interface FreshnessIssue {
  sheet: string
  kind: string
  detail: string
}

export interface FreshnessResult {
  ok: boolean
  generated_at?: string
  age_seconds?: number | null
  stale?: boolean
  stale_after_seconds?: number
  checked_at?: string
  changed?: boolean
  issues?: FreshnessIssue[]
  warnings?: string[]
  error?: string | null
}

export interface FormulaAttachment {
  id?: string
  kind: 'image' | 'file' | 'link'
  name: string
  mime?: string
  size?: number
  path?: string
  link?: string
  text?: string
}

export interface FormulaRequest {
  target: {
    sheet: string
    column: string
    name?: string
    row?: number
  }
  fields: FieldRef[]
  intent: string
  attachments?: FormulaAttachment[]
}

export interface FormulaTrial {
  row?: number
  inputs?: Record<string, unknown>
  result?: unknown
}

export interface FormulaResponse {
  ok: boolean
  formula?: string
  rule_summary?: string
  explanation?: string
  trials?: FormulaTrial[]
  assumptions?: string[]
  warnings?: string[]
  error?: string
  detail?: unknown
  prompt?: string
  raw?: string
}

export interface SheetOption {
  title: string
  sheet_id?: string
  hidden?: boolean
  row_count?: number
  column_count?: number
}

export interface SheetListResponse {
  title: string
  sheets: SheetOption[]
}

export interface FormulaRequestCreated {
  id: string
  status: string
  prompt: string
}

export interface WriteCheck {
  ok: boolean
  can_write: boolean
  needs_header: boolean
  error?: string | null
  sheet: string
  column: string
  header: string
  header_row: number
  role: string
  row_count: number
  data_start_row?: number | null
  data_end_row?: number | null
}

export interface WriteSample {
  row: number
  old_formula: string
  old_value: string
  new_formula: string
}

export interface WritePlan {
  ok: boolean
  plan_id: string
  token: string
  expires_at: number
  target: { sheet: string; column: string; header: string }
  range: { start_row: number; end_row: number; count: number }
  header_row: number
  needs_header: boolean
  role: string
  formula_row: number
  formula_template: string
  samples: WriteSample[]
  warnings: string[]
}

export interface WriteApplyResult {
  ok: boolean
  plan_id: string
  target?: { sheet: string; column: string; header: string }
  range?: string
  count?: number
  formula_row?: number
  header_created?: boolean
  readback_ok?: boolean
  rolled_back?: boolean
  error?: string
  mismatches?: unknown[]
}

export interface FormulaRequestRecord {
  id: string
  status: 'pending' | 'completed' | 'invalid'
  prompt?: string
  formula?: string
  rule_summary?: string
  explanation?: string
  trials?: FormulaTrial[]
  assumptions?: string[]
  warnings?: string[]
  errors?: string[]
  error?: string
  submitted_at?: string
}

export interface PreviewCell {
  value: string
  formula: string
}

export interface PreviewRow {
  row: number
  type: 'title' | 'subtitle' | 'header' | 'data' | 'total' | 'note' | 'empty'
  non_empty: number
  cells: PreviewCell[]
}

export interface SheetPreviewData {
  sheet: string
  header_row: number
  row_count: number
  data_start_row?: number | null
  data_end_row?: number | null
  columns: { letter: string; name: string; role: string }[]
  rows: PreviewRow[]
  omitted?: number
}

export interface WriteUndoResult {
  ok: boolean
  plan_id: string
  target?: { sheet: string; column: string; header: string }
  range?: string
  count?: number
  restored?: boolean
  mismatches?: unknown[]
  error?: string
}

export interface WriteBackup {
  ok: boolean
  plan_id: string
  target?: { sheet: string; column: string; header: string }
  header_row?: number
  needs_header?: boolean
  old_header?: string
  cells: WriteSample[]
  applied_at?: string
}

export interface WriteAuditEntry {
  event: string
  at: string
  plan_id: string
  sheet?: string
  column?: string
  range?: string
  count?: number
  ok?: boolean
  error?: string
  rolled_back?: boolean
  header_created?: boolean
}

export interface WriteHistoryItem {
  plan_id: string
  token: string
  target?: { sheet: string; column: string; header: string }
  start_row?: number
  end_row?: number
  count?: number
  applied_at?: string
  undone_at?: string
  expires_at?: number
  expired?: boolean
  needs_header?: boolean
  role?: string
}
