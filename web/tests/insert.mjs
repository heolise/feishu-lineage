import path from 'node:path'
import { BASE_URL, WORK_DIR, launchBrowser } from './helpers.mjs'

const browser = await launchBrowser()

try {
  const page = await browser.newPage({
    viewport: { width: 1500, height: 1300 },
  })
  await page.goto(`${BASE_URL}/?insert=1`, {
    waitUntil: 'networkidle',
  })
  await page.waitForSelector('.field-btn', { timeout: 30000 })

  await page.locator('button[title="订单!C 金额"]').click()
  await page.locator('button[title="订单!D 税率"]').click()

  const value1 = (await page.locator('.intent-editor').innerText()).replace(
    /×/g,
    '',
  )
  const chips = await page
    .locator('.intent-token > span')
    .allInnerTexts()

  // Put the caret at the start, then click another field.
  await page.locator('.intent-editor').evaluate((el) => {
    el.focus()
    const range = document.createRange()
    range.selectNodeContents(el)
    range.collapse(true)
    const sel = window.getSelection()
    sel.removeAllRanges()
    sel.addRange(range)
  })
  await page.locator('button[title="订单!E 税额"]').click()

  const value2 = (await page.locator('.intent-editor').innerText()).replace(
    /×/g,
    '',
  )

  // Remove the first token via its × and verify the palette deselects it.
  await page.locator('.intent-token-x').first().click()
  const afterRemove = await page.locator('.intent-token').count()
  const eSelected = await page
    .locator('button[title="订单!E 税额"]')
    .evaluate((el) => el.classList.contains('on'))

  // Range-based paste: no document.execCommand.
  await page.locator('.intent-editor').evaluate((el) => {
    el.focus()
    const range = document.createRange()
    range.selectNodeContents(el)
    range.collapse(false)
    const sel = window.getSelection()
    sel.removeAllRanges()
    sel.addRange(range)
    const dt = new DataTransfer()
    dt.setData('text/plain', ' 粘贴测试')
    el.dispatchEvent(
      new ClipboardEvent('paste', {
        clipboardData: dt,
        bubbles: true,
        cancelable: true,
      }),
    )
  })
  const pasted = await page.locator('.intent-editor').innerText()
  if (!pasted.includes('粘贴测试')) {
    throw new Error(`paste failed: ${pasted}`)
  }

  await page.screenshot({
    path: path.join(WORK_DIR, 'insert-test.png'),
    fullPage: true,
  })

  console.log(
    JSON.stringify(
      { value1, chips, value2, afterRemove, eSelected, pasted },
      null,
      2,
    ),
  )
} finally {
  await browser.close()
}
