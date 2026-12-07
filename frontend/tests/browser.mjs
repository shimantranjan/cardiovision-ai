import assert from 'node:assert/strict'
import { createHash } from 'node:crypto'
import { chromium } from 'playwright-core'

const base = process.env.CARDIOVISION_TEST_URL || 'http://127.0.0.1:5173'
const browser = await chromium.launch({
  ...(process.env.CHROME_PATH ? { executablePath: process.env.CHROME_PATH } : {}),
  headless: true,
})
const failures = []
const page = await browser.newPage({ viewport: { width: 1440, height: 1100 }, colorScheme: 'light', reducedMotion: 'reduce' })
page.setDefaultTimeout(12_000)
let createdPrediction
let expectedNetworkError = false
page.on('pageerror', error => failures.push(error.stack ?? error.message))
page.on('console', entry => {
  if (entry.type() === 'error' && !expectedNetworkError) failures.push(`${entry.text()} ${entry.location().url}`)
})
page.on('response', response => {
  if (response.status() >= 400 && !expectedNetworkError) failures.push(`HTTP ${response.status()} ${response.url()}`)
})
const routes = [
  ['/', 'Research overview'],
  ['/analysis', 'Retinal analysis'],
  ['/explainability', 'Explainability laboratory'],
  ['/vascular', 'Vascular analysis'],
  ['/performance', 'Model performance'],
  ['/dataset', 'Dataset intelligence'],
  ['/training', 'Training center'],
  ['/history', 'Prediction history'],
  ['/reports', 'Research reports'],
  ['/settings', 'System settings'],
]

async function heading(title) {
  await page.getByRole('heading', { name: title, exact: true }).first().waitFor()
}

async function go(path, title) {
  await page.goto(`${base}${path}`)
  await heading(title)
  await page.getByRole('banner').getByText('API online', { exact: true }).waitFor()
}

async function assertNoOverflow(width) {
  const range = await page.evaluate(() => [document.documentElement.scrollWidth, innerWidth])
  assert(range[0] <= range[1], `Horizontal overflow at ${width}px on ${page.url()}: ${range[0]} > ${range[1]}`)
}

async function setTheme(name, resolved = name.toLowerCase()) {
  await page.getByRole('button', { name: /^Color theme:/ }).click()
  await page.locator('.theme-options').getByText(name, { exact: true }).click()
  await page.locator(`html[data-theme=${resolved}]`).waitFor()
  await page.keyboard.press('Escape')
}

async function overview() {
  await go('/', 'Research overview')
  await page.getByText('Audit passed', { exact: true }).first().waitFor()
  await page.getByText('2,903', { exact: true }).first().waitFor()
  await page.getByText('5,806', { exact: true }).first().waitFor()
}

async function screenshot(path) {
  if (!path) return
  await page.waitForLoadState('networkidle')
  await page.evaluate(() => document.fonts.ready)
  await page.evaluate(() => document.activeElement instanceof HTMLElement && document.activeElement.blur())
  await page.screenshot({ path, animations: 'disabled' })
}

try {
  await overview()
  await setTheme('Light')
  assert.equal(await page.locator('body').evaluate(body => getComputedStyle(body).backgroundColor), 'rgb(245, 248, 250)')
  const hero = page.locator('.overview-hero')
  const heroBackground = await hero.evaluate(element => getComputedStyle(element, '::before').backgroundImage)
  assert.match(heroBackground, /retina-hero\.webp/)
  const artwork = await page.request.get(`${base}/retina-hero.webp`)
  assert.equal(artwork.status(), 200)
  assert.equal(createHash('sha256').update(await artwork.body()).digest('hex'),
    '21cc7d78231f6008b5fa02f908e9f7c74a140c037c947375a3b076e957f64ef9')
  await screenshot(process.env.CARDIOVISION_SCREENSHOT)
  await setTheme('Dark')
  await overview()
  assert.equal(await page.locator('html').getAttribute('data-theme'), 'dark', 'Dark theme must survive reload')
  assert.equal(await page.locator('meta[name="theme-color"]').getAttribute('content'), '#000000')
  assert.deepEqual(await page.locator('body').evaluate(body => {
    const style = getComputedStyle(body)
    return [style.backgroundColor, style.backgroundImage]
  }), ['rgb(0, 0, 0)', 'none'])
  assert.equal(await hero.evaluate(element => getComputedStyle(element, '::before').backgroundImage), heroBackground)
  await screenshot(process.env.CARDIOVISION_DARK_SCREENSHOT)
  for (const [route, title] of routes) {
    await go(route, title)
    await page.waitForLoadState('networkidle')
    assert.equal(await page.getByRole('alert').count(), 0, `Unexpected API error on ${route}`)
    await assertNoOverflow(1440)
  }
  await setTheme('System', 'light')
  await page.emulateMedia({ colorScheme: 'dark' })
  await page.locator('html[data-theme=dark]').waitFor()
  await page.emulateMedia({ colorScheme: 'light' })
  await page.locator('html[data-theme=light]').waitFor()

  await overview()
  await page.getByRole('button', { name: 'Collapse sidebar' }).click()
  await page.getByRole('button', { name: 'Expand sidebar' }).waitFor()
  await page.reload()
  await page.getByRole('button', { name: 'Expand sidebar' }).click()
  await page.getByRole('link', { name: 'New retinal analysis' }).click()
  const input = page.getByLabel('Fundus image file')
  await input.setInputFiles({ name: 'readme.txt', mimeType: 'text/plain', buffer: Buffer.from('wrong format') })
  await page.getByRole('alert').getByText('Choose a PNG or JPEG image.').waitFor()
  const fundus = process.env.CARDIOVISION_TEST_FUNDUS
  if (fundus) {
    await input.setInputFiles(fundus)
    await page.getByRole('img', { name: 'Selected fundus image' }).waitFor()
    await page.getByText(/512\s*×\s*512/).first().waitFor()
    await page.getByRole('checkbox', { name: 'Extract vascular measurements' }).check()
    const response = page.waitForResponse(reply => reply.url().endsWith('/api/v1/predictions') && reply.request().method() === 'POST')
    await page.getByRole('button', { name: 'Analyze image', exact: true }).click()
    const reply = await response
    assert.equal(reply.status(), 200, `Real analysis responded with ${reply.status()}`)
    const prediction = await reply.json()
    assert(prediction.id && prediction.model?.architecture && prediction.explanation?.heatmap)
    createdPrediction = `${base}/api/v1/predictions/${prediction.id}`
    assert.equal(prediction.threshold, prediction.model.threshold)
    assert.equal(prediction.prediction.class_id, Number(prediction.probabilities.abnormal >= prediction.threshold))
    assert.equal(prediction.explanation.target_class, prediction.prediction.class_id)
    const method = prediction.model.source_image_size ? 'technical_image_quality_and_source_resolution' : 'technical_image_quality'
    assert.equal(prediction.uncertainty.input_domain_check.method, method)
    await heading('Prediction result')
    await page.getByText('Not assessed', { exact: true }).waitFor()
    await page.getByText('Input domain check', { exact: true }).click()
    assert.equal(await page.getByText('[object Object]', { exact: true }).count(), 0)
    await page.getByRole('img', { name: 'Grad-CAM activated image regions' }).waitFor()
    await page.getByText(/^vessel density$/i).first().waitFor()
    const savedReport = await page.request.get(`${createdPrediction}/report`)
    assert.equal(savedReport.status(), 200)
    await page.getByRole('link', { name: 'View research report' }).click()
    await heading('Retinal analysis report')
    await page.getByRole('button', { name: 'Print or save PDF' }).waitFor()
    await page.emulateMedia({ media: 'print', colorScheme: 'dark' })
    await page.locator('html[data-theme=dark]').waitFor()
    assert.equal(await page.locator('.topbar').isVisible(), false)
    assert.equal(await page.locator('html').evaluate(root => getComputedStyle(root).backgroundColor), 'rgb(255, 255, 255)')
    await heading('Retinal analysis report')
    const pdf = await page.pdf({ format: 'A4', printBackground: true })
    assert.equal(pdf.subarray(0, 4).toString(), '%PDF')
    await page.emulateMedia({ media: 'screen', colorScheme: 'light' })

    await page.getByRole('button', { name: 'Start presentation' }).click()
    await heading('Research overview')
    const next = page.getByRole('button', { name: 'Next presentation stage' })
    assert.equal(await page.getByRole('navigation', { name: 'Main navigation' }).count(), 0)
    await next.click()
    await heading('Dataset intelligence')
    await next.click()
    await heading('Retinal analysis')
    await next.click()
    await heading('Prediction result')
    await next.click()
    await heading('Explainability laboratory')
    await page.getByRole('img', { name: 'Grad-CAM activated image regions' }).waitFor()
    await page.getByRole('button', { name: 'Expand Original', exact: true }).click()
    await page.getByRole('dialog', { name: 'Expanded retinal image' }).waitFor()
    await page.getByRole('button', { name: 'Close expanded image' }).click()
    await page.getByRole('slider', { name: 'Heatmap opacity' }).focus()
    await page.keyboard.press('End')
    assert.equal(await page.getByRole('slider', { name: 'Heatmap opacity' }).inputValue(), '100')
    await page.getByRole('button', { name: 'Reset', exact: true }).click()
    await next.click()
    await heading('Vascular measurements')
    await heading('Training feature correlations')
    await next.click()
    await heading('Model performance')
    await page.getByRole('img', { name: 'ROC curve' }).waitFor()
    await page.getByLabel('Partition').selectOption('test')
    await heading('95% bootstrap confidence intervals')
    await next.click()
    await heading('Retinal analysis report')
    await page.getByRole('button', { name: 'Exit presentation' }).click()
    await page.getByRole('navigation', { name: 'Main navigation' }).waitFor()

    await go('/history', 'Prediction history')
    await page.getByRole('link', { name: prediction.id.slice(0, 8), exact: true }).first().waitFor()
    await page.getByRole('link', { name: `Open report ${prediction.id.slice(0, 8)}`, exact: true }).waitFor()
    await page.getByRole('button', { name: `Delete prediction ${prediction.id.slice(0, 8)}`, exact: true }).click()
    const confirm = page.getByRole('dialog', { name: 'Delete prediction?' })
    await confirm.getByRole('button', { name: 'Cancel', exact: true }).click()
    await page.getByRole('link', { name: prediction.id.slice(0, 8), exact: true }).first().waitFor()
  }
  for (const width of [1180, 850, 390, 320]) {
    await page.setViewportSize({ width, height: 844 })
    for (const [path, title] of routes.filter(([path]) => ['/', '/analysis', '/performance', '/training'].includes(path))) {
      await go(path, title)
      await page.waitForLoadState('networkidle')
      await assertNoOverflow(width)
    }
  }
  await overview()
  assert.match(await hero.evaluate(element => getComputedStyle(element, '::before').backgroundImage), /retina-hero\.webp/)
  await page.getByRole('button', { name: 'Open navigation' }).click()
  await page.getByRole('dialog', { name: 'Workspace navigation' }).getByRole('link', { name: 'Dataset Intelligence' }).click()
  await heading('Dataset intelligence')
  await assertNoOverflow(320)
  expectedNetworkError = true
  await page.route('**/api/v1/health', route => route.fulfill({ status: 503, contentType: 'application/json', body: '{"detail":"Backend offline"}' }))
  await page.route('**/api/v1/model/status', route => route.fulfill({ status: 503, contentType: 'application/json', body: '{"detail":"Model status unavailable"}' }))
  await page.goto(`${base}/analysis`)
  await page.getByRole('banner').getByText('API offline', { exact: true }).waitFor()
  await page.getByRole('alert').getByText('Model status unavailable', { exact: true }).waitFor()
  assert.deepEqual(failures, [])
  console.log(`Verified ${routes.length} routes, three appearance choices, theme persistence, responsive layout, and unavailable states${fundus ? ', plus genuine inference, Grad-CAM, vascular data, history, reports, and the eight-stage presentation' : ''}.`)
} finally {
  if (createdPrediction) await page.request.delete(createdPrediction)
  await browser.close()
}
