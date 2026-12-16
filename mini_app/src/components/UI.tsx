import { useEffect, useState } from 'react'
import { motion } from 'framer-motion'

/* ─── Стеклянная карточка ─── */
export const GlassCard = ({
  children, style = {}, glow, onClick,
}: {
  children: React.ReactNode
  style?: React.CSSProperties
  glow?: string
  onClick?: () => void
}) => (
  <motion.div
    whileTap={onClick ? { scale: 0.98 } : undefined}
    onClick={onClick}
    style={{
      background: 'rgba(255,255,255,0.04)',
      border: '1px solid rgba(255,255,255,0.08)',
      borderRadius: 20,
      backdropFilter: 'blur(12px)',
      boxShadow: glow ? `0 8px 32px ${glow}` : '0 4px 24px rgba(0,0,0,0.4)',
      cursor: onClick ? 'pointer' : 'default',
      ...style,
    }}
  >
    {children}
  </motion.div>
)

/* ─── Анимированный счётчик ─── */
export function AnimatedNumber({ value, prefix = '', suffix = '', decimals = 0 }: {
  value: number; prefix?: string; suffix?: string; decimals?: number
}) {
  const [display, setDisplay] = useState(0)

  useEffect(() => {
    let start = 0
    const end = value
    const duration = 900
    const step = 16
    const inc = (end - start) / (duration / step)
    const timer = setInterval(() => {
      start += inc
      if ((inc > 0 && start >= end) || (inc < 0 && start <= end)) {
        setDisplay(end)
        clearInterval(timer)
      } else {
        setDisplay(start)
      }
    }, step)
    return () => clearInterval(timer)
  }, [value])

  const formatted = new Intl.NumberFormat('ru-RU', {
    minimumFractionDigits: decimals,
    maximumFractionDigits: decimals,
  }).format(Math.round(display))

  return <span>{prefix}{formatted}{suffix}</span>
}

/* ─── Прогресс-бар ─── */
export function ProgressBar({ value, color = '#7C4DFF', height = 5 }: {
  value: number; color?: string; height?: number
}) {
  return (
    <div style={{ height, background: 'rgba(255,255,255,0.07)', borderRadius: height }}>
      <motion.div
        initial={{ width: 0 }}
        animate={{ width: `${Math.min(100, value)}%` }}
        transition={{ duration: 0.8, ease: [0.25, 0.46, 0.45, 0.94] as [number,number,number,number] }}
        style={{ height, borderRadius: height, background: color }}
      />
    </div>
  )
}

/* ─── Иконка категории ─── */
const CAT_CONFIG: Record<string, { icon: string; bg: string }> = {
  'Еда и рестораны': { icon: '🍔', bg: 'rgba(255,152,0,0.15)' },
  'Транспорт':       { icon: '🚗', bg: 'rgba(33,150,243,0.15)' },
  'Коммуналка и связь': { icon: '💡', bg: 'rgba(255,235,59,0.12)' },
  'Покупки':         { icon: '🛍', bg: 'rgba(233,30,99,0.12)' },
  'Развлечения':     { icon: '🎭', bg: 'rgba(156,39,176,0.15)' },
  'Здоровье':        { icon: '💊', bg: 'rgba(76,175,80,0.15)' },
  'Прочее':          { icon: '📦', bg: 'rgba(158,158,158,0.12)' },
}

export function CategoryIcon({ category, size = 44 }: { category?: string | null; size?: number }) {
  const cfg = CAT_CONFIG[category || ''] || { icon: '💸', bg: 'rgba(124,77,255,0.15)' }
  return (
    <div style={{
      width: size, height: size, borderRadius: size * 0.3,
      background: cfg.bg, display: 'flex', alignItems: 'center',
      justifyContent: 'center', fontSize: size * 0.48, flexShrink: 0,
    }}>{cfg.icon}</div>
  )
}

/* ─── Пустое состояние ─── */
export function EmptyState({ icon, title, subtitle }: { icon: string; title: string; subtitle?: string }) {
  return (
    <motion.div
      initial={{ opacity: 0, y: 20 }}
      animate={{ opacity: 1, y: 0 }}
      style={{ textAlign: 'center', paddingTop: 80, padding: '80px 32px 0' }}
    >
      <div style={{ fontSize: 56, marginBottom: 16 }}>{icon}</div>
      <p style={{ fontSize: 18, fontWeight: 600, marginBottom: 8 }}>{title}</p>
      {subtitle && <p style={{ fontSize: 14, color: 'var(--text-2)' }}>{subtitle}</p>}
    </motion.div>
  )
}

/* ─── Загрузка ─── */
export function Loader() {
  return (
    <div style={{ display: 'flex', flexDirection: 'column', alignItems: 'center', justifyContent: 'center', height: '55vh', gap: 16 }}>
      <div style={{
        width: 44, height: 44, borderRadius: '50%',
        border: '3px solid rgba(124,77,255,0.15)',
        borderTop: '3px solid #7C4DFF',
        animation: 'spin 0.7s linear infinite',
      }} />
      <p style={{ color: 'var(--text-3)', fontSize: 13 }}>Загрузка...</p>
    </div>
  )
}

/* ─── Chip ─── */
export function Chip({ children, color = '#7C4DFF' }: { children: React.ReactNode; color?: string }) {
  return (
    <span style={{
      display: 'inline-flex', alignItems: 'center', gap: 4,
      padding: '3px 10px', borderRadius: 20,
      background: `${color}22`, border: `1px solid ${color}44`,
      fontSize: 11, fontWeight: 500, color,
    }}>{children}</span>
  )
}
