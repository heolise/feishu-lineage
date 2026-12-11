import { chromium } from 'playwright-core'
import fs from 'node:fs'
import path from 'node:path'
import { fileURLToPath } from 'node:url'

const here = path.dirname(fileURLToPath(import.meta.url))

export const BASE_URL = process.env.BASE_URL || 'http://127.0.0.1:8000'
export const WORK_DIR = path.resolve(here, '..', '..', 'work', 'test-artifacts')

fs.mkdirSync(WORK_DIR, { recursive: true })

export async function waitForFormulaResult(page, timeout = 180000) {
  await page
    .locator('.formula-box, .error')
    .first()
    .waitFor({ state: 'visible', timeout })

  if ((await page.locator('.error').count()) > 0) {
    const message = (await page.locator('.error').innerText()).trim()
    throw new Error(`formula generation failed: ${message}`)
  }
}

export async function launchBrowser() {
  if (process.env.EDGE_PATH) {
    return chromium.launch({
      headless: true,
      executablePath: process.env.EDGE_PATH,
    })
  }

  try {
    return await chromium.launch({ headless: true, channel: 'msedge' })
  } catch {
    // Windows fallback used by this project.
    return chromium.launch({
      headless: true,
      executablePath:
        'C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe',
    })
  }
}
