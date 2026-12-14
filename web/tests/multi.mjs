import path from 'node:path'
import { BASE_URL, WORK_DIR, launchBrowser } from './helpers.mjs'

const browser = await launchBrowser()

try {
  const page = await browser.newPage({ viewport: { width: 1500, height: 1500 } })
  await page.goto(`${BASE_URL}/?multi-test=1`, { waitUntil: 'networkidle' })
  await page.waitForSelector('.field-btn', { timeout: 30000 })

  await page.locator('button[title="订单!B 客户"]').click()
  await page.locator('button[title="订单!F 含税金额"]').click()

  await page.waitForSelector('.target-chip')
  while ((await page.locator('.target-chip-x').count()) > 0) {
    await page.locator('.target-chip-x').first().click()
  }

  await page.getByLabel('目标 sheet').selectOption('汇总')
  await page.getByLabel('目标列').fill('C')
  await page.getByRole('button', { name: '添加目标' }).click()
  await page.getByLabel('目标 sheet').selectOption('订单')
  await page.getByLabel('目标列').fill('G')
  await page.getByRole('button', { name: '添加目标' }).click()

  await page.waitForFunction(
    () => document.querySelectorAll('.target-chip').length === 2,
  )
  const pill = (await page.locator('.graph-target-pill').innerText()).trim()
  if (!pill.includes('2 个目标')) {
    throw new Error(`expected 2-target pill, got ${pill}`)
  }

  await page.locator('.intent-editor').evaluate((el) => {
    el.focus()
    const range = document.createRange()
    range.selectNodeContents(el)
    range.collapse(false)
    const sel = window.getSelection()
    sel.removeAllRanges()
    sel.addRange(range)
  })
  await page.keyboard.type('给每个目标列生成测试公式')
  await page.getByRole('button', { name: '提交给 Agent' }).click()

  await page.waitForFunction(
    () => document.querySelectorAll('.batch-card').length === 2,
    { timeout: 15000 },
  )
  const ids = await page.locator('.batch-card').evaluateAll((els) =>
    els.map((el) => el.getAttribute('data-request-id')),
  )
  if (ids.length !== 2 || ids.some((id) => !id)) {
    throw new Error(`missing request ids: ${JSON.stringify(ids)}`)
  }

  for (const [index, id] of ids.entries()) {
    const response = await fetch(
      `${BASE_URL}/api/formula/requests/${id}/submit`,
      {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          formula: '=A2+1',
          explanation: `目标 ${index + 1} 的规则总结`,
        }),
      },
    )
    if (!response.ok) {
      throw new Error(`submit ${id} failed: ${response.status}`)
    }
  }

  await page.waitForFunction(
    () => document.querySelectorAll('.formula-box').length === 2,
    { timeout: 15000 },
  )

  const targets = await page.locator('.batch-card-target').allInnerTexts()
  const rules = await page.locator('.rule-summary p').allInnerTexts()
  const formulas = await page
    .locator('.formula-box code')
    .allInnerTexts()

  if (!targets.some((target) => target.includes('汇总!C'))) {
    throw new Error(`missing 汇总!C: ${JSON.stringify(targets)}`)
  }
  if (!targets.some((target) => target.includes('订单!G'))) {
    throw new Error(`missing 订单!G: ${JSON.stringify(targets)}`)
  }
  if (rules.length !== 2 || formulas.length !== 2) {
    throw new Error(
      `expected 2 rules/formulas, got ${rules.length}/${formulas.length}`,
    )
  }
  if (formulas.some((formula) => formula.trim() !== '=A2+1')) {
    throw new Error(`unexpected formulas: ${JSON.stringify(formulas)}`)
  }

  await page.screenshot({
    path: path.join(WORK_DIR, 'multi-target.png'),
    fullPage: true,
  })
  console.log(JSON.stringify({ pill, targets, rules, formulas }, null, 2))
} finally {
  await browser.close()
}
