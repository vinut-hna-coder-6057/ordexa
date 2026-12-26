import { useCallback, useEffect, useState } from 'react'
import { Link, useNavigate, useParams, useLocation } from 'react-router-dom'
import { ArrowLeft, Check, Menu, RefreshCw } from 'lucide-react'
import { cancelOrder, getCommerceError, getOrder } from '../api/commerceApi'

const steps = ['placed', 'accepted', 'preparing', 'out_for_delivery', 'delivered']
const labels = { placed: 'Placed', accepted: 'Accepted', preparing: 'Preparing', out_for_delivery: 'Out for delivery', delivered: 'Delivered', cancelled: 'Cancelled' }
export default function OrderDetailPage({ onOpenMenu, menuOpen = false }) {
  const { orderId } = useParams()
  const location = useLocation()
  const navigate = useNavigate()
  const [order, setOrder] = useState(null)
  const [loading, setLoading] = useState(true)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState(location.state?.placed ? 'Your order was placed successfully.' : '')
  const refresh = useCallback(async () => { setLoading(true); try { setOrder(await getOrder(orderId)); setError('') } catch (e) { setError(getCommerceError(e)) } finally { setLoading(false) } }, [orderId])
  useEffect(() => { refresh() }, [refresh])
  async function cancel() {
    if (!window.confirm('Cancel this order? This cannot be undone.')) return
    setBusy(true); setError(''); setNotice('')
    try { const result = await cancelOrder(orderId); setOrder((value) => ({ ...value, status: result.status })); setNotice(result.message || 'Order cancelled.') }
    catch (e) { setError(getCommerceError(e)); refresh() }
    finally { setBusy(false) }
  }
  const cancellable = order && ['placed', 'accepted'].includes(order.status)
  const activeStep = order ? steps.indexOf(order.status) : -1
  return <main className="main-panel commerce-page"><header className="topbar"><button className="mobile-menu icon-button" type="button" aria-label="Open navigation" aria-expanded={menuOpen} onClick={onOpenMenu}><Menu size={21}/></button><Link to="/orders" className="back-link"><ArrowLeft size={17}/> Orders</Link><div className="topbar-title">Order details</div><button className="icon-button refresh-button" type="button" aria-label="Refresh order status" onClick={refresh} disabled={loading}><RefreshCw size={17}/></button></header><section className="commerce-content">
    {loading ? <p role="status">Loading order…</p> : error && !order ? <div className="error-banner" role="alert">{error}<button onClick={() => navigate('/orders')}>Back to orders</button></div> : order && <><div className="eyebrow">{order.restaurant_name}</div><h1>{order.order_id}</h1><p className="commerce-lede">Placed {new Date(order.created_at).toLocaleString()}</p>{notice && <div className="success-banner" role="status">{notice}</div>}{error && <div className="error-banner" role="alert">{error}</div>}
      <div className="card-surface order-detail-card"><div className="order-card-head"><h2>Order status</h2><span className={`status-badge status-${order.status}`}>{labels[order.status] || order.status}</span></div>
        {order.status === 'cancelled' ? <div className="cancelled-notice">This order was cancelled.</div> : <ol className="status-timeline">{steps.map((step, index) => <li key={step} className={index <= activeStep ? 'timeline-done' : ''}><span className="timeline-marker">{index < activeStep ? <Check size={13}/> : index + 1}</span><span>{labels[step]}</span></li>)}</ol>}
        <div className="preview-items">{order.items.map((item) => <div className="preview-line" key={`${item.dish_id}-${item.quantity}`}><span>{item.quantity} × {item.dish_name}</span><strong>₹{Number(item.subtotal).toFixed(2)}</strong></div>)}</div><div className="preview-line preview-total"><span>Total</span><strong>₹{Number(order.total).toFixed(2)}</strong></div>
        {order.eta_available ? <p className="eta-box">Estimated delivery: {order.eta_minutes} min (prep {order.prep_minutes} + travel {order.travel_minutes}).</p> : <p className="notice-box">ETA unavailable: {order.eta_unavailable_reason || 'No estimate was returned.'}</p>}
        <div className="order-detail-actions"><button className="secondary-action" onClick={refresh} disabled={loading}>Refresh status</button>{cancellable && <button className="danger-action" onClick={cancel} disabled={busy}>{busy ? 'Cancelling…' : 'Cancel order'}</button>}</div>
      </div></>}
  </section></main>
}
