import React, { useEffect, useState, useCallback } from 'react'
import { haptic } from '../utils/haptic'
import { ListSkeleton } from '../components/Skeleton'
import { motion, AnimatePresence } from 'framer-motion'
import { getCredits, createCredit, payCredit, deleteCredit, generateCreditReport } from '../api/client'
import { useAppContext } from '../App'
import { translations } from '../i18n'
import type { Credit } from '../types'

const fmt = (n: number) => new Intl.NumberFormat('ru-RU').format(Math.round(n))

/* ─────────────── Лист добавления кредита ─────────────── */
function AddCreditSheet({ onClose, onSuccess }: { onClose: () => void; onSuccess: () => void }) {
  const [bank, setBank]           = useState('')
  const [total, setTotal]         = useState('')
  const [monthly, setMonthly]     = useState('')
  const [duration, setDuration]   = useState('12')
  const [rate, setRate]           = useState('')
  const currency = 'UZS'
  const [startDate, setStartDate] = useState(() => { const d = new Date(); return `${d.getFullYear()}-${String(d.getMonth()+1).padStart(2,'0')}-${String(d.getDate()).padStart(2,'0')}` })
  const [desc, setDesc]           = useState('')
  const { lang } = useAppContext()
  const t = translations[lang].credits
  const [loading, setLoading]     = useState(false)
  const [error, setError]         = useState('')

  // Авторасчёт ежемесячного платежа
  const calcMonthly = () => {
    const t = Number(total), d = Number(duration) || 12, r = Number(rate)
    if (!t || !d) return ''
    if (r > 0) {
      const monthRate = r / 100 / 12
      const payment = t * monthRate / (1 - Math.pow(1 + monthRate, -d))
      return String(Math.round(payment))
    }
    return String(Math.round(t / d))
  }

  const submit = async () => {
    if (!bank.trim()) { setError(t.errBank); return }
    if (!total || Number(total) <= 0) { setError(t.errAmount); return }
    setLoading(true); setError('')
    // Если ежемесячный платёж не введён — рассчитываем автоматически
    const finalMonthly = monthly ? Number(monthly) : Number(calcMonthly()) || undefined
    try {
      await createCredit({
        bank_name: bank.trim(),
        total_amount: Number(total),
        currency,
        monthly_payment: finalMonthly,
        duration_months: Number(duration) || 12,
        interest_rate: rate ? Number(rate) : undefined,
        start_date: startDate,
        description: desc || undefined,
      })
      haptic.success(); onSuccess()
    } catch (e: any) {
      haptic.error()
      const msg = e?.response?.data?.detail || e?.message || t.errConn
      setError(typeof msg === 'string' ? msg : JSON.stringify(msg))
    } finally { setLoading(false) }
  }

  return (
    <BottomSheet onClose={onClose} title={t.addCreditTitle}>
      {/* Банк */}
      <input value={bank} onChange={e => setBank(e.target.value)} placeholder={t.bankName}
        style={inputStyle} />

      {/* Сумма + валюта */}
      <div style={{ display: 'flex', gap: 8, alignItems: 'center', marginBottom: 10 }}>
        <input type="number" inputMode="decimal" value={total} onChange={e => setTotal(e.target.value)} placeholder={t.creditAmount}
          style={{ ...inputStyle, flex: 1, marginBottom: 0, fontSize: 20, fontWeight: 700 }} />
        <span style={{ fontSize: 14, fontWeight: 600, color: 'var(--text-3)', paddingRight: 4 }}>UZS</span>
      </div>

      {/* Ежемесячный платёж */}
      <div style={{ position: 'relative', marginBottom: 10 }}>
        <input type="number" inputMode="decimal" value={monthly} onChange={e => setMonthly(e.target.value)}
          placeholder={calcMonthly() ? `≈ ${Number(calcMonthly()).toLocaleString('ru-RU')} (${t.auto})` : t.monthlyPayment}
          style={{ ...inputStyle, marginBottom: 0, width: '100%' }} />
        {!monthly && calcMonthly() && (
          <span style={{ position: 'absolute', right: 12, top: '50%', transform: 'translateY(-50%)', fontSize: 11, color: 'var(--accent)', fontWeight: 500 }}>{t.auto}</span>
        )}
      </div>

      {/* Срок и ставка */}
      <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 10, marginBottom: 10 }}>
        <div>
          <p style={{ fontSize: 12, color: 'var(--text-3)', marginBottom: 5 }}>{t.duration}</p>
          <input type="number" inputMode="numeric" value={duration} onChange={e => setDuration(e.target.value)}
            style={{ ...inputStyle, marginBottom: 0 }} />
        </div>
        <div>
          <p style={{ fontSize: 12, color: 'var(--text-3)', marginBottom: 5 }}>{t.rate}</p>
          <input type="number" inputMode="decimal" value={rate} onChange={e => setRate(e.target.value)} placeholder="0"
            style={{ ...inputStyle, marginBottom: 0 }} />
        </div>
      </div>

      {/* Дата начала */}
      <div style={{ marginBottom: 10, overflow: 'hidden' }}>
        <p style={{ fontSize: 12, color: 'var(--text-3)', marginBottom: 5 }}>{t.startDate}</p>
        <input type="date" value={startDate} onChange={e => setStartDate(e.target.value)}
          style={{ ...inputStyle, marginBottom: 0, WebkitAppearance: 'none' } as React.CSSProperties} />
      </div>

      {/* Описание */}
      <input value={desc} onChange={e => setDesc(e.target.value)} placeholder={t.descOptional}
        style={inputStyle} />

      {error && <p style={{ color: 'var(--red)', fontSize: 13, marginBottom: 10, textAlign: 'center' }}>{error}</p>}
      <SaveBtn loading={loading} onClick={submit} />
    </BottomSheet>
  )
}

/* ─────────────── Лист платежа по кредиту ─────────────── */
function PayCreditSheet({ credit, onClose, onSuccess }: { credit: Credit; onClose: () => void; onSuccess: () => void }) {
  const { lang } = useAppContext()
  const t = translations[lang].credits
  const [amount, setAmount] = useState(credit.monthly_payment ? String(Math.round(credit.monthly_payment)) : '')
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')

  const submit = async () => {
    const val = Number(amount)
    if (!val || val <= 0) { setError(t.errAmount); return }
    setLoading(true); setError('')
    try {
      await payCredit(credit.id, val)
      haptic.success(); onSuccess()
    } catch (e: any) {
      haptic.error()
      const msg = e?.response?.data?.detail || e?.message || t.errConn
      setError(typeof msg === 'string' ? msg : JSON.stringify(msg))
    } finally { setLoading(false) }
  }

  return (
    <BottomSheet onClose={onClose} title={t.payFor(credit.bank_name)}>
      <div style={{ background: 'var(--surface-2)', borderRadius: 16, padding: '14px 16px', marginBottom: 16 }}>
        <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 10 }}>
          <div>
            <p style={{ fontSize: 11, color: 'var(--text-3)' }}>{t.remaining}</p>
            <p style={{ fontSize: 18, fontWeight: 700, color: 'var(--red)', marginTop: 3 }}>{fmt(credit.remaining)}</p>
          </div>
          {credit.monthly_payment && (
            <div>
              <p style={{ fontSize: 11, color: 'var(--text-3)' }}>{t.monthly}</p>
              <p style={{ fontSize: 18, fontWeight: 700, color: 'var(--text)', marginTop: 3 }}>{fmt(credit.monthly_payment)}</p>
            </div>
          )}
        </div>
      </div>

      <p style={{ fontSize: 12, color: 'var(--text-3)', marginBottom: 8 }}>{t.payAmount}</p>
      <input type="number" inputMode="decimal" value={amount} onChange={e => setAmount(e.target.value)}
        style={{ width: '100%', padding: '14px 16px', borderRadius: 14, border: '1px solid var(--border)', background: 'var(--surface-2)', color: 'var(--text)', fontSize: 24, fontWeight: 700, textAlign: 'right', marginBottom: 14, outline: 'none' }} />

      {/* Быстрые варианты — всегда показываем */}
      <div style={{ display: 'flex', gap: 8, marginBottom: 16 }}>
        {credit.monthly_payment && (
          <button onClick={() => setAmount(String(Math.round(credit.monthly_payment!)))} style={quickBtn}>
            {t.makePayment}<br />
            <span style={{ fontSize: 10, opacity: 0.7 }}>{Math.round(credit.monthly_payment).toLocaleString('ru-RU')}</span>
          </button>
        )}
        <button onClick={() => setAmount(String(Math.round(credit.remaining)))} style={{ ...quickBtn, flex: 1 }}>
          {t.fullAmount}<br />
          <span style={{ fontSize: 10, opacity: 0.7 }}>{Math.round(credit.remaining).toLocaleString('ru-RU')}</span>
        </button>
      </div>

      {error && <p style={{ color: 'var(--red)', fontSize: 13, marginBottom: 10, textAlign: 'center' }}>{error}</p>}
      <SaveBtn loading={loading} onClick={submit} label={t.addPayment} />
    </BottomSheet>
  )
}

/* ─────────────── Лист отчёта по кредитам ─────────────── */
function CreditReportSheet({ onClose }: { onClose: () => void }) {
  const { lang } = useAppContext()
  const tR = translations[lang].reports
  const tC = translations[lang].credits
  const [sending, setSending] = useState(false)
  const [done, setDone]       = useState(false)
  const [error, setError]     = useState('')

  const create = async () => {
    setSending(true); setError('')
    try {
      await generateCreditReport()
      setDone(true)
      setTimeout(onClose, 2000)
    } catch (e: any) {
      setError(e?.response?.data?.detail || tR.errSend)
    } finally { setSending(false) }
  }

  return (
    <>
      <motion.div initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }} onClick={onClose}
        style={{ position: 'fixed', inset: 0, background: 'rgba(0,0,0,0.6)', zIndex: 200, backdropFilter: 'blur(4px)' }} />
      <motion.div initial={{ y: '100%' }} animate={{ y: 0 }} exit={{ y: '100%' }} transition={{ type: 'spring', damping: 30, stiffness: 300 }}
        style={{ position: 'fixed', bottom: 0, left: 0, right: 0, background: 'var(--surface)', borderRadius: '24px 24px 0 0', padding: '0 0 env(safe-area-inset-bottom)', zIndex: 201 }}>
        <div style={{ display: 'flex', justifyContent: 'center', padding: '12px 0 4px' }}>
          <div style={{ width: 36, height: 4, borderRadius: 2, background: 'rgba(255,255,255,0.15)' }} />
        </div>
        <div style={{ padding: '8px 20px 28px' }}>
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 20 }}>
            <p style={{ fontSize: 18, fontWeight: 700 }}>{tR.sheetTitle}</p>
            <button onClick={onClose} style={{ background: 'none', border: 'none', cursor: 'pointer', padding: 4 }}>
              <svg width="20" height="20" viewBox="0 0 24 24" fill="none"><path d="M6 6l12 12M6 18L18 6" stroke="rgba(255,255,255,0.5)" strokeWidth="2" strokeLinecap="round" /></svg>
            </button>
          </div>
          <div style={{ background: 'var(--surface-2)', borderRadius: 14, padding: '14px 16px', marginBottom: 20 }}>
            <p style={{ fontSize: 13, color: 'var(--text-3)' }}>{tR.creditReport}</p>
            <p style={{ fontSize: 17, fontWeight: 600, marginTop: 4 }}>{tC.allCredits}</p>
          </div>
          {done ? (
            <div style={{ textAlign: 'center', padding: '12px 0' }}>
              <p style={{ fontSize: 16, fontWeight: 600, color: 'var(--green)' }}>{tR.sent}</p>
            </div>
          ) : error ? (
            <p style={{ color: 'var(--red)', fontSize: 13, textAlign: 'center', marginBottom: 12 }}>{error}</p>
          ) : null}
          {!done && (
            <motion.button whileTap={{ scale: 0.97 }} onClick={create} disabled={sending}
              style={{ width: '100%', padding: 16, borderRadius: 16, border: 'none', background: sending ? 'rgba(91,110,254,0.4)' : 'var(--accent)', color: '#fff', fontSize: 16, fontWeight: 700, cursor: sending ? 'not-allowed' : 'pointer', display: 'flex', alignItems: 'center', justifyContent: 'center', gap: 8 }}>
              {sending
                ? <><div style={{ width: 18, height: 18, border: '2px solid rgba(255,255,255,0.3)', borderTop: '2px solid #fff', borderRadius: '50%', animation: 'spin 0.7s linear infinite' }} />{tR.creating}</>
                : tR.createBtn}
            </motion.button>
          )}
        </div>
      </motion.div>
    </>
  )
}

/* ─────────────── Основная страница ─────────────── */
export default function Credits({ onBack }: { onBack?: () => void }) {
  const [credits, setCredits]   = useState<Credit[]>([])
  const [loading, setLoading]   = useState(true)
  const [showAdd, setShowAdd]   = useState(false)
  const [payTarget, setPayTarget] = useState<Credit | null>(null)
  const [showReport, setShowReport] = useState(false)

  const { lang } = useAppContext()
  const t = translations[lang].credits
  const tR = translations[lang].reports

  const load = useCallback(() => {
    setLoading(true)
    getCredits().then(setCredits).finally(() => setLoading(false))
  }, [])

  useEffect(() => { load() }, [load])

  const handleDelete = async (id: number) => {
    if (!confirm(t.confirmDelete)) return
    haptic.warning()
    setCredits(prev => prev.filter(c => c.id !== id))
    try {
      await deleteCredit(id)
    } catch (e: any) {
      const status = e?.response?.status
      if (status !== 404) load()
    }
  }

  const totalDebt  = credits.reduce((s, c) => s + c.remaining, 0)
  const totalPaid  = credits.reduce((s, c) => s + c.paid_amount, 0)
  const totalAll   = credits.reduce((s, c) => s + c.total_amount, 0)
  const overallPct = totalAll > 0 ? (totalPaid / totalAll) * 100 : 0

  const [expanded, setExpanded] = useState<number | null>(null)
  const toggleExpand = (id: number) => setExpanded(prev => prev === id ? null : id)

  return (
    <div style={{ paddingBottom: 8 }}>
      <AnimatePresence>
        {showAdd && <AddCreditSheet onClose={() => setShowAdd(false)} onSuccess={() => { setShowAdd(false); load() }} />}
        {payTarget && <PayCreditSheet credit={payTarget} onClose={() => setPayTarget(null)} onSuccess={() => { setPayTarget(null); load() }} />}
        {showReport && <CreditReportSheet onClose={() => setShowReport(false)} />}
      </AnimatePresence>

      {/* ── Шапка ── */}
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
            {translations[lang].reports.back}
          </button>
        )}
        <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', marginBottom: 16 }}>
          <p style={{ fontSize: 20, fontWeight: 700 }}>{t.title}</p>
          {credits.length > 0 && (
            <button onClick={() => setShowReport(true)} style={{
              background: 'rgba(91,110,254,0.12)', border: '1px solid rgba(91,110,254,0.2)',
              borderRadius: 10, padding: '6px 12px', cursor: 'pointer',
              fontSize: 13, fontWeight: 600, color: 'var(--accent)',
            }}>
              {tR.reportBtn}
            </button>
          )}
        </div>
      </div>

      {/* FAB — добавить кредит */}
      <motion.button
        whileTap={{ scale: 0.9 }}
        onClick={() => setShowAdd(true)}
        style={{
          position: 'fixed', bottom: 80, right: 20,
          width: 52, height: 52, borderRadius: '50%',
          background: 'linear-gradient(135deg, #5B6EFE, #7C8FFE)',
          border: 'none', cursor: 'pointer',
          display: 'flex', alignItems: 'center', justifyContent: 'center',
          boxShadow: '0 4px 20px rgba(91,110,254,0.5)',
          zIndex: 90,
        }}
      >
        <svg width="22" height="22" viewBox="0 0 24 24" fill="none">
          <path d="M12 5v14M5 12h14" stroke="#fff" strokeWidth="2.5" strokeLinecap="round" />
        </svg>
      </motion.button>

      <div style={{ padding: '0 16px' }}>
        {loading ? (
          <ListSkeleton rows={3} />
        ) : credits.length === 0 ? (
          <div style={{ textAlign: 'center', paddingTop: 80, color: 'var(--text-3)' }}>
            <div style={{ fontSize: 52, marginBottom: 12 }}>🏦</div>
            <p style={{ fontSize: 16, fontWeight: 500 }}>{t.noCredits}</p>
            <button onClick={() => setShowAdd(true)} style={{ marginTop: 16, padding: '10px 20px', borderRadius: 12, border: 'none', background: 'var(--accent)', color: '#fff', fontSize: 14, fontWeight: 600, cursor: 'pointer' }}>{t.addCredit}</button>
          </div>
        ) : (
          <>
            {/* Общий блок */}
            <motion.div initial={{ opacity: 0, y: 14 }} animate={{ opacity: 1, y: 0 }} style={{
              background: 'linear-gradient(135deg, rgba(255,71,87,0.12), rgba(91,110,254,0.08))',
              border: '1px solid rgba(255,71,87,0.2)', borderRadius: 20, padding: 18, marginBottom: 14,
            }}>
              <p style={{ fontSize: 12, color: 'var(--text-3)', marginBottom: 6 }}>{t.totalDebt}</p>
              <p style={{ fontSize: 30, fontWeight: 800, color: 'var(--red)', marginBottom: 14 }}>
                {fmt(totalDebt)} <span style={{ fontSize: 14, fontWeight: 400, color: 'var(--text-3)' }}>UZS</span>
              </p>
              <div style={{ height: 6, background: 'rgba(255,255,255,0.08)', borderRadius: 4, marginBottom: 6 }}>
                <motion.div initial={{ width: 0 }} animate={{ width: `${Math.min(100, overallPct)}%` }} transition={{ duration: 0.8 }}
                  style={{ height: 6, borderRadius: 4, background: 'linear-gradient(90deg, var(--accent), var(--green))' }} />
              </div>
              <p style={{ fontSize: 12, color: 'var(--text-3)' }}>{t.paidPct(Math.round(overallPct), fmt(totalPaid), fmt(totalAll))}</p>
            </motion.div>

            {/* Карточки */}
            <div style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
              {credits.map((c, idx) => (
                <CreditCard
                  key={c.id} credit={c} idx={idx}
                  isOpen={expanded === c.id}
                  onToggle={() => toggleExpand(c.id)}
                  onPay={() => setPayTarget(c)}
                  onDelete={() => handleDelete(c.id)}
                />
              ))}
            </div>
          </>
        )}
      </div>
    </div>
  )
}

/* ─────────────── Карточка кредита ─────────────── */
function CreditCard({ credit: c, idx, isOpen, onToggle, onPay, onDelete }: {
  credit: Credit; idx: number; isOpen: boolean
  onToggle: () => void; onPay: () => void; onDelete: () => void
}) {
  const { lang } = useAppContext()
  const t = translations[lang].credits
  const locale = lang === 'uz' ? 'uz-UZ' : 'ru-RU'
  const progress  = c.total_amount > 0 ? (c.paid_amount / c.total_amount) * 100 : 0
  const nextPay   = c.next_payment_date ? new Date(c.next_payment_date).toLocaleDateString(locale, { day: '2-digit', month: 'short' }) : '—'
  const daysLeft  = c.next_payment_date ? Math.ceil((new Date(c.next_payment_date).getTime() - Date.now()) / 86400000) : null
  const isUrgent  = daysLeft !== null && daysLeft <= 3

  return (
    <motion.div initial={{ opacity: 0, y: 14 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: idx * 0.05 }}
      style={{ background: 'var(--surface)', border: `1px solid ${isUrgent ? 'rgba(255,71,87,0.3)' : isOpen ? 'rgba(91,110,254,0.25)' : 'var(--border)'}`, borderRadius: 20, overflow: 'hidden' }}>

      <button onClick={onToggle} style={{ width: '100%', background: 'none', border: 'none', cursor: 'pointer', padding: '16px', textAlign: 'left' }}>
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 12 }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
            <div style={{ width: 42, height: 42, borderRadius: 13, background: 'rgba(91,110,254,0.12)', display: 'flex', alignItems: 'center', justifyContent: 'center', fontSize: 20 }}>🏦</div>
            <div>
              <p style={{ fontWeight: 600, fontSize: 15, color: 'var(--text)' }}>{c.bank_name}</p>
              <p style={{ fontSize: 11, color: 'var(--text-3)', marginTop: 2 }}>{Math.round(progress)}% {t.paidOf}</p>
            </div>
          </div>
          <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
            <div style={{ textAlign: 'right' }}>
              <p style={{ fontSize: 18, fontWeight: 700, color: 'var(--red)' }}>{fmt(c.remaining)}</p>
              <p style={{ fontSize: 10, color: 'var(--text-3)' }}>{t.remainLabel} {c.currency}</p>
            </div>
            <svg width="16" height="16" viewBox="0 0 24 24" fill="none" style={{ transform: isOpen ? 'rotate(180deg)' : 'none', transition: 'transform 0.2s', opacity: 0.35 }}>
              <path d="M6 9l6 6 6-6" stroke="white" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" />
            </svg>
          </div>
        </div>
        <div style={{ height: 5, background: 'rgba(255,255,255,0.08)', borderRadius: 4 }}>
          <motion.div initial={{ width: 0 }} animate={{ width: `${Math.min(100, progress)}%` }} transition={{ delay: 0.1 + idx * 0.05, duration: 0.7 }}
            style={{ height: 5, borderRadius: 4, background: 'linear-gradient(90deg, var(--accent), var(--green))' }} />
        </div>
      </button>

      <AnimatePresence>
        {isOpen && (
          <motion.div initial={{ height: 0, opacity: 0 }} animate={{ height: 'auto', opacity: 1 }} exit={{ height: 0, opacity: 0 }} transition={{ duration: 0.2 }} style={{ overflow: 'hidden' }}>
            <div style={{ padding: '0 16px 14px', borderTop: '1px solid var(--border)' }}>
              <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 8, margin: '12px 0' }}>
                <div style={{ background: 'var(--surface-2)', borderRadius: 12, padding: '10px 12px' }}>
                  <p style={{ fontSize: 11, color: 'var(--text-3)' }}>{t.monthly}</p>
                  <p style={{ fontSize: 14, fontWeight: 700, marginTop: 2 }}>{c.monthly_payment ? fmt(c.monthly_payment) : '—'}</p>
                </div>
                <div style={{ background: isUrgent ? 'rgba(255,71,87,0.1)' : 'var(--surface-2)', outline: isUrgent ? '1px solid rgba(255,71,87,0.3)' : 'none', borderRadius: 12, padding: '10px 12px' }}>
                  <p style={{ fontSize: 11, color: isUrgent ? 'rgba(255,71,87,0.8)' : 'var(--text-3)' }}>{isUrgent ? t.soon : t.next}</p>
                  <p style={{ fontSize: 14, fontWeight: 700, marginTop: 2, color: isUrgent ? 'var(--red)' : 'var(--text)' }}>{nextPay}</p>
                </div>
                <div style={{ background: 'var(--surface-2)', borderRadius: 12, padding: '10px 12px' }}>
                  <p style={{ fontSize: 11, color: 'var(--text-3)' }}>{t.paidLabel}</p>
                  <p style={{ fontSize: 14, fontWeight: 700, marginTop: 2, color: 'var(--green)' }}>{fmt(c.paid_amount)}</p>
                </div>
                <div style={{ background: 'var(--surface-2)', borderRadius: 12, padding: '10px 12px' }}>
                  <p style={{ fontSize: 11, color: 'var(--text-3)' }}>{t.total}</p>
                  <p style={{ fontSize: 14, fontWeight: 700, marginTop: 2 }}>{fmt(c.total_amount)}</p>
                </div>
              </div>
              {c.description && <p style={{ fontSize: 13, color: 'var(--text-3)', marginBottom: 10 }}>{c.description}</p>}
              <div style={{ display: 'flex', gap: 8 }}>
                <button onClick={onPay} style={{ flex: 1, padding: '10px', borderRadius: 12, border: 'none', cursor: 'pointer', background: 'rgba(91,110,254,0.12)', color: 'var(--accent-2)', fontSize: 13, fontWeight: 600, outline: '1px solid rgba(91,110,254,0.2)' }}>
                  {t.makePayment}
                </button>
                <button onClick={onDelete} style={{ padding: '10px 14px', borderRadius: 12, border: 'none', cursor: 'pointer', background: 'var(--red-bg)', color: 'var(--red)', fontSize: 13, fontWeight: 600, outline: '1px solid rgba(255,71,87,0.2)' }}>
                  <svg width="14" height="14" viewBox="0 0 24 24" fill="none"><path d="M3 6h18M8 6V4h8v2M19 6l-1 14H6L5 6" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" /></svg>
                </button>
              </div>
            </div>
          </motion.div>
        )}
      </AnimatePresence>
    </motion.div>
  )
}

/* ─── Вспомогательные ─── */
const inputStyle: React.CSSProperties = { width: '100%', padding: '13px 16px', borderRadius: 14, border: '1px solid var(--border)', background: 'var(--surface-2)', color: 'var(--text)', fontSize: 15, marginBottom: 10, outline: 'none', boxSizing: 'border-box', minWidth: 0 }
const quickBtn: React.CSSProperties = { flex: 1, padding: '9px', borderRadius: 10, fontSize: 12, fontWeight: 600, border: 'none', cursor: 'pointer', background: 'var(--surface-2)', color: 'var(--text-3)' }

function BottomSheet({ children, onClose, title }: { children: React.ReactNode; onClose: () => void; title: string }) {
  return (
    <>
      <motion.div initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }} onClick={onClose}
        style={{ position: 'fixed', inset: 0, background: 'rgba(0,0,0,0.6)', zIndex: 200, backdropFilter: 'blur(4px)' }} />
      <motion.div initial={{ y: '100%' }} animate={{ y: 0 }} exit={{ y: '100%' }} transition={{ type: 'spring', damping: 30, stiffness: 300 }}
        style={{ position: 'fixed', bottom: 0, left: 0, right: 0, background: 'var(--surface)', borderRadius: '24px 24px 0 0', padding: '0 0 env(safe-area-inset-bottom)', zIndex: 201, maxHeight: '92vh', overflowY: 'auto', overflowX: 'hidden' }}>
        <div style={{ display: 'flex', justifyContent: 'center', padding: '12px 0 4px' }}>
          <div style={{ width: 36, height: 4, borderRadius: 2, background: 'rgba(255,255,255,0.15)' }} />
        </div>
        <div style={{ padding: '8px 20px 24px' }}>
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 20 }}>
            <p style={{ fontSize: 18, fontWeight: 700 }}>{title}</p>
            <button onClick={onClose} style={{ background: 'none', border: 'none', cursor: 'pointer', padding: 4 }}>
              <svg width="20" height="20" viewBox="0 0 24 24" fill="none"><path d="M6 6l12 12M6 18L18 6" stroke="rgba(255,255,255,0.5)" strokeWidth="2" strokeLinecap="round" /></svg>
            </button>
          </div>
          {children}
        </div>
      </motion.div>
    </>
  )
}

function SaveBtn({ loading, onClick, label }: { loading: boolean; onClick: () => void; label?: string }) {
  const { lang } = useAppContext()
  const t = translations[lang].credits
  return (
    <motion.button whileTap={{ scale: 0.97 }} onClick={onClick} disabled={loading} style={{ width: '100%', padding: '16px', borderRadius: 16, border: 'none', background: loading ? 'rgba(91,110,254,0.4)' : 'var(--accent)', color: '#fff', fontSize: 16, fontWeight: 700, cursor: loading ? 'not-allowed' : 'pointer', display: 'flex', alignItems: 'center', justifyContent: 'center', gap: 8 }}>
      {loading ? <><div style={{ width: 18, height: 18, border: '2px solid rgba(255,255,255,0.3)', borderTop: '2px solid #fff', borderRadius: '50%', animation: 'spin 0.7s linear infinite' }} /> {t.saving}</> : `✓ ${label ?? t.save}`}
    </motion.button>
  )
}
