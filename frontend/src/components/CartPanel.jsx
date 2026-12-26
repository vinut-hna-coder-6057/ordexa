import { useCallback, useEffect, useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import { ArrowRight, Minus, Plus, ShoppingBag, Trash2 } from 'lucide-react'
import { CART_CHANGE_KEY, clearCart, getCart, getCommerceError, notifyCartChanged, removeCartItem, updateCartQuantity } from '../api/commerceApi'

export default function CartPanel({ chatActive = false }) {
  const [cart, setCart] = useState(null)
  const [loading, setLoading] = useState(true)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const [mobileOpen, setMobileOpen] = useState(false)
  const refreshSequence = useRef(0)
  const refresh = useCallback(async () => {
    const sequence = ++refreshSequence.current
    try {
      const latestCart = await getCart()
      if (sequence === refreshSequence.current) { setCart(latestCart); setError('') }
    } catch (requestError) {
      if (sequence === refreshSequence.current) setError(getCommerceError(requestError))
    } finally {
      if (sequence === refreshSequence.current) setLoading(false)
    }
  }, [])
  useEffect(() => {
    refresh()
    const onChanged = () => refresh()
    const onStorage = (event) => { if (event.key === CART_CHANGE_KEY) refresh() }
    window.addEventListener('ordexa:cart-changed', onChanged)
    window.addEventListener('focus', onChanged)
    window.addEventListener('storage', onStorage)
    return () => {
      window.removeEventListener('ordexa:cart-changed', onChanged)
      window.removeEventListener('focus', onChanged)
      window.removeEventListener('storage', onStorage)
    }
  }, [refresh])

  useEffect(() => {
    if (!mobileOpen) return undefined
    const closeOnEscape = (event) => { if (event.key === 'Escape') setMobileOpen(false) }
    window.addEventListener('keydown', closeOnEscape)
    return () => window.removeEventListener('keydown', closeOnEscape)
  }, [mobileOpen])

  async function mutate(action, message) {
    setBusy(true); setError(''); setNotice('')
    try { setCart(await action()); setNotice(message); notifyCartChanged() }
    catch (requestError) { setError(getCommerceError(requestError)) }
    finally { setBusy(false) }
  }

  const items = cart?.items || []
  const restaurant = items[0]?.restaurant_name
  return <div className={`cart-dock ${chatActive ? 'chat-cart' : ''}`}><button className="cart-mobile-toggle" type="button" aria-label={`Open cart, ${cart?.item_count || 0} items`} aria-expanded={mobileOpen} onClick={() => setMobileOpen((value) => !value)}><ShoppingBag size={17}/> Cart <span>{cart?.item_count || 0}</span></button>{mobileOpen && <button className="cart-scrim cart-scrim-open" type="button" aria-label="Close cart" onClick={() => setMobileOpen(false)} />}<aside className={`cart-panel ${mobileOpen ? 'cart-panel-open' : ''}`} aria-label="Your cart" aria-modal={mobileOpen ? 'true' : undefined} role={mobileOpen ? 'dialog' : 'complementary'}>
    <div className="cart-panel-heading"><div><span className="eyebrow">YOUR ORDER</span><h2>Cart <span className="cart-count">{cart?.item_count || 0}</span></h2></div><button className="cart-collapse" onClick={() => setMobileOpen(false)}>Close</button></div>
    {loading ? <p className="cart-muted" role="status">Loading your cart…</p> : error && !cart ? <div className="inline-error" role="alert">{error}<button onClick={refresh}>Retry</button></div> : !items.length ? <div className="cart-empty"><ShoppingBag size={25} /><p>Your cart is empty.</p><span>Ask Genie to find something you’ll enjoy.</span></div> : <>
      {restaurant && <div className="cart-restaurant">From <strong>{restaurant}</strong></div>}
      <div className="cart-items">{items.map((item) => <div className="cart-item" key={item.dish_id}>
        <div className="cart-item-copy"><strong>{item.dish_name}</strong><span>{item.restaurant_name}</span><span>₹{Number(item.unit_price).toFixed(2)} each</span><b>₹{Number(item.subtotal).toFixed(2)}</b></div>
        <div className="cart-item-actions"><button aria-label={`Decrease ${item.dish_name}`} disabled={busy} onClick={() => item.quantity <= 1 ? mutate(() => removeCartItem(item.dish_id), 'Item removed.') : mutate(() => updateCartQuantity(item.dish_id, item.quantity - 1), 'Cart updated.')}><Minus size={14}/></button><span>{item.quantity}</span><button aria-label={`Increase ${item.dish_name}`} disabled={busy || item.quantity >= 20} onClick={() => mutate(() => updateCartQuantity(item.dish_id, item.quantity + 1), 'Cart updated.')}><Plus size={14}/></button><button className="remove-item" aria-label={`Remove ${item.dish_name}`} disabled={busy} onClick={() => mutate(() => removeCartItem(item.dish_id), 'Item removed.')}><Trash2 size={14}/></button></div>
      </div>)}</div>
      <div className="cart-total cart-grand-total"><span>Item subtotal</span><strong>₹{Number(cart.total || 0).toFixed(2)}</strong></div>
      <p className="cart-delivery-note">Delivery charges, if any, appear in the order preview.</p>
      <Link className="cart-checkout" to="/checkout">Preview and checkout <ArrowRight size={16}/></Link>
      <button className="cart-clear" disabled={busy} onClick={() => { if (window.confirm('Clear all items from your cart?')) mutate(clearCart, 'Cart cleared.') }}>Clear cart</button>
      {notice && <p className="inline-success" role="status">{notice}</p>}{error && <p className="inline-error" role="alert">{error}</p>}
    </>}
  </aside></div>
}
