import assert from 'node:assert/strict'
import { spawn } from 'node:child_process'
import { once } from 'node:events'
import { mkdtemp, rm } from 'node:fs/promises'
import { createServer as createHttpServer } from 'node:http'
import { randomBytes } from 'node:crypto'
import { tmpdir } from 'node:os'
import { dirname, join, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'
import test from 'node:test'
import react from '@vitejs/plugin-react'
import { createServer as createViteServer } from 'vite'
import { chromium } from 'playwright'

const frontendRoot = resolve(dirname(fileURLToPath(import.meta.url)), '..')
const repoRoot = resolve(frontendRoot, '..')
const backendRoot = join(repoRoot, 'backend')
const python = join(backendRoot, '.venv-agent', 'Scripts', 'python.exe')
const wait = (milliseconds) => new Promise((resolvePromise) => setTimeout(resolvePromise, milliseconds))

async function availablePort() {
  const server = createHttpServer()
  server.listen(0, '127.0.0.1')
  await once(server, 'listening')
  const port = server.address().port
  await new Promise((resolvePromise) => server.close(resolvePromise))
  return port
}

async function waitForCommerce(process, url) {
  const deadline = Date.now() + 15000
  while (Date.now() < deadline) {
    if (process.exitCode !== null) throw new Error('Isolated Commerce test server exited before becoming ready.')
    try {
      const response = await fetch(`${url}/api/v1/health`)
      if (response.ok) return
    } catch {}
    await wait(100)
  }
  throw new Error('Isolated Commerce test server did not become ready.')
}

test('registration, login, protected profile, refresh, logout and validation use isolated real Commerce', async () => {
  const testDataDir = await mkdtemp(join(tmpdir(), 'ordexa-auth-commerce-'))
  const viteEnvDir = await mkdtemp(join(tmpdir(), 'ordexa-auth-vite-env-'))
  const databasePath = join(testDataDir, 'commerce-test.sqlite3').replaceAll('\\', '/')
  const commercePort = await availablePort()
  let agentHealthPort = await availablePort()
  while (agentHealthPort === commercePort) agentHealthPort = await availablePort()
  let vite
  let commerce
  let agentHealth
  let browser
  let page
  const pageErrors = []
  const consoleErrors = []
  const httpErrors = []
  const testEmail = `auth-${crypto.randomUUID()}@example.test`
  const testPassword = 'LocalTestPass123'

  const originalCommerceUrl = process.env.VITE_COMMERCE_API_URL
  const originalAgentUrl = process.env.VITE_AGENT_API_URL
  process.env.VITE_COMMERCE_API_URL = `http://127.0.0.1:${commercePort}`
  process.env.VITE_AGENT_API_URL = `http://127.0.0.1:${agentHealthPort}`

  try {
    agentHealth = createHttpServer((request, response) => {
      response.setHeader('Access-Control-Allow-Origin', request.headers.origin || '*')
      response.setHeader('Access-Control-Allow-Headers', 'Authorization, Content-Type, Accept')
      response.setHeader('Access-Control-Allow-Methods', 'GET, OPTIONS')
      response.setHeader('Content-Type', 'application/json')
      if (request.method === 'OPTIONS') {
        response.writeHead(204)
        response.end()
        return
      }
      response.writeHead(200)
      response.end(JSON.stringify({ status: 'unavailable', agent_ready: false }))
    })
    agentHealth.listen(agentHealthPort, '127.0.0.1')
    await once(agentHealth, 'listening')

    vite = await createViteServer({
      configFile: false,
      plugins: [react()],
      envDir: viteEnvDir,
      root: frontendRoot,
      optimizeDeps: {
        noDiscovery: true,
        include: ['react', 'react-dom/client', 'react/jsx-runtime', 'axios', 'lucide-react'],
      },
      server: { host: '127.0.0.1', port: 0, strictPort: false },
    })
    await vite.listen()
    const vitePort = vite.httpServer.address().port
    const commerceUrl = `http://127.0.0.1:${commercePort}`
    const databaseUrl = `sqlite:///${databasePath}`
    const bootstrap = [
      'import uvicorn',
      'from app.database import Base, engine',
      'from app import models',
      'Base.metadata.create_all(engine)',
      'from app.main import app',
      'uvicorn.run(app, host="127.0.0.1", port=int(__import__("os").environ["ORDEXA_AUTH_TEST_PORT"]), log_level="error")',
    ].join('\n')
    const backendEnv = { ...process.env }
    for (const key of [
      'GEMINI_API_KEY', 'GOOGLE_API_KEY', 'ORDEXA_JWT_SECRET',
      'ORDEXA_DATABASE_URL', 'ORDEXA_CHECKPOINT_DB_PATH', 'ORDEXA_API_BASE_URL',
      'ORDEXA_EVALUATION_MODE', 'ORDEXA_ENVIRONMENT', 'ORDEXA_CORS_ORIGINS',
    ]) delete backendEnv[key]
    Object.assign(backendEnv, {
      ORDEXA_DATABASE_URL: databaseUrl,
      ORDEXA_JWT_SECRET: randomBytes(32).toString('base64url'),
      ORDEXA_ENVIRONMENT: 'development',
      ORDEXA_EVALUATION_MODE: 'false',
      ORDEXA_CORS_ORIGINS: `http://127.0.0.1:${vitePort}`,
      ORDEXA_AUTH_TEST_PORT: String(commercePort),
    })
    commerce = spawn(python, ['-u', '-c', bootstrap], {
      cwd: backendRoot,
      env: backendEnv,
      stdio: 'ignore',
      windowsHide: true,
    })
    await waitForCommerce(commerce, commerceUrl)

    browser = await chromium.launch({ channel: 'msedge', headless: true })
    page = await browser.newPage()
    page.on('pageerror', (error) => pageErrors.push(error.message))
    page.on('console', (message) => { if (message.type() === 'error') consoleErrors.push(message.text()) })
    page.on('response', (response) => {
      if (response.status() >= 400) httpErrors.push({ status: response.status(), url: response.url() })
    })

    await page.goto(`http://127.0.0.1:${vitePort}/register`)
    await page.getByRole('heading', { name: 'Create your account' }).waitFor()
    await page.getByLabel('Full name').fill('Synthetic Auth Tester')
    await page.getByLabel('Email').fill(testEmail)
    await page.getByLabel('Password').fill('password123')
    await page.getByLabel('Delivery address').fill('123 Test Street, Pune')
    await page.getByLabel('City').fill('Pune')
    await page.getByRole('button', { name: 'Create account' }).click()
    await page.getByRole('alert').getByText(/uppercase letter, a lowercase letter, and a number/i).waitFor()

    await page.getByLabel('Password').fill(testPassword)
    await page.route(`${commerceUrl}/api/v1/auth/register`, async (route) => {
      await wait(250)
      await route.continue()
    })
    await page.getByRole('button', { name: 'Create account' }).click()
    const pendingButton = page.getByRole('button', { name: 'Please wait…' })
    await pendingButton.waitFor()
    assert.equal(await pendingButton.isDisabled(), true, 'registration cannot be submitted twice while pending')
    await page.getByRole('heading', { name: 'What sounds good?' }).waitFor()
    await page.unroute(`${commerceUrl}/api/v1/auth/register`)

    const storedToken = await page.evaluate(() => localStorage.getItem('ordexa.accessToken.v1'))
    assert.ok(storedToken, 'a real Commerce registration response must provide a token')
    assert.ok(await page.getByText(testEmail).count())
    await page.getByRole('link', { name: 'Profile' }).click()
    await page.getByRole('heading', { name: 'Profile and preferences' }).waitFor()
    assert.equal(await page.getByLabel('Full name').inputValue(), 'Synthetic Auth Tester')
    await page.reload()
    await page.getByRole('heading', { name: 'Profile and preferences' }).waitFor()
    assert.equal(await page.getByLabel('Email').inputValue(), testEmail)

    await page.getByRole('button', { name: 'Log out' }).click()
    await page.getByRole('heading', { name: 'Welcome back' }).waitFor()
    assert.equal(await page.evaluate(() => localStorage.getItem('ordexa.accessToken.v1')), null)
    await page.goto(`http://127.0.0.1:${vitePort}/profile`)
    await page.getByRole('heading', { name: 'Welcome back' }).waitFor()

    await page.getByLabel('Email').fill(testEmail)
    await page.getByLabel('Password').fill('WrongPassword123')
    await page.getByRole('button', { name: 'Sign in' }).click()
    await page.getByRole('alert').getByText('Invalid email or password').waitFor()

    await page.getByLabel('Password').fill(testPassword)
    await page.getByRole('button', { name: 'Sign in' }).click()
    await page.getByRole('heading', { name: 'What sounds good?' }).waitFor()
    await page.reload()
    await page.getByRole('heading', { name: 'What sounds good?' }).waitFor()
    await page.getByRole('link', { name: 'Profile' }).click()
    await page.getByRole('heading', { name: 'Profile and preferences' }).waitFor()

    await page.getByRole('button', { name: 'Log out' }).click()
    await page.getByRole('heading', { name: 'Welcome back' }).waitFor()
    await page.goto(`http://127.0.0.1:${vitePort}/register`)
    await page.getByLabel('Full name').fill('Synthetic Auth Tester')
    await page.getByLabel('Email').fill(testEmail.toUpperCase())
    await page.getByLabel('Password').fill(testPassword)
    await page.getByLabel('Delivery address').fill('123 Test Street, Pune')
    await page.getByLabel('City').fill('Pune')
    await page.getByRole('button', { name: 'Create account' }).click()
    await page.getByRole('alert').getByText('Email is already registered').waitFor()

    assert.deepEqual(pageErrors, [])
    assert.ok(httpErrors.some(({ status, url }) => status === 401 && url.includes('/api/v1/auth/login')))
    assert.ok(httpErrors.some(({ status, url }) => status === 409 && url.includes('/api/v1/auth/register')))
    const unexpectedConsoleErrors = consoleErrors.filter((text) => (
      !text.includes('401 (Unauthorized)')
      && !text.includes('409 (Conflict)')
      && !text.includes('404 (Not Found)')
    ))
    assert.deepEqual(unexpectedConsoleErrors, [])
  } finally {
    if (browser) await browser.close()
    if (vite) await vite.close()
    if (agentHealth) await new Promise((resolvePromise) => agentHealth.close(resolvePromise))
    if (commerce && commerce.exitCode === null) {
      commerce.kill()
      await once(commerce, 'exit')
    }
    if (originalCommerceUrl === undefined) delete process.env.VITE_COMMERCE_API_URL
    else process.env.VITE_COMMERCE_API_URL = originalCommerceUrl
    if (originalAgentUrl === undefined) delete process.env.VITE_AGENT_API_URL
    else process.env.VITE_AGENT_API_URL = originalAgentUrl
    await rm(viteEnvDir, { recursive: true, force: true })
    await rm(testDataDir, { recursive: true, force: true, maxRetries: 10, retryDelay: 200 })
  }
})
