import { useEffect, useMemo, useState } from 'react'
import { loadConversations, loadSelectedId, saveConversations, saveSelectedId } from '../utils/conversationStorage'

function makeConversation() {
  const now = new Date().toISOString()
  return { id: crypto.randomUUID(), title: 'New conversation', createdAt: now, updatedAt: now, messages: [] }
}

export function useConversations(userId) {
  const [conversations, setConversations] = useState(() => loadConversations(userId))
  const [selectedId, setSelectedId] = useState(() => loadSelectedId(userId))
  const activeConversation = useMemo(() => conversations.find((item) => item.id === selectedId) || null, [conversations, selectedId])

  useEffect(() => {
    setConversations(loadConversations(userId))
    setSelectedId(loadSelectedId(userId))
  }, [userId])
  useEffect(() => {
    saveConversations(userId, conversations)
  }, [userId, conversations])
  useEffect(() => {
    saveSelectedId(userId, selectedId)
  }, [userId, selectedId])

  function createConversation() {
    const conversation = makeConversation()
    setConversations((items) => [conversation, ...items])
    setSelectedId(conversation.id)
    return conversation.id
  }

  function selectConversation(id) { setSelectedId(id) }

  function appendMessage(id, message) {
    setConversations((items) => items.map((item) => item.id === id
      ? { ...item, title: item.messages.length === 0 && message.role === 'user' ? message.content.slice(0, 42) : item.title, messages: [...item.messages, message], updatedAt: message.createdAt }
      : item))
  }

  return { conversations, activeConversation, selectedId, createConversation, selectConversation, appendMessage }
}
