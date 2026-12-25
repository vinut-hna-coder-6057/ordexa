const conversationsKey = (userId) => `ordexa.conversations.v1.${userId}`
const selectedKey = (userId) => `ordexa.selectedConversation.v1.${userId}`

export function loadConversations(userId) {
  try {
    const value = JSON.parse(localStorage.getItem(conversationsKey(userId)) || '[]')
    return Array.isArray(value) ? value : []
  } catch {
    return []
  }
}

export function saveConversations(userId, conversations) {
  localStorage.setItem(conversationsKey(userId), JSON.stringify(conversations))
}

export function loadSelectedId(userId) {
  return localStorage.getItem(selectedKey(userId))
}

export function saveSelectedId(userId, id) {
  if (id) localStorage.setItem(selectedKey(userId), id)
  else localStorage.removeItem(selectedKey(userId))
}
