import { defineConfig, loadEnv } from 'vite'
import react from '@vitejs/plugin-react'

const API_URL_KEYS = ['VITE_COMMERCE_API_URL', 'VITE_AGENT_API_URL']

export function validateProductionApiUrls(env) {
  for (const key of API_URL_KEYS) {
    const value = env[key]?.trim()
    if (!value) throw new Error(`${key} must be set for a production frontend build`)
    let url
    try {
      url = new URL(value)
    } catch {
      throw new Error(`${key} must be an absolute HTTPS URL`)
    }
    const host = url.hostname.toLowerCase()
    const isLoopback = host === 'localhost' || host.endsWith('.localhost') ||
      host.startsWith('127.') || host === '0.0.0.0' || host === '::1' || host === '[::1]'
    const isPlaceholder = host === 'example' || host.endsWith('.example') ||
      ['example.com', 'example.net', 'example.org', 'invalid', 'test'].some(
        (domain) => host === domain || host.endsWith(`.${domain}`),
      ) || host.includes('placeholder')
    if (url.protocol !== 'https:' || !host || url.username || url.password || url.search || url.hash || isLoopback || isPlaceholder) {
      throw new Error(`${key} must be a public HTTPS API URL without credentials`)
    }
  }
}

export default defineConfig(({ command, mode }) => {
  const env = { ...loadEnv(mode, process.cwd(), 'VITE_'), ...process.env }
  if (command === 'build') validateProductionApiUrls(env)
  return { plugins: [react()] }
})
