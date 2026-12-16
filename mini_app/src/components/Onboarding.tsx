/**
 * Онбординг — показывается один раз при первом открытии Mini App.
 * Шаг 1: Финансовый пульс (09:00)
 * Шаг 2: Ежедневный отчёт (22:00)
 * После обоих шагов — сохраняет настройки на сервер.
 */
import { useState } from 'react'
import { motion, AnimatePresence } from 'framer-motion'
import { updateUserSettings } from '../api/client'
import { useAppContext } from '../App'

interface OnboardingProps {
  onDone: () => void
}

interface StepConfig {
  emoji: string
  titleRu: string
  titleUz: string
  descRu: string
  descUz: string
  timeLabel: string
  accentColor: string
  bgGradient: string
  key: 'pulse' | 'report'
}

const STEPS: StepConfig[] = [
  {
    key: 'pulse',
    emoji: '☀️',
    titleRu: 'Финансовый пульс',
    titleUz: 'Moliyaviy puls',
    descRu: 'Каждое утро в 09:00 бот пришлёт краткую AI-сводку:\n• Расходы за вчера\n• Топ категория месяца\n• Совет дня',
    descUz: 'Har kuni 09:00 da bot qisqa AI-xulosa yuboradi:\n• Kecha\'gi xarajatlar\n• Oyning asosiy kategoriyasi\n• Kun maslahati',
    timeLabel: '09:00',
    accentColor: '#00DC82',
    bgGradient: 'linear-gradient(135deg, rgba(0,220,130,0.15), rgba(0,180,100,0.05))',
  },
  {
    key: 'report',
    emoji: '📊',
    titleRu: 'Ежедневный отчёт',
    titleUz: 'Kunlik hisobot',
    descRu: 'Каждый вечер в 22:00 бот пришлёт визуальную карточку с итогами дня:\n• Общий баланс\n• Доходы и расходы\n• Долговые операции',
    descUz: 'Har kuni 22:00 da bot kun yakunlari bilan vizual karta yuboradi:\n• Umumiy balans\n• Daromad va xarajatlar\n• Qarz operatsiyalari',
    timeLabel: '22:00',
    accentColor: '#5B6EFE',
    bgGradient: 'linear-gradient(135deg, rgba(91,110,254,0.15), rgba(91,110,254,0.05))',
  },
]

export default function Onboarding({ onDone }: OnboardingProps) {
  const { lang } = useAppContext()
  const isRu = lang === 'ru'

  const [step, setStep] = useState(0)
  const [choices, setChoices] = useState<Record<string, boolean>>({})
  const [saving, setSaving] = useState(false)

  const current = STEPS[step]
  const isLast = step === STEPS.length - 1

  const handleChoice = async (enabled: boolean) => {
    const newChoices = { ...choices, [current.key]: enabled }
    setChoices(newChoices)

    if (!isLast) {
      setStep(s => s + 1)
      return
    }

    // Последний шаг — сохраняем всё
    setSaving(true)
    try {
      await updateUserSettings({
        pulse_enabled: newChoices.pulse ?? false,
        daily_report_enabled: newChoices.report ?? false,
        onboarding_done: true,
      })
    } catch {
      // Не критично — продолжаем
    }
    onDone()
  }

  return (
    <div style={{
      position: 'fixed', inset: 0, zIndex: 300,
      background: 'var(--bg)',
      display: 'flex', flexDirection: 'column',
      alignItems: 'center', justifyContent: 'center',
      padding: '0 24px',
    }}>
      {/* Индикатор шагов */}
      <div style={{
        position: 'absolute', top: 'calc(var(--safe-top, 0px) + 24px)',
        display: 'flex', gap: 8,
      }}>
        {STEPS.map((s, i) => (
          <div key={s.key} style={{
            width: i === step ? 24 : 8, height: 8,
            borderRadius: 4,
            background: i === step ? current.accentColor : 'var(--border)',
            transition: 'all 0.3s',
          }} />
        ))}
      </div>

      <AnimatePresence mode="wait">
        <motion.div
          key={step}
          initial={{ opacity: 0, x: 40 }}
          animate={{ opacity: 1, x: 0 }}
          exit={{ opacity: 0, x: -40 }}
          transition={{ type: 'spring', damping: 28, stiffness: 280 }}
          style={{ width: '100%', maxWidth: 400 }}
        >
          {/* Карточка */}
          <div style={{
            background: current.bgGradient,
            border: `1px solid ${current.accentColor}33`,
            borderRadius: 28, padding: '32px 28px',
            marginBottom: 28, textAlign: 'center',
          }}>
            {/* Часы */}
            <div style={{
              display: 'inline-flex', alignItems: 'center', gap: 6,
              background: `${current.accentColor}22`,
              border: `1px solid ${current.accentColor}44`,
              borderRadius: 20, padding: '6px 14px',
              marginBottom: 20,
            }}>
              <span style={{ fontSize: 12, fontWeight: 600, color: current.accentColor }}>
                🕐 {current.timeLabel}
              </span>
            </div>

            {/* Эмодзи */}
            <div style={{ fontSize: 64, marginBottom: 16, lineHeight: 1 }}>
              {current.emoji}
            </div>

            {/* Заголовок */}
            <p style={{
              fontSize: 24, fontWeight: 700, marginBottom: 14,
              color: 'var(--text)',
            }}>
              {isRu ? current.titleRu : current.titleUz}
            </p>

            {/* Описание */}
            <p style={{
              fontSize: 14, color: 'var(--text-2)',
              lineHeight: 1.7, whiteSpace: 'pre-line',
            }}>
              {isRu ? current.descRu : current.descUz}
            </p>
          </div>

          {/* Кнопки */}
          <div style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
            <button
              onClick={() => handleChoice(true)}
              disabled={saving}
              style={{
                padding: '16px', borderRadius: 18, border: 'none',
                cursor: saving ? 'default' : 'pointer',
                background: `linear-gradient(135deg, ${current.accentColor}, ${current.accentColor}cc)`,
                color: '#fff', fontSize: 16, fontWeight: 600,
                opacity: saving ? 0.7 : 1,
                boxShadow: `0 4px 20px ${current.accentColor}44`,
              }}
            >
              {saving ? (isRu ? 'Сохранение...' : 'Saqlanmoqda...') : (isRu ? 'Включить' : 'Yoqish')}
            </button>

            <button
              onClick={() => handleChoice(false)}
              disabled={saving}
              style={{
                padding: '16px', borderRadius: 18,
                border: '1px solid var(--border)',
                cursor: saving ? 'default' : 'pointer',
                background: 'var(--surface)', color: 'var(--text-3)',
                fontSize: 15, fontWeight: 500,
                opacity: saving ? 0.5 : 1,
              }}
            >
              {isRu ? 'Пропустить' : 'O\'tkazib yuborish'}
            </button>
          </div>

          {/* Подпись */}
          <p style={{
            textAlign: 'center', fontSize: 12, color: 'var(--text-3)',
            marginTop: 16,
          }}>
            {isRu
              ? 'Настройки можно изменить в любое время'
              : 'Sozlamalarni istalgan vaqtda o\'zgartirish mumkin'}
          </p>
        </motion.div>
      </AnimatePresence>
    </div>
  )
}
