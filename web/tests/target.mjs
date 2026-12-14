import path from 'node:path'
import { BASE_URL, WORK_DIR, launchBrowser } from './helpers.mjs'

const browser = await launchBrowser()

try {
  const page = await browser.newPage({ viewport: { width: 1400, height: 1100 } })
  await page.goto(BASE_URL, { waitUntil: 'networkidle' })
  await page.waitForSelector('.target-chip')
  while ((await page.locator('.target-chip-x').count()) > 0) {
    await page.locator('.target-chip-x').first().click()
  }
  await page.getByLabel('目标 sheet').selectOption('汇总')

  // 源数据列：允许生成公式，但必须提示当前版本不可写回。
  await page.getByLabel('目标列').fill('A')
  await page.getByRole('button', { name: '添加目标' }).click()
  await page.waitForSelector('.target-warning')
  const warning = (await page.locator('.target-warning').innerText()).trim()
  if (!warning.includes('当前版本不可写回')) {
    throw new Error(`unexpected target warning: ${warning}`)
  }

  // 移除源数据目标，换任意新列字母。
  await page.locator('.target-chip-x').click()
  await page.waitForFunction(() => !document.querySelector('.target-warning'))
  await page.getByLabel('目标列').fill('Z')
  await page.getByRole('button', { name: '添加目标' }).click()
  await page.waitForFunction(() =>
    document.querySelector('.graph-target-pill')?.textContent?.includes('汇总!Z'),
  )
  const pill = (await page.locator('.graph-target-pill').innerText()).trim()

  await page.locator('.intent-editor').evaluate((el) => {
    el.focus()
    const range = document.createRange()
    range.selectNodeContents(el)
    range.collapse(false)
    const sel = window.getSelection()
    sel.removeAllRanges()
    sel.addRange(range)
  })
  await page.keyboard.type('测试写入新列')

  const [response] = await Promise.all([
    page.waitForResponse(
      (r) =>
        r.url().includes('/api/formula/requests') &&
        r.request().method() === 'POST',
    ),
    page.getByRole('button', { name: '提交给 Agent' }).click(),
  ])
  if (!response.ok()) {
    throw new Error(`create request failed: ${response.status()}`)
  }
  const body = response.request().postDataJSON()
  if (body.target?.column !== 'Z') {
    throw new Error(`target column not sent: ${JSON.stringify(body.target)}`)
  }
  const created = await response.json()
  if (!created.prompt?.includes('新列')) {
    throw new Error('prompt does not mark the target as a new column')
  }

  await page.screenshot({
    path: path.join(WORK_DIR, 'target-new.png'),
    fullPage: true,
  })
  console.log(JSON.stringify({ warning, pill, target: body.target }, null, 2))
} finally {
  await browser.close()
}
