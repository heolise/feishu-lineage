import type { Analysis, Sheet } from './types'

export function orderSheets(sheets: Sheet[]): Sheet[] {
  return [...sheets].sort(
    (a, b) =>
      (a.cross_sheet_edges || []).length -
      (b.cross_sheet_edges || []).length,
  )
}

export function hasCross(
  analysis: Analysis,
  from: string,
  to: string,
): boolean {
  return (analysis.global.sheet_edges || []).some(
    (edge) =>
      edge.from_sheet === from &&
      edge.to_sheet === to &&
      edge.from_sheet !== edge.to_sheet,
  )
}
