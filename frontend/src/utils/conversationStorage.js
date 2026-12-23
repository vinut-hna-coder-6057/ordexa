const STORAGE_KEY = 'ordexa.conversations.v1'
const SELECTED_KEY = 'ordexa.selectedConversation.v1'

export function loadConversations() {
  try {
    const value = JSON.parse(localStorage.getItem(STORAGE_KEY) || '[]')
    return Array.isArray(value) ? value : []
  } catch {
    return []
  }
}

export function saveConversations(conversations) {
  localStorage.setItem(STORAGE_KEY, JSON.stringify(conversations))
}

export function loadSelectedId() {
  return localStorage.getItem(SELECTED_KEY)
}

export function saveSelectedId(id) {
  if (id) localStorage.setItem(SELECTED_KEY, id)
  else localStorage.removeItem(SELECTED_KEY)
}
