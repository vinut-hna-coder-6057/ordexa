import { ArrowUp } from 'lucide-react'
import { useState } from 'react'

export default function ChatInput({ onSend, disabled }) {
  const [message, setMessage] = useState('')
  function submit(event) {
    event.preventDefault()
    const value = message.trim()
    if (!value || disabled) return
    onSend(value)
    setMessage('')
  }
  return <form className="composer" onSubmit={submit}>
    <textarea aria-label="Message Ordexa" rows="1" maxLength="4000" placeholder="Ask about food, restaurants or your order..." value={message} disabled={disabled} onChange={(event) => setMessage(event.target.value)} onKeyDown={(event) => { if (event.key === 'Enter' && !event.shiftKey) { event.preventDefault(); submit(event) } }} />
    <button className="send-button" type="submit" disabled={disabled || !message.trim()} aria-label="Send message"><ArrowUp size={19} /></button>
  </form>
}
