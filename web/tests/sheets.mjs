import path from 'node:path'
import { BASE_URL, WORK_DIR, launchBrowser } from './helpers.mjs'

const analysis = await (await fetch(`${BASE_URL}/api/analysis`)).json()
const browser = await launchBrowser()

try {
  const page = await browser.newPage({ viewport: { width: 1500, height: 1200 } })
  let analyzeBody = null

  await page.route('**/api/sheets', (route) =>
    route.fulfill({
      status: 200,
      contentType: 'application/json',
      body: JSON.stringify({
        title: '测试',
        sheets: [
          { title: '汇总', sheet_id: 's1', row_count: 4, hidden: false },
          { title: '订单', sheet_id: 's2', row_count: 6, hidden: false },
        ],
      }),
    }),
  )
  await page.route('**/api/analyze', async (route) => {
    analyzeBody = route.request().postDataJSON()
    await route.fulfill({
      status: 200,
      contentType: 'application/json',
      body: JSON.stringify({ ok: true, analysis }),
    })
  })

  await page.goto(BASE_URL, { waitUntil: 'networkidle' })
  await page
    .getByLabel('飞书表格链接')
    .fill('https://x.feishu.cn/sheets/T1')
  await page.getByRole('button', { name: '获取可选 sheet' }).click()
  await page.waitForSelector('.sheet-option')

  const total = await page.locator('.sheet-option').count()
  if (total !== 2) throw new Error(`expected 2 sheet options, got ${total}`)

  await page.locator('.sheet-option input').first().uncheck()
  const selected = await page.locator('.sheet-option.on').count()
  if (selected !== 1) throw new Error(`expected 1 selected sheet, got ${selected}`)

  await page.getByRole('button', { name: '分析表格' }).click()
  await page.waitForTimeout(600)

  if (!analyzeBody) throw new Error('analyze request was not sent')
  if (analyzeBody.sheets !== '订单') {
    throw new Error(
      `expected sheets=订单, got ${JSON.stringify(analyzeBody.sheets)}`,
    )
  }

  await page.screenshot({
    path: path.join(WORK_DIR, 'sheet-picker.png'),
    fullPage: true,
  })
  console.log(JSON.stringify({ total, selected, analyzeBody }, null, 2))
} finally {
  await browser.close()
}
