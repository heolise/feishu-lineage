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
  await page.goto(`${BASE_URL}/?formula-test=1`, { waitUntil: 'networkidle' })
  await page.waitForSelector('.field-btn', { timeout: 30000 })

  // 点字段：订单!B 客户、订单!F 含税金额
  await page.locator('button[title="订单!B 客户"]').click()
  await page.locator('button[title="订单!F 含税金额"]').click()

  // 目标：汇总!C 总金额
  await page.waitForSelector('.target-chip')
  while ((await page.locator('.target-chip-x').count()) > 0) {
    await page.locator('.target-chip-x').first().click()
  }
  await page.getByLabel('目标 sheet').selectOption('汇总')
  await page.getByLabel('目标列').fill('C')
  await page.getByRole('button', { name: '添加目标' }).click()
  await page.waitForFunction(
    () =>
      document
        .querySelector('.graph-target-pill')
        ?.textContent?.includes('汇总!C'),
  )
  if ((await page.locator('.recipe-target.target-active').count()) !== 1) {
    throw new Error('目标列没有在配方行高亮')
  }

  // 意图：光标放到 token 后面继续打字
  await page.locator('.intent-editor').evaluate((el) => {
    el.focus()
    const range = document.createRange()
    range.selectNodeContents(el)
    range.collapse(false)
    const sel = window.getSelection()
    sel.removeAllRanges()
    sel.addRange(range)
  })
  await page.keyboard.type('按当前行的客户，汇总订单表里这个客户的含税金额')

  await page.waitForSelector('.intent-token', { timeout: 5000 })
  await page.waitForTimeout(400)

  // 输入截图（此时还没提交给 Agent）
  await page.screenshot({
    path: path.join(WORK_DIR, 'formula-input.png'),
    fullPage: true,
  })

  // UI 创建请求；测试模拟 MCP agent 读取并回写公式。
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
        formula: "=SUMIF('订单'!B:B,A2,'订单'!F:F)",
        explanation: '按当前行客户汇总订单表含税金额',
      }),
    },
  )
  if (!submitted.ok) {
    throw new Error(
      `submit failed: ${submitted.status} ${await submitted.text()}`,
    )
  }
  await waitForFormulaResult(page)
  await page.waitForTimeout(400)

  // 结果截图
  await page.screenshot({
    path: path.join(WORK_DIR, 'formula-result.png'),
    fullPage: true,
  })

  const formula = (await page.locator('.formula-box code').innerText()).trim()
  const explanation = (await page.locator('.rule-summary p').innerText()).trim()
  const chips = await page
    .locator('.intent-token > span')
    .allInnerTexts()

  console.log(JSON.stringify({ chips, formula, explanation }, null, 2))
} finally {
  await browser.close()
}
