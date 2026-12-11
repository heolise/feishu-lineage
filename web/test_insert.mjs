import { chromium } from 'playwright-core'
import path from 'node:path'

const edgePath =
  'C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe'

const browser = await chromium.launch({
  headless: true,
  channel: 'msedge',
  executablePath: edgePath,
})

try {
  const page = await browser.newPage({
    viewport: { width: 1500, height: 1300 },
  })
  await page.goto('http://127.0.0.1:8000/?insert=1', {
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
  const html = await page
    .locator('.intent-editor')
    .evaluate((el) => el.innerHTML)

  // Remove the first token via its × and verify the palette deselects it.
  await page.locator('.intent-token-x').first().click()
  const afterRemove = await page.locator('.intent-token').count()
  const eSelected = await page
    .locator('button[title="订单!E 税额"]')
    .evaluate((el) => el.classList.contains('on'))

  await page.screenshot({
    path: path.resolve('..', 'work', 'insert_test.png'),
    fullPage: true,
  })

  console.log(
    JSON.stringify(
      { value1, chips, value2, html, afterRemove, eSelected },
      null,
      2,
    ),
  )
} finally {
  await browser.close()
}
