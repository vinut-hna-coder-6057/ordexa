import { useEffect, useState } from 'react'
import { BrowserRouter, Route, Routes, useLocation, useNavigate } from 'react-router-dom'
import Sidebar from './components/Sidebar'
import ChatPage from './pages/ChatPage'
import CommerceGuidePage from './pages/CommerceGuidePage'
import { useConversations } from './hooks/useConversations'
import { AuthProvider, useAuth } from './hooks/AuthContext'
import AuthPage from './pages/AuthPage'
import ProfilePage from './pages/ProfilePage'
import CartPanel from './components/CartPanel'
import CartPage from './pages/CartPage'
import CheckoutPage from './pages/CheckoutPage'
import OrdersPage from './pages/OrdersPage'
import OrderDetailPage from './pages/OrderDetailPage'

function Workspace() {
  const auth = useAuth()
  if (auth.loading) return <main className="auth-loading">Checking your session…</main>
  if (!auth.user) return <Routes>
    <Route path="/register" element={<AuthPage mode="register" />} />
    <Route path="*" element={<AuthPage mode="login" />} />
  </Routes>
  return <AuthenticatedWorkspace key={auth.user.id} user={auth.user} logout={auth.logout} />
}

function AuthenticatedWorkspace({ user, logout }) {
  const state = useConversations(user.id)
  const [menuOpen, setMenuOpen] = useState(false)
  const navigate = useNavigate()
  const location = useLocation()
  const [pendingPrompt, setPendingPrompt] = useState('')

  useEffect(() => {
    if (location.state?.prompt) {
      setPendingPrompt(location.state.prompt)
      navigate('/', { replace: true, state: null })
    }
  }, [location.state, navigate])

  return <div className="app-shell">
    <Sidebar conversations={state.conversations} selectedId={state.selectedId} onNewChat={() => { state.createConversation(); navigate('/') }} onSelect={state.selectConversation} open={menuOpen} onClose={() => setMenuOpen(false)} user={user} onLogout={() => { logout(); navigate('/login', { replace: true }) }} />
    <Routes>
      <Route path="/" element={<ChatPage conversation={state.activeConversation} createConversation={state.createConversation} appendMessage={state.appendMessage} onOpenMenu={() => setMenuOpen(true)} menuOpen={menuOpen} initialPrompt={pendingPrompt} />} />
      <Route path="/restaurants" element={<CommerceGuidePage type="restaurants" onOpenMenu={() => setMenuOpen(true)} menuOpen={menuOpen} />} />
      <Route path="/cart" element={<CartPage onOpenMenu={() => setMenuOpen(true)} menuOpen={menuOpen} />} />
      <Route path="/checkout" element={<CheckoutPage onOpenMenu={() => setMenuOpen(true)} menuOpen={menuOpen} />} />
      <Route path="/orders" element={<OrdersPage onOpenMenu={() => setMenuOpen(true)} menuOpen={menuOpen} />} />
      <Route path="/orders/:orderId" element={<OrderDetailPage onOpenMenu={() => setMenuOpen(true)} menuOpen={menuOpen} />} />
      <Route path="/profile" element={<ProfilePage onOpenMenu={() => setMenuOpen(true)} menuOpen={menuOpen} />} />
      <Route path="*" element={<ChatPage conversation={state.activeConversation} createConversation={state.createConversation} appendMessage={state.appendMessage} onOpenMenu={() => setMenuOpen(true)} menuOpen={menuOpen} />} />
    </Routes>
    <CartPanel chatActive={location.pathname === '/'} />
  </div>
}

export default function App() {
  return <BrowserRouter future={{ v7_startTransition: true, v7_relativeSplatPath: true }}><AuthProvider><Workspace /></AuthProvider></BrowserRouter>
}
