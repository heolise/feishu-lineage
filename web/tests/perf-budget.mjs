import { BASE_URL, launchBrowser } from './helpers.mjs'

const BUDGET = {
  loadMs: 2500,
  nodes: 30000,
  heapMB: 100,
  bodyHeight: 40000,
}

const browser = await launchBrowser()

try {
  const page = await browser.newPage({ viewport: { width: 1500, height: 1300 } })
  const t0 = Date.now()
  await page.goto(`${BASE_URL}/?perf-budget=1`, { waitUntil: 'load' })
  await page.waitForSelector('.recipe-row', { timeout: 60000 })
  const loadMs = Date.now() - t0

  const metrics = await page.evaluate(() => {
    const nav = performance.getEntriesByType('navigation')[0]
    return {
      nodes: document.querySelectorAll('*').length,
      recipeRows: document.querySelectorAll('.recipe-row').length,
      lanes: document.querySelectorAll('.recipe-lane').length,
      bodyHeight: document.body.scrollHeight,
      domContentLoadedMs: nav ? Math.round(nav.domContentLoadedEventEnd) : null,
      heapMB: performance.memory
        ? +(performance.memory.usedJSHeapSize / 1048576).toFixed(1)
        : null,
    }
  })

  const failures = []
  if (metrics.recipeRows === 0) failures.push('no recipe rows rendered')
  if (loadMs > BUDGET.loadMs) failures.push(`loadMs ${loadMs} > ${BUDGET.loadMs}`)
  if (metrics.nodes > BUDGET.nodes) {
    failures.push(`DOM nodes ${metrics.nodes} > ${BUDGET.nodes}`)
  }
  if (metrics.heapMB != null && metrics.heapMB > BUDGET.heapMB) {
    failures.push(`heap ${metrics.heapMB}MB > ${BUDGET.heapMB}MB`)
  }
  if (metrics.bodyHeight > BUDGET.bodyHeight) {
    failures.push(`body height ${metrics.bodyHeight}px > ${BUDGET.bodyHeight}px`)
  }

  console.log(
    JSON.stringify(
      { BASE_URL, loadMs, ...metrics, budget: BUDGET, failures },
      null,
      2,
    ),
  )
  if (failures.length) process.exitCode = 1
} finally {
  await browser.close()
}
