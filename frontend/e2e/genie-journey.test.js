import assert from 'node:assert/strict'
import { once } from 'node:events'
import { mkdtemp, rm } from 'node:fs/promises'
import { createServer as createHttpServer } from 'node:http'
import { tmpdir } from 'node:os'
import { dirname, join, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'
import test from 'node:test'
import react from '@vitejs/plugin-react'
import { createServer as createViteServer } from 'vite'
import { chromium } from 'playwright'

const frontendRoot = resolve(dirname(fileURLToPath(import.meta.url)), '..')
const wait = (ms) => new Promise((resolvePromise) => setTimeout(resolvePromise, ms))
const corsHeaders = {
  'Access-Control-Allow-Origin': '*',
  'Access-Control-Allow-Headers': 'Authorization, Content-Type, Accept',
  'Access-Control-Allow-Methods': 'GET, POST, PATCH, DELETE, OPTIONS',
}

test('Genie browser journey: streamed chat, cart, approved checkout, tracking and cancellation', async () => {
  const oldAgentUrl = process.env.VITE_AGENT_API_URL
  const oldCommerceUrl = process.env.VITE_COMMERCE_API_URL
  const envDir = await mkdtemp(join(tmpdir(), 'ordexa-vite-empty-env-'))
  const screenshotDir = await mkdtemp(join(tmpdir(), 'ordexa-stage4-screenshots-'))
  let agentServer
  let vite
  let browser
  let page
  const pageErrors = []
  const consoleErrors = []
  const state = {
    quantity: 0,
    approved: false,
    budgetAcknowledged: false,
    orderStatus: null,
    previewId: 'PREVIEW-E2E-001',
    orderId: 'ORD-E2E-001',
    commerceCalls: [],
    streamCalls: 0,
    profileReads: 0,
    previewFailures: 1,
    placementFailures: 1,
    previewCount: 0,
  }
  const user = {
    id: 'user-e2e-local',
    full_name: 'Local Genie Tester',
    email: 'genie.browser@example.test',
    phone_number: null,
    delivery_address: '123 Test Street, Bengaluru',
    city: 'Bengaluru',
    dietary_preference: 'veg',
    allergens: ['peanut'],
    default_order_budget: '500.00',
  }

  function cartData() {
    const unitPrice = 343
    const subtotal = unitPrice * state.quantity
    return {
      items: state.quantity ? [{
        dish_id: 'D0001',
        dish_name: 'Mysore Masala Dosa',
        restaurant_id: 'R001',
        restaurant_name: 'Test Udupi Kitchen',
        quantity: state.quantity,
        unit_price: unitPrice,
        subtotal,
      }] : [],
      item_count: state.quantity,
      total: subtotal,
    }
  }

  function orderData(status = state.orderStatus) {
    return {
      order_id: state.orderId,
      confirmation_id: state.previewId,
      status,
      delivery_address: user.delivery_address,
      restaurant_name: 'Test Udupi Kitchen',
      items: [{
        dish_id: 'D0001',
        dish_name: 'Mysore Masala Dosa',
        restaurant_id: 'R001',
        restaurant_name: 'Test Udupi Kitchen',
        quantity: 2,
        unit_price: 343,
        subtotal: 686,
      }],
      item_count: 2,
      subtotal: 686,
      delivery_fee: 30,
      total: 716,
      created_at: '2026-12-25T10:00:00+05:30',
      prep_minutes: 18,
      travel_minutes: 9,
      eta_minutes: 27,
      distance_km: 3.4,
      eta_available: true,
      eta_unavailable_reason: null,
    }
  }

  function jsonResponse(response, status = 200) {
    response.writeHead(status, { ...corsHeaders, 'Content-Type': 'application/json' })
    response.end(JSON.stringify(response.body))
  }

  async function startAgentMock() {
    agentServer = createHttpServer(async (request, response) => {
      response.setHeader('Access-Control-Allow-Origin', '*')
      response.setHeader('Access-Control-Allow-Headers', 'Authorization, Content-Type, Accept')
      response.setHeader('Access-Control-Allow-Methods', 'GET, POST, OPTIONS')
      if (request.method === 'OPTIONS') {
        response.writeHead(204)
        response.end()
        return
      }
      if (request.method === 'GET' && request.url === '/api/v1/assistant/ready') {
        jsonResponse({ writeHead: (...args) => response.writeHead(...args), end: (body) => response.end(body), body: { status: 'healthy', agent_ready: true } })
        return
      }
      if (request.method !== 'POST' || request.url !== '/api/v1/assistant/chat/stream') {
        response.writeHead(404, { ...corsHeaders, 'Content-Type': 'application/json' })
        response.end(JSON.stringify({ detail: 'Not found' }))
        return
      }

      const chunks = []
      for await (const chunk of request) chunks.push(chunk)
      const body = JSON.parse(Buffer.concat(chunks).toString('utf8'))
      state.streamCalls += 1
      response.writeHead(200, {
        ...corsHeaders,
        'Content-Type': 'text/event-stream',
        'Cache-Control': 'no-cache',
        Connection: 'keep-alive',
      })
      const emit = (type, data) => response.write(`event: ${type}\ndata: ${JSON.stringify(data)}\n\n`)

      if (/^interrupt/i.test(body.message)) {
        emit('tool_start', { call_id: 'interrupted-view', name: 'view_cart', summary: 'Viewing cart' })
        emit('text', { text: 'I started checking the cart. ' })
        emit('error', { message: 'The assistant could not complete this response.' })
        response.end()
        return
      } else if (/recover/i.test(body.message)) {
        emit('tool_start', { call_id: 'recovery-view', name: 'view_cart', summary: 'Viewing cart' })
        emit('tool_result', { call_id: 'recovery-view', name: 'view_cart', status: 'completed', summary: 'Cart is empty' })
        emit('text', { text: 'I recovered and confirmed that the cart is empty.' })
      } else if (/blocked dish/i.test(body.message)) {
        emit('tool_start', { name: 'add_to_cart', summary: 'Adding requested dish' })
        await wait(50)
        emit('tool_result', { name: 'add_to_cart', status: 'failed', summary: 'Commerce rejected this dish' })
        emit('error', { message: 'A Commerce operation failed. Please retry.' })
        response.end()
        return
      } else if (/track/i.test(body.message)) {
        emit('tool_start', { name: 'track_order', summary: 'Checking the latest order status' })
        await wait(80)
        emit('tool_result', { name: 'track_order', status: 'completed', summary: `Order ${state.orderId}: ${state.orderStatus}` })
        await wait(80)
        emit('text', { text: `Your order ${state.orderId} is ${state.orderStatus}.` })
      } else {
        emit('tool_start', { name: 'search_restaurants', summary: 'Looking for vegetarian restaurants in Bengaluru' })
        await wait(80)
        emit('tool_result', { name: 'search_restaurants', status: 'completed', summary: 'Found Test Udupi Kitchen' })
        await wait(80)
        emit('text', { text: 'I found a vegetarian restaurant. ' })
        await wait(180)
        emit('text', { text: 'I added Mysore Masala Dosa to your cart.' })
        emit('tool_start', { name: 'add_to_cart', summary: 'Adding Mysore Masala Dosa' })
        state.quantity = 1
        await wait(80)
        emit('tool_result', { name: 'add_to_cart', status: 'completed', summary: 'Added one dish' })
      }
      await wait(50)
      emit('done', { session_id: body.session_id })
      response.end()
    })
    agentServer.listen(0, '127.0.0.1')
    await once(agentServer, 'listening')
    return `http://127.0.0.1:${agentServer.address().port}`
  }

  async function respond(route, body, status = 200) {
    await route.fulfill({
      status,
      headers: corsHeaders,
      contentType: 'application/json',
      body: JSON.stringify(body),
    })
  }

  try {
    const agentUrl = await startAgentMock()
    process.env.VITE_AGENT_API_URL = agentUrl
    process.env.VITE_COMMERCE_API_URL = 'http://127.0.0.1:8002'
    vite = await createViteServer({
      configFile: false,
      plugins: [react()],
      envDir,
      root: frontendRoot,
      optimizeDeps: {
        noDiscovery: true,
        include: ['react', 'react-dom/client', 'react/jsx-runtime', 'axios', 'lucide-react'],
      },
      server: {
        host: '127.0.0.1',
        port: 0,
        strictPort: false,
        fs: { allow: [frontendRoot] },
      },
      logLevel: 'error',
    })
    await vite.listen()
    const address = vite.httpServer.address()
    assert.ok(address && typeof address === 'object')

    browser = await chromium.launch({ channel: 'msedge', headless: true })
    const context = await browser.newContext({ viewport: { width: 1440, height: 1000 } })
    page = await context.newPage()
    page.on('pageerror', (error) => pageErrors.push(error.message))
    page.on('console', (message) => { if (message.type() === 'error') consoleErrors.push(message.text()) })

    // All pages in this browser context (including cross-tab checks) must use
    // the deterministic Commerce mock; page.route only covers the first tab.
    await context.route('http://127.0.0.1:8002/**', async (route) => {
      const request = route.request()
      const url = new URL(request.url())
      const method = request.method()
      const path = url.pathname
      state.commerceCalls.push(`${method} ${path}`)
      if (method === 'OPTIONS') {
        await route.fulfill({ status: 204, headers: corsHeaders })
        return
      }
      if (method === 'POST' && path === '/api/v1/auth/login') {
        await respond(route, { access_token: 'e2e-only-token', user })
      } else if (method === 'GET' && path === '/api/v1/users/me') {
        state.profileReads += 1
        await respond(route, user)
      } else if (method === 'PATCH' && path === '/api/v1/users/me') {
        Object.assign(user, request.postDataJSON())
        await respond(route, user)
      } else if (method === 'GET' && path === '/api/v1/cart') {
        await respond(route, cartData())
      } else if (method === 'PATCH' && path === '/api/v1/cart/items/D0001') {
        state.quantity = request.postDataJSON().quantity
        await respond(route, cartData())
      } else if (method === 'DELETE' && path === '/api/v1/cart/items/D0001') {
        state.quantity = 0
        await respond(route, cartData())
      } else if (method === 'POST' && path === '/api/v1/orders/preview') {
        if (state.previewFailures > 0) {
          state.previewFailures -= 1
          await respond(route, { detail: 'Temporary preview failure; retry is available.' }, 503)
          return
        }
        state.previewCount += 1
        if (state.previewCount > 1) state.previewId = `PREVIEW-E2E-00${state.previewCount}`
        state.approved = false
        state.budgetAcknowledged = false
        const cart = cartData()
        await respond(route, {
          confirmation_id: state.previewId,
          expires_in_seconds: 300,
          delivery_address: user.delivery_address,
          restaurant_name: 'Test Udupi Kitchen',
          items: cart.items,
          item_count: cart.item_count,
          subtotal: cart.total,
          delivery_fee: 30,
          total: cart.total + 30,
          requires_big_order_ack: false,
          budget_limit: Number(user.default_order_budget),
          over_budget: cart.total + 30 > Number(user.default_order_budget),
          requires_budget_ack: cart.total + 30 > Number(user.default_order_budget),
          eta_available: true,
          eta_minutes: 27,
          prep_minutes: 18,
          travel_minutes: 9,
          distance_km: 3.4,
        })
      } else if (method === 'POST' && path === '/api/v1/orders/approval') {
        state.approved = true
        await respond(route, { confirmation_id: state.previewId, approved: true, requires_budget_ack: true, requires_large_order_ack: false, total: 716 })
      } else if (method === 'POST' && path === '/api/v1/orders/acknowledgement') {
        const ack = request.postDataJSON()
        if (!state.approved || ack.confirmation_id !== state.previewId || ack.acknowledged_total !== 716 || ack.acknowledgement_type !== 'budget') {
          await respond(route, { detail: 'Invalid acknowledgement' }, 400)
        } else {
          state.budgetAcknowledged = true
          await respond(route, { confirmation_id: state.previewId, acknowledgement_type: 'budget', acknowledged_total: 716, recorded: true })
        }
      } else if (method === 'POST' && path === '/api/v1/orders') {
        if (state.placementFailures > 0) {
          state.placementFailures -= 1
          await respond(route, { detail: 'Temporary Commerce timeout.' }, 503)
          return
        }
        if (!state.approved || !state.budgetAcknowledged) {
          await respond(route, { detail: 'Approval and budget acknowledgement required' }, 400)
        } else {
          state.orderStatus = 'placed'
          state.quantity = 0
          await respond(route, orderData(), 201)
        }
      } else if (method === 'GET' && path === '/api/v1/orders') {
        await respond(route, state.orderStatus ? [orderData()] : [])
      } else if (method === 'GET' && path === `/api/v1/orders/${state.orderId}`) {
        await respond(route, orderData())
      } else if (method === 'POST' && path === `/api/v1/orders/${state.orderId}/cancel`) {
        if (!['placed', 'accepted'].includes(state.orderStatus)) {
          await respond(route, { detail: 'This order can no longer be cancelled.' }, 400)
        } else {
          state.orderStatus = 'cancelled'
          await respond(route, { status: 'cancelled', message: 'Order cancelled.' })
        }
      } else {
        await respond(route, { detail: 'Unexpected Commerce request in browser test' }, 404)
      }
    })
    await context.route('https://fonts.googleapis.com/**', (route) => route.fulfill({
      status: 200,
      contentType: 'text/css',
      body: '',
    }))

    await page.goto(`http://127.0.0.1:${address.port}/login`)
    await page.getByRole('heading', { name: 'Welcome back' }).waitFor()
    await page.getByRole('heading', { name: 'Good food starts with a better question.' }).waitFor()
    assert.ok(await page.getByText('Explore menus and prices').count())
    for (const viewport of [
      { width: 360, height: 800 }, { width: 390, height: 844 },
      { width: 768, height: 1024 }, { width: 1024, height: 768 },
      { width: 1366, height: 768 }, { width: 1920, height: 1080 },
    ]) {
      await page.setViewportSize(viewport)
      assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth), `auth layout overflows at ${viewport.width}px`)
      assert.ok(await page.getByLabel('Email').isVisible())
    }
    await page.setViewportSize({ width: 360, height: 800 })
    await page.screenshot({ path: join(screenshotDir, 'auth-mobile.png'), fullPage: true })
    await page.getByLabel('Email').fill(user.email)
    await page.getByLabel('Password').fill('test-password-only')
    await page.getByRole('button', { name: 'Sign in' }).click()
    await page.getByRole('heading', { name: 'What sounds good?' }).waitFor()

    for (const viewport of [
      { width: 360, height: 800 }, { width: 390, height: 844 },
      { width: 768, height: 1024 }, { width: 1024, height: 768 },
      { width: 1366, height: 768 }, { width: 1920, height: 1080 },
    ]) {
      await page.setViewportSize(viewport)
      assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth), `chat layout overflows at ${viewport.width}px`)
      assert.ok(await page.getByRole('textbox', { name: 'Message Ordexa' }).isVisible())
    }
    await page.setViewportSize({ width: 360, height: 800 })
    assert.ok(!(await page.locator('.sidebar').getAttribute('class')).includes('sidebar-open'), 'mobile navigation starts closed')
    const mobileCartRect = await page.getByRole('button', { name: /^Open cart/ }).boundingBox()
    const mobileComposerRect = await page.locator('.composer-area').boundingBox()
    assert.ok(mobileCartRect.y + mobileCartRect.height < mobileComposerRect.y, 'cart entry stays above the mobile composer')
    await page.screenshot({ path: join(screenshotDir, 'chat-mobile.png'), fullPage: true })
    const mobileCartButton = page.getByRole('button', { name: /^Open cart/ })
    await mobileCartButton.click()
    await page.getByRole('dialog', { name: 'Your cart' }).waitFor()
    await page.screenshot({ path: join(screenshotDir, 'cart-mobile.png'), fullPage: true })
    await page.getByRole('button', { name: 'Close cart' }).click()
    await page.getByRole('dialog', { name: 'Your cart' }).waitFor({ state: 'detached' })
    await page.getByRole('button', { name: 'Open navigation' }).click()
    await page.getByRole('navigation', { name: 'Main navigation' }).getByRole('link', { name: 'Orders' }).waitFor()
    assert.ok((await page.locator('.sidebar').getAttribute('class')).includes('sidebar-open'))
    await page.waitForTimeout(250)
    const mobileSidebarRect = await page.locator('.sidebar').boundingBox()
    assert.ok(mobileSidebarRect && mobileSidebarRect.x >= 0, 'mobile navigation drawer is fully visible after opening')
    await page.screenshot({ path: join(screenshotDir, 'navigation-mobile.png'), fullPage: true })
    await page.setViewportSize({ width: 1440, height: 1000 })

    const composer = page.getByRole('textbox', { name: 'Message Ordexa' })
    await composer.fill('Find vegetarian restaurants and add Mysore Masala Dosa to my cart')
    await page.getByRole('button', { name: 'Send message' }).click()
    await page.getByText('Searching restaurants').waitFor()
    await page.getByText('I found a vegetarian restaurant.', { exact: false }).waitFor()
    await page.getByText('Adding to cart').waitFor()
    await page.getByText('I added Mysore Masala Dosa to your cart.', { exact: false }).waitFor()
    await page.locator('.cart-item').getByText('Mysore Masala Dosa').waitFor()
    assert.equal((await page.locator('.cart-item-actions span').textContent()).trim(), '1')

    const secondTab = await context.newPage()
    const sharedAuthToken = await page.evaluate(() => localStorage.getItem('ordexa.accessToken.v1'))
    assert.ok(sharedAuthToken, 'the first tab should have a test login token')
    await secondTab.addInitScript((token) => localStorage.setItem('ordexa.accessToken.v1', token), sharedAuthToken)
    // Seed this isolated test tab with the same synthetic account token, then
    // exercise cross-tab cart and profile synchronization in the shared origin.
    await secondTab.goto(`http://127.0.0.1:${address.port}/`)
    await secondTab.locator('.app-shell').waitFor()
    await secondTab.locator('.cart-item').getByText('Mysore Masala Dosa').waitFor()
    await secondTab.getByRole('button', { name: 'Increase Mysore Masala Dosa' }).click()
    await page.waitForFunction(() => document.querySelector('.cart-item-actions span')?.textContent?.trim() === '2')
    const profileReadsBeforeUpdate = state.profileReads
    await secondTab.goto(`http://127.0.0.1:${address.port}/profile`)
    await secondTab.getByRole('heading', { name: 'Profile and preferences' }).waitFor()
    await secondTab.getByLabel('Dietary preference').selectOption('nonveg')
    await secondTab.getByRole('button', { name: 'Save changes' }).click()
    await secondTab.getByText('Your profile was updated.').waitFor()
    for (let attempt = 0; attempt < 20 && state.profileReads <= profileReadsBeforeUpdate; attempt += 1) {
      await page.waitForTimeout(50)
    }
    assert.ok(state.profileReads > profileReadsBeforeUpdate)
    const profileReadsBeforeAddressUpdate = state.profileReads
    await secondTab.getByLabel('Delivery address').fill('Bengaluru')
    await secondTab.getByRole('button', { name: 'Save changes' }).click()
    await secondTab.getByText('Your profile was updated.').waitFor()
    for (let attempt = 0; attempt < 20 && state.profileReads <= profileReadsBeforeAddressUpdate; attempt += 1) {
      await page.waitForTimeout(50)
    }
    assert.ok(state.profileReads > profileReadsBeforeAddressUpdate)
    await secondTab.close()
    await page.getByRole('link', { name: 'Preview and checkout' }).first().click()
    await page.getByRole('heading', { name: 'Order preview' }).waitFor()
    assert.equal(await page.getByRole('button', { name: 'Create order preview' }).isDisabled(), true)
    await page.getByText(/A city name alone is not a complete delivery address/).waitFor()
    assert.equal(state.commerceCalls.filter((call) => call === 'POST /api/v1/orders/preview').length, 0)
    await page.goto(`http://127.0.0.1:${address.port}/profile`)
    await page.getByRole('heading', { name: 'Profile and preferences' }).waitFor()
    await page.getByLabel('Delivery address').fill('123 Test Street, Bengaluru')
    await page.getByRole('button', { name: 'Save changes' }).click()
    await page.getByText('Your profile was updated.').waitFor()
    await page.goto(`http://127.0.0.1:${address.port}/checkout`)
    await page.getByRole('heading', { name: 'Order preview' }).waitFor()
    await page.getByRole('button', { name: 'Create order preview' }).click()
    await page.getByRole('alert').getByText('Temporary preview failure; retry is available.').waitFor()
    assert.equal(state.commerceCalls.filter((call) => call === 'POST /api/v1/orders/preview').length, 1)
    await page.getByRole('button', { name: 'Create order preview' }).click()
    await page.getByRole('heading', { name: 'Confirm these details' }).waitFor()
    await page.screenshot({ path: join(screenshotDir, 'checkout-preview.png'), fullPage: true })
    await page.locator('.preview-items').getByText(/Mysore Masala Dosa/).waitFor()
    assert.ok(await page.getByText(/686\.00/).count())
    assert.ok(await page.getByText(/716\.00/).count())
    assert.ok(await page.getByText(/Estimated 27 min/).count())
    assert.equal(await page.getByRole('button', { name: 'Acknowledge budget overage' }).isDisabled(), true)
    assert.equal(await page.getByRole('button', { name: 'Place approved order' }).count(), 0)

    await page.getByRole('button', { name: 'Approve this exact preview' }).click()
    await page.getByText('This exact preview is approved for your account.').waitFor()
    await page.getByRole('button', { name: 'Acknowledge budget overage' }).click()
    await page.getByRole('button', { name: 'Budget overage acknowledged' }).waitFor()
    await page.getByRole('button', { name: 'Place approved order' }).click()
    await page.getByRole('alert').getByText(/Commerce did not confirm the result/).waitFor()
    assert.equal(await page.getByRole('button', { name: 'Place approved order' }).count(), 0)
    assert.equal(state.commerceCalls.filter((call) => call === 'POST /api/v1/orders').length, 1)
    await page.getByRole('link', { name: /Check order history/ }).click()
    await page.getByRole('heading', { name: 'Orders', exact: true }).waitFor()
    await page.getByRole('heading', { name: 'No orders yet' }).waitFor()
    await page.goto(`http://127.0.0.1:${address.port}/checkout`)
    await page.getByRole('button', { name: 'Create order preview' }).click()
    await page.getByRole('heading', { name: 'Confirm these details' }).waitFor()
    await page.getByRole('button', { name: 'Approve this exact preview' }).click()
    await page.getByRole('button', { name: 'Acknowledge budget overage' }).click()
    await page.getByRole('button', { name: 'Budget overage acknowledged' }).waitFor()
    await page.getByRole('button', { name: 'Place approved order' }).click()
    await page.getByRole('heading', { name: 'ORD-E2E-001' }).waitFor()
    await page.locator('.cart-empty').waitFor()
    await page.locator('.status-badge.status-placed').waitFor()
    await page.getByRole('button', { name: 'Refresh order status' }).click()
    await page.getByRole('button', { name: 'Cancel order' }).waitFor()
    page.once('dialog', (dialog) => dialog.accept())
    await page.getByRole('button', { name: 'Cancel order' }).click()
    await page.getByText('This order was cancelled.').waitFor()

    await page.getByRole('navigation', { name: 'Main navigation' }).getByRole('link', { name: 'Orders' }).click()
    await page.getByRole('heading', { name: 'Orders', exact: true }).waitFor()
    await page.getByText('cancelled', { exact: true }).waitFor()
    await page.getByRole('link', { name: 'Chat' }).click()
    await composer.fill('Track my order')
    await page.getByRole('button', { name: 'Send message' }).click()
    await page.getByText('Checking order status').waitFor()
    await page.getByText('Your order ORD-E2E-001 is cancelled.', { exact: false }).waitFor()

    await composer.fill('Add a blocked dish to my cart')
    await page.getByRole('button', { name: 'Send message' }).click()
    await page.getByRole('alert').getByText('A Commerce operation failed. Please retry.').waitFor()
    assert.equal(await page.locator('.cart-item').count(), 0)

    await composer.fill('Interrupt this response')
    await page.getByRole('button', { name: 'Send message' }).click()
    await page.getByText('The assistant could not complete this response.').waitFor()
    await page.getByText('Response interrupted before this action completed.').waitFor()
    await composer.fill('Recover after the interrupted response')
    await page.getByRole('button', { name: 'Send message' }).click()
    await page.getByText('I recovered and confirmed that the cart is empty.').waitFor({ timeout: 5000 })

    assert.ok(state.commerceCalls.includes('POST /api/v1/orders/preview'))
    assert.ok(state.commerceCalls.includes('POST /api/v1/orders/approval'))
    assert.ok(state.commerceCalls.includes('POST /api/v1/orders/acknowledgement'))
    assert.ok(state.commerceCalls.includes('POST /api/v1/orders'))
    assert.ok(state.commerceCalls.includes('POST /api/v1/orders/ORD-E2E-001/cancel'))
    assert.equal(state.streamCalls, 5)
    assert.deepEqual(pageErrors, [])
    assert.deepEqual(
      consoleErrors.filter((message) => !message.includes('503 (Service Unavailable)')),
      [],
    )
    assert.equal(consoleErrors.length, 2, 'the only console errors are the controlled preview and placement 503 responses')
    const screenshotPath = join(screenshotDir, 'genie-journey-final.png')
    await page.screenshot({ path: screenshotPath, fullPage: true })
    console.log(`Browser: installed Microsoft Edge via Playwright channel msedge`)
    console.log(`Commerce requests verified: ${state.commerceCalls.length}; streamed Agent mock requests: ${state.streamCalls}`)
    console.log(`Browser errors: ${pageErrors.length} page errors, ${consoleErrors.length} console errors`)
    console.log(`Screenshot: ${screenshotPath}`)
  } catch (error) {
    console.error('Mock stream request count at failure:', state.streamCalls)
    if (page) {
      try { console.error('Browser URL at failure:', page.url()) } catch {}
      try { console.error('Visible page text at failure:', (await page.locator('body').innerText()).slice(0, 500)) } catch {}
      try { console.error('Visible page text tail at failure:', (await page.locator('body').innerText()).slice(-1000)) } catch {}
      if (consoleErrors.length) console.error('Browser console errors:', consoleErrors.slice(0, 8))
      if (pageErrors.length) console.error('Browser page errors:', pageErrors.slice(0, 8))
      try { await page.screenshot({ path: join(screenshotDir, 'genie-journey-failure.png'), fullPage: true }) } catch {}
    }
    throw error
  } finally {
    if (browser) await browser.close()
    if (vite) await vite.close()
    if (agentServer) await new Promise((resolvePromise) => agentServer.close(resolvePromise))
    if (oldAgentUrl === undefined) delete process.env.VITE_AGENT_API_URL
    else process.env.VITE_AGENT_API_URL = oldAgentUrl
    if (oldCommerceUrl === undefined) delete process.env.VITE_COMMERCE_API_URL
    else process.env.VITE_COMMERCE_API_URL = oldCommerceUrl
    await rm(envDir, { recursive: true, force: true })
  }
})
