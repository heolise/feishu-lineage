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
  await page.goto(`${base}/?formula-test-2=1`, { waitUntil: 'networkidle' })
  await page.waitForSelector('.field-btn', { timeout: 30000 })

  // 点选 C 金额、D 税率
  await page.locator('button[title="订单!C 金额"]').click()
  await page.locator('button[title="订单!D 税率"]').click()

  // 目标列：订单!G 备注
  await page.selectOption('select', '订单!G')

  // 在 token 后面输入意图
  await page.locator('.intent-editor').evaluate((el) => {
    el.focus()
    const range = document.createRange()
    range.selectNodeContents(el)
    range.collapse(false)
    const sel = window.getSelection()
    sel.removeAllRanges()
    sel.addRange(range)
  })
  await page.keyboard.type(
    '按金额乘以 (1+税率) 算含税金额，超过 1500 标记大额，否则标记普通',
  )

  await page.waitForTimeout(300)
  await page.screenshot({
    path: path.join(workDir, 'formula_test_input.png'),
    fullPage: true,
  })

  await page.getByRole('button', { name: '生成公式' }).click()
  await page.waitForSelector('.formula-box', { timeout: 120000 })
  await page.waitForTimeout(400)

  await page.screenshot({
    path: path.join(workDir, 'formula_test_result.png'),
    fullPage: true,
  })

  const formula = (await page.locator('.formula-box code').innerText()).trim()
  const explanation = (await page.locator('.explain').innerText()).trim()

  console.log(JSON.stringify({ formula, explanation }, null, 2))
} finally {
  await browser.close()
}
