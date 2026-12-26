import axios from 'axios'
import { consumeSseChunk } from './sse.js'

export const agentApi = axios.create({
  baseURL: (import.meta.env?.VITE_AGENT_API_URL || 'http://127.0.0.1:8003').replace(/\/$/, ''),
  timeout: 125000,
  headers: { 'Content-Type': 'application/json', Accept: 'application/json' },
})

agentApi.interceptors.request.use((config) => {
  const token = localStorage.getItem('ordexa.accessToken.v1')
  if (token) config.headers.Authorization = `Bearer ${token}`
  return config
})

agentApi.interceptors.response.use(
  (response) => response,
  (error) => {
    if (error.response?.status === 401 && localStorage.getItem('ordexa.accessToken.v1')) {
      window.dispatchEvent(new Event('ordexa:unauthorized'))
    }
    return Promise.reject(error)
  },
)

export function getApiError(error) {
  if (error.code === 'ECONNABORTED') return 'The assistant took too long to respond. Please try again.'
  if (!error.response) return 'Could not reach Ordexa. Check that the Agent API is running and try again.'
  const detail = error.response.data?.detail
  if (typeof detail === 'string') return detail
  if (error.response.status >= 500) return 'Ordexa is temporarily unavailable. Please try again shortly.'
  return 'Your message could not be sent. Please check it and try again.'
}

export async function sendMessage(sessionId, message) {
  const { data } = await agentApi.post('/api/v1/assistant/chat', { session_id: sessionId, message })
  return data
}

export async function streamMessage(sessionId, message, { signal, onEvent } = {}) {
  const token = localStorage.getItem('ordexa.accessToken.v1')
  const response = await fetch(`${agentApi.defaults.baseURL}/api/v1/assistant/chat/stream`, {
    method: 'POST',
    signal,
    headers: {
      'Content-Type': 'application/json',
      Accept: 'text/event-stream',
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
    },
    body: JSON.stringify({ session_id: sessionId, message }),
  })
  if (!response.ok) {
    let detail
    try { detail = (await response.json()).detail } catch { /* response may not be JSON */ }
    if (response.status === 401) window.dispatchEvent(new Event('ordexa:unauthorized'))
    throw new Error(typeof detail === 'string' ? detail : `Assistant request failed (${response.status}).`)
  }
  if (!response.body) throw new Error('The assistant stream is unavailable.')

  const reader = response.body.getReader()
  const decoder = new TextDecoder()
  let buffer = ''
  let fullText = ''
  let completed = false
  try {
    while (true) {
      const { value, done } = await reader.read()
      const parsed = consumeSseChunk(buffer, decoder.decode(value || new Uint8Array(), { stream: !done }))
      buffer = parsed.buffer
      for (const data of parsed.events) {
        if (data.type === 'text') fullText += data.text || ''
        if (data.type === 'done') completed = true
        onEvent?.(data)
        if (data.type === 'error') throw new Error(data.message || 'The assistant could not complete this response.')
      }
      if (done) break
    }
  } finally {
    reader.releaseLock()
  }
  if (!completed) throw new Error('The assistant stream ended before completion. Please check before sending the request again.')
  if (!fullText.trim()) throw new Error('The assistant completed without a readable reply. Please try a new message.')
  return fullText
}

export async function checkHealth() {
  const { data } = await agentApi.get('/api/v1/assistant/ready', { timeout: 5000 })
  return data
}
