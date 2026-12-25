import { useEffect, useRef, useState } from 'react'
import { ArrowRight, Menu, Sparkles } from 'lucide-react'
import { checkHealth, getApiError, streamMessage } from '../api/agentApi'
import { notifyCartChanged } from '../api/commerceApi'
import ChatInput from '../components/ChatInput'
import ChatMessage from '../components/ChatMessage'
import LoadingIndicator from '../components/LoadingIndicator'

const suggestions = ['Find restaurants near me', 'Show vegetarian options', 'Help me track an order']
const toolLabels = { search_restaurants: 'Searching restaurants', get_menu: 'Retrieving menu', add_to_cart: 'Adding to cart', view_cart: 'Viewing cart', remove_from_cart: 'Updating cart', preview_order: 'Preparing order preview', place_order: 'Placing order', track_order: 'Checking order status', cancel_order: 'Cancelling order' }
const traceLabel = (name) => toolLabels[name] || 'Working with commerce'

export default function ChatPage({ conversation, createConversation, appendMessage, onOpenMenu, initialPrompt = '' }) {
  const [loading, setLoading] = useState(false)
  const [health, setHealth] = useState('checking')
  const [error, setError] = useState('')
  const [streamedReply, setStreamedReply] = useState('')
  const [toolTraces, setToolTraces] = useState([])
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
    let partialReply = ''
    let collectedTraces = []
    try {
      setStreamedReply('')
      setToolTraces([])
      const reply = await streamMessage(id, text, {
        signal: AbortSignal.timeout(125000),
        onEvent(event) {
          if (event.type === 'text') { partialReply += event.text; setStreamedReply(partialReply) }
          if (event.type === 'tool_start') {
            collectedTraces = [...collectedTraces, { ...event, status: 'running' }]
            setToolTraces(collectedTraces)
          }
          if (event.type === 'tool_result') {
            const index = [...collectedTraces].map((item) => item.name).lastIndexOf(event.name)
            if (index < 0) collectedTraces = [...collectedTraces, event]
            else { collectedTraces = [...collectedTraces]; collectedTraces[index] = { ...collectedTraces[index], ...event } }
            setToolTraces(collectedTraces)
            if (event.status === 'completed' && ['add_to_cart', 'remove_from_cart'].includes(event.name)) notifyCartChanged()
          }
        },
      })
      appendMessage(id, { role: 'assistant', content: reply, tool_calls: collectedTraces, createdAt: new Date().toISOString() })
      setToolTraces([])
    } catch (requestError) {
      setError(requestError.message || getApiError(requestError))
      if (partialReply || collectedTraces.length) appendMessage(id, { role: 'assistant', content: partialReply ? `${partialReply}\n\n(Response interrupted.)` : 'The response was interrupted before a reply was available.', tool_calls: collectedTraces, createdAt: new Date().toISOString(), interrupted: true })
    } finally { setLoading(false); setStreamedReply('') }
  }

  return <main className="main-panel">
    <header className="topbar"><button className="mobile-menu icon-button" aria-label="Open navigation" onClick={onOpenMenu}><Menu size={21} /></button><div><div className="topbar-title">Assistant</div><div className="topbar-subtitle">Your food, sorted.</div></div><div className="online-pill"><span className={`status-dot ${health === 'unavailable' ? 'status-offline' : ''} ${health === 'checking' ? 'status-checking' : ''}`} />{health === 'ready' ? 'AI ready' : health === 'checking' ? 'Connecting' : 'Unavailable'}</div></header>
    <section className={`conversation ${messages.length ? 'conversation-active' : ''}`}>
      {messages.length === 0 ? <div className="welcome"><div className="welcome-icon"><Sparkles size={23} /></div><div className="eyebrow">YOUR FOOD COMPANION</div><h1>What sounds good?</h1><p>Find a place, explore a menu, or get help with an order. Just ask.</p><div className="suggestions">{suggestions.map((item) => <button key={item} className="suggestion" onClick={() => submit(item)}>{item}<ArrowRight size={15} /></button>)}</div></div> : <div className="message-list">{messages.map((message, index) => <div className="message-record" key={`${message.createdAt}-${index}`}><ChatMessage message={message} />{message.tool_calls?.length > 0 && <TraceList traces={message.tool_calls} />}</div>)}{toolTraces.length > 0 && loading && <TraceList traces={toolTraces} live />}{loading && <>{streamedReply && <ChatMessage message={{ role: 'assistant', content: streamedReply }} />}<LoadingIndicator /></>}<div ref={endRef} /></div>}
    </section>
    <div className="composer-area">{error && <div className="error-banner" role="alert"><span>{error}</span><button onClick={() => setError('')}>Dismiss</button></div>}<ChatInput onSend={submit} disabled={loading} /><div className="composer-note">Ordexa can make mistakes. Confirm order details before placing.</div></div>
  </main>
}

function TraceList({ traces, live = false }) {
  return <div className="tool-traces" aria-live={live ? 'polite' : undefined}><div className="tool-traces-title">Genie activity</div>{traces.map((trace, index) => <div className={`tool-trace trace-${trace.status}`} key={`${trace.name}-${index}`}><span className="trace-dot"/><div><strong>{traceLabel(trace.name)}</strong>{trace.summary && <small>{trace.summary}</small>}</div><span className="trace-status">{trace.status === 'running' ? 'Working' : trace.status === 'failed' ? 'Could not complete' : 'Done'}</span></div>)}</div>
}
