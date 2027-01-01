import { useEffect, useRef, useState } from 'react'
import { ArrowRight, Menu, Sparkles } from 'lucide-react'
import { checkHealth, getApiError, streamMessage } from '../api/agentApi'
import { notifyCartChanged } from '../api/commerceApi'
import { markRunningTracesFailed, mergeToolTrace } from '../api/toolTrace'
import ChatInput from '../components/ChatInput'
import ChatMessage from '../components/ChatMessage'
import LoadingIndicator from '../components/LoadingIndicator'

const suggestions = [
  'Find vegetarian food under ₹250 in Bengaluru.',
  'Show restaurants serving dosa in Pune.',
  'Find dinner options without peanuts.',
  'I want something spicy for two people.',
]
const toolLabels = { search_restaurants: 'Searching restaurants', get_menu: 'Retrieving menu', add_to_cart: 'Adding to cart', view_cart: 'Viewing cart', remove_from_cart: 'Updating cart', preview_order: 'Preparing order preview', place_order: 'Placing order', track_order: 'Checking order status', preview_cancellation: 'Preparing cancellation preview', confirm_cancellation: 'Confirming cancellation' }
const traceLabel = (name) => toolLabels[name] || 'Working with commerce'

export default function ChatPage({ conversation, createConversation, appendMessage, onOpenMenu, menuOpen = false, initialPrompt = '' }) {
  const [loading, setLoading] = useState(false)
  const [health, setHealth] = useState('checking')
  const [error, setError] = useState('')
  const [streamedReply, setStreamedReply] = useState('')
  const [toolTraces, setToolTraces] = useState([])
  const endRef = useRef(null)
  const sentPromptRef = useRef('')
  const requestRef = useRef(null)
  const submittingRef = useRef(false)
  const mountedRef = useRef(false)
  const messages = conversation?.messages || []

  useEffect(() => {
    mountedRef.current = true
    return () => {
      mountedRef.current = false
      requestRef.current?.abort()
    }
  }, [])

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
    if (submittingRef.current || !text.trim()) return
    submittingRef.current = true
    setError('')
    let id = conversation?.id
    if (!id) id = createConversation()
    const createdAt = new Date().toISOString()
    appendMessage(id, { role: 'user', content: text, createdAt })
    setLoading(true)
    const controller = new AbortController()
    requestRef.current = controller
    const timeoutId = window.setTimeout(() => controller.abort(new DOMException('The assistant took too long to respond. Please try again.', 'TimeoutError')), 125000)
    let partialReply = ''
    let collectedTraces = []
    try {
      setStreamedReply('')
      setToolTraces([])
      const reply = await streamMessage(id, text, {
        signal: controller.signal,
        onEvent(event) {
          if (event.type === 'text') { partialReply += event.text; setStreamedReply(partialReply) }
          if (event.type === 'tool_start') {
            collectedTraces = mergeToolTrace(collectedTraces, event)
            setToolTraces(collectedTraces)
          }
          if (event.type === 'tool_result') {
            collectedTraces = mergeToolTrace(collectedTraces, event)
            setToolTraces(collectedTraces)
            if (event.status === 'completed' && ['add_to_cart', 'remove_from_cart'].includes(event.name)) notifyCartChanged()
          }
        },
      })
      appendMessage(id, { role: 'assistant', content: reply, tool_calls: collectedTraces, createdAt: new Date().toISOString() })
      setToolTraces([])
    } catch (requestError) {
      if (!mountedRef.current && requestError.name === 'AbortError') return
      setError(requestError.message || getApiError(requestError))
      collectedTraces = markRunningTracesFailed(collectedTraces)
      setToolTraces(collectedTraces)
      if (partialReply || collectedTraces.length) appendMessage(id, { role: 'assistant', content: partialReply ? `${partialReply}\n\n(Response interrupted.)` : 'The response was interrupted before a reply was available.', tool_calls: collectedTraces, createdAt: new Date().toISOString(), interrupted: true })
    } finally {
      window.clearTimeout(timeoutId)
      if (requestRef.current === controller) requestRef.current = null
      submittingRef.current = false
      if (mountedRef.current) { setLoading(false); setStreamedReply('') }
    }
  }

  return <main className="main-panel chat-panel">
    <header className="topbar"><button className="mobile-menu icon-button" type="button" aria-label="Open navigation" aria-expanded={menuOpen} onClick={onOpenMenu}><Menu size={21} /></button><div><div className="topbar-title">Assistant</div><div className="topbar-subtitle">Your food, sorted.</div></div><div className="online-pill" role="status"><span className={`status-dot ${health === 'unavailable' ? 'status-offline' : ''} ${health === 'checking' ? 'status-checking' : ''}`} />{health === 'ready' ? 'AI ready' : health === 'checking' ? 'Connecting' : 'Unavailable'}</div></header>
    <section className={`conversation ${messages.length ? 'conversation-active' : ''}`}>
      {messages.length === 0 ? <div className="welcome"><div className="welcome-icon"><Sparkles size={23} /></div><div className="eyebrow">YOUR FOOD COMPANION</div><h1>What sounds good?</h1><p>Search restaurants, explore real menus, and get help with your order. Start with a dish, a craving, or a dietary preference.</p><div className="suggestion-heading">A FEW WAYS TO START</div><div className="suggestions">{suggestions.map((item) => <button key={item} className="suggestion" onClick={() => submit(item)}>{item}<ArrowRight size={15} /></button>)}</div><div className="welcome-trust"><span><span className="status-dot" /> Real menu and price data</span><span>Checkout stays yours to approve</span></div></div> : <div className="message-list" aria-live="polite" aria-relevant="additions text">{messages.map((message, index) => <div className="message-record" key={`${message.createdAt}-${index}`}><ChatMessage message={message} />{message.tool_calls?.length > 0 && <TraceList traces={message.tool_calls} />}</div>)}{toolTraces.length > 0 && loading && <TraceList traces={toolTraces} live />}{loading && <>{streamedReply && <ChatMessage message={{ role: 'assistant', content: streamedReply }} />}<LoadingIndicator /></>}<div ref={endRef} /></div>}
    </section>
    <div className="composer-area">{error && <div className="error-banner" role="alert"><span>{error}</span><button onClick={() => setError('')}>Dismiss</button></div>}<ChatInput onSend={submit} disabled={loading} /><div className="composer-note">Ordexa can make mistakes. Confirm order details before placing.</div></div>
  </main>
}

function TraceList({ traces, live = false }) {
  return <div className="tool-traces" aria-live={live ? 'polite' : undefined}><div className="tool-traces-title">Genie activity</div>{traces.map((trace, index) => <div className={`tool-trace trace-${trace.status}`} key={trace.call_id || `${trace.name}-${index}`}><span className="trace-dot"/><div><strong>{traceLabel(trace.name)}</strong>{trace.summary && <small>{trace.summary}</small>}</div><span className="trace-status">{trace.status === 'running' ? 'Working' : trace.status === 'failed' ? 'Could not complete' : 'Done'}</span></div>)}</div>
}
