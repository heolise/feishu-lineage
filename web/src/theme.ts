import type { Role } from './types'

export const ROLE_LABEL: Record<Role, string> = {
  source: '源数据',
  formula: '公式',
  mixed: '混合',
  empty: '空列',
}

export const ROLE_COLOR: Record<Role, string> = {
  source: '#15803d',
  formula: '#1d4ed8',
  mixed: '#b45309',
  empty: '#a8a29e',
}

export const SHEET_COLORS = [
  '#0f766e',
  '#9a3412',
  '#4338ca',
  '#4d7c0f',
  '#be185d',
  '#0369a1',
]

export function sheetColor(index: number): string {
  return SHEET_COLORS[index % SHEET_COLORS.length]
}
