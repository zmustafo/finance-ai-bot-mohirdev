import { useEffect, useState } from 'react'
import { motion } from 'framer-motion'
import { getLeaderboard } from '../api/client'

interface LeaderEntry {
  name: string
  score: number
  rank: number
  is_me: boolean
  savings_rate: number
  breakdown: {
    regularity: number
    savings: number
    budget: number
    goals: number
    activity: number
  }
}

interface LeaderboardData {
  top10: LeaderEntry[]
  me: LeaderEntry
  total_users: number
}

// CountUp анимация числа
function CountUp({ to, duration = 1200 }: { to: number; duration?: number }) {
  const [val, setVal] = useState(0)
  useEffect(() => {
    const start = Date.now()
    const tick = () => {
      const elapsed = Date.now() - start
      const progress = Math.min(elapsed / duration, 1)
      const ease = 1 - Math.pow(1 - progress, 3)
      setVal(Math.round(ease * to))
      if (progress < 1) requestAnimationFrame(tick)
    }
    requestAnimationFrame(tick)
  }, [to, duration])
  return <>{val}</>
}

const MEDAL_COLORS = ['#F59E0B', '#9CA3AF', '#F97316']
const MEDAL_BG     = ['rgba(245,158,11,0.15)', 'rgba(156,163,175,0.15)', 'rgba(249,115,22,0.15)']
const MEDAL_LABELS = ['🥇', '🥈', '🥉']

function getScoreColor(score: number) {
  if (score >= 70) return '#00C896'
  if (score >= 40) return '#F59E0B'
  return '#EF4444'
}

function getScoreLabel(score: number) {
  if (score >= 80) return 'Эксперт'
  if (score >= 60) return 'Продвинутый'
  if (score >= 40) return 'Средний'
  if (score >= 20) return 'Начинающий'
  return 'Новичок'
}

function initials(name: string) {
  const parts = name.replace('@', '').split(' ')
  if (parts.length >= 2) return (parts[0][0] + parts[1][0]).toUpperCase()
  return name.slice(0, 2).toUpperCase()
}

// Подиум топ-3
function Podium({ top3 }: { top3: LeaderEntry[] }) {
  const order = [1, 0, 2] // 2-й, 1-й, 3-й визуально
  const heights = [80, 110, 60]
  return (
    <div style={{ display: 'flex', alignItems: 'flex-end', justifyContent: 'center', gap: 8, marginBottom: 20, paddingTop: 8 }}>
      {order.map((idx, pos) => {
        const entry = top3[idx]
        if (!entry) return null
        const h = heights[pos]
        return (
          <motion.div
            key={entry.rank}
            initial={{ opacity: 0, y: 30 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ delay: pos * 0.12, duration: 0.5, ease: [0.34, 1.56, 0.64, 1] }}
            style={{ display: 'flex', flexDirection: 'column', alignItems: 'center', flex: 1 }}
          >
            {/* Аватар */}
            <div style={{
              width: idx === 0 ? 54 : 44, height: idx === 0 ? 54 : 44,
              borderRadius: '50%', marginBottom: 6,
              background: entry.is_me ? 'rgba(91,110,254,0.25)' : MEDAL_BG[idx],
              border: `3px solid ${MEDAL_COLORS[idx]}`,
              display: 'flex', alignItems: 'center', justifyContent: 'center',
              fontSize: idx === 0 ? 17 : 14, fontWeight: 800,
              color: entry.is_me ? '#5B6EFE' : MEDAL_COLORS[idx],
              position: 'relative',
            }}>
              {initials(entry.name)}
              {entry.is_me && (
                <div style={{
                  position: 'absolute', bottom: -3, right: -3,
                  width: 16, height: 16, borderRadius: '50%',
                  background: '#5B6EFE', border: '2px solid #fff',
                  display: 'flex', alignItems: 'center', justifyContent: 'center',
                  fontSize: 8, color: '#fff',
                }}>★</div>
              )}
            </div>
            {/* Имя */}
            <p style={{ fontSize: 11, color: MEDAL_COLORS[idx], fontWeight: 700, marginBottom: 4, textAlign: 'center', maxWidth: 80, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
              {entry.is_me ? 'Ты' : entry.name.split(' ')[0]}
            </p>
            {/* Подиум */}
            <div style={{
              width: '100%', height: h, borderRadius: '10px 10px 0 0',
              background: MEDAL_BG[idx],
              border: `2px solid ${MEDAL_COLORS[idx]}`,
              display: 'flex', flexDirection: 'column',
              alignItems: 'center', justifyContent: 'center', gap: 2,
            }}>
              <span style={{ fontSize: 20 }}>{MEDAL_LABELS[idx]}</span>
              <p style={{ fontSize: 18, fontWeight: 900, color: MEDAL_COLORS[idx] }}>
                <CountUp to={entry.score} duration={900 + pos * 150} />
              </p>
              <p style={{ fontSize: 10, color: MEDAL_COLORS[idx], opacity: 0.7 }}>баллов</p>
            </div>
          </motion.div>
        )
      })}
    </div>
  )
}

// Строка списка
function ListRow({ entry, index }: { entry: LeaderEntry; index: number }) {
  const color = getScoreColor(entry.score)
  const isTop3 = entry.rank <= 3
  return (
    <motion.div
      initial={{ opacity: 0, x: -16 }}
      animate={{ opacity: 1, x: 0 }}
      transition={{ delay: index * 0.05, duration: 0.35 }}
      style={{
        display: 'flex', alignItems: 'center', gap: 10,
        padding: '11px 14px', borderRadius: 14,
        background: entry.is_me ? 'rgba(91,110,254,0.1)' : 'var(--surface)',
        border: entry.is_me ? '1.5px solid rgba(91,110,254,0.4)' : '1px solid var(--border)',
        marginBottom: 6,
      }}
    >
      {/* Ранг */}
      <div style={{ width: 30, textAlign: 'center', flexShrink: 0 }}>
        {isTop3
          ? <span style={{ fontSize: 18 }}>{MEDAL_LABELS[entry.rank - 1]}</span>
          : <span style={{ fontSize: 12, fontWeight: 800, color: 'var(--text-3)', background: 'var(--surface-2)', borderRadius: 8, padding: '2px 6px' }}>#{entry.rank}</span>
        }
      </div>
      {/* Аватар */}
      <div style={{
        width: 36, height: 36, borderRadius: '50%', flexShrink: 0,
        background: entry.is_me ? 'rgba(91,110,254,0.18)' : 'var(--surface-2)',
        border: `2px solid ${isTop3 ? MEDAL_COLORS[entry.rank - 1] : entry.is_me ? '#5B6EFE' : 'var(--border)'}`,
        display: 'flex', alignItems: 'center', justifyContent: 'center',
        fontSize: 11, fontWeight: 800,
        color: isTop3 ? MEDAL_COLORS[entry.rank - 1] : entry.is_me ? '#5B6EFE' : 'var(--text-2)',
      }}>
        {initials(entry.name)}
      </div>
      {/* Имя + ярлык */}
      <div style={{ flex: 1, minWidth: 0 }}>
        <p style={{ fontSize: 13, fontWeight: 700, color: entry.is_me ? '#5B6EFE' : 'var(--text)', overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
          {entry.is_me ? `${entry.name.split(' ')[0]} (ты)` : entry.name.split(' ')[0]}
        </p>
        <p style={{ fontSize: 10, fontWeight: 600, color }}>● {getScoreLabel(entry.score)}</p>
      </div>
      {/* Скор + прогресс-бар */}
      <div style={{ textAlign: 'right', flexShrink: 0 }}>
        <p style={{ fontSize: 17, fontWeight: 900, color }}>{entry.score}</p>
        <div style={{ width: 52, height: 4, background: 'var(--surface-2)', borderRadius: 2, marginTop: 3 }}>
          <div style={{ width: `${entry.score}%`, height: '100%', background: color, borderRadius: 2, transition: 'width 0.8s ease' }} />
        </div>
      </div>
    </motion.div>
  )
}

// Breakdown карточка для "моей" позиции
function MyBreakdown({ me }: { me: LeaderEntry }) {
  const items = [
    { label: 'Регулярность', val: me.breakdown.regularity, max: 25, icon: '📅' },
    { label: 'Экономия', val: me.breakdown.savings, max: 25, icon: '💰' },
    { label: 'Бюджет', val: me.breakdown.budget, max: 20, icon: '📊' },
    { label: 'Цели', val: me.breakdown.goals, max: 15, icon: '🎯' },
    { label: 'Активность', val: me.breakdown.activity, max: 15, icon: '⚡' },
  ]
  const color = getScoreColor(me.score)
  return (
    <div style={{ background: 'var(--surface)', borderRadius: 18, border: '1px solid var(--border)', padding: '16px', marginBottom: 16 }}>
      <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', marginBottom: 14 }}>
        <div>
          <p style={{ fontSize: 13, fontWeight: 700 }}>Твой скор</p>
          <p style={{ fontSize: 10, color: 'var(--text-3)' }}>#{me.rank} из {me.rank} пользователей</p>
        </div>
        <div style={{ position: 'relative', width: 52, height: 52 }}>
          <svg width="52" height="52" viewBox="0 0 52 52">
            <circle cx="26" cy="26" r="20" fill="none" stroke="rgba(255,255,255,0.06)" strokeWidth="5" />
            <circle cx="26" cy="26" r="20" fill="none" stroke={color} strokeWidth="5"
              strokeDasharray={`${2 * Math.PI * 20}`}
              strokeDashoffset={`${2 * Math.PI * 20 * (1 - me.score / 100)}`}
              strokeLinecap="round" transform="rotate(-90 26 26)"
              style={{ transition: 'stroke-dashoffset 1s ease' }}
            />
          </svg>
          <div style={{ position: 'absolute', inset: 0, display: 'flex', alignItems: 'center', justifyContent: 'center' }}>
            <p style={{ fontSize: 13, fontWeight: 800, color }}>{me.score}</p>
          </div>
        </div>
      </div>
      {items.map((it) => (
        <div key={it.label} style={{ marginBottom: 8 }}>
          <div style={{ display: 'flex', justifyContent: 'space-between', marginBottom: 4 }}>
            <span style={{ fontSize: 11, color: 'var(--text-2)' }}>{it.icon} {it.label}</span>
            <span style={{ fontSize: 11, fontWeight: 800, color }}>
              {it.val}<span style={{ fontWeight: 400, color: 'var(--text-3)' }}>/{it.max}</span>
            </span>
          </div>
          <div style={{ height: 6, background: 'var(--surface-2)', borderRadius: 3, overflow: 'hidden' }}>
            <motion.div
              initial={{ width: 0 }}
              animate={{ width: `${(it.val / it.max) * 100}%` }}
              transition={{ duration: 0.8, delay: 0.3 }}
              style={{ height: '100%', background: color, borderRadius: 3 }}
            />
          </div>
        </div>
      ))}
    </div>
  )
}

// Главный компонент
export default function Leaderboard({ onBack }: { onBack?: () => void }) {
  const [data, setData] = useState<LeaderboardData | null>(null)
  const [loading, setLoading] = useState(true)
  const [period, setPeriod] = useState<'month' | 'week'>('month')

  useEffect(() => {
    setLoading(true)
    getLeaderboard(period)
      .then(setData)
      .catch(() => {})
      .finally(() => setLoading(false))
  }, [period])

  return (
    <div style={{ minHeight: '100vh', background: 'var(--bg)', paddingBottom: 24 }}>
      {/* Шапка */}
      <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', padding: 'calc(var(--safe-top, 0px) + 16px) 20px 12px' }}>
        {onBack && (
          <button onClick={onBack} style={{ background: 'var(--surface)', border: '1px solid var(--border)', borderRadius: 12, width: 36, height: 36, display: 'flex', alignItems: 'center', justifyContent: 'center', cursor: 'pointer' }}>
            <svg width="18" height="18" viewBox="0 0 24 24" fill="none">
              <path d="M15 18l-6-6 6-6" stroke="var(--text-3)" strokeWidth="2" strokeLinecap="round" />
            </svg>
          </button>
        )}
        <p style={{ fontSize: 17, fontWeight: 700, flex: 1, textAlign: onBack ? 'center' : 'left', marginLeft: onBack ? 0 : 4 }}>🏆 Рейтинг</p>
        {/* Переключатель периода */}
        <div style={{ display: 'flex', background: 'var(--surface)', borderRadius: 20, border: '1px solid var(--border)', padding: 3, gap: 2 }}>
          {(['month', 'week'] as const).map(p => (
            <button key={p} onClick={() => setPeriod(p)} style={{
              fontSize: 11, padding: '3px 10px', borderRadius: 16, border: 'none', cursor: 'pointer',
              background: period === p ? '#5B6EFE' : 'transparent',
              color: period === p ? '#fff' : 'var(--text-3)',
              fontWeight: period === p ? 600 : 400,
              transition: 'all .15s',
            }}>
              {p === 'month' ? 'Месяц' : 'Неделя'}
            </button>
          ))}
        </div>
      </div>

      <div style={{ padding: '0 16px' }}>
        {loading ? (
          <div style={{ display: 'flex', flexDirection: 'column', gap: 10, paddingTop: 16 }}>
            {[1,2,3,4,5].map(i => (
              <div key={i} style={{ height: 58, borderRadius: 14, background: 'var(--surface)', opacity: 0.5 + i * 0.08 }} />
            ))}
          </div>
        ) : data ? (
          <>
            {/* Подиум */}
            {data.top10.length >= 3 && <Podium top3={data.top10.slice(0, 3)} />}

            {/* Как работает рейтинг */}
            <div style={{ background: 'rgba(91,110,254,0.07)', border: '1px solid rgba(91,110,254,0.2)', borderRadius: 18, padding: '14px 16px', marginBottom: 12 }}>
              <p style={{ fontSize: 13, fontWeight: 700, marginBottom: 10, color: 'var(--text)' }}>Как считается рейтинг?</p>
              <div style={{ display: 'flex', flexDirection: 'column', gap: 6 }}>
                {[
                  { emoji: '📅', label: 'Регулярность записей', max: 25 },
                  { emoji: '💰', label: 'Процент экономии',    max: 25 },
                  { emoji: '📊', label: 'Выполнение бюджета',  max: 20 },
                  { emoji: '🎯', label: 'Прогресс по целям',   max: 15 },
                  { emoji: '⚡', label: 'Активность',          max: 15 },
                ].map(f => (
                  <div key={f.label} style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
                    <span style={{ fontSize: 14, width: 20 }}>{f.emoji}</span>
                    <p style={{ flex: 1, fontSize: 12, color: 'var(--text-2)' }}>{f.label}</p>
                    <span style={{ fontSize: 11, fontWeight: 700, color: '#7C8FFE', background: 'rgba(91,110,254,0.12)', padding: '2px 8px', borderRadius: 8 }}>+{f.max}б</span>
                  </div>
                ))}
              </div>
            </div>

            {/* Список 4–10 */}
            {data.top10.slice(3).map((entry, i) => (
              <ListRow key={entry.rank} entry={entry} index={i} />
            ))}

            {/* Разделитель если пользователь вне топ-10 */}
            {data.me.rank > 10 && (
              <>
                <div style={{ display: 'flex', alignItems: 'center', gap: 8, margin: '12px 0' }}>
                  <div style={{ flex: 1, height: 1, background: 'var(--border)' }} />
                  <p style={{ fontSize: 11, color: 'var(--text-3)' }}>твоя позиция</p>
                  <div style={{ flex: 1, height: 1, background: 'var(--border)' }} />
                </div>
                <ListRow entry={data.me} index={0} />
              </>
            )}

            {/* Мой breakdown */}
            <div style={{ marginTop: 16 }}>
              <MyBreakdown me={data.me} />
            </div>

            {/* Всего участников */}
            <p style={{ textAlign: 'center', fontSize: 11, color: 'var(--text-3)', marginTop: 8 }}>
              {data.total_users} {data.total_users === 1 ? 'участник' : data.total_users < 5 ? 'участника' : 'участников'} в рейтинге
            </p>
          </>
        ) : (
          <div style={{ textAlign: 'center', paddingTop: 60 }}>
            <p style={{ fontSize: 40, marginBottom: 12 }}>📊</p>
            <p style={{ fontSize: 15, color: 'var(--text-2)' }}>Не удалось загрузить рейтинг</p>
          </div>
        )}
      </div>
    </div>
  )
}
