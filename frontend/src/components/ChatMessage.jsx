import { Bot, UserRound } from 'lucide-react'

export default function ChatMessage({ message }) {
  const user = message.role === 'user'
  const timestamp = message.createdAt && Number.isFinite(Date.parse(message.createdAt))
    ? new Intl.DateTimeFormat(undefined, { hour: 'numeric', minute: '2-digit' }).format(new Date(message.createdAt))
    : null
  return <div className={`message-row ${user ? 'user-row' : 'assistant-row'}`}>
    <div className={`avatar ${user ? 'user-avatar' : 'ai-avatar'}`}>{user ? <UserRound size={17} /> : <Bot size={17} />}</div>
    <div className="message-content"><div className="message-label">{user ? 'You' : 'Ordexa'}{timestamp && <time dateTime={message.createdAt}>{timestamp}</time>}</div><div className="message-text">{renderBlocks(message.content)}</div></div>
  </div>
}

function renderBlocks(content = '') {
  const blocks = []
  let paragraph = []
  let list = null
  const flushParagraph = () => {
    if (paragraph.length) blocks.push({ type: 'paragraph', lines: paragraph })
    paragraph = []
  }
  const flushList = () => {
    if (list) blocks.push(list)
    list = null
  }
  for (const line of String(content).split(/\r?\n/)) {
    const match = line.match(/^\s*(?:([-*])\s+|(\d+)[.)]\s+)(.*)$/)
    if (match) {
      flushParagraph()
      const type = match[2] ? 'ordered' : 'unordered'
      if (list?.type !== type) { flushList(); list = { type, items: [] } }
      list.items.push(match[3])
    } else if (!line.trim()) {
      flushParagraph()
      flushList()
    } else {
      flushList()
      paragraph.push(line)
    }
  }
  flushParagraph()
  flushList()
  return blocks.map((block, index) => block.type === 'paragraph'
    ? <p key={`p-${index}`}>{block.lines.join(' ')}</p>
    : block.type === 'ordered'
      ? <ol key={`ol-${index}`}>{block.items.map((item, itemIndex) => <li key={itemIndex}>{item}</li>)}</ol>
      : <ul key={`ul-${index}`}>{block.items.map((item, itemIndex) => <li key={itemIndex}>{item}</li>)}</ul>)
}
