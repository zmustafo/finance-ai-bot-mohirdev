/**
 * Splash Screen — показывается при каждом открытии Mini App.
 * Финансовая SVG-анимация ~2 секунды, затем автоматически закрывается.
 */
import { useEffect } from 'react'
import { motion } from 'framer-motion'

interface SplashScreenProps {
  onDone: () => void
  lang?: string
}

export default function SplashScreen({ onDone, lang = 'ru' }: SplashScreenProps) {
  const isUz = lang === 'uz'
  useEffect(() => {
    const timer = setTimeout(onDone, 2300)
    return () => clearTimeout(timer)
  }, [onDone])

  return (
    <motion.div
      exit={{ opacity: 0, scale: 1.04 }}
      transition={{ duration: 0.45, ease: [0.4, 0, 0.2, 1] }}
      style={{
        position: 'fixed', inset: 0, zIndex: 500,
        background: 'radial-gradient(ellipse at 50% 38%, #1A1C3E 0%, #0F0F1A 68%)',
        display: 'flex', flexDirection: 'column',
        alignItems: 'center', justifyContent: 'center',
        userSelect: 'none',
      }}
    >
      {/* ── SVG логотип с анимацией ── */}
      <motion.div
        initial={{ scale: 0.65, opacity: 0 }}
        animate={{ scale: 1, opacity: 1 }}
        transition={{ duration: 0.55, ease: [0.34, 1.56, 0.64, 1] }}
        style={{ marginBottom: 32 }}
      >
        <svg width="130" height="130" viewBox="0 0 130 130" fill="none" xmlns="http://www.w3.org/2000/svg">
          {/* Внешнее кольцо — пульсирующее */}
          <circle cx="65" cy="65" r="60" stroke="#5B6EFE" strokeWidth="1" opacity="0.15" />
          <circle cx="65" cy="65" r="52" stroke="#5B6EFE" strokeWidth="1.5" opacity="0.3">
            <animate attributeName="r" values="52;54;52" dur="2s" repeatCount="indefinite" />
            <animate attributeName="opacity" values="0.3;0.15;0.3" dur="2s" repeatCount="indefinite" />
          </circle>

          {/* Внутренний круг */}
          <circle cx="65" cy="65" r="44" fill="#141630" stroke="#5B6EFE" strokeWidth="1.5" />

          {/* Столбики графика (растут снизу) */}
          <rect x="28" y="86" width="9" height="0" rx="2.5" fill="#5B6EFE" opacity="0.5">
            <animate attributeName="height" values="0;15" dur="0.35s" begin="0.25s" fill="freeze" />
            <animate attributeName="y" values="86;71" dur="0.35s" begin="0.25s" fill="freeze" />
          </rect>
          <rect x="40" y="86" width="9" height="0" rx="2.5" fill="#5B6EFE" opacity="0.65">
            <animate attributeName="height" values="0;24" dur="0.35s" begin="0.42s" fill="freeze" />
            <animate attributeName="y" values="86;62" dur="0.35s" begin="0.42s" fill="freeze" />
          </rect>
          <rect x="52" y="86" width="9" height="0" rx="2.5" fill="#5B6EFE" opacity="0.8">
            <animate attributeName="height" values="0;32" dur="0.35s" begin="0.59s" fill="freeze" />
            <animate attributeName="y" values="86;54" dur="0.35s" begin="0.59s" fill="freeze" />
          </rect>
          <rect x="64" y="86" width="9" height="0" rx="2.5" fill="#5B6EFE">
            <animate attributeName="height" values="0;40" dur="0.35s" begin="0.76s" fill="freeze" />
            <animate attributeName="y" values="86;46" dur="0.35s" begin="0.76s" fill="freeze" />
          </rect>
          <rect x="76" y="86" width="9" height="0" rx="2.5" fill="#00DC82">
            <animate attributeName="height" values="0;52" dur="0.4s" begin="0.93s" fill="freeze" />
            <animate attributeName="y" values="86;34" dur="0.4s" begin="0.93s" fill="freeze" />
          </rect>

          {/* Линия тренда */}
          <polyline
            points="32,74 44,65 56,57 68,48 80,37"
            stroke="#00DC82" strokeWidth="2.2" fill="none"
            strokeLinecap="round" strokeLinejoin="round"
            strokeDasharray="90" strokeDashoffset="90"
          >
            <animate attributeName="stroke-dashoffset" values="90;0" dur="0.7s" begin="0.55s" fill="freeze" />
          </polyline>

          {/* Стрелка вверх в конце линии */}
          <g opacity="0">
            <animate attributeName="opacity" values="0;1" dur="0.2s" begin="1.25s" fill="freeze" />
            <polyline points="76,41 80,37 84,41" stroke="#00DC82" strokeWidth="2.2" fill="none" strokeLinecap="round" strokeLinejoin="round" />
          </g>

          {/* Точка на конце линии */}
          <circle cx="80" cy="37" r="0" fill="#00DC82">
            <animate attributeName="r" values="0;4" dur="0.25s" begin="1.3s" fill="freeze" />
          </circle>
          <circle cx="80" cy="37" r="0" fill="none" stroke="#00DC82" strokeWidth="1.5" opacity="0.5">
            <animate attributeName="r" values="4;9" dur="0.5s" begin="1.3s" fill="freeze" />
            <animate attributeName="opacity" values="0.5;0" dur="0.5s" begin="1.3s" fill="freeze" />
          </circle>
        </svg>
      </motion.div>

      {/* ── Название ── */}
      <motion.p
        initial={{ opacity: 0, y: 10 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ delay: 0.75, duration: 0.5 }}
        style={{
          fontSize: 28, fontWeight: 700, color: '#fff',
          letterSpacing: -0.5, marginBottom: 8,
        }}
      >
        Finance AI
      </motion.p>

      {/* ── Подпись ── */}
      <motion.p
        initial={{ opacity: 0, y: 6 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ delay: 1.0, duration: 0.5 }}
        style={{
          fontSize: 13, color: 'rgba(255,255,255,0.38)',
          letterSpacing: 1.2, textTransform: 'uppercase',
        }}
      >
        {isUz ? "Moliyani aqlli boshqaring" : "Умное управление финансами"}
      </motion.p>

      {/* ── Пульсирующие точки загрузки ── */}
      <motion.div
        initial={{ opacity: 0 }}
        animate={{ opacity: 1 }}
        transition={{ delay: 1.5 }}
        style={{ display: 'flex', gap: 7, marginTop: 36 }}
      >
        {[0, 1, 2].map(i => (
          <motion.div
            key={i}
            animate={{ scale: [1, 1.5, 1], opacity: [0.4, 1, 0.4] }}
            transition={{ duration: 0.9, delay: i * 0.18, repeat: Infinity, ease: 'easeInOut' }}
            style={{ width: 6, height: 6, borderRadius: '50%', background: '#5B6EFE' }}
          />
        ))}
      </motion.div>
    </motion.div>
  )
}
