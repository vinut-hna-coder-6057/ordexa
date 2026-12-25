import { useCallback, useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { ArrowRight, Minus, Plus, ShoppingBag, Trash2 } from 'lucide-react'
import { clearCart, getCart, getCommerceError, removeCartItem, updateCartQuantity } from '../api/commerceApi'

export default function CartPanel() {
  const [cart, setCart] = useState(null)
  const [loading, setLoading] = useState(true)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const [mobileOpen, setMobileOpen] = useState(false)
  const refresh = useCallback(async () => {
    try { setCart(await getCart()); setError('') }
    catch (requestError) { setError(getCommerceError(requestError)) }
    finally { setLoading(false) }
  }, [])
  useEffect(() => {
    refresh()
    const onChanged = () => refresh()
    window.addEventListener('ordexa:cart-changed', onChanged)
    window.addEventListener('focus', onChanged)
    return () => { window.removeEventListener('ordexa:cart-changed', onChanged); window.removeEventListener('focus', onChanged) }
  }, [refresh])

  async function mutate(action, message) {
    setBusy(true); setError(''); setNotice('')
    try { setCart(await action()); setNotice(message); window.dispatchEvent(new Event('ordexa:cart-changed')) }
    catch (requestError) { setError(getCommerceError(requestError)) }
    finally { setBusy(false) }
  }

  const items = cart?.items || []
  const restaurant = items[0]?.restaurant_name
  return <div className="cart-dock"><button className="cart-mobile-toggle" aria-expanded={mobileOpen} onClick={() => setMobileOpen((value) => !value)}><ShoppingBag size={17}/> Cart <span>{cart?.item_count || 0}</span></button><aside className={`cart-panel ${mobileOpen ? 'cart-panel-open' : ''}`} aria-label="Your cart">
    <div className="cart-panel-heading"><div><span className="eyebrow">YOUR ORDER</span><h2>Cart <span className="cart-count">{cart?.item_count || 0}</span></h2></div><button className="cart-collapse" onClick={() => setMobileOpen(false)}>Close</button></div>
    {loading ? <p className="cart-muted" role="status">Loading your cart…</p> : error && !cart ? <div className="inline-error" role="alert">{error}<button onClick={refresh}>Retry</button></div> : !items.length ? <div className="cart-empty"><ShoppingBag size={25} /><p>Your cart is empty.</p><span>Ask Genie to find something you’ll enjoy.</span></div> : <>
      {restaurant && <div className="cart-restaurant">From <strong>{restaurant}</strong></div>}
      <div className="cart-items">{items.map((item) => <div className="cart-item" key={item.dish_id}>
        <div className="cart-item-copy"><strong>{item.dish_name}</strong><span>{item.restaurant_name}</span><span>₹{Number(item.unit_price).toFixed(2)} each</span><b>₹{Number(item.subtotal).toFixed(2)}</b></div>
        <div className="cart-item-actions"><button aria-label={`Decrease ${item.dish_name}`} disabled={busy} onClick={() => item.quantity <= 1 ? mutate(() => removeCartItem(item.dish_id), 'Item removed.') : mutate(() => updateCartQuantity(item.dish_id, item.quantity - 1), 'Cart updated.')}><Minus size={14}/></button><span>{item.quantity}</span><button aria-label={`Increase ${item.dish_name}`} disabled={busy || item.quantity >= 20} onClick={() => mutate(() => updateCartQuantity(item.dish_id, item.quantity + 1), 'Cart updated.')}><Plus size={14}/></button><button className="remove-item" aria-label={`Remove ${item.dish_name}`} disabled={busy} onClick={() => mutate(() => removeCartItem(item.dish_id), 'Item removed.')}><Trash2 size={14}/></button></div>
      </div>)}</div>
      <div className="cart-total"><span>Subtotal</span><strong>₹{Number(cart.total || 0).toFixed(2)}</strong></div>
      <div className="cart-total cart-grand-total"><span>Total</span><strong>₹{Number(cart.total || 0).toFixed(2)}</strong></div>
      <Link className="cart-checkout" to="/checkout">Preview and checkout <ArrowRight size={16}/></Link>
      <button className="cart-clear" disabled={busy} onClick={() => { if (window.confirm('Clear all items from your cart?')) mutate(clearCart, 'Cart cleared.') }}>Clear cart</button>
      {notice && <p className="inline-success" role="status">{notice}</p>}{error && <p className="inline-error" role="alert">{error}</p>}
    </>}
  </aside></div>
}
