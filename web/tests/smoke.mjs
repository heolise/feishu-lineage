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
  await page.waitForSelector('.target-chip')
  while ((await page.locator('.target-chip-x').count()) > 0) {
    await page.locator('.target-chip-x').first().click()
  }
  await page.getByLabel('目标 sheet').selectOption('订单')
  await page.getByLabel('目标列').fill('G')
  await page.getByRole('button', { name: '添加目标' }).click()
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

  const [createdResponse] = await Promise.all([
    page.waitForResponse(
      (response) =>
        response.url().includes('/api/formula/requests') &&
        response.request().method() === 'POST',
    ),
    page.getByRole('button', { name: '提交给 Agent' }).click(),
  ])
  const created = await createdResponse.json()
  const submitted = await fetch(
    `${BASE_URL}/api/formula/requests/${created.id}/submit`,
    {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        formula: '=IF(C2>1000,"大单","小单")',
        explanation: '金额大于 1000 写大单，否则小单',
      }),
    },
  )
  if (!submitted.ok) {
    throw new Error(
      `submit failed: ${submitted.status} ${await submitted.text()}`,
    )
  }

  await waitForFormulaResult(page)
  const formula = (await page.locator('.formula-box code').innerText()).trim()
  const explanation = (await page.locator('.rule-summary p').innerText()).trim()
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
