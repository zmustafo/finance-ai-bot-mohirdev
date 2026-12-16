import { useCallback, useEffect, useState } from 'react'
import { motion, AnimatePresence } from 'framer-motion'
import { haptic } from '../utils/haptic'
import { getDeposits, createDeposit, deleteDeposit } from '../api/client'
import { useAppContext } from '../App'
import { translations } from '../i18n'

const fmt = (n: number) => new Intl.NumberFormat('ru-RU').format(Math.round(n))

interface Deposit {
  id: number
  bank_name: string
  amount: number
  currency: string
  rate: number
  term_months: number
  opened_at: string
  closes_at: string
  interest_earned: number
  total_at_end: number
  note: string | null
}

/* ── Bottom sheet добавления вклада ── */
function AddDepositSheet({ onClose, onSuccess }: { onClose: () => void; onSuccess: () => void }) {
  const { lang } = useAppContext()
  const t = translations[lang].deposits
  const [bank, setBank]         = useState('')
  const [amount, setAmount]     = useState('')
  const [rate, setRate]         = useState('')
  const [term, setTerm]         = useState('12')
  const [openedAt, setOpenedAt] = useState(() => { const d = new Date(); return `${d.getFullYear()}-${String(d.getMonth()+1).padStart(2,'0')}-${String(d.getDate()).padStart(2,'0')}` })
  const [note, setNote]         = useState('')
  const [loading, setLoading]   = useState(false)
  const [error, setError]       = useState('')

  const submit = async () => {
    if (!bank.trim()) { setError(t.errBank); return }
    if (!amount || Number(amount) <= 0) { setError(t.errAmount); return }
    setLoading(true); setError('')
    try {
      await createDeposit({
        bank_name: bank.trim(),
        amount: Number(amount),
        rate: Number(rate) || 0,
        term_months: Number(term) || 12,
        opened_at: openedAt,
        note: note || undefined,
      })
      haptic.success(); onSuccess()
    } catch {
      haptic.error(); setError(t.errConn)
    } finally { setLoading(false) }
  }

  const inputStyle: React.CSSProperties = {
    width: '100%', padding: '13px 16px', borderRadius: 14,
    border: '1px solid var(--border)', background: 'var(--surface-2)',
    color: 'var(--text)', fontSize: 15, marginBottom: 10, outline: 'none',
    boxSizing: 'border-box', minWidth: 0,
  }

  return (
    <>
      <motion.div initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }}
        onClick={onClose} style={{ position: 'fixed', inset: 0, background: 'rgba(0,0,0,0.6)', zIndex: 200, backdropFilter: 'blur(4px)' }} />
      <motion.div initial={{ y: '100%' }} animate={{ y: 0 }} exit={{ y: '100%' }}
        transition={{ type: 'spring', damping: 30, stiffness: 300 }}
        style={{ position: 'fixed', bottom: 0, left: 0, right: 0, background: 'var(--surface)', borderRadius: '24px 24px 0 0', padding: '0 0 env(safe-area-inset-bottom)', zIndex: 201, maxHeight: '92vh', overflowY: 'auto', overflowX: 'hidden' }}>
        <div style={{ display: 'flex', justifyContent: 'center', padding: '12px 0 4px' }}>
          <div style={{ width: 36, height: 4, borderRadius: 2, background: 'rgba(255,255,255,0.15)' }} />
        </div>
        <div style={{ padding: '8px 20px 32px' }}>
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 20 }}>
            <p style={{ fontSize: 18, fontWeight: 700 }}>{t.addDepositTitle}</p>
            <button onClick={onClose} style={{ background: 'none', border: 'none', cursor: 'pointer', padding: 4 }}>
              <svg width="20" height="20" viewBox="0 0 24 24" fill="none"><path d="M6 6l12 12M6 18L18 6" stroke="rgba(255,255,255,0.5)" strokeWidth="2" strokeLinecap="round" /></svg>
            </button>
          </div>

          <input value={bank} onChange={e => setBank(e.target.value)} placeholder={t.bankName} style={inputStyle} />

          <div style={{ display: 'flex', gap: 8, alignItems: 'center', marginBottom: 10 }}>
            <input type="number" inputMode="decimal" value={amount} onChange={e => setAmount(e.target.value)}
              placeholder={t.amount} style={{ ...inputStyle, flex: 1, marginBottom: 0, fontSize: 20, fontWeight: 700 }} />
            <span style={{ fontSize: 14, fontWeight: 600, color: 'var(--text-3)', paddingRight: 4 }}>UZS</span>
          </div>

          <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 10, marginBottom: 10 }}>
            <div>
              <p style={{ fontSize: 12, color: 'var(--text-3)', marginBottom: 5 }}>{t.rate}</p>
              <input type="number" inputMode="decimal" value={rate} onChange={e => setRate(e.target.value)}
                placeholder="0" style={{ ...inputStyle, marginBottom: 0 }} />
            </div>
            <div>
              <p style={{ fontSize: 12, color: 'var(--text-3)', marginBottom: 5 }}>{t.termMonths}</p>
              <input type="number" inputMode="numeric" value={term} onChange={e => setTerm(e.target.value)}
                style={{ ...inputStyle, marginBottom: 0 }} />
            </div>
          </div>

          <div style={{ marginBottom: 10, overflow: 'hidden' }}>
            <p style={{ fontSize: 12, color: 'var(--text-3)', marginBottom: 5 }}>{t.openedAt}</p>
            <input type="date" value={openedAt} onChange={e => setOpenedAt(e.target.value)}
              style={{ ...inputStyle, marginBottom: 0, WebkitAppearance: 'none' } as React.CSSProperties} />
          </div>

          <input value={note} onChange={e => setNote(e.target.value)} placeholder={t.noteOptional} style={inputStyle} />

          {error && <p style={{ color: 'var(--red)', fontSize: 13, marginBottom: 10, textAlign: 'center' }}>{error}</p>}

          <motion.button whileTap={{ scale: 0.97 }} onClick={submit} disabled={loading} style={{
            width: '100%', padding: 16, borderRadius: 16, border: 'none',
            background: loading ? 'rgba(91,110,254,0.4)' : 'var(--accent)',
            color: '#fff', fontSize: 16, fontWeight: 700,
            cursor: loading ? 'not-allowed' : 'pointer',
            display: 'flex', alignItems: 'center', justifyContent: 'center', gap: 8,
          }}>
            {loading
              ? <><div style={{ width: 18, height: 18, border: '2px solid rgba(255,255,255,0.3)', borderTop: '2px solid #fff', borderRadius: '50%', animation: 'spin 0.7s linear infinite' }} />{t.saving}</>
              : `✓ ${t.save}`}
          </motion.button>
        </div>
      </motion.div>
    </>
  )
}

/* ── Основная страница ── */
export default function Deposits({ onBack }: { onBack?: () => void }) {
  const { lang } = useAppContext()
  const t = translations[lang].deposits
  const tR = translations[lang].reports
  const [deposits, setDeposits] = useState<Deposit[]>([])
  const [loading, setLoading]   = useState(true)
  const [showAdd, setShowAdd]   = useState(false)
  const [expanded, setExpanded] = useState<number | null>(null)

  const load = useCallback(() => {
    setLoading(true)
    getDeposits().then(setDeposits).finally(() => setLoading(false))
  }, [])

  useEffect(() => { load() }, [load])

  const handleDelete = async (id: number) => {
    if (!confirm(t.confirmDelete)) return
    haptic.warning()
    setDeposits(prev => prev.filter(d => d.id !== id))
    try { await deleteDeposit(id) } catch { load() }
  }

  const locale = lang === 'uz' ? 'uz-UZ' : 'ru-RU'

  return (
    <div style={{ paddingBottom: 8 }}>
      <AnimatePresence>
        {showAdd && <AddDepositSheet onClose={() => setShowAdd(false)} onSuccess={() => { setShowAdd(false); load() }} />}
      </AnimatePresence>

      {/* Шапка */}
      <div style={{ padding: 'calc(var(--safe-top, 0px) + 16px) 20px 0' }}>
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
        <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', marginBottom: 16 }}>
          <p style={{ fontSize: 20, fontWeight: 700 }}>{t.title}</p>
        </div>
      </div>

      {/* FAB */}
      <motion.button whileTap={{ scale: 0.9 }} onClick={() => setShowAdd(true)} style={{
        position: 'fixed', bottom: 80, right: 20,
        width: 52, height: 52, borderRadius: '50%',
        background: 'linear-gradient(135deg, #00D4AA, #00B894)',
        border: 'none', cursor: 'pointer',
        display: 'flex', alignItems: 'center', justifyContent: 'center',
        boxShadow: '0 4px 20px rgba(0,212,170,0.4)', zIndex: 90,
      }}>
        <svg width="22" height="22" viewBox="0 0 24 24" fill="none">
          <path d="M12 5v14M5 12h14" stroke="#fff" strokeWidth="2.5" strokeLinecap="round" />
        </svg>
      </motion.button>

      <div style={{ padding: '0 16px' }}>
        {loading ? (
          <div style={{ display: 'flex', justifyContent: 'center', paddingTop: 60 }}>
            <div style={{ width: 28, height: 28, border: '3px solid var(--border)', borderTop: '3px solid var(--accent)', borderRadius: '50%', animation: 'spin 0.7s linear infinite' }} />
          </div>
        ) : deposits.length === 0 ? (
          <div style={{ textAlign: 'center', paddingTop: 80, color: 'var(--text-3)' }}>
            <div style={{ fontSize: 52, marginBottom: 12 }}>💰</div>
            <p style={{ fontSize: 16, fontWeight: 500 }}>{t.noDeposits}</p>
            <button onClick={() => setShowAdd(true)} style={{ marginTop: 16, padding: '10px 20px', borderRadius: 12, border: 'none', background: 'var(--accent)', color: '#fff', fontSize: 14, fontWeight: 600, cursor: 'pointer' }}>
              {t.addDeposit}
            </button>
          </div>
        ) : (
          <div style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
            {deposits.map((d, idx) => {
              const isOpen = expanded === d.id
              const closesDate = new Date(d.closes_at).toLocaleDateString(locale, { day: '2-digit', month: 'short', year: 'numeric' })
              const daysLeft = Math.ceil((new Date(d.closes_at).getTime() - Date.now()) / 86400000)
              const isExpired = daysLeft <= 0

              return (
                <motion.div key={d.id} initial={{ opacity: 0, y: 14 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: idx * 0.05 }}
                  style={{ background: 'var(--surface)', border: `1px solid ${isOpen ? 'rgba(0,212,170,0.3)' : 'var(--border)'}`, borderRadius: 20, overflow: 'hidden' }}>

                  <button onClick={() => setExpanded(prev => prev === d.id ? null : d.id)}
                    style={{ width: '100%', background: 'none', border: 'none', cursor: 'pointer', padding: 16, textAlign: 'left' }}>
                    <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 8 }}>
                      <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
                        <div style={{ width: 42, height: 42, borderRadius: 13, background: 'rgba(0,212,170,0.12)', display: 'flex', alignItems: 'center', justifyContent: 'center', fontSize: 20 }}>💰</div>
                        <div>
                          <p style={{ fontWeight: 600, fontSize: 15, color: 'var(--text)' }}>{d.bank_name}</p>
                          <p style={{ fontSize: 11, color: 'var(--text-3)', marginTop: 2 }}>{d.rate}% · {d.term_months} {lang === 'uz' ? 'oy' : 'мес'}</p>
                        </div>
                      </div>
                      <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                        <div style={{ textAlign: 'right' }}>
                          <p style={{ fontSize: 18, fontWeight: 700, color: 'var(--green)' }}>{fmt(d.amount)}</p>
                          <p style={{ fontSize: 10, color: 'var(--text-3)' }}>{d.currency}</p>
                        </div>
                        <svg width="16" height="16" viewBox="0 0 24 24" fill="none" style={{ transform: isOpen ? 'rotate(180deg)' : 'none', transition: 'transform 0.2s', opacity: 0.35 }}>
                          <path d="M6 9l6 6 6-6" stroke="white" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" />
                        </svg>
                      </div>
                    </div>
                  </button>

                  <AnimatePresence>
                    {isOpen && (
                      <motion.div initial={{ height: 0, opacity: 0 }} animate={{ height: 'auto', opacity: 1 }} exit={{ height: 0, opacity: 0 }} transition={{ duration: 0.2 }} style={{ overflow: 'hidden' }}>
                        <div style={{ padding: '0 16px 14px', borderTop: '1px solid var(--border)' }}>
                          <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 8, margin: '12px 0' }}>
                            <div style={{ background: 'var(--surface-2)', borderRadius: 12, padding: '10px 12px' }}>
                              <p style={{ fontSize: 11, color: 'var(--text-3)' }}>{t.interestEarned}</p>
                              <p style={{ fontSize: 14, fontWeight: 700, marginTop: 2, color: 'var(--green)' }}>+{fmt(d.interest_earned)}</p>
                            </div>
                            <div style={{ background: 'var(--surface-2)', borderRadius: 12, padding: '10px 12px' }}>
                              <p style={{ fontSize: 11, color: 'var(--text-3)' }}>{t.totalAtEnd}</p>
                              <p style={{ fontSize: 14, fontWeight: 700, marginTop: 2 }}>{fmt(d.total_at_end)}</p>
                            </div>
                            <div style={{ background: isExpired ? 'rgba(0,212,170,0.08)' : 'var(--surface-2)', borderRadius: 12, padding: '10px 12px' }}>
                              <p style={{ fontSize: 11, color: 'var(--text-3)' }}>{t.closesAt}</p>
                              <p style={{ fontSize: 13, fontWeight: 600, marginTop: 2, color: isExpired ? 'var(--green)' : 'var(--text)' }}>{closesDate}</p>
                            </div>
                            <div style={{ background: 'var(--surface-2)', borderRadius: 12, padding: '10px 12px' }}>
                              <p style={{ fontSize: 11, color: 'var(--text-3)' }}>{lang === 'uz' ? 'Qoldi' : 'Осталось'}</p>
                              <p style={{ fontSize: 13, fontWeight: 600, marginTop: 2, color: isExpired ? 'var(--green)' : 'var(--text)' }}>
                                {isExpired ? (lang === 'uz' ? 'Tugagan' : 'Истёк') : `${daysLeft} ${lang === 'uz' ? 'kun' : 'дн.'}`}
                              </p>
                            </div>
                          </div>
                          {d.note && <p style={{ fontSize: 13, color: 'var(--text-3)', marginBottom: 10 }}>{d.note}</p>}
                          <button onClick={() => handleDelete(d.id)} style={{ padding: '10px 14px', borderRadius: 12, border: 'none', cursor: 'pointer', background: 'var(--red-bg)', color: 'var(--red)', fontSize: 13, fontWeight: 600, outline: '1px solid rgba(255,71,87,0.2)', display: 'flex', alignItems: 'center', gap: 6 }}>
                            <svg width="14" height="14" viewBox="0 0 24 24" fill="none"><path d="M3 6h18M8 6V4h8v2M19 6l-1 14H6L5 6" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" /></svg>
                            {lang === 'uz' ? "O'chirish" : 'Удалить'}
                          </button>
                        </div>
                      </motion.div>
                    )}
                  </AnimatePresence>
                </motion.div>
              )
            })}
          </div>
        )}
      </div>
    </div>
  )
}
