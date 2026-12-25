import { Link } from 'react-router-dom'
import { ArrowRight } from 'lucide-react'
export default function CartPage() {
  return <main className="main-panel commerce-page cart-page"><header className="topbar"><div><div className="topbar-title">Your cart</div><div className="topbar-subtitle">Changes sync with Genie and Commerce</div></div></header><section className="commerce-content"><div className="eyebrow">YOUR ORDER</div><h1>Cart</h1><p className="commerce-lede">Your live Commerce cart is shown in the cart panel. Update quantities or remove dishes there; checkout always creates a fresh server-side preview.</p><div className="card-surface cart-page-card"><strong>Ready to review your items?</strong><span>Order totals and line items update from the authenticated cart API.</span><Link className="cart-checkout" to="/checkout">Preview and checkout <ArrowRight size={16}/></Link></div></section></main>
}
