import { describe, expect, it } from 'vitest'
import { serializeNode, tokenFor } from './intent'

function chip(token: string, withRemove = true): HTMLSpanElement {
  const el = document.createElement('span')
  el.className = 'intent-token'
  el.dataset.token = token
  const text = document.createElement('span')
  text.textContent = token
  el.append(text)
  if (withRemove) {
    const remove = document.createElement('button')
    remove.className = 'intent-token-x'
    remove.textContent = '×'
    el.append(remove)
  }
  return el
}

describe('tokenFor', () => {
  it('includes sheet, column and name', () => {
    expect(tokenFor({ sheet: '订单', column: 'C', name: '金额' })).toBe(
      '[订单!C 金额]',
    )
  })

  it('handles a missing name', () => {
    expect(tokenFor({ sheet: '订单', column: 'C' })).toBe('[订单!C]')
  })
})

describe('serializeNode', () => {
  it('serializes text and tokens, ignoring the remove button', () => {
    const editor = document.createElement('div')
    editor.append(
      chip('[订单!C 金额]'),
      document.createTextNode(' 用 '),
      chip('[订单!D 税率]'),
      document.createTextNode(' 算税额'),
    )
    expect(serializeNode(editor).trim()).toBe(
      '[订单!C 金额] 用 [订单!D 税率] 算税额',
    )
  })

  it('adds newlines for block elements and br', () => {
    const editor = document.createElement('div')
    const line = document.createElement('div')
    line.textContent = '第一行'
    editor.append(line, document.createElement('br'), document.createTextNode('第二行'))
    expect(serializeNode(editor).trim()).toBe('第一行\n\n第二行')
  })

  it('does not serialize the x button text', () => {
    const editor = document.createElement('div')
    editor.append(chip('[订单!C 金额]'))
    expect(serializeNode(editor).trim()).toBe('[订单!C 金额]')
  })
})
