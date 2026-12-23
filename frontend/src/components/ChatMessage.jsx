import { Bot, UserRound } from 'lucide-react'

export default function ChatMessage({ message }) {
  const user = message.role === 'user'
  return <div className={`message-row ${user ? 'user-row' : 'assistant-row'}`}>
    <div className={`avatar ${user ? 'user-avatar' : 'ai-avatar'}`}>{user ? <UserRound size={17} /> : <Bot size={17} />}</div>
    <div className="message-content"><div className="message-label">{user ? 'You' : 'Ordexa'}</div><div className="message-text">{message.content}</div></div>
  </div>
}
