import axios from 'axios'

export const agentApi = axios.create({
  baseURL: (import.meta.env.VITE_AGENT_API_URL || 'http://127.0.0.1:8003').replace(/\/$/, ''),
  timeout: 125000,
  headers: { 'Content-Type': 'application/json', Accept: 'application/json' },
})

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

export async function checkHealth() {
  const { data } = await agentApi.get('/api/v1/assistant/health', { timeout: 5000 })
  return data
}
