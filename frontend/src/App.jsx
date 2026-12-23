import { useEffect, useState } from 'react'
import { BrowserRouter, Route, Routes, useLocation, useNavigate } from 'react-router-dom'
import Sidebar from './components/Sidebar'
import ChatPage from './pages/ChatPage'
import CommerceGuidePage from './pages/CommerceGuidePage'
import { useConversations } from './hooks/useConversations'

function Workspace() {
  const state = useConversations()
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
    <Sidebar conversations={state.conversations} selectedId={state.selectedId} onNewChat={() => { state.createConversation(); navigate('/') }} onSelect={state.selectConversation} open={menuOpen} onClose={() => setMenuOpen(false)} />
    <Routes>
      <Route path="/" element={<ChatPage conversation={state.activeConversation} createConversation={state.createConversation} appendMessage={state.appendMessage} onOpenMenu={() => setMenuOpen(true)} initialPrompt={pendingPrompt} />} />
      <Route path="/restaurants" element={<CommerceGuidePage type="restaurants" onOpenMenu={() => setMenuOpen(true)} />} />
      <Route path="/cart" element={<CommerceGuidePage type="cart" onOpenMenu={() => setMenuOpen(true)} />} />
      <Route path="/orders" element={<CommerceGuidePage type="orders" onOpenMenu={() => setMenuOpen(true)} />} />
      <Route path="*" element={<ChatPage conversation={state.activeConversation} createConversation={state.createConversation} appendMessage={state.appendMessage} onOpenMenu={() => setMenuOpen(true)} />} />
    </Routes>
  </div>
}

export default function App() { return <BrowserRouter><Workspace /></BrowserRouter> }
