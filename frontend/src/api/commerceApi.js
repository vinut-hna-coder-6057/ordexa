import axios from 'axios'

const TOKEN_KEY = 'ordexa.accessToken.v1'
export const CART_CHANGE_KEY = 'ordexa.cart.changedAt.v1'
export const PROFILE_CHANGE_KEY = 'ordexa.profile.changedAt.v1'

export const commerceApi = axios.create({
  baseURL: (import.meta.env?.VITE_COMMERCE_API_URL || 'http://127.0.0.1:8002').replace(/\/$/, ''),
  timeout: 15000,
  headers: { 'Content-Type': 'application/json', Accept: 'application/json' },
})

export function notifyCartChanged() {
  try {
    localStorage.setItem(CART_CHANGE_KEY, `${Date.now()}-${Math.random()}`)
  } catch {
    // The in-tab event still refreshes the current view when storage is blocked.
  }
  window.dispatchEvent(new Event('ordexa:cart-changed'))
}

export function notifyProfileChanged() {
  try {
    localStorage.setItem(PROFILE_CHANGE_KEY, `${Date.now()}-${Math.random()}`)
  } catch {
    // The current tab already has the updated profile response.
  }
}

commerceApi.interceptors.request.use((config) => {
  const token = localStorage.getItem(TOKEN_KEY)
  if (token) config.headers.Authorization = `Bearer ${token}`
  return config
})

commerceApi.interceptors.response.use(
  (response) => response,
  (error) => {
    if (error.response?.status === 401 && localStorage.getItem(TOKEN_KEY)) {
      window.dispatchEvent(new Event('ordexa:unauthorized'))
    }
    return Promise.reject(error)
  },
)

export function getCommerceError(error) {
  const detail = error.response?.data?.detail
  if (typeof detail === 'string') return detail
  if (detail && typeof detail.message === 'string') return detail.message
  if (Array.isArray(detail)) {
    const labels = {
      full_name: 'Full name', email: 'Email', password: 'Password',
      delivery_address: 'Delivery address', city: 'City', phone_number: 'Phone',
      dietary_preference: 'Dietary preference', allergens: 'Allergens',
      default_order_budget: 'Order budget',
    }
    const messages = detail.map((item) => {
      const field = item.loc?.filter((part) => part !== 'body' && typeof part === 'string').at(-1)
      const message = typeof item.msg === 'string' ? item.msg.replace(/^Value error,\s*/i, '') : ''
      return [labels[field], message].filter(Boolean).join(': ')
    }).filter(Boolean)
    if (messages.length) return messages.join('; ')
  }
  if (!error.response) return 'Could not reach the Ordexa Commerce API. Please try again.'
  return 'The request could not be completed. Check the entered details and retry.'
}

export function mutationOutcomeUnknown(error) {
  return !error?.response || error.code === 'ECONNABORTED' || error.code === 'ERR_NETWORK' || error.response.status >= 500
}

export const getCart = async () => (await commerceApi.get('/api/v1/cart')).data
export const updateCartQuantity = async (dishId, quantity) => (
  await commerceApi.patch(`/api/v1/cart/items/${encodeURIComponent(dishId)}`, { quantity })
).data
export const removeCartItem = async (dishId) => (
  await commerceApi.delete(`/api/v1/cart/items/${encodeURIComponent(dishId)}`)
).data
export const clearCart = async () => (await commerceApi.delete('/api/v1/cart')).data
export const previewOrder = async (payload) => (await commerceApi.post('/api/v1/orders/preview', payload)).data
export const approveOrder = async (confirmationId) => (
  await commerceApi.post('/api/v1/orders/approval', { confirmation_id: confirmationId })
).data
export const acknowledgeOrder = async (confirmationId, acknowledgementType, acknowledgedTotal) => (
  await commerceApi.post('/api/v1/orders/acknowledgement', {
    confirmation_id: confirmationId,
    acknowledgement_type: acknowledgementType,
    acknowledged_total: acknowledgedTotal,
  })
).data
export const placeOrder = async (confirmationId) => (
  await commerceApi.post('/api/v1/orders', { confirmation_id: confirmationId })
).data
export const getOrders = async () => (await commerceApi.get('/api/v1/orders')).data
export const getOrder = async (orderId) => (await commerceApi.get(`/api/v1/orders/${encodeURIComponent(orderId)}`)).data
export const previewCancellation = async (orderId) => (
  await commerceApi.post(`/api/v1/orders/${encodeURIComponent(orderId)}/cancellation-preview`)
).data
export const confirmCancellation = async (orderId, confirmationId) => (
  await commerceApi.post(
    `/api/v1/orders/${encodeURIComponent(orderId)}/cancellation-confirmation`,
    { confirmation_id: confirmationId },
  )
).data

export { TOKEN_KEY }
