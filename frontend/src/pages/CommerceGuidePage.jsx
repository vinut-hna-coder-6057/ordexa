import { ArrowUpRight, Menu, MessageSquare, Search, ShoppingBag, Utensils } from 'lucide-react'
import { Link } from 'react-router-dom'

const content = {
  restaurants: { icon: Utensils, eyebrow: 'DISCOVER', title: 'Find your next favorite.', description: 'Tell Ordexa what you’re craving. It can search restaurants and bring back real menus and prices.', prompts: ['Find restaurants near me', 'Show me vegetarian restaurants', 'What restaurants are open now?'] },
  cart: { icon: ShoppingBag, eyebrow: 'YOUR ORDER', title: 'Your cart, in conversation.', description: 'Ask Ordexa to add dishes, review your cart, or prepare an order preview before you confirm.', prompts: ['Show my cart', 'Add a dish to my cart', 'Preview my order'] },
  orders: { icon: Search, eyebrow: 'ORDER HELP', title: 'Keep your order moving.', description: 'Track an order or request a cancellation through Ordexa. It will ask for confirmation when needed.', prompts: ['Track my order', 'Cancel my order'] },
}

export default function CommerceGuidePage({ type, onOpenMenu, menuOpen = false }) {
  const item = content[type]
  const Icon = item.icon
  return <main className="main-panel"><header className="topbar"><button className="mobile-menu icon-button" type="button" aria-label="Open navigation" aria-expanded={menuOpen} onClick={onOpenMenu}><Menu size={21} /></button><div><div className="topbar-title">{item.eyebrow[0] + item.eyebrow.slice(1).toLowerCase()}</div><div className="topbar-subtitle">Let the assistant take it from here.</div></div></header><section className="guide-content"><div className="guide-icon"><Icon size={22} /></div><div className="eyebrow">{item.eyebrow}</div><h1>{item.title}</h1><p>{item.description}</p><div className="guide-card"><div className="guide-card-title"><MessageSquare size={17} /> Try asking</div>{item.prompts.map((prompt) => <Link to="/" key={prompt} state={{ prompt }} className="guide-prompt">{prompt}<ArrowUpRight size={16} /></Link>)}</div><Link className="guide-primary" to="/">Open assistant <ArrowUpRight size={17} /></Link></section></main>
}
