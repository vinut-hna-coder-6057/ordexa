import { useEffect, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { ArrowLeft, CheckCircle2, Clock3, Menu, ArrowRight } from 'lucide-react'
import { acknowledgeOrder, approveOrder, CART_CHANGE_KEY, getCart, getCommerceError, mutationOutcomeUnknown, notifyCartChanged, placeOrder, previewOrder } from '../api/commerceApi'
import { isCityOnlyDeliveryAddress } from '../api/addressValidation'
import { useAuth } from '../hooks/AuthContext'

export default function CheckoutPage({ onOpenMenu, menuOpen = false }) {
  const { user } = useAuth()
  const navigate = useNavigate()
  const [cart, setCart] = useState(null)
  const [preview, setPreview] = useState(null)
  const [approval, setApproval] = useState(null)
  const [budgetAcknowledged, setBudgetAcknowledged] = useState(false)
  const [largeOrderAcknowledged, setLargeOrderAcknowledged] = useState(false)
  const [secondsLeft, setSecondsLeft] = useState(0)
  const [loading, setLoading] = useState(true)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [placementOutcomeUnknown, setPlacementOutcomeUnknown] = useState(false)
  const addressNeedsDetails = isCityOnlyDeliveryAddress(user?.delivery_address, user?.city)
  useEffect(() => { getCart().then(setCart).catch((e) => setError(getCommerceError(e))).finally(() => setLoading(false)) }, [])
  useEffect(() => {
    const invalidate = () => { setPreview(null); setApproval(null); setBudgetAcknowledged(false); setLargeOrderAcknowledged(false); getCart().then(setCart).catch(() => {}) }
    const onStorage = (event) => { if (event.key === CART_CHANGE_KEY) invalidate() }
    window.addEventListener('ordexa:cart-changed', invalidate)
    window.addEventListener('storage', onStorage)
    return () => {
      window.removeEventListener('ordexa:cart-changed', invalidate)
      window.removeEventListener('storage', onStorage)
    }
  }, [])
  useEffect(() => {
    if (!preview) return undefined
    const expiresAt = Date.now() + preview.expires_in_seconds * 1000
    const tick = () => {
      const remaining = Math.max(0, Math.ceil((expiresAt - Date.now()) / 1000))
      setSecondsLeft(remaining)
      if (!remaining) { setPreview(null); setError('This preview expired. Create a fresh preview before placing your order.') }
    }
    tick()
    const timer = window.setInterval(tick, 1000)
    return () => window.clearInterval(timer)
  }, [preview])

  async function makePreview() {
    if (addressNeedsDetails) {
      setError('Please add your street or locality and building details in Profile before creating an order preview.')
      return
    }
    setBusy(true); setError('')
    try {
      const result = await previewOrder({ delivery_address: user.delivery_address })
      setPreview(result); setApproval(null); setBudgetAcknowledged(false); setLargeOrderAcknowledged(false)
    } catch (e) { setPreview(null); setError(getCommerceError(e)) }
    finally { setBusy(false) }
  }
  async function approvePreview() {
    if (!preview || busy) return
    setBusy(true); setError('')
    try { setApproval(await approveOrder(preview.confirmation_id)) }
    catch (e) { setError(getCommerceError(e)); setPreview(null); setApproval(null) }
    finally { setBusy(false) }
  }
  async function recordAcknowledgement(type) {
    if (!preview || !approval || busy) return
    setBusy(true); setError('')
    try {
      await acknowledgeOrder(preview.confirmation_id, type, preview.total)
      if (type === 'budget') setBudgetAcknowledged(true)
      else setLargeOrderAcknowledged(true)
    } catch (e) { setError(getCommerceError(e)); setPreview(null); setApproval(null) }
    finally { setBusy(false) }
  }
  async function placeApprovedOrder() {
    if (!preview || busy || placementOutcomeUnknown) return
    setBusy(true); setError('')
    try {
      const order = await placeOrder(preview.confirmation_id)
      notifyCartChanged()
      navigate(`/orders/${encodeURIComponent(order.order_id)}`, { state: { placed: true } })
    } catch (e) {
      const message = getCommerceError(e)
      const outcomeUnknown = mutationOutcomeUnknown(e)
      setPlacementOutcomeUnknown(outcomeUnknown)
      setError(outcomeUnknown
        ? 'Commerce did not confirm the result. Check Orders before trying again to avoid a duplicate order.'
        : message)
      if (!outcomeUnknown && /expired|cart has changed|closed|currently closed|profile preferences|price|total changed/i.test(message)) { setPreview(null); setApproval(null) }
    } finally { setBusy(false) }
  }
  if (loading) return <main className="main-panel commerce-page"><header className="topbar"><button className="mobile-menu icon-button" type="button" aria-label="Open navigation" aria-expanded={menuOpen} onClick={onOpenMenu}><Menu size={21}/></button><p role="status">Loading checkout…</p></header></main>
  return <main className="main-panel commerce-page"><header className="topbar"><button className="mobile-menu icon-button" type="button" aria-label="Open navigation" aria-expanded={menuOpen} onClick={onOpenMenu}><Menu size={21}/></button><Link to="/cart" className="back-link"><ArrowLeft size={17}/> Back to cart</Link><div className="topbar-title">Review your order</div></header><section className="commerce-content">
    <div className="eyebrow">CHECKOUT</div><h1>Order preview</h1><p className="commerce-lede">Review the Commerce API’s current cart and delivery details before placing your order.</p>
    {!preview ? <div className="preview-start card-surface">{cart?.items?.length ? <><div><strong>{cart.item_count} items</strong><span>Subtotal ₹{Number(cart.total || 0).toFixed(2)}</span><span>Delivering to {user.delivery_address}</span>{addressNeedsDetails && <span role="status">A city name alone is not a complete delivery address. Add street or locality and building details in <Link to="/profile">Profile settings</Link>.</span>}<span>Profile restrictions: {user.dietary_preference}; allergens to avoid: {user.allergens.length ? user.allergens.join(', ') : 'none recorded in profile'}</span></div><button className="primary-action" disabled={busy || addressNeedsDetails} onClick={makePreview}>{busy ? 'Preparing preview…' : 'Create order preview'}</button></> : <div><strong>Your cart is empty</strong><span>Add dishes before creating an order preview.</span><Link className="cart-checkout" to="/cart">Return to cart</Link></div>}</div> : <div className="card-surface preview-card">
      <div className="preview-title"><div><div className="eyebrow">{preview.restaurant_name}</div><h2>Confirm these details</h2></div><CheckCircle2 size={22}/></div>
      <div className="preview-items">{preview.items.map((item) => <div className="preview-line" key={item.dish_id}><span>{item.quantity} × {item.dish_name}</span><strong>₹{Number(item.subtotal).toFixed(2)}</strong></div>)}</div>
      <div className="preview-line"><span>Subtotal</span><strong>₹{Number(preview.subtotal).toFixed(2)}</strong></div>
      <div className="preview-line"><span>Delivery fee</span><strong>₹{Number(preview.delivery_fee).toFixed(2)}</strong></div>
      <div className="preview-line preview-total"><span>Total</span><strong>₹{Number(preview.total).toFixed(2)}</strong></div>
      {preview.eta_available ? <div className="eta-box"><Clock3 size={17}/><span>Estimated {preview.eta_minutes} min (prep {preview.prep_minutes} + travel {preview.travel_minutes}); distance {preview.distance_km} km.</span></div> : <div className="notice-box">Delivery ETA unavailable: {preview.eta_unavailable_reason || 'The service did not provide an estimate.'}</div>}
      <div className="notice-box">Profile restrictions: {user.dietary_preference}; allergens to avoid: {user.allergens.length ? user.allergens.join(', ') : 'none'}. An empty catalog allergen list is not a cross-contact guarantee; Commerce enforces saved restrictions.</div>
      {approval && <div className="success-banner" role="status">This exact preview is approved for your account.</div>}
      {preview.requires_budget_ack && <div className="ack-box"><span>This total ₹{Number(preview.total).toFixed(2)} exceeds your configured budget ₹{Number(preview.budget_limit).toFixed(2)}. You may proceed after acknowledging the exact total.</span><button className="secondary-action" disabled={!approval || busy || budgetAcknowledged} onClick={() => recordAcknowledgement('budget')}>{budgetAcknowledged ? 'Budget overage acknowledged' : 'Acknowledge budget overage'}</button></div>}
      {preview.requires_big_order_ack && <div className="ack-box"><span>Separate acknowledgement required for this exact total of ₹{Number(preview.total).toFixed(2)}.</span><button className="secondary-action" disabled={!approval || busy || largeOrderAcknowledged} onClick={() => recordAcknowledgement('large_order')}>{largeOrderAcknowledged ? '₹2,000 acknowledgement recorded' : 'Acknowledge order above ₹2,000'}</button></div>}
      <div className="checkout-expiry">This preview expires in {secondsLeft} seconds. A cart change requires a fresh preview.</div>
      <div className="checkout-actions"><button className="secondary-action" disabled={busy || placementOutcomeUnknown} onClick={() => { setPreview(null); setApproval(null); setBudgetAcknowledged(false); setLargeOrderAcknowledged(false) }}>Create new preview</button>{placementOutcomeUnknown ? <Link className="primary-action" to="/orders">Check order history <ArrowRight size={16}/></Link> : !approval ? <button className="primary-action" disabled={busy} onClick={approvePreview}>{busy ? 'Recording approval…' : 'Approve this exact preview'}</button> : <button className="primary-action" disabled={busy || (preview.requires_budget_ack && !budgetAcknowledged) || (preview.requires_big_order_ack && !largeOrderAcknowledged)} onClick={placeApprovedOrder}>{busy ? 'Placing order…' : 'Place approved order'}</button>}</div>
    </div>}
    {error && <div className="error-banner" role="alert">{error}</div>}
  </section></main>
}
