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

  // 目标列：汇总!C 总金额
  await page.selectOption('select', '汇总!C')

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

  // 输入截图（此时还没点生成）
  await page.screenshot({
    path: path.join(WORK_DIR, 'formula-input.png'),
    fullPage: true,
  })

  await page.getByRole('button', { name: '生成公式' }).click()
  await waitForFormulaResult(page)
  await page.waitForTimeout(400)

  // 结果截图
  await page.screenshot({
    path: path.join(WORK_DIR, 'formula-result.png'),
    fullPage: true,
  })

  const formula = (await page.locator('.formula-box code').innerText()).trim()
  const explanation = (await page.locator('.explain').innerText()).trim()
  const chips = await page
    .locator('.intent-token > span')
    .allInnerTexts()

  console.log(JSON.stringify({ chips, formula, explanation }, null, 2))
} finally {
  await browser.close()
}
