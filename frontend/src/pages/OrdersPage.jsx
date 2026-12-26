import { useCallback, useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { ArrowRight, Menu, PackageCheck, RefreshCw } from 'lucide-react'
import { getCommerceError, getOrders } from '../api/commerceApi'

function date(value) { return new Date(value).toLocaleString() }
export default function OrdersPage({ onOpenMenu, menuOpen = false }) {
  const [orders, setOrders] = useState([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const refresh = useCallback(async () => { setLoading(true); try { setOrders(await getOrders()); setError('') } catch (e) { setError(getCommerceError(e)) } finally { setLoading(false) } }, [])
  useEffect(() => { refresh() }, [refresh])
  return <main className="main-panel commerce-page"><header className="topbar"><button className="mobile-menu icon-button" type="button" aria-label="Open navigation" aria-expanded={menuOpen} onClick={onOpenMenu}><Menu size={21}/></button><div><div className="topbar-title">Your orders</div><div className="topbar-subtitle">Order history and current status</div></div><button className="icon-button refresh-button" type="button" aria-label="Refresh orders" onClick={refresh} disabled={loading}><RefreshCw size={17}/></button></header><section className="commerce-content"><div className="eyebrow">ORDER HISTORY</div><h1>Orders</h1><p className="commerce-lede">Your authenticated account’s orders, returned by Commerce.</p>
    {loading ? <p role="status">Loading orders…</p> : error ? <div className="error-banner" role="alert">{error}<button onClick={refresh}>Retry</button></div> : !orders.length ? <div className="empty-card"><PackageCheck size={25}/><h2>No orders yet</h2><p>Orders you place with Genie will show up here.</p></div> : <div className="order-list">{orders.map((order) => <article className="order-card" key={order.order_id}><div className="order-card-head"><div><div className="eyebrow">{order.restaurant_name}</div><h2>{order.order_id}</h2></div><span className={`status-badge status-${order.status}`}>{order.status.replaceAll('_', ' ')}</span></div><p>{order.items.map((item) => `${item.quantity} × ${item.dish_name}`).join(' · ')}</p><div className="order-card-meta"><span>{date(order.created_at)}</span><strong>₹{Number(order.total).toFixed(2)}</strong></div><Link className="order-open" to={`/orders/${encodeURIComponent(order.order_id)}`}>View order <ArrowRight size={15}/></Link></article>)}</div>}
  </section></main>
}
