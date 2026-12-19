import { useEffect, useState, useCallback, useRef } from 'react'
import { motion, AnimatePresence } from 'framer-motion'
import { BarChart, Bar, XAxis, YAxis, ResponsiveContainer, Tooltip, Cell, PieChart, Pie } from 'recharts'
import { getDashboard, getMonthlySummary, getGoals, getForecast } from '../api/client'
import { useAppContext } from '../App'
import { translations } from '../i18n'
import type { DashboardData } from '../types'
import Settings from './Settings'

import Goals from './Goals'
import BudgetSettings from './BudgetSettings'
import Credits from './Credits'
import Deposits from './Deposits'
import SavedPayments from './SavedPayments'
import Leaderboard from './Leaderboard'
import Currency from './Currency'
import { getLeaderboard } from '../api/client'
import { useCountUp, getFinLevel } from '../utils/finance'
import { DashboardSkeleton } from '../components/Skeleton'
import { fmtAmount, sortCurrencies } from './debts/format'

const fmt = (n: number) => new Intl.NumberFormat('ru-RU').format(Math.round(n))
const REDUCE_MOTION = '(prefers-reduced-motion: reduce)'

const CAT_ICONS: Record<string, string> = {
  'Еда и рестораны': '🍔', 'Транспорт': '🚗', 'Коммуналка и связь': '💡',
  'Покупки': '🛍', 'Развлечения': '🎭', 'Здоровье': '💊',
  'Образование': '📚', 'Одежда и обувь': '👗', 'Красота и уход': '💅',
  'Спорт': '🏋️', 'Дом и ремонт': '🔨', 'Путешествия': '✈️', 'Прочее': '📦',
  'Зарплата': '💼', 'Фриланс': '💻', 'Подарок': '🎁', 'Инвестиции': '📈',
  'Дал в долг': '🤝', 'Взял в долг': '🤝', 'Долг возвращён': '✅',
  'Долг погашен': '✅', 'Долг выдан': '🤝', 'Долг получен': '🤝', 'Кредит': '🏦',
}
const PIE_COLORS = ['#5B6EFE', '#00D4AA', '#FF4757', '#FFB300', '#FF6B9D', '#26C6DA']

/* Overlay-страница поверх дашборда */
function PageOverlay({ children }: { children: React.ReactNode }) {
  return (
    <motion.div
      initial={{ x: '100%' }} animate={{ x: 0 }} exit={{ x: '100%' }}
      transition={{ type: 'spring', damping: 30, stiffness: 300 }}
      style={{ position: 'fixed', inset: 0, background: 'var(--bg)', zIndex: 110, overflowY: 'auto' }}
    >
      {children}
    </motion.div>
  )
}

export default function Dashboard() {
  const { lang, theme, refreshKey } = useAppContext()
  const t = translations[lang]
  const MONTHS = t.months
  const MONTHS_SHORT = t.monthsShort

  const now = new Date()
  const [year, setYear]   = useState(now.getFullYear())
  const [month, setMonth] = useState(now.getMonth() + 1)
  const [data, setData]   = useState<DashboardData | null>(null)
  const [loading, setLoading]         = useState(true)
  const [error, setError]             = useState(false)
  const [hideBalance, setHideBalance] = useState(false)
  const [chartData, setChartData]     = useState<any[]>([])
  const [pieActive, setPieActive]     = useState<number | null>(null)

  const [showSettings, setShowSettings]       = useState(false)

  const [showGoals, setShowGoals] = useState(false)
  const [showBudgets, setShowBudgets] = useState(false)
  const [showCredits, setShowCredits] = useState(false)
  const [showDeposits, setShowDeposits] = useState(false)
  const [showSavedPayments, setShowSavedPayments] = useState(false)
  const [showLeaderboard, setShowLeaderboard] = useState(false)
  const [showCurrency, setShowCurrency] = useState(false)
  const [myRank, setMyRank] = useState<number | null>(null)
  const [myScore, setMyScore] = useState<number | null>(null)
  const [activeGoals, setActiveGoals] = useState<any[]>([])
  const [forecast, setForecast] = useState<any>(null)
  const modulesRef = useRef<HTMLDivElement>(null)
  // «уменьшить движение» — волна карточки баланса стоит; настройку сменили при открытой главной — сразу
  const [waveStill, setWaveStill] = useState(() => window.matchMedia(REDUCE_MOTION).matches)
  useEffect(() => {
    const media = window.matchMedia(REDUCE_MOTION)
    const onChange = () => setWaveStill(media.matches)
    media.addEventListener('change', onChange)
    return () => media.removeEventListener('change', onChange)
  }, [])

  const isCurrentMonth = year === now.getFullYear() && month === now.getMonth() + 1

  const loadDashboard = useCallback(() => {
    setLoading(true); setError(false)
    getDashboard(year, month)
      .then(setData)
      .catch(() => setError(true))
      .finally(() => setLoading(false))
  }, [year, month]) // eslint-disable-line

  useEffect(() => { loadDashboard() }, [year, month]) // eslint-disable-line
  useEffect(() => { loadDashboard() }, [refreshKey]) // eslint-disable-line

  useEffect(() => {
    const onVisible = () => { if (document.visibilityState === 'visible') loadDashboard() }
    document.addEventListener('visibilitychange', onVisible)
    return () => document.removeEventListener('visibilitychange', onVisible)
  }, [year, month]) // eslint-disable-line

  // 6 месяцев для бар-чарта
  useEffect(() => {
    const n = new Date()
    const promises = Array.from({ length: 6 }, (_, i) => {
      const d = new Date(n.getFullYear(), n.getMonth() - 5 + i, 1)
      return getMonthlySummary(d.getFullYear(), d.getMonth() + 1).then((res: any) => ({
        name: MONTHS_SHORT[d.getMonth() + 1],
        income:  res.summary?.income?.UZS  || 0,
        expense: res.summary?.expense?.UZS || 0,
      }))
    })
    Promise.all(promises).then(setChartData).catch(() => {})
  }, []) // eslint-disable-line


  // Активные цели
  useEffect(() => {
    getGoals().then((gs: any[]) => setActiveGoals(gs.filter((g: any) => g.pct < 100))).catch(() => {})
  }, [refreshKey]) // eslint-disable-line

  // Мой ранг для бейджа в шапке
  useEffect(() => {
    getLeaderboard('month').then((d: any) => {
      if (d?.me) { setMyRank(d.me.rank); setMyScore(d.me.score) }
    }).catch(() => {})
  }, []) // eslint-disable-line

  // Прогноз расходов
  useEffect(() => {
    getForecast().then(setForecast).catch(() => {})
  }, [refreshKey]) // eslint-disable-line

  // Авто-прокрутка модулей (запускается когда data загрузилась и ref прикреплён)
  useEffect(() => {
    const el = modulesRef.current
    if (!el) return
    // система просит уменьшить движение — лента сама не едет, листать рукой можно; matches живой: смену настройки
    // лента видит без перезагрузки
    const reduceMotion = window.matchMedia('(prefers-reduced-motion: reduce)')
    let paused = false
    let raf: number
    let lastTime = 0
    let acc = 0

    const tick = (time: number) => {
      if (!paused && !reduceMotion.matches && lastTime) {
        acc += (time - lastTime) * 0.025 // 25px/sec
        const steps = Math.floor(acc)
        if (steps > 0) {
          acc -= steps
          const maxScroll = el.scrollWidth - el.clientWidth
          if (maxScroll > 0) {
            if (el.scrollLeft >= maxScroll - 1) {
              el.scrollLeft = 0
              acc = 0
            } else {
              el.scrollLeft += steps
            }
          }
        }
      }
      lastTime = time
      raf = requestAnimationFrame(tick)
    }
    raf = requestAnimationFrame(tick)

    const pause = () => { paused = true }
    const resume = () => { setTimeout(() => { paused = false }, 5000) }
    el.addEventListener('touchstart', pause, { passive: true })
    el.addEventListener('touchend', resume, { passive: true })
    el.addEventListener('mousedown', pause)
    el.addEventListener('mouseup', resume)

    return () => {
      cancelAnimationFrame(raf)
      el.removeEventListener('touchstart', pause)
      el.removeEventListener('touchend', resume)
      el.removeEventListener('mousedown', pause)
      el.removeEventListener('mouseup', resume)
    }
  }, [data]) // eslint-disable-line

  const prevMonth = () => {
    if (month === 1) { setYear(y => y - 1); setMonth(12) }
    else setMonth(m => m - 1)
  }
  const nextMonth = () => {
    if (isCurrentMonth) return
    if (month === 12) { setYear(y => y + 1); setMonth(1) }
    else setMonth(m => m + 1)
  }

  const tgUser = (window as any).Telegram?.WebApp?.initDataUnsafe?.user

  // Вычисляем значения ДО хуков (нужны даже при loading)
  const income  = data ? Object.values(data.summary.income  as Record<string,number>).reduce((a, b) => a + b, 0) : 0
  const expense = data ? Object.values(data.summary.expense as Record<string,number>).reduce((a, b) => a + b, 0) : 0
  const balance = income - expense

  // CountUp хуки — ОБЯЗАТЕЛЬНО до любых return
  const animBalance = useCountUp(Math.abs(balance), 1200, !loading && !!data)
  const animIncome  = useCountUp(income,  1000, !loading && !!data)
  const animExpense = useCountUp(expense, 1100, !loading && !!data)

  // Финансовый уровень
  const finLevel = myScore !== null ? getFinLevel(myScore) : null

  if (loading) return <DashboardSkeleton />

  if (error || !data) return (
    <div style={{ textAlign: 'center', paddingTop: 120 }}>
      <div style={{ fontSize: 52, marginBottom: 16 }}>⚠️</div>
      <p style={{ fontSize: 17, fontWeight: 600, marginBottom: 8 }}>{t.dashboard.noConnection}</p>
      <p style={{ fontSize: 13, color: 'var(--text-2)' }}>{t.dashboard.checkServer}</p>
    </div>
  )

  const savingsRate = income > 0 ? Math.round((balance / income) * 100) : 0

  // Health Score
  const i_owe = data.debts.i_owe
  let score = 0
  if (savingsRate >= 30) score += 35
  else if (savingsRate >= 20) score += 25
  else if (savingsRate >= 10) score += 15
  else if (savingsRate >= 0) score += 5
  if (i_owe === 0) score += 20
  else if (i_owe < income * 0.1) score += 10
  if (income > 0) score += 20
  if (expense <= income * 0.7) score += 25
  else if (expense <= income) score += 15
  const scoreColor = score >= 70 ? '#00D4AA' : score >= 40 ? '#FFB300' : '#FF4757'

  const pieData = data!.top_categories
    .filter(c => c.total > 0)
    .map((c, i) => ({
      name:  c.category || 'Прочее',
      value: c.total,
      color: PIE_COLORS[i % PIE_COLORS.length],
      pct:   expense > 0 ? Math.round((c.total / expense) * 100) : 0,
    }))

  const catLabel = (name: string) => t.catLabels[name] || name

  return (
    <>
      <AnimatePresence>
        {showSettings && (
          <PageOverlay>
            <Settings onBack={() => setShowSettings(false)} />
          </PageOverlay>
        )}

        {showGoals && (
          <PageOverlay>
            <Goals onBack={() => setShowGoals(false)} />
          </PageOverlay>
        )}
        {showBudgets && (
          <PageOverlay>
            <BudgetSettings onBack={() => setShowBudgets(false)} />
          </PageOverlay>
        )}
        {showCredits && (
          <PageOverlay>
            <Credits onBack={() => setShowCredits(false)} />
          </PageOverlay>
        )}
        {showDeposits && (
          <PageOverlay>
            <Deposits onBack={() => setShowDeposits(false)} />
          </PageOverlay>
        )}
        {showSavedPayments && (
          <PageOverlay>
            <SavedPayments onBack={() => setShowSavedPayments(false)} />
          </PageOverlay>
        )}
        {showLeaderboard && (
          <PageOverlay>
            <Leaderboard onBack={() => setShowLeaderboard(false)} />
          </PageOverlay>
        )}
        {showCurrency && (
          <PageOverlay>
            <Currency onBack={() => setShowCurrency(false)} />
          </PageOverlay>
        )}
      </AnimatePresence>

      <div style={{ paddingBottom: 16 }}>
        {/* заголовок страницы для экранного диктора: на экране его нет, дальше блоки — h2 (как .sr-only прототипа) */}
        <h1 style={{ position: 'absolute', width: 1, height: 1, overflow: 'hidden', clip: 'rect(0 0 0 0)', whiteSpace: 'nowrap', margin: 0 }}>{t.nav.dashboard}</h1>
        {/* ── Шапка ── */}
        <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', padding: 'calc(var(--safe-top, 0px) + 16px) 16px 12px', gap: 10 }}>

          {/* Левая часть — аватар + имя */}
          <div style={{ display: 'flex', alignItems: 'center', gap: 10, flex: 1, minWidth: 0 }}>
            <div style={{
              width: 40, height: 40, borderRadius: '50%', flexShrink: 0,
              background: 'linear-gradient(135deg, #5B6EFE, #7C8FFE)',
              display: 'flex', alignItems: 'center', justifyContent: 'center',
              fontSize: 17, fontWeight: 700, color: '#fff',
            }}>
              {tgUser?.first_name?.[0]?.toUpperCase() || 'U'}
            </div>
            <div style={{ minWidth: 0 }}>
              <p style={{ fontSize: 15, fontWeight: 700, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
                {tgUser?.first_name ? `${tgUser.first_name}${tgUser.last_name ? ' ' + tgUser.last_name : ''}` : 'Finance AI'}
              </p>
              <p style={{ fontSize: 11, color: 'var(--text-3)' }}>Finance AI Bot</p>
            </div>
          </div>

          {/* Центр — кнопка рейтинга */}
          <motion.button
            onClick={() => setShowLeaderboard(true)}
            whileTap={{ scale: 0.93 }}
            initial={{ opacity: 0, y: -6 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ delay: 0.4, duration: 0.35 }}
            style={{
              display: 'flex', alignItems: 'center', gap: 7,
              padding: '7px 12px 7px 10px',
              borderRadius: 20, cursor: 'pointer',
              background: 'linear-gradient(135deg, rgba(239,159,39,0.18), rgba(186,117,23,0.1))',
              border: '1px solid rgba(239,159,39,0.35)',
              flexShrink: 0,
            }}
          >
            {/* Трофей */}
            <div style={{
              width: 28, height: 28, borderRadius: '50%',
              background: 'linear-gradient(135deg, #EF9F27, #BA7517)',
              display: 'flex', alignItems: 'center', justifyContent: 'center',
              fontSize: 14, flexShrink: 0,
            }}>
              🏆
            </div>
            <div style={{ textAlign: 'left' }}>
              <p style={{ fontSize: 10, color: 'rgba(239,159,39,0.7)', lineHeight: 1.2 }}>Рейтинг</p>
              <p style={{ fontSize: 13, fontWeight: 800, color: '#EF9F27', lineHeight: 1.2 }}>
                {myRank ? (myRank <= 3 ? ['🥇','🥈','🥉'][myRank-1] : `#${myRank}`) : '...'}
              </p>
            </div>
            {myScore !== null && (
              <div style={{
                borderLeft: '1px solid rgba(239,159,39,0.25)',
                paddingLeft: 8, marginLeft: 2,
              }}>
                <p style={{ fontSize: 9, color: 'rgba(239,159,39,0.6)', lineHeight: 1.2 }}>Баллы</p>
                <p style={{ fontSize: 13, fontWeight: 800, color: '#EF9F27', lineHeight: 1.2 }}>{myScore}</p>
              </div>
            )}
          </motion.button>

          {/* Правая часть — настройки */}
          <button
            onClick={() => setShowSettings(true)}
            style={{ background: 'var(--surface)', border: '1px solid var(--border)', borderRadius: 12, width: 38, height: 38, flexShrink: 0, display: 'flex', alignItems: 'center', justifyContent: 'center', cursor: 'pointer' }}
          >
            <svg width="18" height="18" viewBox="0 0 24 24" fill="none">
              <circle cx="12" cy="12" r="3" stroke="var(--text-3)" strokeWidth="2"/>
              <path d="M12 2v2m0 16v2M4.22 4.22l1.42 1.42m12.72 12.72 1.42 1.42M2 12h2m16 0h2M4.22 19.78l1.42-1.42M18.36 5.64l1.42-1.42" stroke="var(--text-3)" strokeWidth="2" strokeLinecap="round"/>
            </svg>
          </button>
        </div>

        {/* ── Карточка баланса ── */}
        <motion.div
          initial={{ opacity: 0, y: 16 }} animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.4, ease: [0.25, 0.46, 0.45, 0.94] as [number,number,number,number] }}
          style={{ margin: '0 16px 12px', borderRadius: 22, overflow: 'hidden' }}
        >
          <div style={{
            background: 'linear-gradient(135deg, #0D1B4B 0%, #1A1060 50%, #0D3B6B 100%)',
            padding: '22px 20px', position: 'relative', overflow: 'hidden',
          }}>
            <div style={{ position: 'absolute', top: -40, right: -40, width: 180, height: 180, borderRadius: '50%', background: 'radial-gradient(circle, rgba(91,110,254,0.25) 0%, transparent 70%)', pointerEvents: 'none' }} />
            <div style={{ position: 'absolute', bottom: -30, left: -20, width: 140, height: 140, borderRadius: '50%', background: 'radial-gradient(circle, rgba(0,212,170,0.15) 0%, transparent 70%)', pointerEvents: 'none' }} />
            {/* Живая волна */}
            <div data-wave style={{ position: 'absolute', bottom: 0, left: 0, right: 0, height: 40, pointerEvents: 'none', opacity: 0.18, overflow: 'hidden', borderRadius: '0 0 22px 22px' }}>
              <svg viewBox="0 0 400 40" preserveAspectRatio="none" style={{ width: '100%', height: '100%' }}>
                {/* «уменьшить движение» — волна стоит: без <animate>, у пути первый кадр */}
                <path d="M0,20 C100,0 200,40 300,20 S400,0 400,20 L400,40 L0,40 Z" fill={balance >= 0 ? '#00D4AA' : '#FF4757'}>
                  {!waveStill && <animate attributeName="d"
                    dur="3s" repeatCount="indefinite"
                    values="M0,20 C100,0 200,40 300,20 S400,0 400,20 L400,40 L0,40 Z;
                            M0,20 C100,40 200,0 300,20 S400,40 400,20 L400,40 L0,40 Z;
                            M0,20 C100,0 200,40 300,20 S400,0 400,20 L400,40 L0,40 Z"/>}
                </path>
              </svg>
            </div>

            <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', marginBottom: 16, position: 'relative' }}>
              <button onClick={prevMonth} style={{ background: 'rgba(255,255,255,0.1)', border: 'none', borderRadius: 8, padding: '4px 10px', cursor: 'pointer', color: '#fff', fontSize: 18 }}>‹</button>
              <p style={{ fontSize: 13, color: 'rgba(255,255,255,0.6)', fontWeight: 500 }}>{MONTHS[month]} {year}</p>
              <button onClick={nextMonth} disabled={isCurrentMonth} style={{
                background: isCurrentMonth ? 'rgba(255,255,255,0.04)' : 'rgba(255,255,255,0.1)',
                border: 'none', borderRadius: 8, padding: '4px 10px',
                cursor: isCurrentMonth ? 'default' : 'pointer',
                color: isCurrentMonth ? 'rgba(255,255,255,0.2)' : '#fff', fontSize: 18,
              }}>›</button>
            </div>

            <div style={{ display: 'flex', alignItems: 'center', gap: 12, marginBottom: 4 }}>
              <p style={{ fontSize: 12, color: 'rgba(255,255,255,0.45)', letterSpacing: 0.5 }}>{t.dashboard.monthBalance}</p>
              <button onClick={() => setHideBalance(h => !h)} style={{ background: 'none', border: 'none', cursor: 'pointer', padding: 0, opacity: 0.5 }}>
                {hideBalance
                  ? <svg width="16" height="16" viewBox="0 0 24 24" fill="none"><path d="M3 3l18 18M10.5 10.5A3 3 0 0013.5 13.5M6.5 6.5C4.5 8 3 10 3 12s4 7 9 7 7-1.5 8.5-3.5" stroke="#fff" strokeWidth="2" strokeLinecap="round" /><path d="M9 4.5C9.9 4.2 11 4 12 4c5 0 9 4 9 8 0 .9-.2 1.8-.5 2.6" stroke="#fff" strokeWidth="2" strokeLinecap="round" /></svg>
                  : <svg width="16" height="16" viewBox="0 0 24 24" fill="none"><path d="M1 12s4-7 11-7 11 7 11 7-4 7-11 7S1 12 1 12z" stroke="#fff" strokeWidth="2" /><circle cx="12" cy="12" r="3" stroke="#fff" strokeWidth="2" /></svg>
                }
              </button>
            </div>

            {hideBalance
              ? <p style={{ fontSize: 36, fontWeight: 800, color: '#fff', letterSpacing: -1, marginBottom: 16 }}>••••••</p>
              : <p style={{ fontSize: 36, fontWeight: 800, letterSpacing: -1, marginBottom: 16, color: balance >= 0 ? '#00D4AA' : '#FF4757' }}>
                  {balance >= 0 ? '+' : '-'}{fmt(animBalance)} <span style={{ fontSize: 16, fontWeight: 400, color: 'rgba(255,255,255,0.35)' }}>UZS</span>
                </p>
            }

            <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr 1fr', gap: 8 }}>
              <div style={{ background: 'rgba(0,212,170,0.1)', border: '1px solid rgba(0,212,170,0.2)', borderRadius: 12, padding: '10px 10px 8px' }}>
                <p style={{ fontSize: 10, color: 'rgba(0,212,170,0.7)', marginBottom: 4 }}>↑ {t.dashboard.income}</p>
                <p style={{ fontSize: 14, fontWeight: 700, color: '#00D4AA' }}>{hideBalance ? '••••' : fmt(animIncome)}</p>
              </div>
              <div style={{ background: 'rgba(255,71,87,0.1)', border: '1px solid rgba(255,71,87,0.2)', borderRadius: 12, padding: '10px 10px 8px' }}>
                <p style={{ fontSize: 10, color: 'rgba(255,71,87,0.7)', marginBottom: 4 }}>↓ {t.dashboard.expense}</p>
                <p style={{ fontSize: 14, fontWeight: 700, color: '#FF4757' }}>{hideBalance ? '••••' : fmt(animExpense)}</p>
              </div>
              <div style={{ background: 'rgba(91,110,254,0.1)', border: '1px solid rgba(91,110,254,0.2)', borderRadius: 12, padding: '10px 10px 8px' }}>
                <p style={{ fontSize: 10, color: 'rgba(91,110,254,0.7)', marginBottom: 4 }}>💾 {t.dashboard.savings}</p>
                <p style={{ fontSize: 14, fontWeight: 700, color: '#7C8FFE' }}>{savingsRate}%</p>
              </div>
            </div>
          </div>
        </motion.div>

        {/* ── Модули (горизонтальный скролл) ── */}
        <div ref={modulesRef} data-modules style={{ overflowX: 'auto', scrollbarWidth: 'none', padding: '0 16px 2px', marginBottom: 12 } as React.CSSProperties}>
          <div style={{ display: 'flex', gap: 10, width: 'max-content' }}>
            <button onClick={() => setShowGoals(true)} style={{
              width: 140, padding: '14px', borderRadius: 18, cursor: 'pointer', textAlign: 'left',
              background: 'linear-gradient(135deg, rgba(91,110,254,0.12), rgba(91,110,254,0.04))',
              border: '1px solid rgba(91,110,254,0.2)', display: 'flex', flexDirection: 'column', gap: 6,
            }}>
              <span style={{ fontSize: 26 }}>🎯</span>
              <p style={{ fontSize: 13, fontWeight: 700, color: 'var(--text)' }}>{t.goals.title}</p>
              <p style={{ fontSize: 11, color: 'var(--text-3)', marginTop: 2 }}>
                {activeGoals.length > 0 ? `${activeGoals.length} ${t.dashboard.active}` : t.goals.empty}
              </p>
            </button>
            <button onClick={() => setShowBudgets(true)} style={{
              width: 140, padding: '14px', borderRadius: 18, cursor: 'pointer', textAlign: 'left',
              background: 'linear-gradient(135deg, rgba(0,212,170,0.12), rgba(0,212,170,0.04))',
              border: '1px solid rgba(0,212,170,0.2)', display: 'flex', flexDirection: 'column', gap: 6,
            }}>
              <span style={{ fontSize: 26 }}>💰</span>
              <p style={{ fontSize: 13, fontWeight: 700, color: 'var(--text)' }}>{t.budgets.title}</p>
              <p style={{ fontSize: 11, color: 'var(--text-3)', marginTop: 2 }}>{t.budgets.hint}</p>
            </button>
            <button onClick={() => setShowCredits(true)} style={{
              width: 140, padding: '14px', borderRadius: 18, cursor: 'pointer', textAlign: 'left',
              background: 'linear-gradient(135deg, rgba(255,71,87,0.1), rgba(91,110,254,0.06))',
              border: '1px solid rgba(255,71,87,0.15)', display: 'flex', flexDirection: 'column', gap: 6,
            }}>
              <span style={{ fontSize: 26 }}>🏦</span>
              <p style={{ fontSize: 13, fontWeight: 700, color: 'var(--text)' }}>{t.dashboard.creditsModule}</p>
              <p style={{ fontSize: 11, color: 'var(--text-3)', marginTop: 2 }}>
                {data && data.credits.count > 0 ? `${data.credits.count} ${t.dashboard.active}` : t.dashboard.creditsModuleHint}
              </p>
            </button>
            <button onClick={() => setShowDeposits(true)} style={{
              width: 140, padding: '14px', borderRadius: 18, cursor: 'pointer', textAlign: 'left',
              background: 'linear-gradient(135deg, rgba(0,212,170,0.1), rgba(0,180,148,0.04))',
              border: '1px solid rgba(0,212,170,0.2)', display: 'flex', flexDirection: 'column', gap: 6,
            }}>
              <span style={{ fontSize: 26 }}>💎</span>
              <p style={{ fontSize: 13, fontWeight: 700, color: 'var(--text)' }}>{t.dashboard.depositsModule}</p>
              <p style={{ fontSize: 11, color: 'var(--text-3)', marginTop: 2 }}>{t.dashboard.depositsModuleHint}</p>
            </button>
            <button onClick={() => setShowSavedPayments(true)} style={{
              width: 140, padding: '14px', borderRadius: 18, cursor: 'pointer', textAlign: 'left',
              background: 'linear-gradient(135deg, rgba(255,179,0,0.12), rgba(255,179,0,0.04))',
              border: '1px solid rgba(255,179,0,0.25)', display: 'flex', flexDirection: 'column', gap: 6,
            }}>
              <span style={{ fontSize: 26 }}>💳</span>
              <p style={{ fontSize: 13, fontWeight: 700, color: 'var(--text)' }}>{t.dashboard.savedPaymentsModule}</p>
              <p style={{ fontSize: 11, color: 'var(--text-3)', marginTop: 2 }}>{t.dashboard.savedPaymentsModuleHint}</p>
            </button>
            <button onClick={() => setShowCurrency(true)} style={{
              width: 140, padding: '14px', borderRadius: 18, cursor: 'pointer', textAlign: 'left',
              background: 'linear-gradient(135deg, rgba(0,212,170,0.15), rgba(0,180,148,0.05))',
              border: '1px solid rgba(0,212,170,0.3)', display: 'flex', flexDirection: 'column', gap: 6,
            }}>
              <span style={{ fontSize: 26 }}>💱</span>
              <p style={{ fontSize: 13, fontWeight: 700, color: 'var(--text)' }}>Курсы валют</p>
              <p style={{ fontSize: 11, color: 'var(--text-3)', marginTop: 2 }}>ЦБ РУз · USD EUR RUB</p>
            </button>
          </div>
        </div>

        <div style={{ padding: '0 16px' }}>

          {/* ── Финансовый уровень ── */}
          {finLevel && (
            <motion.div
              initial={{ opacity: 0, y: 14 }} animate={{ opacity: 1, y: 0 }}
              transition={{ delay: 0.03, duration: 0.4 }}
              onClick={() => setShowLeaderboard(true)}
              style={{ background: 'var(--surface)', borderRadius: 20, border: `1px solid ${finLevel.color}44`, padding: '14px 18px', marginBottom: 12, cursor: 'pointer' }}
            >
              <div style={{ display: 'flex', alignItems: 'center', gap: 12 }}>
                <div style={{ width: 48, height: 48, borderRadius: 14, background: `${finLevel.color}22`, display: 'flex', alignItems: 'center', justifyContent: 'center', fontSize: 26, flexShrink: 0 }}>
                  {finLevel.emoji}
                </div>
                <div style={{ flex: 1, minWidth: 0 }}>
                  <div style={{ display: 'flex', alignItems: 'center', gap: 8, marginBottom: 4 }}>
                    <p style={{ fontSize: 14, fontWeight: 700 }}>{finLevel.title}</p>
                    <span style={{ fontSize: 10, fontWeight: 700, background: `${finLevel.color}22`, color: finLevel.color, padding: '2px 8px', borderRadius: 10 }}>Ур. {finLevel.level}</span>
                  </div>
                  <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                    <div style={{ flex: 1, height: 5, background: 'var(--surface-2)', borderRadius: 3, overflow: 'hidden' }}>
                      <motion.div
                        initial={{ width: 0 }}
                        animate={{ width: `${((myScore! - (finLevel.level - 1) * 10) / 10) * 100}%` }}
                        transition={{ duration: 1, delay: 0.5 }}
                        style={{ height: '100%', background: finLevel.color, borderRadius: 3 }}
                      />
                    </div>
                    <span style={{ fontSize: 10, color: 'var(--text-3)', flexShrink: 0 }}>{myScore} / {finLevel.next} б</span>
                  </div>
                </div>
                <svg width="16" height="16" viewBox="0 0 24 24" fill="none" style={{ flexShrink: 0, opacity: 0.4 }}>
                  <path d="M9 18l6-6-6-6" stroke="var(--text)" strokeWidth="2" strokeLinecap="round"/>
                </svg>
              </div>
            </motion.div>
          )}

          {/* ── Health Score ── */}
          {income > 0 && (
            <motion.div
              initial={{ opacity: 0, y: 14 }} animate={{ opacity: 1, y: 0 }}
              transition={{ delay: 0.05, duration: 0.4, ease: [0.25, 0.46, 0.45, 0.94] as [number,number,number,number] }}
              style={{ background: 'var(--surface)', borderRadius: 20, border: `1px solid ${scoreColor}33`, padding: 18, marginBottom: 12 }}
            >
              <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between' }}>
                <div>
                  <p style={{ fontSize: 14, fontWeight: 700, marginBottom: 4 }}>{t.dashboard.healthScore}</p>
                  <p style={{ fontSize: 11, color: 'var(--text-3)' }}>{t.dashboard.healthHint(score)}</p>
                </div>
                <div style={{ position: 'relative', width: 64, height: 64 }}>
                  <svg width="64" height="64" viewBox="0 0 64 64">
                    <circle cx="32" cy="32" r="26" fill="none" stroke="rgba(255,255,255,0.06)" strokeWidth="6" />
                    <circle cx="32" cy="32" r="26" fill="none" stroke={scoreColor} strokeWidth="6"
                      strokeDasharray={`${2 * Math.PI * 26}`}
                      strokeDashoffset={`${2 * Math.PI * 26 * (1 - score / 100)}`}
                      strokeLinecap="round"
                      transform="rotate(-90 32 32)"
                      style={{ transition: 'stroke-dashoffset 1s ease' }}
                    />
                  </svg>
                  <div style={{ position: 'absolute', inset: 0, display: 'flex', alignItems: 'center', justifyContent: 'center' }}>
                    <p style={{ fontSize: 16, fontWeight: 800, color: scoreColor }}>{score}</p>
                  </div>
                </div>
              </div>
            </motion.div>
          )}

          {/* ── Прогноз расходов ── */}
          {forecast && forecast.days_elapsed > 2 && forecast.spent_so_far > 0 && (
            <motion.div
              initial={{ opacity: 0, y: 14 }} animate={{ opacity: 1, y: 0 }}
              transition={{ delay: 0.08, duration: 0.4, ease: [0.25, 0.46, 0.45, 0.94] as [number,number,number,number] }}
              style={{ background: 'var(--surface)', borderRadius: 20, border: '1px solid var(--border)', padding: 18, marginBottom: 12 }}
            >
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start' }}>
                <div style={{ flex: 1 }}>
                  <p style={{ fontSize: 14, fontWeight: 700, marginBottom: 4 }}>{t.forecast.title}</p>
                  <p style={{ fontSize: 26, fontWeight: 800, color: 'var(--red)', letterSpacing: -0.5, marginBottom: 2 }}>
                    {fmt(forecast.projected_total)} <span style={{ fontSize: 13, fontWeight: 400, color: 'var(--text-3)' }}>UZS</span>
                  </p>
                  <p style={{ fontSize: 11, color: 'var(--text-3)' }}>{t.forecast.projectedTotal}</p>
                </div>
                <div style={{ textAlign: 'right', flexShrink: 0, marginLeft: 12 }}>
                  {forecast.diff_pct !== null && (
                    <div style={{
                      display: 'inline-flex', alignItems: 'center', gap: 4,
                      padding: '4px 10px', borderRadius: 20,
                      background: forecast.diff_pct > 0 ? 'rgba(255,71,87,0.1)' : 'rgba(0,212,170,0.1)',
                      border: `1px solid ${forecast.diff_pct > 0 ? 'rgba(255,71,87,0.2)' : 'rgba(0,212,170,0.2)'}`,
                    }}>
                      <span style={{ fontSize: 13 }}>{forecast.diff_pct > 0 ? '↑' : '↓'}</span>
                      <span style={{ fontSize: 13, fontWeight: 700, color: forecast.diff_pct > 0 ? 'var(--red)' : 'var(--green)' }}>
                        {Math.abs(forecast.diff_pct)}%
                      </span>
                    </div>
                  )}
                  <p style={{ fontSize: 10, color: 'var(--text-3)', marginTop: 4 }}>{t.forecast.vsLastMonth}</p>
                </div>
              </div>
              <div style={{ marginTop: 12 }}>
                <div style={{ display: 'flex', justifyContent: 'space-between', marginBottom: 6 }}>
                  <span style={{ fontSize: 11, color: 'var(--text-3)' }}>{fmt(forecast.spent_so_far)} UZS</span>
                  <span style={{ fontSize: 11, color: 'var(--text-3)' }}>{forecast.days_elapsed}/{forecast.days_total} {lang === 'uz' ? 'kun' : 'дн.'}</span>
                </div>
                <div style={{ height: 4, background: 'var(--surface-2)', borderRadius: 4 }}>
                  <motion.div
                    initial={{ width: 0 }}
                    animate={{ width: `${Math.min(100, Math.round(forecast.days_elapsed / forecast.days_total * 100))}%` }}
                    transition={{ duration: 0.8 }}
                    style={{ height: 4, borderRadius: 4, background: 'linear-gradient(90deg, var(--accent), var(--red))' }}
                  />
                </div>
              </div>
            </motion.div>
          )}

          {/* ── График за 6 месяцев ── */}
          {chartData.length > 0 && (
            <motion.div
              initial={{ opacity: 0, y: 14 }} animate={{ opacity: 1, y: 0 }}
              transition={{ delay: 0.1, duration: 0.4, ease: [0.25, 0.46, 0.45, 0.94] as [number,number,number,number] }}
              style={{ background: 'var(--surface)', borderRadius: 20, border: '1px solid var(--border)', padding: '18px 16px 12px', marginBottom: 12 }}
            >
              <p style={{ fontSize: 14, fontWeight: 700, marginBottom: 16 }}>{t.dashboard.stats6m}</p>
              <ResponsiveContainer width="100%" height={130}>
                <BarChart data={chartData} barGap={4} barCategoryGap="25%">
                  <XAxis dataKey="name" axisLine={false} tickLine={false} tick={{ fill: theme === 'light' ? 'rgba(0,0,0,0.4)' : 'rgba(255,255,255,0.35)', fontSize: 11 }} />
                  <YAxis hide />
                  <Tooltip
                    contentStyle={{ background: theme === 'light' ? '#fff' : '#1A2236', border: `1px solid ${theme === 'light' ? 'rgba(0,0,0,0.1)' : 'rgba(255,255,255,0.15)'}`, borderRadius: 10, fontSize: 12, color: theme === 'light' ? '#0D1117' : '#fff' }}
                    itemStyle={{ color: theme === 'light' ? '#0D1117' : '#fff' }}
                    labelStyle={{ color: theme === 'light' ? '#0D1117' : 'rgba(255,255,255,0.6)', fontWeight: 600 }}
                    formatter={(v: unknown, name) => [fmt(v as number) + ' UZS', name === 'income' ? t.dashboard.income : t.dashboard.expense]}
                    cursor={{ fill: theme === 'light' ? 'rgba(0,0,0,0.04)' : 'rgba(255,255,255,0.04)' }}
                  />
                  <Bar dataKey="income"  radius={[4,4,0,0]}>
                    {chartData.map((_, i) => <Cell key={i} fill="#00D4AA" fillOpacity={0.8} />)}
                  </Bar>
                  <Bar dataKey="expense" radius={[4,4,0,0]}>
                    {chartData.map((_, i) => <Cell key={i} fill="#FF4757" fillOpacity={0.7} />)}
                  </Bar>
                </BarChart>
              </ResponsiveContainer>
              <div style={{ display: 'flex', gap: 16, justifyContent: 'center' }}>
                <div style={{ display: 'flex', alignItems: 'center', gap: 5 }}>
                  <div style={{ width: 8, height: 8, borderRadius: 2, background: '#00D4AA' }} />
                  <span style={{ fontSize: 11, color: 'var(--text-3)' }}>{t.dashboard.income}</span>
                </div>
                <div style={{ display: 'flex', alignItems: 'center', gap: 5 }}>
                  <div style={{ width: 8, height: 8, borderRadius: 2, background: '#FF4757' }} />
                  <span style={{ fontSize: 11, color: 'var(--text-3)' }}>{t.dashboard.expense}</span>
                </div>
              </div>
            </motion.div>
          )}

          {/* ── Круговая диаграмма расходов ── */}
          {pieData.length > 0 && expense > 0 && (
            <motion.div
              initial={{ opacity: 0, y: 14 }} animate={{ opacity: 1, y: 0 }}
              transition={{ delay: 0.15, duration: 0.4, ease: [0.25, 0.46, 0.45, 0.94] as [number,number,number,number] }}
              style={{ background: 'var(--surface)', borderRadius: 20, border: '1px solid var(--border)', padding: '18px', marginBottom: 12 }}
            >
              <p style={{ fontSize: 14, fontWeight: 700, marginBottom: 16 }}>{t.dashboard.topExpenses}</p>

              <div style={{ display: 'flex', alignItems: 'center', gap: 12 }}>
                <div style={{ position: 'relative', flexShrink: 0 }}>
                  <PieChart width={160} height={160}>
                    <Pie
                      data={pieData} cx={75} cy={75}
                      innerRadius={48} outerRadius={72} paddingAngle={3} dataKey="value"
                      onMouseEnter={(_: any, i: number) => setPieActive(i)}
                      onMouseLeave={() => setPieActive(null)}
                    >
                      {pieData.map((entry, i) => (
                        <Cell key={i} fill={entry.color} fillOpacity={pieActive === null || pieActive === i ? 1 : 0.35} stroke="none" />
                      ))}
                    </Pie>
                    <Tooltip
                      contentStyle={{ background: theme === 'light' ? '#fff' : '#1A2236', border: `1px solid ${theme === 'light' ? 'rgba(0,0,0,0.1)' : 'rgba(255,255,255,0.1)'}`, borderRadius: 10, fontSize: 12, color: theme === 'light' ? '#0D1117' : '#fff' }}
                      formatter={(v: unknown, _: any, props: any) => [fmt(v as number) + ' UZS', catLabel(props?.payload?.name || '')]}
                    />
                  </PieChart>
                  <div style={{ position: 'absolute', top: '50%', left: '50%', transform: 'translate(-50%,-50%)', textAlign: 'center', pointerEvents: 'none' }}>
                    <p style={{ fontSize: 10, color: 'var(--text-3)', marginBottom: 1 }}>
                      {pieActive !== null ? catLabel(pieData[pieActive].name).slice(0, 8) : t.dashboard.expense}
                    </p>
                    <p style={{ fontSize: 13, fontWeight: 800, color: pieActive !== null ? pieData[pieActive].color : '#FF4757', lineHeight: 1.2 }}>
                      {fmt(pieActive !== null ? pieData[pieActive].value : expense)}
                    </p>
                  </div>
                </div>

                {/* minWidth: 0 у колонки и подписи — иначе элемент flex не уже своего текста и процент уходит за край экрана */}
                <div style={{ flex: 1, minWidth: 0, display: 'flex', flexDirection: 'column', gap: 8 }}>
                  {pieData.map((entry, i) => (
                    <div key={i}
                      onMouseEnter={() => setPieActive(i)} onMouseLeave={() => setPieActive(null)}
                      style={{ display: 'flex', alignItems: 'center', gap: 8, opacity: pieActive === null || pieActive === i ? 1 : 0.35, transition: 'opacity 0.2s', cursor: 'default' }}>
                      <div style={{ width: 10, height: 10, borderRadius: 3, background: entry.color, flexShrink: 0 }} />
                      <p style={{ flex: 1, minWidth: 0, fontSize: 12, color: 'var(--text)', overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
                        {CAT_ICONS[entry.name] || '📦'} {catLabel(entry.name)}
                      </p>
                      <p style={{ fontSize: 12, fontWeight: 600, color: 'var(--text-3)', flexShrink: 0 }}>{entry.pct}%</p>
                    </div>
                  ))}
                </div>
              </div>
            </motion.div>
          )}

          {/* ── Долги ── по строке на валюту из by_currency (договор API, 3.2); старый сервер поля не отдаёт — прежний вид */}
          {(() => {
            const bc = data.debts.by_currency
            const lines = (sums: Record<string, number>, sign: string) =>
              sortCurrencies(Object.keys(sums).filter(c => sums[c] > 0)).map(c => ({ amt: `${sign}${fmtAmount(sums[c])}`, cur: c }))
            const they = bc ? lines(bc.they_owe, '+') : data.debts.they_owe_me > 0 ? [{ amt: `+${fmt(data.debts.they_owe_me)}`, cur: '' }] : []
            const me = bc ? lines(bc.i_owe, '−') : data.debts.i_owe > 0 ? [{ amt: `-${fmt(data.debts.i_owe)}`, cur: '' }] : []
            // сумма и код валюты не разрываются, код мельче — как .tot-amt в debts.css; одинокий код читался как ещё одна строка
            // shortcut: сумма от 100 млн в узкой ячейке вылезет за край, тогда — уменьшать шрифт по длине
            const row = (color: string) => ({ amt, cur }: { amt: string; cur: string }) => (
              <p key={amt + cur} style={{ fontSize: 16, fontWeight: 700, color, whiteSpace: 'nowrap' }}>
                {amt}{cur && <> <span style={{ fontSize: 12, fontWeight: 600 }}>{cur}</span></>}
              </p>
            )
            return (they.length > 0 || me.length > 0) && (
            <motion.section
              aria-labelledby="home-debts"
              initial={{ opacity: 0, y: 14 }} animate={{ opacity: 1, y: 0 }}
              transition={{ delay: 0.2, duration: 0.4, ease: [0.25, 0.46, 0.45, 0.94] as [number,number,number,number] }}
              style={{ background: 'var(--surface)', borderRadius: 20, border: '1px solid var(--border)', padding: 18, marginBottom: 12 }}
            >
              <h2 id="home-debts" style={{ fontSize: 14, fontWeight: 700, margin: '0 0 14px' }}>{t.dashboard.debts}</h2>
              <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 10 }}>
                {they.length > 0 && (
                  <div data-debts="they_owe" style={{ background: 'var(--green-bg)', border: '1px solid rgba(0,212,170,0.2)', borderRadius: 14, padding: 12 }}>
                    <p style={{ fontSize: 11, color: 'rgba(0,212,170,0.7)', marginBottom: 6 }}>{t.dashboard.theyOweMe}</p>
                    {they.map(row('var(--green)'))}
                  </div>
                )}
                {me.length > 0 && (
                  <div data-debts="i_owe" style={{ background: 'var(--red-bg)', border: '1px solid rgba(255,71,87,0.2)', borderRadius: 14, padding: 12 }}>
                    <p style={{ fontSize: 11, color: 'rgba(255,71,87,0.7)', marginBottom: 6 }}>{t.dashboard.iOwe}</p>
                    {me.map(row('var(--red)'))}
                  </div>
                )}
              </div>
            </motion.section>
            )
          })()}

          {/* ── Кредиты ── */}
          {data.credits.count > 0 && (
            <motion.div
              initial={{ opacity: 0, y: 14 }} animate={{ opacity: 1, y: 0 }}
              transition={{ delay: 0.25, duration: 0.4, ease: [0.25, 0.46, 0.45, 0.94] as [number,number,number,number] }}
              style={{ background: 'var(--surface)', borderRadius: 20, border: '1px solid rgba(91,110,254,0.15)', padding: 18, marginBottom: 12, boxShadow: '0 4px 24px rgba(91,110,254,0.08)' }}
            >
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 10 }}>
                <p style={{ fontSize: 14, fontWeight: 700 }}>{t.dashboard.credits}</p>
                <span style={{ fontSize: 11, color: 'var(--text-3)', background: 'rgba(91,110,254,0.12)', padding: '3px 10px', borderRadius: 20 }}>{t.dashboard.activeCredits(data.credits.count)}</span>
              </div>
              <p style={{ fontSize: 26, fontWeight: 800, color: 'var(--red)', letterSpacing: -0.5 }}>
                {fmt(data.credits.total_remaining)} <span style={{ fontSize: 14, fontWeight: 400, color: 'var(--text-3)' }}>UZS</span>
              </p>
              <p style={{ fontSize: 12, color: 'var(--text-3)', marginTop: 4 }}>{t.dashboard.totalDebt}</p>
            </motion.div>
          )}

          {/* ── Активные цели (мини-виджет) ── */}
          {activeGoals.length > 0 && (
            <motion.div
              initial={{ opacity: 0, y: 14 }} animate={{ opacity: 1, y: 0 }}
              transition={{ delay: 0.24, duration: 0.4, ease: [0.25, 0.46, 0.45, 0.94] as [number,number,number,number] }}
              style={{ background: 'var(--surface)', borderRadius: 20, border: '1px solid var(--border)', padding: 18, marginBottom: 12 }}
            >
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 12 }}>
                <p style={{ fontSize: 14, fontWeight: 700 }}>{t.dashboard.goalsBtn}</p>
                <button onClick={() => setShowGoals(true)} style={{ background: 'none', border: 'none', cursor: 'pointer', fontSize: 12, color: 'var(--accent)', fontWeight: 600 }}>
                  {t.dashboard.allTx} →
                </button>
              </div>
              <div style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
                {activeGoals.slice(0, 3).map((g: any) => (
                  <div key={g.id} style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
                    <span style={{ fontSize: 20 }}>{g.emoji}</span>
                    <div style={{ flex: 1, minWidth: 0 }}>
                      <div style={{ display: 'flex', justifyContent: 'space-between', marginBottom: 4 }}>
                        <p style={{ fontSize: 13, fontWeight: 500, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>{g.title}</p>
                        <span style={{ fontSize: 12, fontWeight: 700, color: 'var(--accent)', flexShrink: 0, marginLeft: 8 }}>{g.pct}%</span>
                      </div>
                      <div style={{ height: 4, background: 'var(--surface-2)', borderRadius: 4 }}>
                        <div style={{ height: 4, borderRadius: 4, width: `${g.pct}%`, background: 'var(--accent)', transition: 'width 0.6s' }} />
                      </div>
                    </div>
                  </div>
                ))}
              </div>
            </motion.div>
          )}

        </div>
      </div>
    </>
  )
}
