import { createContext, useContext, useEffect, useMemo, useState } from 'react'
import { commerceApi, notifyProfileChanged, PROFILE_CHANGE_KEY, TOKEN_KEY } from '../api/commerceApi'

const AuthContext = createContext(null)

export function AuthProvider({ children }) {
  const [token, setToken] = useState(() => localStorage.getItem(TOKEN_KEY))
  const [user, setUser] = useState(null)
  const [loading, setLoading] = useState(Boolean(localStorage.getItem(TOKEN_KEY)))

  function logout() {
    localStorage.removeItem(TOKEN_KEY)
    setToken(null)
    setUser(null)
    setLoading(false)
  }

  useEffect(() => {
    function onStorage(event) {
      if (event.key === TOKEN_KEY) {
        setToken(event.newValue)
        setUser(null)
        setLoading(Boolean(event.newValue))
      } else if (event.key === PROFILE_CHANGE_KEY && localStorage.getItem(TOKEN_KEY)) {
        commerceApi.get('/api/v1/users/me')
          .then(({ data }) => setUser(data))
          .catch(() => {})
      }
    }
    window.addEventListener('storage', onStorage)
    return () => window.removeEventListener('storage', onStorage)
  }, [])

  useEffect(() => {
    if (!token) return undefined
    let active = true
    commerceApi.get('/api/v1/users/me')
      .then(({ data }) => { if (active) setUser(data) })
      .catch(() => { if (active) logout() })
      .finally(() => { if (active) setLoading(false) })
    const onUnauthorized = () => logout()
    window.addEventListener('ordexa:unauthorized', onUnauthorized)
    return () => {
      active = false
      window.removeEventListener('ordexa:unauthorized', onUnauthorized)
    }
  }, [token])

  async function acceptAuthResponse(promise) {
    const { data } = await promise
    localStorage.setItem(TOKEN_KEY, data.access_token)
    setToken(data.access_token)
    setUser(data.user)
    setLoading(false)
    return data.user
  }

  const value = useMemo(() => ({
    user,
    token,
    loading,
    login: (email, password) => acceptAuthResponse(
      commerceApi.post('/api/v1/auth/login', { email, password }),
    ),
    register: (payload) => acceptAuthResponse(
      commerceApi.post('/api/v1/auth/register', payload),
    ),
    updateProfile: async (payload) => {
      const { data } = await commerceApi.patch('/api/v1/users/me', payload)
      setUser(data)
      notifyProfileChanged()
      return data
    },
    logout,
  }), [user, token, loading])

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>
}

export function useAuth() {
  const context = useContext(AuthContext)
  if (!context) throw new Error('useAuth must be used inside AuthProvider')
  return context
}
