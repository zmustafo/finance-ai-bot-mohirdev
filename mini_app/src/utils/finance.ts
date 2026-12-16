import { useEffect, useState, useRef } from 'react'

// CountUp хук — анимирует число от 0 до target
export function useCountUp(target: number, duration = 1000, start = true) {
  const [val, setVal] = useState(0)
  const raf = useRef<number>(0)
  useEffect(() => {
    if (!start || target === 0) { setVal(target); return }
    const startTime = Date.now()
    const tick = () => {
      const elapsed = Date.now() - startTime
      const progress = Math.min(elapsed / duration, 1)
      const ease = 1 - Math.pow(1 - progress, 3)
      setVal(Math.round(ease * target))
      if (progress < 1) raf.current = requestAnimationFrame(tick)
    }
    raf.current = requestAnimationFrame(tick)
    return () => cancelAnimationFrame(raf.current)
  }, [target, duration, start])
  return val
}

// Уровень финансовой грамотности
export function getFinLevel(score: number) {
  if (score >= 90) return { level: 10, title: 'Финансовый гений',  emoji: '💎', color: '#00D4AA', next: 100 }
  if (score >= 80) return { level: 9,  title: 'Мастер',            emoji: '🏆', color: '#EF9F27', next: 90 }
  if (score >= 70) return { level: 8,  title: 'Эксперт',           emoji: '⭐', color: '#5B6EFE', next: 80 }
  if (score >= 60) return { level: 7,  title: 'Продвинутый',       emoji: '🚀', color: '#7C8FFE', next: 70 }
  if (score >= 50) return { level: 6,  title: 'Уверенный',         emoji: '💪', color: '#FF6B9D', next: 60 }
  if (score >= 40) return { level: 5,  title: 'Средний',           emoji: '📊', color: '#FFB300', next: 50 }
  if (score >= 30) return { level: 4,  title: 'Развивающийся',     emoji: '🌱', color: '#26C6DA', next: 40 }
  if (score >= 20) return { level: 3,  title: 'Начинающий',        emoji: '📚', color: '#FF7043', next: 30 }
  if (score >= 10) return { level: 2,  title: 'Стартующий',        emoji: '🎯', color: '#AB47BC', next: 20 }
  return           { level: 1,  title: 'Новичок',           emoji: '🌟', color: '#78909C', next: 10 }
}

// Ачивки
export const ACHIEVEMENTS = [
  { id: 'first_tx',    emoji: '✅', title: 'Первый шаг',     desc: 'Добавил первую транзакцию',  condition: (s:any) => s.total_tx >= 1   },
  { id: 'week_streak', emoji: '🔥', title: '7 дней подряд',  desc: 'Вёл учёт 7 дней',           condition: (s:any) => s.active_days >= 7  },
  { id: 'saver',       emoji: '💰', title: 'Экономист',      desc: 'Сэкономил более 20%',        condition: (s:any) => s.savings_rate >= 20 },
  { id: 'goal_done',   emoji: '🎯', title: 'Целеустремлён',  desc: 'Достиг финансовой цели',    condition: () => false },
  { id: 'top10',       emoji: '🏆', title: 'Топ-10',         desc: 'Вошёл в топ-10 рейтинга',   condition: (s:any) => s.rank <= 10 },
]
