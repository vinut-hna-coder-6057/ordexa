import assert from 'node:assert/strict'
import test from 'node:test'
import { validateProductionApiUrls } from '../vite.config.js'

const valid = {
  VITE_COMMERCE_API_URL: 'https://commerce.example.test',
  VITE_AGENT_API_URL: 'https://agent.example.test',
}

test('production API URLs require explicit HTTPS endpoints', () => {
  assert.doesNotThrow(() => validateProductionApiUrls(valid))
  for (const key of Object.keys(valid)) {
    const missing = { ...valid, [key]: '' }
    assert.throws(() => validateProductionApiUrls(missing), new RegExp(key))
    const insecure = { ...valid, [key]: 'http://api.example.test' }
    assert.throws(() => validateProductionApiUrls(insecure), new RegExp(key))
    const local = { ...valid, [key]: 'https://127.0.0.1:8002' }
    assert.throws(() => validateProductionApiUrls(local), new RegExp(key))
  }
})

test('production API URLs reject embedded credentials and URL fragments', () => {
  assert.throws(
    () => validateProductionApiUrls({ ...valid, VITE_AGENT_API_URL: 'https://user:pass@agent.example.test' }),
    /VITE_AGENT_API_URL/,
  )
  assert.throws(
    () => validateProductionApiUrls({ ...valid, VITE_AGENT_API_URL: 'https://agent.example.test/#token' }),
    /VITE_AGENT_API_URL/,
  )
})
