import { useEffect, useRef, useState } from 'react'
import { ArrowRight, Menu, Sparkles } from 'lucide-react'
import { checkHealth, getApiError, sendMessage } from '../api/agentApi'
import ChatInput from '../components/ChatInput'
import ChatMessage from '../components/ChatMessage'
import LoadingIndicator from '../components/LoadingIndicator'

const suggestions = ['Find restaurants near me', 'Show vegetarian options', 'Help me track an order']

export default function ChatPage({ conversation, createConversation, appendMessage, onOpenMenu, initialPrompt = '' }) {
  const [loading, setLoading] = useState(false)
  const [health, setHealth] = useState('checking')
  const [error, setError] = useState('')
  const endRef = useRef(null)
  const sentPromptRef = useRef('')
  const messages = conversation?.messages || []

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: 'smooth', block: 'end' })
  }, [messages.length, loading])

  useEffect(() => {
    let current = true
    checkHealth().then((result) => {
      if (current) setHealth(result.agent_ready && result.status === 'healthy' ? 'ready' : 'unavailable')
    }).catch(() => { if (current) setHealth('unavailable') })
    return () => { current = false }
  }, [])

  useEffect(() => {
    if (initialPrompt && initialPrompt !== sentPromptRef.current) {
      sentPromptRef.current = initialPrompt
      submit(initialPrompt)
    }
  }, [initialPrompt])

  async function submit(text) {
    setError('')
    let id = conversation?.id
    if (!id) id = createConversation()
    const createdAt = new Date().toISOString()
    appendMessage(id, { role: 'user', content: text, createdAt })
    setLoading(true)
    try {
      const response = await sendMessage(id, text)
      if (response.session_id !== id) throw new Error('The assistant returned a mismatched conversation session.')
      appendMessage(id, { role: 'assistant', content: response.reply, createdAt: new Date().toISOString() })
    } catch (requestError) {
      setError(requestError.message?.includes('mismatched') ? requestError.message : getApiError(requestError))
    } finally { setLoading(false) }
  }

  return <main className="main-panel">
    <header className="topbar"><button className="mobile-menu icon-button" aria-label="Open navigation" onClick={onOpenMenu}><Menu size={21} /></button><div><div className="topbar-title">Assistant</div><div className="topbar-subtitle">Your food, sorted.</div></div><div className="online-pill"><span className={`status-dot ${health === 'unavailable' ? 'status-offline' : ''} ${health === 'checking' ? 'status-checking' : ''}`} />{health === 'ready' ? 'AI ready' : health === 'checking' ? 'Connecting' : 'Unavailable'}</div></header>
    <section className={`conversation ${messages.length ? 'conversation-active' : ''}`}>
      {messages.length === 0 ? <div className="welcome"><div className="welcome-icon"><Sparkles size={23} /></div><div className="eyebrow">YOUR FOOD COMPANION</div><h1>What sounds good?</h1><p>Find a place, explore a menu, or get help with an order. Just ask.</p><div className="suggestions">{suggestions.map((item) => <button key={item} className="suggestion" onClick={() => submit(item)}>{item}<ArrowRight size={15} /></button>)}</div></div> : <div className="message-list">{messages.map((message, index) => <ChatMessage key={`${message.createdAt}-${index}`} message={message} />)}{loading && <LoadingIndicator />}<div ref={endRef} /></div>}
    </section>
    <div className="composer-area">{error && <div className="error-banner" role="alert"><span>{error}</span><button onClick={() => setError('')}>Dismiss</button></div>}<ChatInput onSend={submit} disabled={loading} /><div className="composer-note">Ordexa can make mistakes. Confirm order details before placing.</div></div>
  </main>
}
