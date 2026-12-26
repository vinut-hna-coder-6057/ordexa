import { LogOut, MessageSquare, Plus, Settings, ShoppingBag, Utensils, X } from 'lucide-react'
import { NavLink } from 'react-router-dom'

const links = [
  { to: '/', label: 'Chat', icon: MessageSquare },
  { to: '/restaurants', label: 'Restaurants', icon: Utensils },
  { to: '/cart', label: 'Cart', icon: ShoppingBag },
  { to: '/orders', label: 'Orders', icon: ShoppingBag },
  { to: '/profile', label: 'Profile', icon: Settings },
]

export default function Sidebar({ conversations, selectedId, onNewChat, onSelect, open, onClose, user, onLogout }) {
  return <>
    {open && <button className="mobile-scrim" aria-label="Close navigation" onClick={onClose} />}
    <aside className={`sidebar ${open ? 'sidebar-open' : ''}`}>
      <div className="brand"><div className="brand-mark">O</div><span>ordexa</span><button className="mobile-close icon-button" aria-label="Close navigation" onClick={onClose}><X size={19} /></button></div>
      <button className="new-chat" type="button" onClick={() => { onNewChat(); onClose() }}><Plus size={17} /> New chat</button>
      <nav className="nav-links" aria-label="Main navigation">{links.map(({ to, label, icon: Icon }) => <NavLink key={to} to={to} end={to === '/'} onClick={onClose} className={({ isActive }) => `nav-link ${isActive ? 'nav-active' : ''}`}><Icon size={17} />{label}</NavLink>)}</nav>
      <div className="history-heading">Recent conversations</div>
      <div className="history-list">{conversations.length ? conversations.map((item) => <button key={item.id} className={`history-item ${item.id === selectedId ? 'history-selected' : ''}`} onClick={() => { onSelect(item.id); onClose() }} title={item.title}><MessageSquare size={15} /><span>{item.title}</span></button>) : <div className="history-empty">Your conversations will appear here.</div>}</div>
      <div className="sidebar-account"><div className="account-avatar">{user?.full_name?.[0]?.toUpperCase() || 'U'}</div><div className="account-copy"><strong>{user?.full_name}</strong><span>{user?.email}</span></div><button className="icon-button logout-button" aria-label="Log out" title="Log out" onClick={onLogout}><LogOut size={16} /></button></div>
      <div className="sidebar-foot"><span className="status-dot" /> Powered by Ordexa AI</div>
    </aside>
  </>
}
