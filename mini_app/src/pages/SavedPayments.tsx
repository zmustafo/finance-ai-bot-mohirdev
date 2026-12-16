import { useState, useEffect, useCallback } from 'react'
import { motion } from 'framer-motion'
import { useAppContext } from '../App'
import { translations } from '../i18n'
import { getSavedPayments, createSavedPayment, deleteSavedPayment } from '../api/client'
import { ListSkeleton } from '../components/Skeleton'

const CAT_LIST = [
  'Коммуналка и связь', 'Транспорт', 'Еда и рестораны', 'Покупки',
  'Здоровье', 'Образование', 'Развлечения', 'Кредит', 'Прочее',
]
const CAT_ICONS: Record<string, string> = {
  'Коммуналка и связь': '💡', 'Транспорт': '🚗', 'Еда и рестораны': '🍔',
  'Покупки': '🛍', 'Здоровье': '💊', 'Образование': '📚',
  'Развлечения': '🎭', 'Кредит': '🏦', 'Прочее': '📦',
}

interface SavedPayment {
  id: number
  name: string
  amount: number
  category: string
  due_day: number
  note?: string
  created_at: string
}

const fmt = (n: number) => new Intl.NumberFormat('ru-RU').format(Math.round(n))

function getDaysUntilDue(dueDay: number): number {
  const now = new Date()
  const today = now.getDate()
  if (dueDay >= today) return dueDay - today
  // следующий месяц
  const nextMonth = new Date(now.getFullYear(), now.getMonth() + 1, dueDay)
  return Math.ceil((nextMonth.getTime() - now.getTime()) / 86400000)
}

export default function SavedPayments({ onBack }: { onBack?: () => void }) {
  const { lang } = useAppContext()
  const t = translations[lang]
  const ts = t.savedPayments

  const [payments, setPayments] = useState<SavedPayment[]>([])
  const [loading, setLoading] = useState(true)
  const [showAdd, setShowAdd] = useState(false)
  const [actionItem, setActionItem] = useState<SavedPayment | null>(null)

  // Form state
  const [name, setName] = useState('')
  const [amount, setAmount] = useState('')
  const [category, setCategory] = useState(CAT_LIST[0])
  const [dueDay, setDueDay] = useState('1')
  const [note, setNote] = useState('')
  const [saving, setSaving] = useState(false)
  const [errors, setErrors] = useState<Record<string, string>>({})

  const load = useCallback(() => {
    setLoading(true)
    getSavedPayments()
      .then(setPayments)
      .catch(() => setPayments([]))
      .finally(() => setLoading(false))
  }, [])

  useEffect(() => { load() }, [load])

  const resetForm = () => {
    setName(''); setAmount(''); setCategory(CAT_LIST[0])
    setDueDay('1'); setNote(''); setErrors({})
  }

  const handleSave = async () => {
    const errs: Record<string, string> = {}
    if (!name.trim()) errs.name = ts.errName
    if (!amount || isNaN(Number(amount)) || Number(amount) <= 0) errs.amount = ts.errAmount
    if (Object.keys(errs).length > 0) { setErrors(errs); return }

    setSaving(true)
    try {
      await createSavedPayment({
        name: name.trim(),
        amount: Number(amount),
        category,
        due_day: Math.max(1, Math.min(31, Number(dueDay) || 1)),
        note: note.trim() || undefined,
      })
      resetForm()
      setShowAdd(false)
      load()
    } catch {
      setErrors({ name: ts.errName })
    } finally {
      setSaving(false)
    }
  }

  const handleDelete = async (id: number) => {
    try {
      await deleteSavedPayment(id)
      setActionItem(null)
      load()
    } catch { /* ignore */ }
  }

  const inputStyle: React.CSSProperties = {
    width: '100%', padding: '11px 14px', borderRadius: 12,
    border: '1px solid var(--border)', background: 'var(--surface-2)',
    color: 'var(--text)', fontSize: 15, outline: 'none', boxSizing: 'border-box',
  }

  const sorted = [...payments].sort((a, b) => getDaysUntilDue(a.due_day) - getDaysUntilDue(b.due_day))

  return (
    <div style={{ paddingBottom: 100 }}>
      {/* Шапка */}
      <div style={{ padding: 'calc(var(--safe-top, 0px) + 16px) 20px 16px', display: 'flex', alignItems: 'center', gap: 12 }}>
        {onBack && (
          <button onClick={onBack} style={{ background: 'none', border: 'none', cursor: 'pointer', color: 'var(--accent)', fontSize: 16, fontWeight: 600, padding: 0 }}>
            ‹ {lang === 'uz' ? 'Orqaga' : 'Назад'}
          </button>
        )}
        <p style={{ fontSize: 20, fontWeight: 700 }}>{ts.title}</p>
      </div>

      {/* Список */}
      <div style={{ padding: '0 16px' }}>
        {loading ? (
          <ListSkeleton rows={3} />
        ) : sorted.length === 0 ? (
          <div style={{ textAlign: 'center', paddingTop: 60, color: 'var(--text-3)' }}>
            <div style={{ fontSize: 52, marginBottom: 14 }}>💳</div>
            <p style={{ fontSize: 16, fontWeight: 600 }}>{ts.empty}</p>
            <p style={{ fontSize: 13, marginTop: 6 }}>{ts.emptyHint}</p>
          </div>
        ) : sorted.map(p => {
          const daysLeft = getDaysUntilDue(p.due_day)
          const urgent = daysLeft <= 3
          const icon = CAT_ICONS[p.category] || '📦'
          const catLabel = t.catLabels[p.category] || p.category
          return (
            <motion.div
              key={p.id}
              initial={{ opacity: 0, y: 10 }} animate={{ opacity: 1, y: 0 }}
              onClick={() => setActionItem(p)}
              style={{
                display: 'flex', alignItems: 'center', gap: 14,
                background: 'var(--surface)',
                border: `1px solid ${urgent ? 'rgba(255,71,87,0.35)' : 'var(--border)'}`,
                borderRadius: 18, padding: '14px 16px', marginBottom: 10, cursor: 'pointer',
              }}
            >
              <div style={{
                width: 48, height: 48, borderRadius: 14, flexShrink: 0,
                background: urgent ? 'rgba(255,71,87,0.12)' : 'rgba(91,110,254,0.1)',
                display: 'flex', alignItems: 'center', justifyContent: 'center', fontSize: 24,
              }}>
                {icon}
              </div>
              <div style={{ flex: 1, minWidth: 0 }}>
                <p style={{ fontSize: 15, fontWeight: 600, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
                  {p.name}
                </p>
                <p style={{ fontSize: 12, color: 'var(--text-3)', marginTop: 2 }}>{catLabel}</p>
                <p style={{ fontSize: 12, color: urgent ? 'var(--red)' : 'var(--text-3)', marginTop: 2, fontWeight: urgent ? 600 : 400 }}>
                  {ts.dueLabel(p.due_day)}
                  {' · '}
                  {daysLeft === 0
                    ? (lang === 'uz' ? '🔴 Bugun!' : '🔴 Сегодня!')
                    : daysLeft === 1
                      ? (lang === 'uz' ? '🟡 Ertaga' : '🟡 Завтра')
                      : `${daysLeft} ${lang === 'uz' ? 'kun' : 'дн.'}`}
                </p>
              </div>
              <div style={{ textAlign: 'right', flexShrink: 0 }}>
                <p style={{ fontSize: 16, fontWeight: 700, color: 'var(--red)' }}>{fmt(p.amount)}</p>
                <p style={{ fontSize: 10, color: 'var(--text-3)' }}>UZS</p>
              </div>
            </motion.div>
          )
        })}
      </div>

      {/* FAB */}
      <motion.button
        whileTap={{ scale: 0.9 }}
        onClick={() => { resetForm(); setShowAdd(true) }}
        style={{
          position: 'fixed', bottom: 80, right: 20,
          width: 52, height: 52, borderRadius: '50%',
          background: 'linear-gradient(135deg, #5B6EFE, #7C8FFE)',
          border: 'none', cursor: 'pointer',
          boxShadow: '0 4px 20px rgba(91,110,254,0.5)', zIndex: 90,
          display: 'flex', alignItems: 'center', justifyContent: 'center',
        }}
      >
        <svg width="22" height="22" viewBox="0 0 24 24" fill="none">
          <path d="M12 5v14M5 12h14" stroke="#fff" strokeWidth="2.5" strokeLinecap="round" />
        </svg>
      </motion.button>

      {/* Шит добавления */}
      {showAdd && (
        <>
          <div onClick={() => setShowAdd(false)} style={{ position: 'fixed', inset: 0, background: 'rgba(0,0,0,0.5)', zIndex: 200 }} />
          <div style={{
            position: 'fixed', bottom: 0, left: 0, right: 0, zIndex: 201,
            background: 'var(--surface)', borderRadius: '20px 20px 0 0',
            padding: '12px 16px calc(env(safe-area-inset-bottom) + 24px)',
            boxShadow: '0 -8px 40px rgba(0,0,0,0.3)',
            maxHeight: '90vh', overflowY: 'auto',
          }}>
            <div style={{ width: 36, height: 4, borderRadius: 2, background: 'var(--border)', margin: '0 auto 18px' }} />
            <p style={{ fontSize: 17, fontWeight: 700, marginBottom: 16 }}>{ts.addTitle}</p>

            <p style={{ fontSize: 12, color: 'var(--text-3)', marginBottom: 6, fontWeight: 500 }}>{ts.name}</p>
            <input value={name} onChange={e => setName(e.target.value)}
              style={{ ...inputStyle, marginBottom: errors.name ? 4 : 12, borderColor: errors.name ? 'var(--red)' : 'var(--border)' }} />
            {errors.name && <p style={{ fontSize: 12, color: 'var(--red)', marginBottom: 10 }}>{errors.name}</p>}

            <p style={{ fontSize: 12, color: 'var(--text-3)', marginBottom: 6, fontWeight: 500 }}>{ts.amount}</p>
            <input type="number" value={amount} onChange={e => setAmount(e.target.value)}
              style={{ ...inputStyle, marginBottom: errors.amount ? 4 : 12, borderColor: errors.amount ? 'var(--red)' : 'var(--border)' }} />
            {errors.amount && <p style={{ fontSize: 12, color: 'var(--red)', marginBottom: 10 }}>{errors.amount}</p>}

            <p style={{ fontSize: 12, color: 'var(--text-3)', marginBottom: 6, fontWeight: 500 }}>{ts.category}</p>
            <div style={{ display: 'flex', flexWrap: 'wrap', gap: 8, marginBottom: 14 }}>
              {CAT_LIST.map(cat => (
                <button key={cat} onClick={() => setCategory(cat)} style={{
                  padding: '7px 12px', borderRadius: 20, fontSize: 13, fontWeight: 500, cursor: 'pointer',
                  border: category === cat ? '1px solid var(--accent)' : '1px solid var(--border)',
                  background: category === cat ? 'rgba(91,110,254,0.12)' : 'var(--surface-2)',
                  color: category === cat ? 'var(--accent)' : 'var(--text)',
                }}>
                  {CAT_ICONS[cat]} {t.catLabels[cat] || cat}
                </button>
              ))}
            </div>

            <p style={{ fontSize: 12, color: 'var(--text-3)', marginBottom: 6, fontWeight: 500 }}>{ts.dueDay}</p>
            <input type="number" min="1" max="31" value={dueDay} onChange={e => setDueDay(e.target.value)}
              style={{ ...inputStyle, marginBottom: 12 }} />

            <p style={{ fontSize: 12, color: 'var(--text-3)', marginBottom: 6, fontWeight: 500 }}>{ts.note}</p>
            <input value={note} onChange={e => setNote(e.target.value)}
              style={{ ...inputStyle, marginBottom: 20 }} />

            <button onClick={handleSave} disabled={saving} style={{
              width: '100%', padding: '14px 0', borderRadius: 14, border: 'none',
              background: saving ? 'var(--surface-2)' : 'var(--accent)',
              color: saving ? 'var(--text-3)' : '#fff',
              fontSize: 15, fontWeight: 700, cursor: saving ? 'default' : 'pointer',
            }}>
              {saving ? ts.saving : ts.save}
            </button>
          </div>
        </>
      )}

      {/* Action sheet */}
      {actionItem && (
        <>
          <div onClick={() => setActionItem(null)} style={{ position: 'fixed', inset: 0, background: 'rgba(0,0,0,0.5)', zIndex: 200 }} />
          <div style={{
            position: 'fixed', bottom: 0, left: 0, right: 0, zIndex: 201,
            background: 'var(--surface)', borderRadius: '20px 20px 0 0',
            padding: '12px 16px calc(env(safe-area-inset-bottom) + 16px)',
            boxShadow: '0 -8px 40px rgba(0,0,0,0.3)',
          }}>
            <div style={{ width: 36, height: 4, borderRadius: 2, background: 'var(--border)', margin: '0 auto 16px' }} />
            <div style={{ display: 'flex', alignItems: 'center', gap: 14, padding: '0 4px 14px', borderBottom: '1px solid var(--border)', marginBottom: 12 }}>
              <div style={{ width: 44, height: 44, borderRadius: 13, background: 'rgba(91,110,254,0.1)', display: 'flex', alignItems: 'center', justifyContent: 'center', fontSize: 22 }}>
                {CAT_ICONS[actionItem.category] || '📦'}
              </div>
              <div style={{ flex: 1, minWidth: 0 }}>
                <p style={{ fontSize: 15, fontWeight: 600 }}>{actionItem.name}</p>
                <p style={{ fontSize: 13, color: 'var(--red)', fontWeight: 700, marginTop: 2 }}>{fmt(actionItem.amount)} UZS</p>
                <p style={{ fontSize: 12, color: 'var(--text-3)', marginTop: 2 }}>{ts.dueLabel(actionItem.due_day)}</p>
              </div>
            </div>
            <button onClick={() => handleDelete(actionItem.id)}
              style={{ width: '100%', padding: '14px 16px', borderRadius: 14, border: 'none', background: 'rgba(255,71,87,0.1)', cursor: 'pointer', display: 'flex', alignItems: 'center', gap: 12 }}>
              <span style={{ fontSize: 18 }}>🗑</span>
              <span style={{ fontSize: 15, fontWeight: 600, color: 'var(--red)' }}>
                {lang === 'uz' ? 'O\'chirish' : 'Удалить'}
              </span>
            </button>
          </div>
        </>
      )}
    </div>
  )
}
