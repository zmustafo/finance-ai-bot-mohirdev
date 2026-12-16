import { useEffect, useState } from 'react'
import { useAppContext } from '../App'
import { translations } from '../i18n'
import { getBudgets, setBudget, deleteBudget } from '../api/client'

const EXPENSE_CATEGORIES = [
  'Еда и рестораны', 'Транспорт', 'Коммуналка и связь', 'Покупки',
  'Развлечения', 'Здоровье', 'Образование', 'Одежда и обувь',
  'Красота и уход', 'Спорт', 'Дом и ремонт', 'Путешествия', 'Прочее',
]

const CAT_ICONS: Record<string, string> = {
  'Еда и рестораны': '🍔', 'Транспорт': '🚗', 'Коммуналка и связь': '💡',
  'Покупки': '🛍', 'Развлечения': '🎭', 'Здоровье': '💊',
  'Образование': '📚', 'Одежда и обувь': '👗', 'Красота и уход': '💅',
  'Спорт': '🏋️', 'Дом и ремонт': '🔨', 'Путешествия': '✈️', 'Прочее': '📦',
}

export default function BudgetSettings({ onBack }: { onBack: () => void }) {
  const { lang } = useAppContext()
  const t = translations[lang]
  const tR = translations[lang].reports
  const [budgets, setBudgets] = useState<Record<string, number>>({})
  const [saving, setSaving] = useState<Record<string, boolean>>({})
  const [loaded, setLoaded] = useState(false)

  useEffect(() => {
    getBudgets()
      .then((data: { category: string; limit_amount: number }[]) => {
        const map: Record<string, number> = {}
        data.forEach(b => { map[b.category] = b.limit_amount })
        setBudgets(map)
      })
      .catch(() => {})
      .finally(() => setLoaded(true))
  }, [])

  const handleChange = (cat: string, val: string) => {
    const n = val === '' ? 0 : Math.max(0, Number(val))
    setBudgets(prev => {
      const next = { ...prev }
      if (n === 0) delete next[cat]
      else next[cat] = n
      return next
    })
  }

  const handleBlur = async (cat: string) => {
    const val = budgets[cat] ?? 0
    setSaving(prev => ({ ...prev, [cat]: true }))
    try {
      if (val > 0) {
        await setBudget(cat, val)
      } else {
        await deleteBudget(cat).catch(() => {})
      }
    } catch {}
    setSaving(prev => ({ ...prev, [cat]: false }))
  }

  const handleClear = async (cat: string) => {
    setBudgets(prev => {
      const next = { ...prev }
      delete next[cat]
      return next
    })
    try { await deleteBudget(cat) } catch {}
  }

  return (
    <div style={{ paddingBottom: 100 }}>
      <div style={{ padding: 'calc(var(--safe-top, 0px) + 12px) 20px 16px' }}>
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
        <p style={{ fontSize: 20, fontWeight: 700 }}>{t.budgets.title}</p>
        <p style={{ fontSize: 13, color: 'var(--text-3)', marginTop: 4 }}>{t.budgets.hint}</p>
      </div>

      {!loaded ? (
        <div style={{ textAlign: 'center', padding: 40, color: 'var(--text-3)' }}>...</div>
      ) : (
        <div style={{ padding: '0 16px', display: 'flex', flexDirection: 'column', gap: 8 }}>
          {EXPENSE_CATEGORIES.map(cat => {
            const val = budgets[cat] || 0
            return (
              <div key={cat} style={{
                background: 'var(--surface)', border: '1px solid var(--border)',
                borderRadius: 16, padding: '12px 14px',
                display: 'flex', alignItems: 'center', gap: 12,
              }}>
                <div style={{ width: 36, height: 36, borderRadius: 10, background: 'rgba(91,110,254,0.1)', display: 'flex', alignItems: 'center', justifyContent: 'center', fontSize: 18, flexShrink: 0 }}>
                  {CAT_ICONS[cat] || '📦'}
                </div>
                <div style={{ flex: 1, minWidth: 0 }}>
                  <p style={{ fontSize: 13, fontWeight: 500, marginBottom: 4 }}>{t.catLabels[cat] || cat}</p>
                  <div style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
                    <input
                      type="number"
                      inputMode="numeric"
                      value={val === 0 ? '' : val}
                      onChange={e => handleChange(cat, e.target.value)}
                      onBlur={() => handleBlur(cat)}
                      placeholder={t.budgets.noLimit}
                      style={{
                        flex: 1, padding: '7px 10px', borderRadius: 10,
                        border: `1px solid ${val > 0 ? 'var(--accent)' : 'var(--border)'}`,
                        background: 'var(--surface-2)', color: 'var(--text)',
                        fontSize: 14, fontWeight: val > 0 ? 600 : 400, outline: 'none',
                        opacity: saving[cat] ? 0.6 : 1,
                      }}
                    />
                    <span style={{ fontSize: 12, color: 'var(--text-3)', flexShrink: 0 }}>UZS</span>
                  </div>
                </div>
                {val > 0 && (
                  <button onClick={() => handleClear(cat)} style={{ background: 'none', border: 'none', cursor: 'pointer', padding: 4, opacity: 0.4, flexShrink: 0 }}>
                    <svg width="16" height="16" viewBox="0 0 24 24" fill="none">
                      <path d="M6 6l12 12M6 18L18 6" stroke="var(--text)" strokeWidth="2" strokeLinecap="round" />
                    </svg>
                  </button>
                )}
              </div>
            )
          })}
        </div>
      )}
    </div>
  )
}
