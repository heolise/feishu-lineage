import { chromium } from 'playwright-core'
import path from 'node:path'
import { pathToFileURL } from 'node:url'

const edgePath =
  'C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe'
const htmlPath = path.resolve('..', 'work', 'lineage_compare.html')
const outDir = path.resolve('..', 'work')

const browser = await chromium.launch({
  headless: true,
  channel: 'msedge',
  executablePath: edgePath,
})

try {
  const page = await browser.newPage({
    viewport: { width: 1260, height: 1000 },
    deviceScaleFactor: 2,
  })
  await page.goto(pathToFileURL(htmlPath).href, { waitUntil: 'load' })
  await page.waitForTimeout(300)

  const sections = page.locator('section.panel, section.summary')
  const count = await sections.count()
  for (let i = 0; i < count; i++) {
    await sections.nth(i).screenshot({
      path: path.join(outDir, `compare_${i + 1}.png`),
    })
  }
  console.log(`captured ${count} sections`)
} finally {
  await browser.close()
}
