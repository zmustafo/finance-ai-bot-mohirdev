import { useEffect, useState } from 'react'
import { motion, AnimatePresence } from 'framer-motion'

interface Rate { code: string; name: string; rate: number; diff: number; date: string }
interface BankCurrency { code: string; buy: number; sell: number; cbu: number }
interface Bank { id: string; name: string; color: string; currencies: BankCurrency[] }
interface CbuMeta {
  saved_at_readable: string | null
  rate_date: string | null
  age_hours: number | null
  is_weekend: boolean
  is_after_hours: boolean
  warning: string | null
  warning_level: 'info' | 'warn' | null
}

const FLAG: Record<string, string> = {
  USD: '🇺🇸', EUR: '🇪🇺', RUB: '🇷🇺', GBP: '🇬🇧', CNY: '🇨🇳', KZT: '🇰🇿', TRY: '🇹🇷',
}
const SHORT: Record<string, string> = {
  USD: 'Доллар США', EUR: 'Евро', RUB: 'Рос. рубль',
  GBP: 'Фунт стерлингов', CNY: 'Юань', KZT: 'Тенге', TRY: 'Лира',
}
const fmt = (n: number, dec = 0) =>
  new Intl.NumberFormat('ru-RU', { minimumFractionDigits: dec, maximumFractionDigits: dec }).format(n)

// ── Конвертер ──────────────────────────────────────────────────────────────
function ConvertModal({ rates, onClose }: { rates: Rate[]; onClose: () => void }) {
  const [amount, setAmount] = useState('1')
  const [from, setFrom] = useState('USD')
  const [to, setTo] = useState('UZS')
  const ccys = ['UZS', ...rates.map(r => r.code)]
  const getRate = (code: string) => code === 'UZS' ? 1 : (rates.find(r => r.code === code)?.rate || 1)
  const result = parseFloat(amount || '0') * getRate(from) / getRate(to)
  return (
    <div style={{ position: 'fixed', inset: 0, background: 'rgba(0,0,0,0.65)', zIndex: 200, display: 'flex', alignItems: 'flex-end' }}>
      <motion.div initial={{ y: '100%' }} animate={{ y: 0 }} exit={{ y: '100%' }}
        transition={{ type: 'spring', damping: 28, stiffness: 300 }}
        style={{ width: '100%', background: 'var(--bg)', borderRadius: '22px 22px 0 0', padding: '24px 20px 44px' }}>
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 20 }}>
          <p style={{ fontSize: 17, fontWeight: 700 }}>⇄ Конвертер</p>
          <button onClick={onClose} style={{ background: 'var(--surface)', border: '1px solid var(--border)', borderRadius: 10, width: 32, height: 32, cursor: 'pointer', color: 'var(--text)', fontSize: 16 }}>✕</button>
        </div>
        <input type="number" value={amount} onChange={e => setAmount(e.target.value)}
          style={{ width: '100%', fontSize: 30, fontWeight: 800, background: 'var(--surface)', border: '1px solid var(--border)', borderRadius: 14, padding: '12px 16px', color: 'var(--text)', marginBottom: 12, boxSizing: 'border-box' }} />
        <div style={{ display: 'grid', gridTemplateColumns: '1fr 44px 1fr', gap: 8, alignItems: 'center', marginBottom: 20 }}>
          <select value={from} onChange={e => setFrom(e.target.value)}
            style={{ padding: '10px', borderRadius: 12, background: 'var(--surface)', border: '1px solid var(--border)', color: 'var(--text)', fontSize: 15, fontWeight: 600, width: '100%' }}>
            {ccys.map(c => <option key={c} value={c}>{FLAG[c] || '🏳️'} {c}</option>)}
          </select>
          <button onClick={() => { const t = from; setFrom(to); setTo(t) }}
            style={{ background: '#5B6EFE', border: 'none', borderRadius: 10, height: 40, cursor: 'pointer', fontSize: 18, color: '#fff', display: 'flex', alignItems: 'center', justifyContent: 'center' }}>⇄</button>
          <select value={to} onChange={e => setTo(e.target.value)}
            style={{ padding: '10px', borderRadius: 12, background: 'var(--surface)', border: '1px solid var(--border)', color: 'var(--text)', fontSize: 15, fontWeight: 600, width: '100%' }}>
            {ccys.map(c => <option key={c} value={c}>{FLAG[c] || '🏳️'} {c}</option>)}
          </select>
        </div>
        <div style={{ background: 'linear-gradient(135deg, #5B6EFE22, #7C8FFE11)', border: '1px solid #5B6EFE44', borderRadius: 16, padding: '18px 20px', textAlign: 'center' }}>
          <p style={{ fontSize: 13, color: 'var(--text-3)', marginBottom: 8 }}>{amount} {from} =</p>
          <p style={{ fontSize: 36, fontWeight: 900, color: '#5B6EFE', letterSpacing: -1 }}>
            {fmt(result, to === 'UZS' ? 0 : 4)} <span style={{ fontSize: 16, fontWeight: 400, color: 'var(--text-3)' }}>{to}</span>
          </p>
          <p style={{ fontSize: 11, color: 'var(--text-3)', marginTop: 8 }}>Курс ЦБ РУз</p>
        </div>
      </motion.div>
    </div>
  )
}

// ── Баннер предупреждения ─────────────────────────────────────────────────
function StalenessAlert({ meta }: { meta: CbuMeta | null }) {
  if (!meta?.warning) return null
  const isWarn = meta.warning_level === 'warn'
  return (
    <div style={{
      background: isWarn ? 'rgba(245,158,11,0.12)' : 'rgba(91,110,254,0.10)',
      border: `1px solid ${isWarn ? 'rgba(245,158,11,0.35)' : 'rgba(91,110,254,0.3)'}`,
      borderRadius: 14, padding: '12px 14px', marginBottom: 12,
      display: 'flex', gap: 10, alignItems: 'flex-start',
    }}>
      <span style={{ fontSize: 18, flexShrink: 0 }}>{isWarn ? '⚠️' : 'ℹ️'}</span>
      <p style={{ fontSize: 12, color: isWarn ? '#F59E0B' : '#7C8FFE', lineHeight: 1.6, margin: 0 }}>
        {meta.warning}
      </p>
    </div>
  )
}

// ── Блок «Текущие данные кэша» ────────────────────────────────────────────
function CacheInfoBlock({ meta }: { meta: CbuMeta | null }) {
  if (!meta) return null
  return (
    <div style={{ marginTop: 14, background: 'var(--surface)', borderRadius: 14, padding: '12px 16px', border: '1px solid var(--border)' }}>
      <p style={{ fontSize: 12, fontWeight: 700, marginBottom: 8 }}>📦 Данные в кэше</p>
      <div style={{ display: 'flex', flexDirection: 'column', gap: 5 }}>
        {[
          ['Дата курсов ЦБ', meta.rate_date || '—', null],
          ['Сохранено в кэш', meta.saved_at_readable || '—', null],
          ['Возраст данных',
            meta.age_hours !== null ? (meta.age_hours < 1 ? 'менее 1 ч.' : `${meta.age_hours} ч.`) : '—',
            meta.age_hours && meta.age_hours > 24 ? '#F59E0B' : '#22C55E'],
        ].map(([label, value, color]) => (
          <div key={label as string} style={{ display: 'flex', justifyContent: 'space-between', fontSize: 12 }}>
            <span style={{ color: 'var(--text-3)' }}>{label}</span>
            <span style={{ fontWeight: 600, color: (color as string) || 'var(--text)' }}>{value}</span>
          </div>
        ))}
      </div>
      <p style={{ fontSize: 11, color: 'var(--text-3)', lineHeight: 1.6, marginTop: 8 }}>
        🔄 Данные с <span style={{ color: '#5B6EFE' }}>cbu.uz</span>, кэш каждый час.
        ЦБ обновляет курсы рабочие дни до 9:00.
        {meta.is_weekend ? ' Сегодня выходной — в кэше пятничные курсы.' : ''}
      </p>
    </div>
  )
}

// ── Вкладка ЦБ ────────────────────────────────────────────────────────────
function CbuTab({ rates, loading, meta }: { rates: Rate[]; loading: boolean; meta: CbuMeta | null }) {
  const usd = rates.find(r => r.code === 'USD')
  return (
    <>
      <StalenessAlert meta={meta} />
      {usd && (
        <div style={{ margin: '0 0 16px', background: 'linear-gradient(135deg, #0D1B4B, #1A1060)', borderRadius: 20, padding: '20px', position: 'relative', overflow: 'hidden' }}>
          <div style={{ position: 'absolute', top: -30, right: -30, width: 120, height: 120, borderRadius: '50%', background: 'radial-gradient(circle, rgba(91,110,254,0.3) 0%, transparent 70%)' }} />
          <p style={{ fontSize: 11, color: 'rgba(255,255,255,0.5)', marginBottom: 4 }}>1 USD сегодня (ЦБ)</p>
          <p style={{ fontSize: 40, fontWeight: 900, color: '#fff', letterSpacing: -1 }}>
            {fmt(usd.rate)} <span style={{ fontSize: 15, color: 'rgba(255,255,255,0.4)', fontWeight: 400 }}>UZS</span>
          </p>
          <div style={{ display: 'inline-flex', alignItems: 'center', gap: 4, marginTop: 8, background: usd.diff > 0 ? 'rgba(255,71,87,0.2)' : 'rgba(0,212,170,0.2)', borderRadius: 20, padding: '3px 10px' }}>
            <span style={{ fontSize: 12, fontWeight: 700, color: usd.diff > 0 ? '#FF6B7A' : '#00D4AA' }}>
              {usd.diff > 0 ? '↑' : '↓'} {Math.abs(usd.diff).toFixed(2)} UZS
            </span>
            <span style={{ fontSize: 10, color: 'rgba(255,255,255,0.4)' }}>vs вчера</span>
          </div>
        </div>
      )}
      <div style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
        {loading
          ? [1,2,3,4].map(i => <div key={i} style={{ height: 72, borderRadius: 16, background: 'var(--surface)' }} />)
          : rates.map((r, i) => {
            const up = r.diff > 0
            const pct = r.rate > 0 ? Math.abs(r.diff / r.rate * 100) : 0
            return (
              <motion.div key={r.code} initial={{ opacity: 0, x: -12 }} animate={{ opacity: 1, x: 0 }} transition={{ delay: i * 0.05 }}
                style={{ display: 'flex', alignItems: 'center', gap: 12, background: 'var(--surface)', borderRadius: 16, padding: '13px 16px', border: '1px solid var(--border)' }}>
                <div style={{ width: 44, height: 44, borderRadius: '50%', background: 'var(--surface-2)', display: 'flex', alignItems: 'center', justifyContent: 'center', fontSize: 24, flexShrink: 0 }}>
                  {FLAG[r.code] || '🏳️'}
                </div>
                <div style={{ flex: 1 }}>
                  <p style={{ fontSize: 15, fontWeight: 700 }}>{r.code}</p>
                  <p style={{ fontSize: 11, color: 'var(--text-3)' }}>{SHORT[r.code] || r.name}</p>
                </div>
                <div style={{ textAlign: 'right' }}>
                  <p style={{ fontSize: 16, fontWeight: 800 }}>{fmt(r.rate)}</p>
                  <p style={{ fontSize: 11, fontWeight: 600, color: up ? '#EF4444' : r.diff < 0 ? '#22C55E' : 'var(--text-3)' }}>
                    {r.diff > 0 ? '+' : ''}{r.diff.toFixed(2)}
                    {pct > 0 && <span style={{ fontWeight: 400, color: 'var(--text-3)' }}> ({pct.toFixed(2)}%)</span>}
                  </p>
                </div>
              </motion.div>
            )
          })
        }
      </div>
      <CacheInfoBlock meta={meta} />
    </>
  )
}

// ── Вкладка Банков ────────────────────────────────────────────────────────
function BanksTab({ banks, loading, meta }: { banks: Bank[]; loading: boolean; date: string; meta: CbuMeta | null }) {
  const [ccy, setCcy] = useState<'USD' | 'EUR' | 'RUB'>('USD')
  return (
    <>
      <StalenessAlert meta={meta} />
      <div style={{ display: 'flex', gap: 8, marginBottom: 16 }}>
        {(['USD', 'EUR', 'RUB'] as const).map(c => (
          <button key={c} onClick={() => setCcy(c)} style={{
            flex: 1, padding: '8px', borderRadius: 12, border: 'none', cursor: 'pointer', fontWeight: 700, fontSize: 13,
            background: ccy === c ? '#5B6EFE' : 'var(--surface)',
            color: ccy === c ? '#fff' : 'var(--text-3)', transition: 'all .15s',
          }}>{FLAG[c]} {c}</button>
        ))}
      </div>
      <div style={{ display: 'grid', gridTemplateColumns: '1fr 72px 72px', gap: 8, padding: '0 4px', marginBottom: 6 }}>
        <p style={{ fontSize: 11, color: 'var(--text-3)', fontWeight: 600 }}>Банк</p>
        <p style={{ fontSize: 11, color: '#22C55E', fontWeight: 700, textAlign: 'right' }}>Покупка</p>
        <p style={{ fontSize: 11, color: '#EF4444', fontWeight: 700, textAlign: 'right' }}>Продажа</p>
      </div>
      {loading
        ? [1,2,3,4,5].map(i => <div key={i} style={{ height: 56, borderRadius: 14, background: 'var(--surface)', marginBottom: 6 }} />)
        : banks.map((bank, i) => {
          const rate = bank.currencies.find(c => c.code === ccy)
          if (!rate) return null
          return (
            <motion.div key={bank.id} initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: i * 0.04 }}
              style={{ display: 'grid', gridTemplateColumns: '1fr 72px 72px', gap: 8, alignItems: 'center', background: 'var(--surface)', borderRadius: 14, padding: '12px 14px', marginBottom: 6, border: '1px solid var(--border)' }}>
              <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                <div style={{ width: 8, height: 28, borderRadius: 3, background: bank.color, flexShrink: 0 }} />
                <p style={{ fontSize: 13, fontWeight: 700 }}>{bank.name}</p>
              </div>
              <div style={{ textAlign: 'right' }}>
                <p style={{ fontSize: 14, fontWeight: 800, color: '#22C55E' }}>{fmt(rate.buy)}</p>
              </div>
              <div style={{ textAlign: 'right' }}>
                <p style={{ fontSize: 14, fontWeight: 800, color: '#EF4444' }}>{fmt(rate.sell)}</p>
              </div>
            </motion.div>
          )
        })
      }
      {!loading && banks.length > 0 && (
        <div style={{ marginTop: 12, background: 'rgba(34,197,94,0.08)', border: '1px solid rgba(34,197,94,0.2)', borderRadius: 12, padding: '10px 14px' }}>
          <p style={{ fontSize: 11, color: 'var(--text-3)', lineHeight: 1.6 }}>
            💡 <strong>Покупка</strong> — банк покупает у вас. <strong>Продажа</strong> — банк продаёт вам.
            Курсы рассчитаны на основе ЦБ с типичной маржой.
          </p>
        </div>
      )}
    </>
  )
}

// ── Главный компонент ─────────────────────────────────────────────────────
export default function Currency({ onBack }: { onBack: () => void }) {
  const [rates, setRates] = useState<Rate[]>([])
  const [banks, setBanks] = useState<Bank[]>([])
  const [loadingCbu, setLoadingCbu] = useState(true)
  const [loadingBanks, setLoadingBanks] = useState(true)
  const [showConvert, setShowConvert] = useState(false)
  const [meta, setMeta] = useState<CbuMeta | null>(null)
  const [bankDate, setBankDate] = useState('')
  const [tab, setTab] = useState<'cbu' | 'banks'>('cbu')

  useEffect(() => {
    fetch('/api/currency/')
      .then(r => r.json())
      .then(d => {
        setRates(d.rates || [])
        setMeta({
          saved_at_readable: d.saved_at_readable ?? null,
          rate_date: d.rate_date ?? null,
          age_hours: d.age_hours ?? null,
          is_weekend: d.is_weekend ?? false,
          is_after_hours: d.is_after_hours ?? false,
          warning: d.warning ?? null,
          warning_level: d.warning_level ?? null,
        })
      })
      .catch(() => {})
      .finally(() => setLoadingCbu(false))

    fetch('/api/currency/banks')
      .then(r => r.json())
      .then(d => { setBanks(d.banks || []); setBankDate(d.date || '') })
      .catch(() => {})
      .finally(() => setLoadingBanks(false))
  }, [])

  const headerDate = tab === 'cbu'
    ? (meta?.rate_date || '...')
    : (bankDate || '...')

  return (
    <div style={{ minHeight: '100vh', background: 'var(--bg)', paddingBottom: 32 }}>
      <div style={{ display: 'flex', alignItems: 'center', gap: 12, padding: 'calc(var(--safe-top, 0px) + 16px) 16px 0' }}>
        <button onClick={onBack} style={{ background: 'var(--surface)', border: '1px solid var(--border)', borderRadius: 12, width: 36, height: 36, display: 'flex', alignItems: 'center', justifyContent: 'center', cursor: 'pointer', flexShrink: 0 }}>
          <svg width="18" height="18" viewBox="0 0 24 24" fill="none"><path d="M15 18l-6-6 6-6" stroke="var(--text-3)" strokeWidth="2" strokeLinecap="round"/></svg>
        </button>
        <div style={{ flex: 1, minWidth: 0 }}>
          <p style={{ fontSize: 17, fontWeight: 700 }}>💱 Курсы валют</p>
          <p style={{ fontSize: 11, color: 'var(--text-3)' }}>
            {tab === 'cbu' ? 'ЦБ РУз' : 'Банки'} · {headerDate}
            {meta?.is_weekend && ' · 📅 выходной'}
          </p>
        </div>
        <button onClick={() => setShowConvert(true)} style={{
          background: 'linear-gradient(135deg, #5B6EFE, #7C8FFE)', border: 'none', borderRadius: 12,
          padding: '8px 14px', cursor: 'pointer', color: '#fff', fontSize: 13, fontWeight: 600, flexShrink: 0,
        }}>⇄</button>
      </div>

      <div style={{ display: 'flex', gap: 8, padding: '12px 16px', borderBottom: '1px solid var(--border)' }}>
        {([['cbu', '🏛️ ЦБ РУз'], ['banks', '🏦 Банки']] as const).map(([t, label]) => (
          <button key={t} onClick={() => setTab(t)} style={{
            flex: 1, padding: '10px', borderRadius: 12, border: 'none', cursor: 'pointer',
            fontWeight: 700, fontSize: 13,
            background: tab === t ? '#5B6EFE' : 'var(--surface)',
            color: tab === t ? '#fff' : 'var(--text-3)', transition: 'all .15s',
          }}>{label}</button>
        ))}
      </div>

      <div style={{ padding: '16px 16px 0' }}>
        <AnimatePresence mode="wait">
          {tab === 'cbu' ? (
            <motion.div key="cbu" initial={{ opacity: 0, x: -10 }} animate={{ opacity: 1, x: 0 }} exit={{ opacity: 0, x: 10 }} transition={{ duration: 0.2 }}>
              <CbuTab rates={rates} loading={loadingCbu} meta={meta} />
            </motion.div>
          ) : (
            <motion.div key="banks" initial={{ opacity: 0, x: 10 }} animate={{ opacity: 1, x: 0 }} exit={{ opacity: 0, x: -10 }} transition={{ duration: 0.2 }}>
              <BanksTab banks={banks} loading={loadingBanks} date={bankDate} meta={meta} />
            </motion.div>
          )}
        </AnimatePresence>
      </div>

      <AnimatePresence>
        {showConvert && <ConvertModal rates={rates} onClose={() => setShowConvert(false)} />}
      </AnimatePresence>
    </div>
  )
}
