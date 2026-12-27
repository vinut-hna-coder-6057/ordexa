import test from 'node:test'
import assert from 'node:assert/strict'
import { consumeSseChunk } from '../src/api/sse.js'
import { streamMessage } from '../src/api/agentApi.js'
import { acknowledgeOrder, approveOrder, CART_CHANGE_KEY, commerceApi, getCommerceError, mutationOutcomeUnknown, notifyCartChanged, placeOrder } from '../src/api/commerceApi.js'

test('SSE parser preserves partial frames until the next chunk', () => {
  const first = consumeSseChunk('', 'event: text\ndata: {"text":"Hello"}\n\nevent: tool_start\ndata: {"name":"get_menu"}')
  assert.deepEqual(first.events, [{ type: 'text', text: 'Hello' }])
  assert.equal(first.buffer, 'event: tool_start\ndata: {"name":"get_menu"}')

  const second = consumeSseChunk(first.buffer, '\n\nevent: done\ndata: {}\n\n')
  assert.deepEqual(second.events, [
    { type: 'tool_start', name: 'get_menu' },
    { type: 'done' },
  ])
  assert.equal(second.buffer, '')
})

test('SSE parser skips malformed frames and keeps valid tool failure events', () => {
  const parsed = consumeSseChunk('', 'event: tool_result\ndata: nope\n\nevent: tool_result\ndata: {"name":"cancel_order","status":"failed"}\n\n')
  assert.deepEqual(parsed.events, [{ type: 'tool_result', name: 'cancel_order', status: 'failed' }])
})

test('a stream without a done event is not returned as a completed assistant reply', async () => {
  const originalFetch = globalThis.fetch
  const originalStorage = globalThis.localStorage
  globalThis.localStorage = { getItem: () => null }
  globalThis.fetch = async () => new Response(
    'event: text\ndata: {"text":"Partial answer"}\n\n',
    { headers: { 'Content-Type': 'text/event-stream' } },
  )
  try {
    await assert.rejects(streamMessage('session-incomplete', 'hello'), /ended before completion/)
  } finally {
    globalThis.fetch = originalFetch
    if (originalStorage === undefined) delete globalThis.localStorage
    else globalThis.localStorage = originalStorage
  }
})

test('a completed stream without readable text is not saved as a reply', async () => {
  const originalFetch = globalThis.fetch
  const originalStorage = globalThis.localStorage
  globalThis.localStorage = { getItem: () => null }
  globalThis.fetch = async () => new Response(
    'event: done\ndata: {}\n\n',
    { headers: { 'Content-Type': 'text/event-stream' } },
  )
  try {
    await assert.rejects(streamMessage('session-empty', 'hello'), /without a readable reply/)
  } finally {
    globalThis.fetch = originalFetch
    if (originalStorage === undefined) delete globalThis.localStorage
    else globalThis.localStorage = originalStorage
  }
})

test('mutation errors are separated from outcomes that may have reached Commerce', () => {
  assert.equal(mutationOutcomeUnknown({ code: 'ECONNABORTED' }), true)
  assert.equal(mutationOutcomeUnknown({}), true)
  assert.equal(mutationOutcomeUnknown({ response: { status: 503 } }), true)
  assert.equal(mutationOutcomeUnknown({ response: { status: 409 } }), false)
})

test('Commerce validation errors identify the rejected field without exposing request values', () => {
  const message = getCommerceError({ response: { data: { detail: [
    { loc: ['body', 'password'], msg: 'Value error, Password must contain lowercase, uppercase, and numeric characters', input: 'secret-value' },
    { loc: ['body', 'delivery_address'], msg: 'String should have at least 5 characters', input: 'private address' },
  ] } } })
  assert.match(message, /Password: Password must contain lowercase, uppercase, and numeric characters/)
  assert.match(message, /Delivery address: String should have at least 5 characters/)
  assert.doesNotMatch(message, /secret-value|private address/)
})

test('streamMessage sends the authenticated session and exposes text/tool events in order', async () => {
  const originalFetch = globalThis.fetch
  const originalStorage = globalThis.localStorage
  let request
  globalThis.localStorage = { getItem: (key) => key === 'ordexa.accessToken.v1' ? 'session-token' : null }
  globalThis.fetch = async (url, options) => {
    request = { url, options }
    return new Response([
      'event: tool_start\ndata: {"name":"get_menu","summary":"Loaded menu"}\n\n',
      'event: text\ndata: {"text":"Here are the dishes."}\n\n',
      'event: done\ndata: {"session_id":"chat_1"}\n\n',
    ].join(''), { headers: { 'Content-Type': 'text/event-stream' } })
  }
  try {
    const events = []
    const reply = await streamMessage('chat_1', 'Show the menu', { onEvent: (event) => events.push(event) })
    assert.equal(reply, 'Here are the dishes.')
    assert.deepEqual(events.map((event) => event.type), ['tool_start', 'text', 'done'])
    assert.equal(request.options.headers.Authorization, 'Bearer session-token')
    assert.deepEqual(JSON.parse(request.options.body), { session_id: 'chat_1', message: 'Show the menu' })
  } finally {
    globalThis.fetch = originalFetch
    if (originalStorage === undefined) delete globalThis.localStorage
    else globalThis.localStorage = originalStorage
  }
})

test('checkout approval, exact-total acknowledgements, and placement are separate Commerce requests', async () => {
  const originalAdapter = commerceApi.defaults.adapter
  const originalStorage = globalThis.localStorage
  globalThis.localStorage = { getItem: () => null }
  const requests = []
  commerceApi.defaults.adapter = async (config) => {
    requests.push({ method: config.method, url: config.url, data: config.data })
    return { data: { recorded: true }, status: 200, statusText: 'OK', headers: {}, config }
  }
  try {
    await approveOrder('preview_123')
    await acknowledgeOrder('preview_123', 'budget', 2345.67)
    await acknowledgeOrder('preview_123', 'large_order', 2345.67)
    await placeOrder('preview_123')
  } finally {
    commerceApi.defaults.adapter = originalAdapter
    if (originalStorage === undefined) delete globalThis.localStorage
    else globalThis.localStorage = originalStorage
  }
  assert.deepEqual(requests.map((request) => request.url), [
    '/api/v1/orders/approval',
    '/api/v1/orders/acknowledgement',
    '/api/v1/orders/acknowledgement',
    '/api/v1/orders',
  ])
  assert.deepEqual(JSON.parse(requests[1].data), {
    confirmation_id: 'preview_123', acknowledgement_type: 'budget', acknowledged_total: 2345.67,
  })
  assert.deepEqual(JSON.parse(requests[2].data), {
    confirmation_id: 'preview_123', acknowledgement_type: 'large_order', acknowledged_total: 2345.67,
  })
  assert.deepEqual(JSON.parse(requests[3].data), { confirmation_id: 'preview_123' })
})

test('cart changes notify the current tab and publish a storage event for other tabs', () => {
  const originalStorage = globalThis.localStorage
  const originalWindow = globalThis.window
  const writes = []
  const events = []
  globalThis.localStorage = { setItem: (...args) => writes.push(args) }
  globalThis.window = { dispatchEvent: (event) => events.push(event.type) }
  try {
    notifyCartChanged()
  } finally {
    if (originalStorage === undefined) delete globalThis.localStorage
    else globalThis.localStorage = originalStorage
    if (originalWindow === undefined) delete globalThis.window
    else globalThis.window = originalWindow
  }
  assert.equal(writes.length, 1)
  assert.equal(writes[0][0], CART_CHANGE_KEY)
  assert.equal(events[0], 'ordexa:cart-changed')
})
