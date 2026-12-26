import { useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { getCommerceError } from '../api/commerceApi'
import { useAuth } from '../hooks/AuthContext'

export default function AuthPage({ mode }) {
  const isRegister = mode === 'register'
  const { login, register } = useAuth()
  const navigate = useNavigate()
  const [form, setForm] = useState({
    full_name: '', email: '', password: '', phone_number: '',
    delivery_address: '', city: '', dietary_preference: 'veg',
    allergens: '', default_order_budget: '500',
  })
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  function update(event) { setForm((value) => ({ ...value, [event.target.name]: event.target.value })) }

  async function submit(event) {
    event.preventDefault()
    setError('')
    setBusy(true)
    try {
      if (isRegister) {
        await register({
          ...form,
          phone_number: form.phone_number || null,
          allergens: form.allergens.split(',').map((item) => item.trim()).filter(Boolean),
          default_order_budget: Number(form.default_order_budget),
        })
      } else {
        await login(form.email, form.password)
      }
      navigate('/', { replace: true })
    } catch (requestError) {
      setError(getCommerceError(requestError))
    } finally { setBusy(false) }
  }

  return <main className={`auth-page ${isRegister ? 'auth-register' : 'auth-login'}`}>
    <section className="auth-story" aria-label="About Ordexa">
      <Link to="/login" className="auth-story-brand"><span className="brand-mark">O</span> ordexa</Link>
      <div className="auth-story-copy">
        <span className="story-kicker"><span className="story-spark" /> FOOD, THOUGHT THROUGH</span>
        <h2>Good food starts with a better question.</h2>
        <p>Tell Genie what you’re craving. Explore real restaurant menus, keep your cart in view, and review every order before you approve it.</p>
        <div className="story-steps" aria-label="How Ordexa works">
          <div><span>01</span><strong>Say what you want</strong></div>
          <div><span>02</span><strong>Explore menus and prices</strong></div>
          <div><span>03</span><strong>Review before checkout</strong></div>
        </div>
      </div>
      <div className="story-examples"><span>TRY A REQUEST</span><p>“Find vegetarian food under ₹250.”</p><p>“Show me restaurants serving dosa.”</p></div>
      <div className="story-foot"><span className="story-foot-mark">✓</span><span>Clear details. Your choice at checkout.</span></div>
    </section>
    <section className="auth-card">
      <Link to="/login" className="auth-brand"><span className="brand-mark">O</span> ordexa</Link>
      <div className="eyebrow">YOUR FOOD COMPANION</div>
      <h1>{isRegister ? 'Create your account' : 'Welcome back'}</h1>
      <p className="auth-intro">{isRegister ? 'Save your preferences and keep your cart yours.' : 'Sign in to continue to your Ordexa assistant.'}</p>
      {error && <div className="error-banner" role="alert">{error}</div>}
      <form className="auth-form" onSubmit={submit}>
        {isRegister && <label>Full name<input name="full_name" autoComplete="name" required minLength="2" value={form.full_name} onChange={update} /></label>}
        <label>Email<input name="email" type="email" autoComplete="email" required value={form.email} onChange={update} /></label>
        <label>Password<input name="password" type="password" autoComplete={isRegister ? 'new-password' : 'current-password'} required minLength={isRegister ? 8 : undefined} value={form.password} onChange={update} /></label>
        {isRegister && <>
          <label>Delivery address<input name="delivery_address" autoComplete="street-address" required minLength="5" value={form.delivery_address} onChange={update} /></label>
          <div className="form-columns"><label>City<input name="city" autoComplete="address-level2" required value={form.city} onChange={update} /></label><label>Phone (optional)<input name="phone_number" autoComplete="tel" value={form.phone_number} onChange={update} /></label></div>
          <div className="form-columns"><label>Dietary preference<select name="dietary_preference" value={form.dietary_preference} onChange={update}><option value="veg">Vegetarian</option><option value="nonveg">Non vegetarian</option><option value="jain">Jain</option><option value="eggetarian">Eggetarian</option></select></label><label>Order budget (₹)<input name="default_order_budget" type="number" min="1" step="0.01" required value={form.default_order_budget} onChange={update} /></label></div>
          <label>Allergens <span className="field-hint">comma separated</span><input name="allergens" placeholder="peanuts, shellfish" value={form.allergens} onChange={update} /></label>
        </>}
        <button className="auth-submit" disabled={busy}>{busy ? 'Please wait…' : isRegister ? 'Create account' : 'Sign in'}</button>
      </form>
      <div className="auth-switch">{isRegister ? 'Already registered?' : 'New to Ordexa?'} <Link to={isRegister ? '/login' : '/register'}>{isRegister ? 'Sign in' : 'Create an account'}</Link></div>
    </section>
  </main>
}
