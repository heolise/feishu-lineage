import path from 'node:path'
import {
  BASE_URL,
  WORK_DIR,
  launchBrowser,
  waitForFormulaResult,
} from './helpers.mjs'

const browser = await launchBrowser()

try {
  const page = await browser.newPage({ viewport: { width: 1500, height: 1300 } })
  await page.goto(`${BASE_URL}/?smoke=1`, { waitUntil: 'networkidle' })
  await page.waitForSelector('.field-btn', { timeout: 30000 })

  await page.locator('button[title="订单!C 金额"]').click()
  await page.locator('button[title="订单!D 税率"]').click()
  await page.selectOption('select', '订单!G')
  await page.locator('.intent-editor').evaluate((el) => {
    el.focus()
    const range = document.createRange()
    range.selectNodeContents(el)
    range.collapse(false)
    const sel = window.getSelection()
    sel.removeAllRanges()
    sel.addRange(range)
  })
  await page.keyboard.type('金额大于 1000 写大单，否则写小单')
  await page.getByRole('button', { name: '生成公式' }).click()

  await waitForFormulaResult(page)
  const formula = (await page.locator('.formula-box code').innerText()).trim()
  const explanation = (await page.locator('.explain').innerText()).trim()
  const selectedMarkers = await page
    .locator('.recipe-chip.selected, .recipe-target.selected')
    .count()

  await page.screenshot({
    path: path.join(WORK_DIR, 'smoke-result.png'),
    fullPage: true,
  })

  console.log(
    JSON.stringify({ formula, explanation, selectedMarkers }, null, 2),
  )
} finally {
  await browser.close()
}
