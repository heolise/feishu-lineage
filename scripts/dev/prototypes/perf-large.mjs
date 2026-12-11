import { BASE_URL, launchBrowser } from '../../../web/tests/helpers.mjs'

const browser = await launchBrowser()

try {
  const page = await browser.newPage({ viewport: { width: 1500, height: 1300 } })
  const t0 = Date.now()
  await page.goto(`${BASE_URL}/?perf=1`, { waitUntil: 'load' })
  await page.waitForSelector('.recipe-row', { timeout: 60000 })
  const loadMs = Date.now() - t0

  const metrics = await page.evaluate(() => {
    const nav = performance.getEntriesByType('navigation')[0]
    return {
      nodes: document.querySelectorAll('*').length,
      recipeRows: document.querySelectorAll('.recipe-row').length,
      sourceChips: document.querySelectorAll('.recipe-source-chips .recipe-chip')
        .length,
      fieldButtons: document.querySelectorAll('.field-btn').length,
      lanes: document.querySelectorAll('.recipe-lane').length,
      bodyHeight: document.body.scrollHeight,
      domContentLoadedMs: nav ? Math.round(nav.domContentLoadedEventEnd) : null,
      loadEventMs: nav ? Math.round(nav.loadEventEnd) : null,
      heapMB: performance.memory
        ? +(performance.memory.usedJSHeapSize / 1048576).toFixed(1)
        : null,
    }
  })

  console.log(JSON.stringify({ BASE_URL, loadMs, ...metrics }, null, 2))
} finally {
  await browser.close()
}
