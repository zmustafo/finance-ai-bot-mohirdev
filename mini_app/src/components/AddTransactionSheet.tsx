import { useState, useEffect } from 'react'
import { haptic } from '../utils/haptic'
import { motion, AnimatePresence } from 'framer-motion'
import { createTransaction, updateTransaction } from '../api/client'
import { useAppContext } from '../App'
import { translations } from '../i18n'

/* ── Шаблоны платежей (localStorage) ── */
const TEMPLATES_KEY = 'payment_templates'

interface Template {
  id: string
  name: string
  amount: number
  category: string
  type: 'expense' | 'income'
}

function loadTemplates(): Template[] {
  try { return JSON.parse(localStorage.getItem(TEMPLATES_KEY) || '[]') } catch { return [] }
}
function saveTemplates(list: Template[]) {
  try { localStorage.setItem(TEMPLATES_KEY, JSON.stringify(list)) } catch {}
}

const CATEGORIES = {
  expense: [
    'Еда и рестораны', 'Транспорт', 'Коммуналка и связь', 'Покупки',
    'Развлечения', 'Здоровье', 'Образование', 'Одежда и обувь',
    'Красота и уход', 'Спорт', 'Дом и ремонт', 'Путешествия', 'Прочее',
  ],
  income: ['Зарплата', 'Фриланс', 'Подарок', 'Инвестиции', 'Прочее'],
}

const CAT_ICONS: Record<string, string> = {
  'Еда и рестораны': '🍔', 'Транспорт': '🚗', 'Коммуналка и связь': '💡',
  'Покупки': '🛍', 'Развлечения': '🎭', 'Здоровье': '💊',
  'Образование': '📚', 'Одежда и обувь': '👗', 'Красота и уход': '💅',
  'Спорт': '🏋️', 'Дом и ремонт': '🔨', 'Путешествия': '✈️', 'Прочее': '📦',
  'Зарплата': '💼', 'Фриланс': '💻', 'Подарок': '🎁', 'Инвестиции': '📈',
}

interface EditTx {
  id: number
  type: 'income' | 'expense'
  amount: number
  currency: string
  category?: string | null
  description?: string | null
}

interface Props {
  open: boolean
  onClose: () => void
  onSuccess: () => void
  editTx?: EditTx | null
}

export default function AddTransactionSheet({ open, onClose, onSuccess, editTx }: Props) {
  const { lang } = useAppContext()
  const t = translations[lang].add
  const tCat = translations[lang].catLabels
  const tTpl = translations[lang].templates
  const [type, setType]         = useState<'expense' | 'income'>('expense')
  const [amount, setAmount]     = useState('')
  const currency = 'UZS'
  const [category, setCategory] = useState('')
  const [desc, setDesc]         = useState('')
  const [loading, setLoading]   = useState(false)
  const [error, setError]       = useState('')
  const [templates, setTemplates]       = useState<Template[]>(loadTemplates)
  const [savingTpl, setSavingTpl]       = useState(false)
  const [tplName, setTplName]           = useState('')

  const applyTemplate = (tpl: Template) => {
    setType(tpl.type)
    setAmount(String(tpl.amount))
    setCategory(tpl.category)
    haptic.select()
  }

  const deleteTemplate = (id: string) => {
    const next = templates.filter(t => t.id !== id)
    setTemplates(next); saveTemplates(next)
  }

  const confirmSaveTemplate = () => {
    if (!tplName.trim() || !amount || Number(amount) <= 0) return
    const tpl: Template = {
      id: Date.now().toString(),
      name: tplName.trim(),
      amount: Number(amount),
      category,
      type,
    }
    const next = [...templates, tpl]
    setTemplates(next); saveTemplates(next)
    setSavingTpl(false); setTplName('')
    haptic.success()
  }

  useEffect(() => {
    if (open && editTx) {
      setType(editTx.type)
      setAmount(String(editTx.amount))
      setCategory(editTx.category || '')
      setDesc(editTx.description || '')
    } else if (open && !editTx) {
      setType('expense')
      setAmount('')
      setCategory('')
      setDesc('')
      setError('')
    }
  }, [open, editTx])

  const reset = () => {
    setAmount(''); setCategory(''); setDesc(''); setError('')
  }

  const handleClose = () => { reset(); onClose() }

  const handleSubmit = async () => {
    if (!amount || isNaN(Number(amount)) || Number(amount) <= 0) {
      setError(t.errAmount); return
    }
    setLoading(true); setError('')
    try {
      if (editTx) {
        await updateTransaction(editTx.id, {
          type, amount: Number(amount), currency,
          category: category || undefined,
          description: desc || undefined,
        })
      } else {
        await createTransaction({
          type, amount: Number(amount), currency,
          category: category || undefined,
          description: desc || undefined,
        })
      }
      haptic.success(); reset(); onSuccess()
    } catch (e: any) {
      haptic.error()
      // 404 правки — операцию уже удалили: строка словаря, а не «Долг не найден» договора API — трата могла не быть долгом
      const msg = editTx && e?.response?.status === 404 ? translations[lang].debtsPerson.undoGone
        : e?.response?.data?.detail || e?.message || t.errConn
      setError(typeof msg === 'string' ? msg : JSON.stringify(msg))
    } finally {
      setLoading(false)
    }
  }

  return (
    <AnimatePresence>
      {open && (
        <>
          {/* Оверлей */}
          <motion.div
            initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }}
            onClick={handleClose}
            style={{
              position: 'fixed', inset: 0, background: 'rgba(0,0,0,0.6)',
              zIndex: 200, backdropFilter: 'blur(4px)',
            }}
          />

          {/* Лист снизу */}
          <motion.div
            initial={{ y: '100%' }} animate={{ y: 0 }} exit={{ y: '100%' }}
            transition={{ type: 'spring', damping: 30, stiffness: 300 }}
            style={{
              position: 'fixed', bottom: 0, left: 0, right: 0,
              background: 'var(--surface)',
              borderRadius: '24px 24px 0 0',
              padding: '0 0 env(safe-area-inset-bottom)',
              zIndex: 201,
              maxHeight: '90vh',
              overflowY: 'auto',
            }}
          >
            {/* Ручка */}
            <div style={{ display: 'flex', justifyContent: 'center', padding: '12px 0 4px' }}>
              <div style={{ width: 36, height: 4, borderRadius: 2, background: 'rgba(255,255,255,0.15)' }} />
            </div>

            <div style={{ padding: '8px 20px 24px' }}>
              {/* Заголовок */}
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 20 }}>
                <p style={{ fontSize: 18, fontWeight: 700 }}>{editTx ? t.editTitle : t.title}</p>
                <button onClick={handleClose} style={{ background: 'none', border: 'none', cursor: 'pointer', padding: 4 }}>
                  <svg width="20" height="20" viewBox="0 0 24 24" fill="none">
                    <path d="M6 6l12 12M6 18L18 6" stroke="rgba(255,255,255,0.5)" strokeWidth="2" strokeLinecap="round" />
                  </svg>
                </button>
              </div>

              {/* Тип: Расход / Доход */}
              <div style={{
                display: 'grid', gridTemplateColumns: '1fr 1fr',
                background: 'var(--surface-2)', borderRadius: 14, padding: 4, marginBottom: 20,
              }}>
                {(['expense', 'income'] as const).map(typ => (
                  <button key={typ} onClick={() => { setType(typ); setCategory('') }} style={{
                    padding: '10px 0', border: 'none', cursor: 'pointer', borderRadius: 11,
                    background: type === typ
                      ? typ === 'expense' ? 'var(--red-bg)' : 'var(--green-bg)'
                      : 'transparent',
                    color: type === typ
                      ? typ === 'expense' ? 'var(--red)' : 'var(--green)'
                      : 'var(--text-3)',
                    fontWeight: 600, fontSize: 14, transition: 'all 0.2s',
                    outline: type === typ
                      ? `1px solid ${typ === 'expense' ? 'rgba(255,71,87,0.3)' : 'rgba(0,212,170,0.3)'}`
                      : '1px solid transparent',
                  }}>
                    {typ === 'expense' ? t.expenseBtn : t.incomeBtn}
                  </button>
                ))}
              </div>

              {/* Поле суммы */}
              <div style={{ marginBottom: 16 }}>
                <div style={{ display: 'flex', gap: 8, alignItems: 'center' }}>
                  <input
                    type="number"
                    inputMode="decimal"
                    placeholder="0"
                    value={amount}
                    onChange={e => setAmount(e.target.value)}
                    style={{
                      flex: 1, padding: '14px 16px', fontSize: 28, fontWeight: 700,
                      borderRadius: 14, border: '1px solid var(--border)',
                      background: 'var(--surface-2)', color: 'var(--text)',
                      outline: 'none', textAlign: 'right',
                    }}
                  />
                  <span style={{ fontSize: 14, fontWeight: 600, color: 'var(--text-3)', paddingRight: 4 }}>UZS</span>
                </div>
              </div>

              {/* Шаблоны */}
              {templates.length > 0 && (
                <div style={{ marginBottom: 14 }}>
                  <p style={{ fontSize: 12, color: 'var(--text-3)', marginBottom: 8, fontWeight: 500, textTransform: 'uppercase' as const, letterSpacing: 0.5 }}>{tTpl.title}</p>
                  <div style={{ display: 'flex', gap: 8, overflowX: 'auto', scrollbarWidth: 'none' as const, paddingBottom: 2 }}>
                    {templates.map(tpl => (
                      <div key={tpl.id} style={{ display: 'flex', alignItems: 'center', gap: 0, flexShrink: 0 }}>
                        <button onClick={() => applyTemplate(tpl)} style={{
                          padding: '7px 12px', borderRadius: '20px 0 0 20px',
                          border: '1px solid var(--border)', borderRight: 'none',
                          background: 'var(--surface-2)', cursor: 'pointer',
                          fontSize: 13, fontWeight: 500, color: 'var(--text)',
                          whiteSpace: 'nowrap' as const,
                        }}>
                          {CAT_ICONS[tpl.category] || '📦'} {tpl.name}
                        </button>
                        <button onClick={() => deleteTemplate(tpl.id)} style={{
                          padding: '7px 8px', borderRadius: '0 20px 20px 0',
                          border: '1px solid var(--border)',
                          background: 'var(--surface-2)', cursor: 'pointer',
                          fontSize: 11, color: 'var(--text-3)',
                        }}>✕</button>
                      </div>
                    ))}
                  </div>
                </div>
              )}

              {/* Категории */}
              <p style={{ fontSize: 12, color: 'var(--text-3)', marginBottom: 10, fontWeight: 500, textTransform: 'uppercase', letterSpacing: 0.5 }}>{t.category}</p>
              <div style={{ display: 'grid', gridTemplateColumns: 'repeat(4, 1fr)', gap: 8, marginBottom: 16 }}>
                {CATEGORIES[type].map(cat => {
                  const active = category === cat
                  return (
                    <button key={cat} onClick={() => setCategory(active ? '' : cat)} style={{
                      padding: '10px 4px', borderRadius: 12, border: 'none', cursor: 'pointer',
                      background: active ? 'rgba(91,110,254,0.2)' : 'var(--surface-2)',
                      display: 'flex', flexDirection: 'column', alignItems: 'center', gap: 4,
                      outline: active ? '1px solid rgba(91,110,254,0.5)' : '1px solid transparent',
                      transition: 'all 0.15s',
                    }}>
                      <span style={{ fontSize: 20 }}>{CAT_ICONS[cat] || '📦'}</span>
                      <span style={{ fontSize: 9, color: active ? 'var(--accent-2)' : 'var(--text-3)', textAlign: 'center', lineHeight: 1.2 }}>{tCat[cat] || cat}</span>
                    </button>
                  )
                })}
              </div>

              {/* Описание */}
              <input
                type="text"
                placeholder={t.descOptional}
                value={desc}
                onChange={e => setDesc(e.target.value)}
                style={{
                  width: '100%', padding: '12px 16px', borderRadius: 14,
                  border: '1px solid var(--border)', background: 'var(--surface-2)',
                  color: 'var(--text)', fontSize: 14, marginBottom: 16, outline: 'none',
                }}
              />

              {/* Сохранить как шаблон */}
              {!editTx && (
                savingTpl ? (
                  <div style={{ display: 'flex', gap: 8, marginBottom: 12, alignItems: 'center' }}>
                    <input
                      value={tplName}
                      onChange={e => setTplName(e.target.value)}
                      placeholder={tTpl.templateName}
                      autoFocus
                      style={{ flex: 1, padding: '10px 14px', borderRadius: 12, border: '1px solid var(--border)', background: 'var(--surface-2)', color: 'var(--text)', fontSize: 14, outline: 'none' }}
                    />
                    <button onClick={confirmSaveTemplate} style={{ padding: '10px 14px', borderRadius: 12, border: 'none', background: 'var(--accent)', color: '#fff', fontSize: 13, fontWeight: 600, cursor: 'pointer', whiteSpace: 'nowrap' }}>
                      {tTpl.save}
                    </button>
                    <button onClick={() => { setSavingTpl(false); setTplName('') }} style={{ padding: '10px 12px', borderRadius: 12, border: '1px solid var(--border)', background: 'none', color: 'var(--text-3)', fontSize: 13, cursor: 'pointer' }}>
                      ✕
                    </button>
                  </div>
                ) : (
                  <button onClick={() => setSavingTpl(true)} style={{ display: 'flex', alignItems: 'center', gap: 6, marginBottom: 12, background: 'none', border: 'none', cursor: 'pointer', fontSize: 13, color: 'var(--text-3)', padding: '4px 0' }}>
                    ⭐ {tTpl.saveTemplate}
                  </button>
                )
              )}

              {error && (
                <p style={{ color: 'var(--red)', fontSize: 13, marginBottom: 12, textAlign: 'center' }}>{error}</p>
              )}

              {/* Кнопка сохранить */}
              <motion.button
                whileTap={{ scale: 0.97 }}
                onClick={handleSubmit}
                disabled={loading}
                style={{
                  width: '100%', padding: '16px', borderRadius: 16, border: 'none',
                  background: loading ? 'rgba(91,110,254,0.4)' : 'var(--accent)',
                  color: '#fff', fontSize: 16, fontWeight: 700, cursor: loading ? 'not-allowed' : 'pointer',
                  display: 'flex', alignItems: 'center', justifyContent: 'center', gap: 8,
                }}
              >
                {loading
                  ? <><div style={{ width: 18, height: 18, border: '2px solid rgba(255,255,255,0.3)', borderTop: '2px solid #fff', borderRadius: '50%', animation: 'spin 0.7s linear infinite' }} /> {t.saving}</>
                  : editTx ? t.saveChanges : t.save}
              </motion.button>
            </div>
          </motion.div>
        </>
      )}
    </AnimatePresence>
  )
}
