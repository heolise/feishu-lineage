import { chromium } from 'playwright-core'
import path from 'node:path'

const edgePath =
  'C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe'
const base = process.env.BASE_URL || 'http://127.0.0.1:8000'

const browser = await chromium.launch({
  headless: true,
  channel: 'msedge',
  executablePath: edgePath,
})

try {
  const page = await browser.newPage({ viewport: { width: 1500, height: 1300 } })
  await page.goto(`${base}/?smoke=1`, { waitUntil: 'networkidle' })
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

  await page.waitForSelector('.formula-box', { timeout: 120000 })
  const formula = (await page.locator('.formula-box code').innerText()).trim()
  const explanation = (await page.locator('.explain').innerText()).trim()
  const selectedNodes = await page
    .locator('.recipe-chip.selected, .recipe-target.selected')
    .count()

  await page.screenshot({
    path: path.resolve('..', 'work', 'web_ui_result.png'),
    fullPage: true,
  })

  console.log(JSON.stringify({ formula, explanation, selectedNodes }, null, 2))
} finally {
  await browser.close()
}
