import { useEffect, useState, useCallback, useMemo, useRef } from 'react'
import { getTransactions, deleteTransaction, generateTransactionReport } from '../api/client'
import { useAppContext } from '../App'
import { translations } from '../i18n'
import type { Transaction } from '../types'
import AddTransactionSheet from '../components/AddTransactionSheet'
import { ListSkeleton } from '../components/Skeleton'

const fmt = (n: number) => new Intl.NumberFormat('ru-RU').format(Math.round(n))
const localDateStr = (d: Date) => {
  const y = d.getFullYear()
  const m = String(d.getMonth() + 1).padStart(2, '0')
  const day = String(d.getDate()).padStart(2, '0')
  return `${y}-${m}-${day}`
}
const todayStr = () => localDateStr(new Date())

const CAT_COLORS: Record<string, string> = {
  'Еда и рестораны': '#FF6B6B', 'Транспорт': '#4ECDC4', 'Коммуналка и связь': '#45B7D1',
  'Покупки': '#96CEB4', 'Развлечения': '#A855F7', 'Здоровье': '#EC4899',
  'Образование': '#F59E0B', 'Зарплата': '#10B981', 'Фриланс': '#3B82F6',
  'Подарок': '#F97316', 'Инвестиции': '#6366F1', 'Прочее': '#6B7280',
  'Дал в долг': '#8B5CF6', 'Взял в долг': '#14B8A6',
  'Долг возвращён': '#22C55E', 'Долг погашен': '#22C55E', 'Кредит': '#EF4444',
}
const CAT_ICONS: Record<string, string> = {
  'Еда и рестораны': '🍔', 'Транспорт': '🚗', 'Коммуналка и связь': '💡',
  'Покупки': '🛍', 'Развлечения': '🎭', 'Здоровье': '💊',
  'Образование': '📚', 'Зарплата': '💼', 'Фриланс': '💻',
  'Подарок': '🎁', 'Инвестиции': '📈', 'Прочее': '📦',
  'Дал в долг': '🤝', 'Взял в долг': '📥', 'Долг возвращён': '✅', 'Долг погашен': '✅',
  'Кредит': '🏦',
}
const PIE_COLORS = ['#5B6EFE', '#00D4AA', '#FF4757', '#FFB300', '#FF6B9D', '#26C6DA', '#A855F7', '#F59E0B']

const MONTHS_DRUM_RU = ['Января','Февраля','Марта','Апреля','Мая','Июня','Июля','Августа','Сентября','Октября','Ноября','Декабря']
const MONTHS_DRUM_UZ = ['Yanvar','Fevral','Mart','Aprel','May','Iyun','Iyul','Avgust','Sentabr','Oktabr','Noyabr','Dekabr']
const MONTHS_SHORT_RU = ['янв','фев','мар','апр','май','июн','июл','авг','сен','окт','ноя','дек']
const MONTHS_SHORT_UZ = ['yan','fev','mar','apr','may','iyn','iyl','avg','sen','okt','noy','dek']

interface DateParts { day: string; month: string; year: string }

const now = new Date()
const DAY_ITEMS = Array.from({ length: 31 }, (_, i) => ({ value: String(i + 1).padStart(2, '0'), label: String(i + 1) }))
const MONTH_ITEMS = (lang: string) =>
  (lang === 'uz' ? MONTHS_DRUM_UZ : MONTHS_DRUM_RU).map((label, i) => ({ value: String(i + 1).padStart(2, '0'), label }))
const YEAR_ITEMS = Array.from({ length: now.getFullYear() - 2019 }, (_, i) => {
  const y = String(2020 + i); return { value: y, label: y }
})

const toDateStr = (d: DateParts) => `${d.year}-${d.month}-${d.day}`
const parseDateStr = (s: string): DateParts => ({ day: s.slice(8, 10), month: s.slice(5, 7), year: s.slice(0, 4) })
const formatBox = (d: DateParts, lang: string) => {
  const names = lang === 'uz' ? MONTHS_SHORT_UZ : MONTHS_SHORT_RU
  return `${parseInt(d.day)} ${names[parseInt(d.month) - 1]}. ${d.year}`
}

// ── Drum Picker ─────────────────────────────────────────────
function DrumPicker({ items, value, onChange }: {
  items: { value: string; label: string }[]
  value: string
  onChange: (v: string) => void
}) {
  const ITEM_H = 46
  const PAD = 2
  const ref = useRef<HTMLDivElement>(null)
  const prog = useRef(false)

  useEffect(() => {
    const el = ref.current; if (!el) return
    const idx = items.findIndex(i => i.value === value)
    if (idx < 0) return
    prog.current = true
    el.scrollTop = idx * ITEM_H
    setTimeout(() => { prog.current = false }, 200)
  }, [value, items])

  const onScroll = () => {
    if (prog.current) return
    const el = ref.current; if (!el) return
    const idx = Math.round(el.scrollTop / ITEM_H)
    const item = items[Math.max(0, Math.min(idx, items.length - 1))]
    if (item && item.value !== value) onChange(item.value)
  }

  return (
    <div style={{ position: 'relative', height: ITEM_H * (PAD * 2 + 1), flex: 1, overflow: 'hidden' }}>
      {/* Верхняя линия выделения */}
      <div style={{ position: 'absolute', top: ITEM_H * PAD, left: 0, right: 0, height: 1, background: 'rgba(255,255,255,0.18)', pointerEvents: 'none', zIndex: 3 }} />
      {/* Нижняя линия выделения */}
      <div style={{ position: 'absolute', top: ITEM_H * (PAD + 1), left: 0, right: 0, height: 1, background: 'rgba(255,255,255,0.18)', pointerEvents: 'none', zIndex: 3 }} />
      {/* Подсветка центральной строки */}
      <div style={{ position: 'absolute', top: ITEM_H * PAD, left: 0, right: 0, height: ITEM_H, background: 'rgba(255,255,255,0.05)', pointerEvents: 'none', zIndex: 1 }} />
      {/* Затемнение сверху */}
      <div style={{ position: 'absolute', top: 0, left: 0, right: 0, height: ITEM_H * PAD, background: 'linear-gradient(to bottom, var(--surface) 10%, rgba(0,0,0,0) 100%)', pointerEvents: 'none', zIndex: 2 }} />
      {/* Затемнение снизу */}
      <div style={{ position: 'absolute', bottom: 0, left: 0, right: 0, height: ITEM_H * PAD, background: 'linear-gradient(to top, var(--surface) 10%, rgba(0,0,0,0) 100%)', pointerEvents: 'none', zIndex: 2 }} />
      <div ref={ref} onScroll={onScroll} style={{ height: '100%', overflowY: 'scroll', scrollSnapType: 'y mandatory', scrollbarWidth: 'none', WebkitOverflowScrolling: 'touch' } as React.CSSProperties}>
        {[0, 1].map(i => <div key={`t${i}`} style={{ height: ITEM_H, scrollSnapAlign: 'start', flexShrink: 0 }} />)}
        {items.map(item => (
          <div key={item.value} style={{ height: ITEM_H, scrollSnapAlign: 'start', flexShrink: 0, display: 'flex', alignItems: 'center', justifyContent: 'center', fontSize: item.value === value ? 19 : 14, fontWeight: item.value === value ? 700 : 400, color: item.value === value ? 'var(--text)' : 'var(--text-3)', letterSpacing: item.value === value ? 0.2 : 0 }}>
            {item.label}
          </div>
        ))}
        {[0, 1].map(i => <div key={`b${i}`} style={{ height: ITEM_H, flexShrink: 0 }} />)}
      </div>
    </div>
  )
}

// ── Donut Chart ──────────────────────────────────────────────
function DonutChart({ data, total, label }: { data: { label: string; value: number; color: string }[]; total: number; label: string }) {
  const sz = 220, r = 80, cx = 110, cy = 110
  const circ = 2 * Math.PI * r
  let off = 0
  const slices = data.map(d => {
    const dash = total > 0 ? (d.value / total) * circ : 0
    const s = { ...d, off, dash }; off += dash; return s
  })
  return (
    <svg width={sz} height={sz} viewBox={`0 0 ${sz} ${sz}`} style={{ display: 'block', margin: '0 auto' }}>
      <circle cx={cx} cy={cy} r={r} fill="none" stroke="var(--surface-2)" strokeWidth="30" />
      {slices.map((s, i) => (
        <circle key={i} cx={cx} cy={cy} r={r} fill="none" stroke={s.color} strokeWidth="30"
          strokeDasharray={`${s.dash} ${circ - s.dash}`}
          strokeDashoffset={-(s.off - circ * 0.25)}
          style={{ transition: 'stroke-dasharray 0.5s' }} />
      ))}
      <text x={cx} y={cy - 12} textAnchor="middle" style={{ fill: 'var(--text-3)', fontSize: 13 }}>{label}</text>
      <text x={cx} y={cy + 10} textAnchor="middle" style={{ fill: 'var(--text)', fontSize: 20, fontWeight: 'bold' }}>
        {new Intl.NumberFormat('ru-RU', { notation: 'compact', maximumFractionDigits: 1 }).format(total)}
      </text>
      <text x={cx} y={cy + 26} textAnchor="middle" style={{ fill: 'var(--text-3)', fontSize: 12 }}>сум</text>
    </svg>
  )
}

// ── Main Component ───────────────────────────────────────────
export default function Transactions({ onBack }: { onBack?: () => void }) {
  const { lang, triggerRefresh } = useAppContext()
  const t = translations[lang]
  const monthItems = MONTH_ITEMS(lang)

  // Period state: null = all time
  const [dateFrom, setDateFrom] = useState<string | null>(null)
  const [dateTo, setDateTo] = useState<string | null>(null)
  const [periodLabel, setPeriodLabel] = useState(t.transactions.allPeriod)
  const [typeFilter, setTypeFilter] = useState<'all' | 'income' | 'expense'>('all')
  const [selectedCats, setSelectedCats] = useState<string[]>([])

  // Data
  const [items, setItems] = useState<Transaction[]>([])
  const [loading, setLoading] = useState(true)

  // Period sheet
  const [periodOpen, setPeriodOpen] = useState(false)
  const [activeField, setActiveField] = useState<'start' | 'end'>('start')
  const [pendingStart, setPendingStart] = useState<DateParts>(() => {
    const d = new Date(); d.setDate(1)
    return parseDateStr(localDateStr(d))
  })
  const [pendingEnd, setPendingEnd] = useState<DateParts>(() => parseDateStr(todayStr()))

  // Category sheet
  const [catOpen, setCatOpen] = useState(false)
  const [catSearch, setCatSearch] = useState('')
  const [pendingCats, setPendingCats] = useState<string[]>([])

  // Chart overlay
  const [showChart, setShowChart] = useState(false)

  // Report sheet
  const [reportOpen, setReportOpen] = useState(false)
  const [reportSending, setReportSending] = useState(false)
  const [reportDone, setReportDone] = useState(false)
  const [reportError, setReportError] = useState('')

  // Action
  const [editOpen, setEditOpen] = useState(false)
  const [editTx, setEditTx] = useState<Transaction | null>(null)
  const [actionTx, setActionTx] = useState<Transaction | null>(null)

  const load = useCallback(() => {
    setLoading(true)
    getTransactions({
      date_from: dateFrom ?? '2000-01-01',
      date_to: (dateTo ?? todayStr()) + 'T23:59:59',
    }).then(setItems).finally(() => setLoading(false))
  }, [dateFrom, dateTo])

  useEffect(() => { load() }, [load])

  useEffect(() => {
    const onVisible = () => { if (document.visibilityState === 'visible') load() }
    document.addEventListener('visibilitychange', onVisible)
    return () => document.removeEventListener('visibilitychange', onVisible)
  }, [load])

  const handleDelete = async (id: number) => {
    await deleteTransaction(id); load(); triggerRefresh()
  }

  // Derived data
  const displayedItems = useMemo(() => {
    let result = items
    if (typeFilter !== 'all') result = result.filter(tx => tx.type === typeFilter)
    if (selectedCats.length > 0) result = result.filter(tx => tx.category && selectedCats.includes(tx.category))
    return result
  }, [items, typeFilter, selectedCats])

  const totalIncome = useMemo(() => displayedItems.filter(t => t.type === 'income').reduce((s, t) => s + t.amount, 0), [displayedItems])
  const totalExpense = useMemo(() => displayedItems.filter(t => t.type === 'expense').reduce((s, t) => s + t.amount, 0), [displayedItems])

  const allCats = useMemo(() => {
    const set = new Set<string>(); items.forEach(tx => { if (tx.category) set.add(tx.category) }); return Array.from(set).sort()
  }, [items])

  const filteredCats = useMemo(() => allCats.filter(c => {
    const label = (t.catLabels[c] || c).toLowerCase()
    return label.includes(catSearch.toLowerCase())
  }), [allCats, catSearch, t])

  const chartCatStats = useMemo(() => {
    const map: Record<string, number> = {}
    items.filter(tx => tx.type === 'expense').forEach(tx => { const k = tx.category || 'Прочее'; map[k] = (map[k] || 0) + tx.amount })
    const total = Object.values(map).reduce((s, v) => s + v, 0)
    return { list: Object.entries(map).sort(([, a], [, b]) => b - a).map(([label, value], i) => ({ label, value, color: PIE_COLORS[i % PIE_COLORS.length] })), total }
  }, [items])

  const grouped = useMemo(() => {
    const g: Record<string, Transaction[]> = {}
    displayedItems.forEach(tx => {
      const d = new Date(tx.date)
      const key = d.toLocaleDateString(lang === 'uz' ? 'uz-UZ' : 'ru-RU', { day: 'numeric', month: 'long', year: 'numeric' })
      if (!g[key]) g[key] = []; g[key].push(tx)
    })
    return g
  }, [displayedItems, lang])

  // Drum helpers
  const drumDay = activeField === 'start' ? pendingStart.day : pendingEnd.day
  const drumMonth = activeField === 'start' ? pendingStart.month : pendingEnd.month
  const drumYear2 = activeField === 'start' ? pendingStart.year : pendingEnd.year
  const updateDrum = (field: 'day' | 'month' | 'year', val: string) => {
    if (activeField === 'start') setPendingStart(p => ({ ...p, [field]: val }))
    else setPendingEnd(p => ({ ...p, [field]: val }))
  }

  const openPeriodSheet = () => {
    setPendingStart(dateFrom ? parseDateStr(dateFrom) : { day: '01', month: String(now.getMonth() + 1).padStart(2, '0'), year: String(now.getFullYear()) })
    setPendingEnd(dateTo ? parseDateStr(dateTo) : parseDateStr(todayStr()))
    setActiveField('start')
    setPeriodOpen(true)
  }

  const applyPeriod = (from: string | null, to: string | null, label: string) => {
    setDateFrom(from); setDateTo(to); setPeriodLabel(label); setPeriodOpen(false)
  }

  const applyPreset = (preset: string) => {
    const d = new Date()
    if (preset === 'all') { applyPeriod(null, null, t.transactions.allPeriod); return }
    if (preset === 'today') { const s = todayStr(); applyPeriod(s, s, t.transactions.today); return }
    if (preset === 'yesterday') {
      const y = new Date(d); y.setDate(d.getDate() - 1); const s = localDateStr(y)
      applyPeriod(s, s, t.transactions.yesterday); return
    }
    if (preset === 'thisWeek') {
      const day = d.getDay() || 7; const mon = new Date(d); mon.setDate(d.getDate() - day + 1)
      applyPeriod(localDateStr(mon), todayStr(), t.transactions.thisWeek); return
    }
    if (preset === 'thisMonth') {
      const first = new Date(d.getFullYear(), d.getMonth(), 1)
      applyPeriod(localDateStr(first), todayStr(), t.transactions.thisMonth); return
    }
    if (preset === 'lastMonth') {
      const first = new Date(d.getFullYear(), d.getMonth() - 1, 1)
      const last = new Date(d.getFullYear(), d.getMonth(), 0)
      applyPeriod(localDateStr(first), localDateStr(last), t.transactions.lastMonth); return
    }
  }

  const PRESETS = ['all', 'today', 'yesterday', 'thisWeek', 'thisMonth', 'lastMonth'] as const

  // ── Chart overlay ──
  if (showChart) {
    return (
      <div style={{ minHeight: '100vh', paddingBottom: 80 }}>
        {/* Chart header */}
        <div style={{ padding: 'calc(var(--safe-top, 0px) + 16px) 20px 12px', display: 'flex', alignItems: 'center', justifyContent: 'space-between' }}>
          <button onClick={() => setShowChart(false)} style={{ background: 'none', border: 'none', cursor: 'pointer', color: 'var(--accent)', fontSize: 16, fontWeight: 600, padding: 0 }}>
            ‹ {lang === 'uz' ? 'Orqaga' : 'Назад'}
          </button>
          <p style={{ fontSize: 17, fontWeight: 700 }}>{lang === 'uz' ? 'Xarajatlar' : 'Расходы'}</p>
          <div style={{ width: 60 }} />
        </div>
        {/* Period label */}
        <p style={{ textAlign: 'center', fontSize: 13, color: 'var(--text-3)', marginBottom: 16 }}>{periodLabel}</p>
        {chartCatStats.total === 0 ? (
          <div style={{ textAlign: 'center', padding: 60, color: 'var(--text-3)' }}>
            <div style={{ fontSize: 40, marginBottom: 12 }}>📭</div>
            <p style={{ fontSize: 15 }}>{lang === 'uz' ? 'Ma\'lumot yo\'q' : 'Нет данных'}</p>
          </div>
        ) : (
          <div style={{ padding: '0 20px' }}>
            <DonutChart data={chartCatStats.list} total={chartCatStats.total} label={lang === 'uz' ? 'Xarajat' : 'Расход'} />
            <div style={{ marginTop: 24, display: 'flex', flexDirection: 'column' }}>
              {chartCatStats.list.map(({ label: cat, value, color }) => {
                const pct = chartCatStats.total > 0 ? ((value / chartCatStats.total) * 100).toFixed(1) : '0'
                return (
                  <div key={cat} style={{ display: 'flex', alignItems: 'center', padding: '14px 0', borderBottom: '1px solid var(--border)' }}>
                    <div style={{ width: 36, height: 36, borderRadius: '50%', background: color + '33', display: 'flex', alignItems: 'center', justifyContent: 'center', marginRight: 12, flexShrink: 0 }}>
                      <span style={{ fontSize: 16 }}>{CAT_ICONS[cat] || '📦'}</span>
                    </div>
                    <span style={{ flex: 1, fontSize: 15, fontWeight: 500 }}>{t.catLabels[cat] || cat}</span>
                    <span style={{ fontSize: 13, color: 'var(--text-3)', marginRight: 12 }}>{pct}%</span>
                    <span style={{ fontSize: 15, fontWeight: 600, color: 'var(--red)' }}>{fmt(value)}</span>
                  </div>
                )
              })}
            </div>
          </div>
        )}
      </div>
    )
  }

  return (
    <div style={{ paddingBottom: 8 }}>

      {/* ── Шапка ── */}
      <div style={{ padding: 'calc(var(--safe-top, 0px) + 14px) 20px 0', display: 'flex', alignItems: 'center' }}>
        {onBack && (
          <button onClick={onBack} style={{ background: 'none', border: 'none', cursor: 'pointer', color: 'var(--accent)', fontSize: 16, fontWeight: 600, padding: 0, marginRight: 12 }}>‹</button>
        )}
        <p style={{ flex: 1, textAlign: 'center', fontSize: 18, fontWeight: 700 }}>{t.transactions.title}</p>
        {/* Иконка диаграммы */}
        <button onClick={() => setShowChart(true)} style={{ background: 'none', border: 'none', cursor: 'pointer', padding: '6px 6px 6px 10px', color: 'var(--text-2)' }}>
          <svg width="22" height="22" viewBox="0 0 24 24" fill="none">
            <path d="M12 2a10 10 0 1 0 10 10H12V2Z" stroke="currentColor" strokeWidth="1.8" strokeLinejoin="round" />
            <path d="M12 2a10 10 0 0 1 10 10" stroke="var(--accent)" strokeWidth="1.8" strokeLinejoin="round" />
          </svg>
        </button>
        {/* Иконка скачать */}
        <button onClick={() => { setReportDone(false); setReportError(''); setReportOpen(true) }} style={{ background: 'none', border: 'none', cursor: 'pointer', padding: '6px 6px 6px 4px', color: 'var(--text-2)' }}>
          <svg width="22" height="22" viewBox="0 0 24 24" fill="none">
            <path d="M12 3v13M7 11l5 5 5-5" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" />
            <path d="M5 20h14" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" />
          </svg>
        </button>
      </div>

      {/* ── Фильтр-чипы ── */}
      <div style={{ display: 'flex', gap: 8, padding: '12px 16px', overflowX: 'auto', scrollbarWidth: 'none' }}>
        {/* Период */}
        <button onClick={openPeriodSheet} style={{
          display: 'flex', alignItems: 'center', gap: 6, flexShrink: 0,
          padding: '9px 14px', borderRadius: 22, border: '1px solid var(--border)',
          background: dateFrom ? 'rgba(91,110,254,0.1)' : 'var(--surface)',
          color: dateFrom ? 'var(--accent)' : 'var(--text)', cursor: 'pointer', fontSize: 14, fontWeight: 500,
        }}>
          <span>{periodLabel}</span>
          <svg width="12" height="12" viewBox="0 0 24 24" fill="none">
            <path d="M6 9l6 6 6-6" stroke="currentColor" strokeWidth="2.5" strokeLinecap="round" strokeLinejoin="round" />
          </svg>
        </button>
        {/* Категории */}
        <button onClick={() => { setPendingCats(selectedCats); setCatSearch(''); setCatOpen(true) }} style={{
          display: 'flex', alignItems: 'center', gap: 6, flexShrink: 0,
          padding: '9px 14px', borderRadius: 22,
          border: selectedCats.length > 0 ? '1px solid var(--accent)' : '1px solid var(--border)',
          background: selectedCats.length > 0 ? 'rgba(91,110,254,0.1)' : 'var(--surface)',
          color: selectedCats.length > 0 ? 'var(--accent)' : 'var(--text)', cursor: 'pointer', fontSize: 14, fontWeight: 500,
        }}>
          <span>{t.transactions.filterByCategory}</span>
          {selectedCats.length > 0 && (
            <span style={{ background: 'var(--accent)', color: '#fff', borderRadius: '50%', width: 16, height: 16, fontSize: 10, fontWeight: 700, display: 'flex', alignItems: 'center', justifyContent: 'center', flexShrink: 0 }}>{selectedCats.length}</span>
          )}
          <svg width="12" height="12" viewBox="0 0 24 24" fill="none">
            <path d="M6 9l6 6 6-6" stroke="currentColor" strokeWidth="2.5" strokeLinecap="round" strokeLinejoin="round" />
          </svg>
        </button>
      </div>

      {/* ── Итоги периода (кликабельны для фильтрации) ── */}
      {!loading && (
        <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 0, padding: '0 16px 12px' }}>
          <button onClick={() => setTypeFilter(f => f === 'income' ? 'all' : 'income')} style={{
            background: typeFilter === 'income' ? 'rgba(0,212,170,0.1)' : 'transparent',
            border: typeFilter === 'income' ? '1px solid rgba(0,212,170,0.3)' : '1px solid transparent',
            borderRadius: 12, padding: '8px 10px', cursor: 'pointer', textAlign: 'left', transition: 'all 0.15s',
          }}>
            <p style={{ fontSize: 12, color: 'var(--green)', marginBottom: 2 }}>{t.transactions.incomePeriod(periodLabel)}</p>
            <p style={{ fontSize: 18, fontWeight: 700, color: 'var(--green)' }}>+{fmt(totalIncome)} <span style={{ fontSize: 11, fontWeight: 400 }}>сум</span></p>
          </button>
          <button onClick={() => setTypeFilter(f => f === 'expense' ? 'all' : 'expense')} style={{
            background: typeFilter === 'expense' ? 'rgba(255,71,87,0.1)' : 'transparent',
            border: typeFilter === 'expense' ? '1px solid rgba(255,71,87,0.3)' : '1px solid transparent',
            borderRadius: 12, padding: '8px 10px', cursor: 'pointer', textAlign: 'left', transition: 'all 0.15s',
          }}>
            <p style={{ fontSize: 12, color: 'var(--red)', marginBottom: 2 }}>{t.transactions.expensePeriod(periodLabel)}</p>
            <p style={{ fontSize: 18, fontWeight: 700, color: 'var(--red)' }}>-{fmt(totalExpense)} <span style={{ fontSize: 11, fontWeight: 400 }}>сум</span></p>
          </button>
        </div>
      )}

      {/* ── Список транзакций ── */}
      {loading ? (
        <div style={{ padding: '0 16px' }}><ListSkeleton rows={6} /></div>
      ) : Object.keys(grouped).length === 0 ? (
        <div style={{ textAlign: 'center', paddingTop: 60, color: 'var(--text-3)' }}>
          <div style={{ fontSize: 48, marginBottom: 12 }}>📭</div>
          <p style={{ fontSize: 16, fontWeight: 500 }}>{t.transactions.noTx}</p>
          <p style={{ fontSize: 13, marginTop: 6 }}>{t.transactions.noPeriod}</p>
        </div>
      ) : (
        Object.entries(grouped).map(([date, txs]) => {
          const dayTotal = txs.reduce((s, tx) => s + (tx.type === 'expense' ? -tx.amount : tx.amount), 0)
          return (
            <div key={date}>
              {/* Дата-заголовок */}
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', padding: '10px 20px 6px', borderTop: '1px solid var(--border)' }}>
                <p style={{ fontSize: 13, color: 'var(--text-3)', fontWeight: 500 }}>{date}</p>
                <p style={{ fontSize: 13, color: dayTotal >= 0 ? 'var(--green)' : 'var(--red)', fontWeight: 500 }}>
                  {dayTotal >= 0 ? '+' : ''}{fmt(dayTotal)}.00 сум
                </p>
              </div>
              {/* Транзакции */}
              {txs.map(tx => {
                const isIncome = tx.type === 'income'
                const icon = tx.category ? (CAT_ICONS[tx.category] || '📦') : (isIncome ? '💰' : '💸')
                const catColor = tx.category ? (CAT_COLORS[tx.category] || '#6B7280') : (isIncome ? '#10B981' : '#6B7280')
                const catLabel = tx.category ? (t.catLabels[tx.category] || tx.category) : null
                const time = new Date(tx.date).toLocaleTimeString(lang === 'uz' ? 'uz-UZ' : 'ru-RU', { hour: '2-digit', minute: '2-digit' })
                return (
                  <div key={tx.id} onClick={() => setActionTx(tx)} style={{ display: 'flex', alignItems: 'center', gap: 14, padding: '10px 20px', cursor: 'pointer', borderTop: '1px solid var(--border)' }}>
                    {/* Иконка */}
                    <div style={{ width: 50, height: 50, borderRadius: 14, background: catColor + '22', display: 'flex', alignItems: 'center', justifyContent: 'center', fontSize: 24, flexShrink: 0 }}>
                      {icon}
                    </div>
                    {/* Название + категория */}
                    <div style={{ flex: 1, minWidth: 0 }}>
                      <p style={{ fontSize: 15, fontWeight: 600, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
                        {tx.description || (catLabel || (isIncome ? t.transactions.incomeLabel : t.transactions.expenseLabel))}
                      </p>
                      {catLabel && (
                        <div style={{ marginTop: 4 }}>
                          <span style={{ fontSize: 11, fontWeight: 600, color: '#fff', background: catColor, borderRadius: 6, padding: '2px 8px', display: 'inline-block' }}>
                            {catLabel}
                          </span>
                        </div>
                      )}
                    </div>
                    {/* Сумма + время */}
                    <div style={{ textAlign: 'right', flexShrink: 0 }}>
                      <p style={{ fontSize: 15, fontWeight: 700, color: isIncome ? 'var(--green)' : 'var(--text)' }}>
                        {isIncome ? '+' : '-'}{fmt(tx.amount)} сум
                      </p>
                      <p style={{ fontSize: 12, color: 'var(--text-3)', marginTop: 2 }}>{time}</p>
                    </div>
                  </div>
                )
              })}
            </div>
          )
        })
      )}

      <AddTransactionSheet
        open={editOpen}
        onClose={() => { setEditOpen(false); setEditTx(null) }}
        onSuccess={() => { setEditOpen(false); setEditTx(null); load(); triggerRefresh() }}
        editTx={editTx}
      />

      {/* ── Шит выбора периода ── */}
      {periodOpen && (
        <>
          <div onClick={() => setPeriodOpen(false)} style={{ position: 'fixed', inset: 0, background: 'rgba(0,0,0,0.5)', zIndex: 200 }} />
          <div style={{ position: 'fixed', bottom: 0, left: 0, right: 0, zIndex: 201, background: 'var(--surface)', borderRadius: '20px 20px 0 0', padding: '0 0 calc(env(safe-area-inset-bottom) + 20px)', boxShadow: '0 -8px 40px rgba(0,0,0,0.4)' }}>
            <div style={{ width: 36, height: 4, borderRadius: 2, background: 'var(--border)', margin: '12px auto 16px' }} />
            <p style={{ fontSize: 17, fontWeight: 700, padding: '0 20px 14px' }}>{t.transactions.choosePeriod}</p>

            {/* Начало / Конец боксы */}
            <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 10, padding: '0 16px 16px' }}>
              {(['start', 'end'] as const).map(field => (
                <button key={field} onClick={() => setActiveField(field)} style={{
                  padding: '12px 14px', borderRadius: 14, border: `2px solid ${activeField === field ? 'var(--accent)' : 'var(--border)'}`,
                  background: activeField === field ? 'rgba(91,110,254,0.08)' : 'var(--surface-2)',
                  cursor: 'pointer', textAlign: 'left',
                }}>
                  <p style={{ fontSize: 11, color: 'var(--text-3)', marginBottom: 4 }}>{field === 'start' ? t.transactions.from : t.transactions.to}</p>
                  <p style={{ fontSize: 14, fontWeight: 600, color: activeField === field ? 'var(--accent)' : 'var(--text)' }}>
                    {formatBox(field === 'start' ? pendingStart : pendingEnd, lang)}
                  </p>
                </button>
              ))}
            </div>

            {/* Drum picker */}
            <div style={{ display: 'flex', padding: '0 16px', borderTop: '1px solid var(--border)', borderBottom: '1px solid var(--border)' }}>
              <DrumPicker key={`day-${activeField}`} items={DAY_ITEMS} value={drumDay} onChange={v => updateDrum('day', v)} />
              <DrumPicker key={`mon-${activeField}`} items={monthItems} value={drumMonth} onChange={v => updateDrum('month', v)} />
              <DrumPicker key={`yr-${activeField}`} items={YEAR_ITEMS} value={drumYear2} onChange={v => updateDrum('year', v)} />
            </div>

            {/* Пресеты */}
            <div style={{ display: 'flex', gap: 8, padding: '14px 16px', overflowX: 'auto', scrollbarWidth: 'none' }}>
              {PRESETS.map(p => (
                <button key={p} onClick={() => applyPreset(p)} style={{
                  flexShrink: 0, padding: '8px 14px', borderRadius: 20, border: '1px solid var(--border)',
                  background: 'var(--surface-2)', color: 'var(--text)', fontSize: 13, fontWeight: 500, cursor: 'pointer',
                }}>
                  {p === 'all' ? t.transactions.allPeriod : t.transactions[p] as string}
                </button>
              ))}
            </div>

            {/* Применить */}
            <div style={{ padding: '0 16px' }}>
              <button onClick={() => {
                const from = toDateStr(pendingStart)
                const to = toDateStr(pendingEnd)
                const label = `${formatBox(pendingStart, lang)} — ${formatBox(pendingEnd, lang)}`
                applyPeriod(from, to, label)
              }} style={{ width: '100%', padding: '14px 0', borderRadius: 14, border: 'none', background: 'var(--accent)', color: '#fff', fontSize: 15, fontWeight: 700, cursor: 'pointer' }}>
                {t.transactions.apply}
              </button>
            </div>
          </div>
        </>
      )}

      {/* ── Шит категорий ── */}
      {catOpen && (
        <>
          <div onClick={() => setCatOpen(false)} style={{ position: 'fixed', inset: 0, background: 'rgba(0,0,0,0.5)', zIndex: 200 }} />
          <div style={{ position: 'fixed', bottom: 0, left: 0, right: 0, zIndex: 201, background: 'var(--surface)', borderRadius: '20px 20px 0 0', maxHeight: '75vh', display: 'flex', flexDirection: 'column', boxShadow: '0 -8px 40px rgba(0,0,0,0.4)', paddingBottom: 'calc(env(safe-area-inset-bottom) + 20px)' }}>
            <div style={{ width: 36, height: 4, borderRadius: 2, background: 'var(--border)', margin: '12px auto 0' }} />
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', padding: '14px 20px 8px' }}>
              <p style={{ fontSize: 17, fontWeight: 700 }}>{t.transactions.filterByCategory}</p>
              {pendingCats.length > 0 && (
                <button onClick={() => setPendingCats([])} style={{ background: 'none', border: 'none', cursor: 'pointer', fontSize: 13, color: 'var(--accent)', fontWeight: 600 }}>{t.transactions.allCategories}</button>
              )}
            </div>
            {/* Поиск */}
            <div style={{ padding: '0 16px 10px' }}>
              <input
                placeholder={t.transactions.searchCategories}
                value={catSearch} onChange={e => setCatSearch(e.target.value)}
                style={{ width: '100%', padding: '11px 14px', borderRadius: 12, border: '1px solid var(--border)', background: 'var(--surface-2)', color: 'var(--text)', fontSize: 14, outline: 'none', boxSizing: 'border-box' } as React.CSSProperties}
              />
            </div>
            {/* Список */}
            <div style={{ overflowY: 'auto', flex: 1, padding: '0 12px' }}>
              {filteredCats.map(cat => {
                const checked = pendingCats.includes(cat)
                const color = CAT_COLORS[cat] || '#6B7280'
                return (
                  <button key={cat} onClick={() => setPendingCats(p => p.includes(cat) ? p.filter(c => c !== cat) : [...p, cat])}
                    style={{ display: 'flex', alignItems: 'center', gap: 14, width: '100%', padding: '12px 8px', border: 'none', background: 'transparent', cursor: 'pointer', borderBottom: '1px solid var(--border)' }}>
                    <div style={{ width: 40, height: 40, borderRadius: '50%', background: color, display: 'flex', alignItems: 'center', justifyContent: 'center', fontSize: 18, flexShrink: 0 }}>
                      {CAT_ICONS[cat] || '📦'}
                    </div>
                    <span style={{ flex: 1, fontSize: 15, fontWeight: 500, color: 'var(--text)', textAlign: 'left' }}>{t.catLabels[cat] || cat}</span>
                    <div style={{ width: 22, height: 22, borderRadius: 5, border: checked ? 'none' : `2px solid var(--accent)`, background: checked ? 'var(--accent)' : 'transparent', display: 'flex', alignItems: 'center', justifyContent: 'center', flexShrink: 0 }}>
                      {checked && <svg width="12" height="12" viewBox="0 0 24 24" fill="none"><path d="M5 12l5 5L20 7" stroke="#fff" strokeWidth="3" strokeLinecap="round" strokeLinejoin="round" /></svg>}
                    </div>
                  </button>
                )
              })}
            </div>
            <div style={{ padding: '12px 16px 0' }}>
              <button onClick={() => { setSelectedCats(pendingCats); setCatOpen(false) }}
                style={{ width: '100%', padding: '14px 0', borderRadius: 14, border: 'none', background: 'var(--accent)', color: '#fff', fontSize: 15, fontWeight: 700, cursor: 'pointer' }}>
                {t.transactions.apply}
              </button>
            </div>
          </div>
        </>
      )}

      {/* ── Action sheet ── */}
      {actionTx && (
        <>
          <div onClick={() => setActionTx(null)} style={{ position: 'fixed', inset: 0, background: 'rgba(0,0,0,0.5)', zIndex: 200 }} />
          <div style={{ position: 'fixed', bottom: 0, left: 0, right: 0, zIndex: 201, background: 'var(--surface)', borderRadius: '20px 20px 0 0', padding: '12px 16px calc(env(safe-area-inset-bottom) + 16px)', boxShadow: '0 -8px 40px rgba(0,0,0,0.3)' }}>
            <div style={{ width: 36, height: 4, borderRadius: 2, background: 'var(--border)', margin: '0 auto 16px' }} />
            <div style={{ display: 'flex', alignItems: 'center', gap: 12, padding: '0 4px 14px', borderBottom: '1px solid var(--border)', marginBottom: 10 }}>
              <div style={{ width: 42, height: 42, borderRadius: 12, background: actionTx.type === 'income' ? 'var(--green-bg)' : 'var(--red-bg)', display: 'flex', alignItems: 'center', justifyContent: 'center', fontSize: 20 }}>
                {actionTx.category ? (CAT_ICONS[actionTx.category] || '📦') : (actionTx.type === 'income' ? '💰' : '💸')}
              </div>
              <div style={{ flex: 1, minWidth: 0 }}>
                <p style={{ fontSize: 14, fontWeight: 600, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
                  {actionTx.description || (actionTx.category ? (t.catLabels[actionTx.category] || actionTx.category) : (actionTx.type === 'income' ? t.transactions.incomeLabel : t.transactions.expenseLabel))}
                </p>
                <p style={{ fontSize: 13, color: actionTx.type === 'income' ? 'var(--green)' : 'var(--red)', fontWeight: 700, marginTop: 2 }}>
                  {actionTx.type === 'income' ? '+' : '-'}{fmt(actionTx.amount)} сум
                </p>
              </div>
            </div>
            <button onClick={() => { setActionTx(null); setEditTx(actionTx); setEditOpen(true) }}
              style={{ width: '100%', padding: '14px 16px', borderRadius: 14, border: 'none', background: 'rgba(91,110,254,0.1)', cursor: 'pointer', display: 'flex', alignItems: 'center', gap: 12, marginBottom: 8 }}>
              <span style={{ fontSize: 18 }}>✏️</span>
              <span style={{ fontSize: 15, fontWeight: 600, color: 'var(--accent)' }}>{t.transactions.edit}</span>
            </button>
            <button onClick={async () => { setActionTx(null); await handleDelete(actionTx.id) }}
              style={{ width: '100%', padding: '14px 16px', borderRadius: 14, border: 'none', background: 'rgba(255,71,87,0.1)', cursor: 'pointer', display: 'flex', alignItems: 'center', gap: 12 }}>
              <span style={{ fontSize: 18 }}>🗑</span>
              <span style={{ fontSize: 15, fontWeight: 600, color: 'var(--red)' }}>{t.transactions.delete}</span>
            </button>
          </div>
        </>
      )}

      {/* ── Report sheet ── */}
      {reportOpen && (
        <>
          <div onClick={() => setReportOpen(false)} style={{ position: 'fixed', inset: 0, background: 'rgba(0,0,0,0.5)', zIndex: 200 }} />
          <div style={{ position: 'fixed', bottom: 0, left: 0, right: 0, zIndex: 201, background: 'var(--surface)', borderRadius: '20px 20px 0 0', padding: '12px 20px calc(env(safe-area-inset-bottom) + 24px)', boxShadow: '0 -8px 40px rgba(0,0,0,0.3)' }}>
            <div style={{ width: 36, height: 4, borderRadius: 2, background: 'var(--border)', margin: '0 auto 18px' }} />
            <p style={{ fontSize: 17, fontWeight: 700, marginBottom: 16 }}>{t.reports.sheetTitle}</p>
            {reportDone ? (
              <div style={{ background: 'rgba(0,212,170,0.1)', border: '1px solid rgba(0,212,170,0.25)', borderRadius: 14, padding: 16, textAlign: 'center' }}>
                <p style={{ fontSize: 15, fontWeight: 600, color: 'var(--green)' }}>{t.reports.sent}</p>
              </div>
            ) : (
              <>
                <div style={{ background: 'var(--surface-2)', borderRadius: 14, marginBottom: 10 }}>
                  {[
                    [t.reports.period, periodLabel],
                    [lang === 'uz' ? 'Tur' : 'Тип', typeFilter === 'income' ? (lang === 'uz' ? 'Kirim' : 'Доходы') : typeFilter === 'expense' ? (lang === 'uz' ? 'Chiqim' : 'Расходы') : (lang === 'uz' ? 'Barchasi' : 'Все')],
                    [t.transactions.filterByCategory, selectedCats.length > 0 ? selectedCats.map(c => t.catLabels[c] || c).join(', ') : (lang === 'uz' ? 'Barchasi' : 'Все')],
                  ].map(([label, val]) => (
                    <div key={label} style={{ padding: '12px 16px', borderBottom: '1px solid var(--border)' }}>
                      <p style={{ fontSize: 12, color: 'var(--text-3)', marginBottom: 2 }}>{label}</p>
                      <p style={{ fontSize: 14, fontWeight: 600 }}>{val}</p>
                    </div>
                  ))}
                  <div style={{ padding: '12px 16px' }}>
                    <p style={{ fontSize: 12, color: 'var(--text-3)', marginBottom: 2 }}>{lang === 'uz' ? 'Operatsiyalar' : 'Операций'}</p>
                    <p style={{ fontSize: 14, fontWeight: 600 }}>{t.transactions.txCount(displayedItems.length)}</p>
                  </div>
                </div>
                {reportError && <p style={{ color: 'var(--red)', fontSize: 13, marginBottom: 10, textAlign: 'center' }}>{reportError}</p>}
                <button
                  disabled={reportSending}
                  onClick={async () => {
                    setReportSending(true); setReportError('')
                    try {
                      await generateTransactionReport({
                        date_from: dateFrom ?? '2000-01-01',
                        date_to: (dateTo ?? todayStr()) + 'T23:59:59',
                        period_label: periodLabel,
                        type_filter: typeFilter !== 'all' ? typeFilter : null,
                        categories: selectedCats.length > 0 ? selectedCats : undefined,
                      })
                      setReportDone(true)
                      setTimeout(() => setReportOpen(false), 2000)
                    } catch { setReportError(t.reports.errSend) }
                    finally { setReportSending(false) }
                  }}
                  style={{ width: '100%', padding: '15px 0', borderRadius: 14, border: 'none', background: reportSending ? 'var(--surface-2)' : 'var(--accent)', color: reportSending ? 'var(--text-3)' : '#fff', fontSize: 15, fontWeight: 700, cursor: reportSending ? 'default' : 'pointer' }}
                >
                  {reportSending ? t.reports.creating : t.reports.createBtn}
                </button>
              </>
            )}
          </div>
        </>
      )}
    </div>
  )
}
