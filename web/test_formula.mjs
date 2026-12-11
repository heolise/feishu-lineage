import { chromium } from 'playwright-core'
import path from 'node:path'

const edgePath =
  'C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe'
const base = process.env.BASE_URL || 'http://127.0.0.1:8000'
const workDir = path.resolve('..', 'work')

const browser = await chromium.launch({
  headless: true,
  channel: 'msedge',
  executablePath: edgePath,
})

try {
  const page = await browser.newPage({ viewport: { width: 1500, height: 1300 } })
  await page.goto(`${base}/?formula-test=1`, { waitUntil: 'networkidle' })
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
    path: path.join(workDir, 'formula_input.png'),
    fullPage: true,
  })

  await page.getByRole('button', { name: '生成公式' }).click()
  await page.waitForSelector('.formula-box', { timeout: 120000 })
  await page.waitForTimeout(400)

  // 结果截图
  await page.screenshot({
    path: path.join(workDir, 'formula_result.png'),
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
