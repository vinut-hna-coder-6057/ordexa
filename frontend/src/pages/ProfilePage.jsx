import { useEffect, useState } from 'react'
import { ArrowLeft, Menu, Save } from 'lucide-react'
import { Link } from 'react-router-dom'
import { getCommerceError } from '../api/commerceApi'
import { useAuth } from '../hooks/AuthContext'

export default function ProfilePage({ onOpenMenu, menuOpen = false }) {
  const { user, updateProfile } = useAuth()
  const [form, setForm] = useState(null)
  const [notice, setNotice] = useState('')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  useEffect(() => {
    if (user) setForm({ ...user, allergens: user.allergens.join(', ') })
  }, [user])

  if (!form) return null
  function update(event) { setForm((value) => ({ ...value, [event.target.name]: event.target.value })) }

  async function submit(event) {
    event.preventDefault()
    setBusy(true)
    setError('')
    setNotice('')
    try {
      await updateProfile({
        full_name: form.full_name,
        phone_number: form.phone_number || null,
        delivery_address: form.delivery_address,
        city: form.city,
        dietary_preference: form.dietary_preference,
        allergens: form.allergens.split(',').map((value) => value.trim()).filter(Boolean),
        default_order_budget: Number(form.default_order_budget),
      })
      setNotice('Your profile was updated.')
    } catch (requestError) { setError(getCommerceError(requestError)) }
    finally { setBusy(false) }
  }

  return <main className="main-panel">
    <header className="topbar"><button className="mobile-menu icon-button" type="button" aria-label="Open navigation" aria-expanded={menuOpen} onClick={onOpenMenu}><Menu size={21}/></button><Link className="back-link" to="/"><ArrowLeft size={17} /> Back to chat</Link><div className="topbar-title">Profile settings</div></header>
    <section className="profile-content"><div className="eyebrow">YOUR ACCOUNT</div><h1>Profile and preferences</h1><p>These preferences help Ordexa tailor food suggestions and order previews.</p>
      {notice && <div className="success-banner" role="status">{notice}</div>}{error && <div className="error-banner" role="alert">{error}</div>}
      <form className="profile-form" onSubmit={submit}>
        <label>Email<input value={form.email} readOnly /></label>
        <label>Full name<input name="full_name" required minLength="2" value={form.full_name} onChange={update} /></label>
        <label>Phone number<input name="phone_number" value={form.phone_number || ''} onChange={update} /></label>
        <label>Delivery address<input name="delivery_address" required minLength="5" value={form.delivery_address} onChange={update} /></label>
        <div className="form-columns"><label>City<input name="city" required minLength="2" value={form.city} onChange={update} /></label><label>Default order budget (₹)<input name="default_order_budget" type="number" min="1" step="0.01" required value={form.default_order_budget} onChange={update} /></label></div>
        <label>Dietary preference<select name="dietary_preference" value={form.dietary_preference} onChange={update}><option value="veg">Vegetarian</option><option value="nonveg">Non vegetarian</option><option value="jain">Jain</option><option value="eggetarian">Eggetarian</option></select></label>
        <label>Allergens <span className="field-hint">comma separated</span><input name="allergens" value={form.allergens} onChange={update} /></label>
        <button className="auth-submit" disabled={busy}><Save size={16} /> {busy ? 'Saving…' : 'Save changes'}</button>
      </form>
    </section>
  </main>
}
