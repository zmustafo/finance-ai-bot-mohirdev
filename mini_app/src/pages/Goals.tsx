import { useEffect, useState, useCallback } from 'react'
import { motion, AnimatePresence } from 'framer-motion'
import { getGoals, createGoal, addGoalSavings, deleteGoal } from '../api/client'
import { useAppContext } from '../App'
import { translations } from '../i18n'
import { haptic } from '../utils/haptic'
import { ListSkeleton } from '../components/Skeleton'

const fmt = (n: number) => new Intl.NumberFormat('ru-RU').format(Math.round(n))

interface Goal {
  id: number
  title: string
  emoji: string
  target: number
  saved: number
  currency: string
  deadline: string | null
  pct: number
}

const EMOJIS = ['🎯','🏠','🚗','✈️','💻','📱','💍','🎓','💰','🏋️','👶','🌴']

export default function Goals({ onBack }: { onBack?: () => void }) {
  const { lang } = useAppContext()
  const t = translations[lang].goals
  const tR = translations[lang].reports
  const [goals, setGoals] = useState<Goal[]>([])
  const [loading, setLoading] = useState(true)
  const [showAdd, setShowAdd] = useState(false)
  const [addTarget, setAddTarget] = useState<Goal | null>(null)

  const load = useCallback(() => {
    setLoading(true)
    getGoals().then(setGoals).catch(() => {}).finally(() => setLoading(false))
  }, [])

  useEffect(() => { load() }, [load])

  const handleDelete = async (id: number) => {
    if (!confirm(t.confirmDelete)) return
    haptic.warning()
    setGoals(prev => prev.filter(g => g.id !== id))
    await deleteGoal(id).catch(() => {})
  }

  return (
    <>
      <AnimatePresence>
        {showAdd && <AddGoalSheet onClose={() => setShowAdd(false)} onSuccess={() => { setShowAdd(false); load() }} />}
        {addTarget && <AddSavingsSheet goal={addTarget} onClose={() => setAddTarget(null)} onSuccess={(g) => { setAddTarget(null); setGoals(prev => prev.map(x => x.id === g.id ? { ...x, saved: g.saved, pct: g.pct } : x)) }} />}
      </AnimatePresence>

      <div style={{ paddingBottom: 8 }}>
        <div style={{ padding: 'calc(var(--safe-top, 0px) + 12px) 20px 16px' }}>
          {onBack && (
            <button onClick={onBack} style={{
              display: 'flex', alignItems: 'center', gap: 6, marginBottom: 14,
              background: 'var(--surface)', border: '1px solid var(--border)',
              borderRadius: 14, padding: '10px 16px', cursor: 'pointer',
              fontSize: 14, fontWeight: 600, color: 'var(--accent)',
            }}>
              <svg width="16" height="16" viewBox="0 0 24 24" fill="none">
                <path d="M15 18l-6-6 6-6" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" />
              </svg>
              {tR.back}
            </button>
          )}
          <p style={{ fontSize: 20, fontWeight: 700 }}>{t.title}</p>
        </div>

        <div style={{ padding: '0 16px' }}>
          {loading ? <ListSkeleton rows={3} /> : goals.length === 0 ? (
            <div style={{ textAlign: 'center', paddingTop: 80, color: 'var(--text-3)' }}>
              <div style={{ fontSize: 52, marginBottom: 12 }}>🎯</div>
              <p style={{ fontSize: 16, fontWeight: 500 }}>{t.empty}</p>
              <p style={{ fontSize: 13, marginTop: 8, color: 'var(--text-3)' }}>{t.emptyHint}</p>
              <button onClick={() => setShowAdd(true)} style={{ marginTop: 20, padding: '12px 24px', borderRadius: 14, border: 'none', background: 'var(--accent)', color: '#fff', fontSize: 14, fontWeight: 600, cursor: 'pointer' }}>
                {t.addFirst}
              </button>
            </div>
          ) : (
            <div style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
              {goals.map((g, idx) => {
                const color = g.pct >= 100 ? '#00D4AA' : '#5B6EFE'
                const circumference = 2 * Math.PI * 22
                return (
                  <motion.div key={g.id} initial={{ opacity: 0, y: 14 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: idx * 0.05 }}
                    style={{ background: 'var(--surface)', border: '1px solid var(--border)', borderRadius: 20, padding: '16px' }}
                  >
                    <div style={{ display: 'flex', alignItems: 'center', gap: 12 }}>
                      {/* Circle progress */}
                      <div style={{ position: 'relative', width: 52, height: 52, flexShrink: 0 }}>
                        <svg width="52" height="52" viewBox="0 0 52 52">
                          <circle cx="26" cy="26" r="22" fill="none" stroke="rgba(255,255,255,0.06)" strokeWidth="4" />
                          <circle cx="26" cy="26" r="22" fill="none" stroke={color} strokeWidth="4"
                            strokeDasharray={`${circumference}`}
                            strokeDashoffset={`${circumference * (1 - Math.min(1, g.pct / 100))}`}
                            strokeLinecap="round" transform="rotate(-90 26 26)"
                            style={{ transition: 'stroke-dashoffset 0.8s ease' }}
                          />
                        </svg>
                        <div style={{ position: 'absolute', inset: 0, display: 'flex', alignItems: 'center', justifyContent: 'center', fontSize: 18 }}>
                          {g.emoji}
                        </div>
                      </div>

                      <div style={{ flex: 1, minWidth: 0 }}>
                        <p style={{ fontSize: 15, fontWeight: 600, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>{g.title}</p>
                        <p style={{ fontSize: 12, color: 'var(--text-3)', marginTop: 3 }}>
                          {fmt(g.saved)} / {fmt(g.target)} {g.currency}
                        </p>
                        {g.deadline && (
                          <p style={{ fontSize: 11, color: 'var(--text-3)', marginTop: 2 }}>📅 {g.deadline}</p>
                        )}
                      </div>

                      <div style={{ textAlign: 'right', flexShrink: 0 }}>
                        <p style={{ fontSize: 18, fontWeight: 800, color }}>{g.pct}%</p>
                      </div>
                    </div>

                    {g.pct < 100 && (
                      <div style={{ marginTop: 12, display: 'flex', gap: 8 }}>
                        <button onClick={() => setAddTarget(g)} style={{
                          flex: 1, padding: '9px', borderRadius: 12, border: 'none', cursor: 'pointer',
                          background: 'rgba(91,110,254,0.12)', color: 'var(--accent)', fontSize: 13, fontWeight: 600,
                          outline: '1px solid rgba(91,110,254,0.2)',
                        }}>+ {t.addSavings}</button>
                        <button onClick={() => handleDelete(g.id)} style={{
                          padding: '9px 12px', borderRadius: 12, border: 'none', cursor: 'pointer',
                          background: 'var(--red-bg)', color: 'var(--red)', outline: '1px solid rgba(255,71,87,0.2)',
                        }}>
                          <svg width="14" height="14" viewBox="0 0 24 24" fill="none">
                            <path d="M3 6h18M8 6V4h8v2M19 6l-1 14H6L5 6" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" />
                          </svg>
                        </button>
                      </div>
                    )}
                    {g.pct >= 100 && (
                      <div style={{ marginTop: 10, background: 'var(--green-bg)', borderRadius: 10, padding: '8px', textAlign: 'center' }}>
                        <p style={{ fontSize: 13, color: 'var(--green)', fontWeight: 600 }}>🎉 {t.achieved}</p>
                      </div>
                    )}
                  </motion.div>
                )
              })}
            </div>
          )}
        </div>
      </div>

      {/* FAB */}
      <motion.button whileTap={{ scale: 0.9 }} onClick={() => setShowAdd(true)} style={{
        position: 'fixed', bottom: 80, right: 20,
        width: 52, height: 52, borderRadius: '50%',
        background: 'linear-gradient(135deg, #5B6EFE, #7C8FFE)',
        border: 'none', cursor: 'pointer',
        display: 'flex', alignItems: 'center', justifyContent: 'center',
        boxShadow: '0 4px 20px rgba(91,110,254,0.5)', zIndex: 90,
      }}>
        <svg width="22" height="22" viewBox="0 0 24 24" fill="none">
          <path d="M12 5v14M5 12h14" stroke="#fff" strokeWidth="2.5" strokeLinecap="round" />
        </svg>
      </motion.button>
    </>
  )
}

function AddGoalSheet({ onClose, onSuccess }: { onClose: () => void; onSuccess: () => void }) {
  const { lang } = useAppContext()
  const t = translations[lang].goals
  const [title, setTitle] = useState('')
  const [emoji, setEmoji] = useState('🎯')
  const [target, setTarget] = useState('')
  const [deadline, setDeadline] = useState('')
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')

  const submit = async () => {
    if (!title.trim()) { setError(t.errTitle); return }
    if (!target || Number(target) <= 0) { setError(t.errAmount); return }
    setLoading(true); setError('')
    try {
      await createGoal({ title: title.trim(), emoji, target: Number(target), currency: 'UZS', deadline: deadline || undefined })
      haptic.success(); onSuccess()
    } catch {
      haptic.error(); setError(t.errConn)
    } finally { setLoading(false) }
  }

  return (
    <>
      <motion.div initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }} onClick={onClose}
        style={{ position: 'fixed', inset: 0, background: 'rgba(0,0,0,0.6)', zIndex: 200, backdropFilter: 'blur(4px)' }} />
      <motion.div initial={{ y: '100%' }} animate={{ y: 0 }} exit={{ y: '100%' }}
        transition={{ type: 'spring', damping: 30, stiffness: 300 }}
        style={{ position: 'fixed', bottom: 0, left: 0, right: 0, background: 'var(--surface)', borderRadius: '24px 24px 0 0', padding: '0 0 env(safe-area-inset-bottom)', zIndex: 201, maxHeight: '90vh', overflowY: 'auto' }}>
        <div style={{ display: 'flex', justifyContent: 'center', padding: '12px 0 4px' }}>
          <div style={{ width: 36, height: 4, borderRadius: 2, background: 'rgba(255,255,255,0.15)' }} />
        </div>
        <div style={{ padding: '8px 20px 28px' }}>
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 20 }}>
            <p style={{ fontSize: 18, fontWeight: 700 }}>{t.newGoal}</p>
            <button onClick={onClose} style={{ background: 'none', border: 'none', cursor: 'pointer', padding: 4 }}>
              <svg width="20" height="20" viewBox="0 0 24 24" fill="none"><path d="M6 6l12 12M6 18L18 6" stroke="rgba(255,255,255,0.5)" strokeWidth="2" strokeLinecap="round" /></svg>
            </button>
          </div>

          <p style={{ fontSize: 12, color: 'var(--text-3)', marginBottom: 8 }}>{t.chooseEmoji}</p>
          <div style={{ display: 'flex', flexWrap: 'wrap', gap: 8, marginBottom: 14 }}>
            {EMOJIS.map(e => (
              <button key={e} onClick={() => setEmoji(e)} style={{
                width: 40, height: 40, borderRadius: 12, fontSize: 20, border: 'none', cursor: 'pointer',
                background: emoji === e ? 'rgba(91,110,254,0.2)' : 'var(--surface-2)',
                outline: emoji === e ? '2px solid var(--accent)' : 'none',
              }}>{e}</button>
            ))}
          </div>

          <input value={title} onChange={e => setTitle(e.target.value)} placeholder={t.goalTitle}
            style={{ width: '100%', padding: '13px 16px', borderRadius: 14, border: '1px solid var(--border)', background: 'var(--surface-2)', color: 'var(--text)', fontSize: 15, marginBottom: 10, outline: 'none', boxSizing: 'border-box' }} />

          <div style={{ display: 'flex', gap: 8, alignItems: 'center', marginBottom: 10 }}>
            <input type="number" inputMode="decimal" value={target} onChange={e => setTarget(e.target.value)}
              placeholder={t.targetAmount}
              style={{ flex: 1, padding: '13px 16px', borderRadius: 14, border: '1px solid var(--border)', background: 'var(--surface-2)', color: 'var(--text)', fontSize: 20, fontWeight: 700, outline: 'none' }} />
            <span style={{ fontSize: 14, fontWeight: 600, color: 'var(--text-3)', paddingRight: 4 }}>UZS</span>
          </div>

          <div style={{ marginBottom: 16 }}>
            <p style={{ fontSize: 12, color: 'var(--text-3)', marginBottom: 6 }}>{t.deadline}</p>
            <input type="date" value={deadline} onChange={e => setDeadline(e.target.value)}
              style={{ width: '100%', padding: '12px 16px', borderRadius: 14, border: '1px solid var(--border)', background: 'var(--surface-2)', color: 'var(--text)', fontSize: 14, outline: 'none', boxSizing: 'border-box' }} />
          </div>

          {error && <p style={{ color: 'var(--red)', fontSize: 13, marginBottom: 10, textAlign: 'center' }}>{error}</p>}
          <motion.button whileTap={{ scale: 0.97 }} onClick={submit} disabled={loading}
            style={{ width: '100%', padding: 16, borderRadius: 16, border: 'none', background: loading ? 'rgba(91,110,254,0.4)' : 'var(--accent)', color: '#fff', fontSize: 16, fontWeight: 700, cursor: loading ? 'not-allowed' : 'pointer', display: 'flex', alignItems: 'center', justifyContent: 'center', gap: 8 }}>
            {loading ? <><div style={{ width: 18, height: 18, border: '2px solid rgba(255,255,255,0.3)', borderTop: '2px solid #fff', borderRadius: '50%', animation: 'spin 0.7s linear infinite' }} /> {t.saving}</> : `✓ ${t.save}`}
          </motion.button>
        </div>
      </motion.div>
    </>
  )
}

function AddSavingsSheet({ goal, onClose, onSuccess }: { goal: Goal; onClose: () => void; onSuccess: (g: any) => void }) {
  const { lang } = useAppContext()
  const t = translations[lang].goals
  const [amount, setAmount] = useState('')
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')
  const remaining = goal.target - goal.saved

  const submit = async () => {
    const val = Number(amount)
    if (!val || val <= 0) { setError(t.errAmount); return }
    setLoading(true); setError('')
    try {
      const updated = await addGoalSavings(goal.id, val)
      haptic.success(); onSuccess(updated)
    } catch {
      haptic.error(); setError(t.errConn)
    } finally { setLoading(false) }
  }

  return (
    <>
      <motion.div initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }} onClick={onClose}
        style={{ position: 'fixed', inset: 0, background: 'rgba(0,0,0,0.6)', zIndex: 200, backdropFilter: 'blur(4px)' }} />
      <motion.div initial={{ y: '100%' }} animate={{ y: 0 }} exit={{ y: '100%' }}
        transition={{ type: 'spring', damping: 30, stiffness: 300 }}
        style={{ position: 'fixed', bottom: 0, left: 0, right: 0, background: 'var(--surface)', borderRadius: '24px 24px 0 0', padding: '0 0 env(safe-area-inset-bottom)', zIndex: 201 }}>
        <div style={{ display: 'flex', justifyContent: 'center', padding: '12px 0 4px' }}>
          <div style={{ width: 36, height: 4, borderRadius: 2, background: 'rgba(255,255,255,0.15)' }} />
        </div>
        <div style={{ padding: '8px 20px 28px' }}>
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 16 }}>
            <p style={{ fontSize: 18, fontWeight: 700 }}>{goal.emoji} {goal.title}</p>
            <button onClick={onClose} style={{ background: 'none', border: 'none', cursor: 'pointer', padding: 4 }}>
              <svg width="20" height="20" viewBox="0 0 24 24" fill="none"><path d="M6 6l12 12M6 18L18 6" stroke="rgba(255,255,255,0.5)" strokeWidth="2" strokeLinecap="round" /></svg>
            </button>
          </div>

          <div style={{ background: 'var(--surface-2)', borderRadius: 14, padding: '12px 16px', marginBottom: 16 }}>
            <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 10 }}>
              <div>
                <p style={{ fontSize: 11, color: 'var(--text-3)' }}>{t.saved}</p>
                <p style={{ fontSize: 16, fontWeight: 700, color: 'var(--green)', marginTop: 2 }}>{fmt(goal.saved)}</p>
              </div>
              <div>
                <p style={{ fontSize: 11, color: 'var(--text-3)' }}>{t.remaining}</p>
                <p style={{ fontSize: 16, fontWeight: 700, marginTop: 2 }}>{fmt(remaining)}</p>
              </div>
            </div>
          </div>

          <input type="number" inputMode="decimal" value={amount} onChange={e => setAmount(e.target.value)}
            placeholder={t.amountPlaceholder}
            style={{ width: '100%', padding: '14px 16px', borderRadius: 14, border: '1px solid var(--border)', background: 'var(--surface-2)', color: 'var(--text)', fontSize: 24, fontWeight: 700, textAlign: 'right', marginBottom: 12, outline: 'none', boxSizing: 'border-box' }} />

          <div style={{ display: 'flex', gap: 8, marginBottom: 16 }}>
            {[25, 50, 100].map(pct => (
              <button key={pct} onClick={() => setAmount(String(Math.round(remaining * pct / 100)))}
                style={{ flex: 1, padding: '8px 0', borderRadius: 10, fontSize: 12, fontWeight: 600, border: 'none', cursor: 'pointer', background: 'var(--surface-2)', color: 'var(--text-3)' }}>
                {pct}%
              </button>
            ))}
            <button onClick={() => setAmount(String(Math.round(remaining)))}
              style={{ flex: 1, padding: '8px 0', borderRadius: 10, fontSize: 12, fontWeight: 600, border: 'none', cursor: 'pointer', background: 'var(--surface-2)', color: 'var(--text-3)' }}>
              100%
            </button>
          </div>

          {error && <p style={{ color: 'var(--red)', fontSize: 13, marginBottom: 10, textAlign: 'center' }}>{error}</p>}
          <motion.button whileTap={{ scale: 0.97 }} onClick={submit} disabled={loading}
            style={{ width: '100%', padding: 16, borderRadius: 16, border: 'none', background: loading ? 'rgba(91,110,254,0.4)' : 'var(--accent)', color: '#fff', fontSize: 16, fontWeight: 700, cursor: loading ? 'not-allowed' : 'pointer', display: 'flex', alignItems: 'center', justifyContent: 'center', gap: 8 }}>
            {loading ? <><div style={{ width: 18, height: 18, border: '2px solid rgba(255,255,255,0.3)', borderTop: '2px solid #fff', borderRadius: '50%', animation: 'spin 0.7s linear infinite' }} /> {t.saving}</> : `✓ ${t.addSavings}`}
          </motion.button>
        </div>
      </motion.div>
    </>
  )
}
