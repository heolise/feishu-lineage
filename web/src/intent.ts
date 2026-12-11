import type { FieldRef } from './types'

export function tokenFor(field: FieldRef): string {
  const name = (field.name || '').trim()
  return name
    ? `[${field.sheet}!${field.column} ${name}]`
    : `[${field.sheet}!${field.column}]`
}

export function serializeNode(node: Node): string {
  if (node.nodeType === Node.TEXT_NODE) return node.textContent || ''
  if (node.nodeType !== Node.ELEMENT_NODE) return ''
  const el = node as HTMLElement
  if (el.classList.contains('intent-token')) return el.dataset.token || ''
  if (el.classList.contains('intent-token-x')) return ''
  if (el.tagName === 'BR') return '\n'
  let text = ''
  el.childNodes.forEach((child) => {
    text += serializeNode(child)
  })
  return el.tagName === 'DIV' || el.tagName === 'P' ? text + '\n' : text
}
