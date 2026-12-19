import { useState } from 'react'
import { updateTransaction } from '../../api/client'
import { useAppContext } from '../../App'
import Sheet from '../../components/Sheet'
import { translations } from '../../i18n'
import type { PersonTx } from '../../types'
import { haptic } from '../../utils/haptic'

/* Лист правки операции по прототипу docs/design/dolgi-prototype.html (editBody); перенесён из Person.tsx.
   Запрос — PUT /api/transactions/{id} (договор API, 4.5): только изменённые поля, type и currency не шлются.
   Пределы суммы экран заранее не считает: отказ 409 — внизу листа; 404 — лист закрывается, карточка сообщает
   и перезагружается (договор API, раздел 2). */

type Field = 'amount' | 'description' | 'date'
type ApiError = { response?: { status?: number; data?: { detail?: unknown } } }

export default function EditTxSheet({ tx, onClose, onSuccess, onGone }: {
  tx: PersonTx; onClose: () => void; onSuccess: () => void; onGone: () => void
}) {
  const { lang } = useAppContext()
  const t = translations[lang].debts
  const tp = translations[lang].debtsPerson
  const ts = translations[lang].debtsSheet
  const [amount, setAmount] = useState(String(tx.amount))
  const [desc, setDesc] = useState(tx.description ?? '')
  const [date, setDate] = useState(tx.date.slice(0, 10))
  const [saving, setSaving] = useState(false)
  const [fieldErr, setFieldErr] = useState<Field | null>(null)
  const [error, setError] = useState<{ text: string; detail?: string } | null>(null)

  const submit = async () => {
    const val = Number(amount)
    if (!val || val <= 0) { setFieldErr('amount'); setError(null); document.getElementById('f-eamount')?.focus(); return }
    // только то, что изменили: несменённая дата иначе сбросила бы время операции на сервере
    const body: { amount?: number; description?: string | null; date?: string } = {}
    if (val !== tx.amount) body.amount = val
    if ((desc.trim() || null) !== (tx.description ?? null)) body.description = desc.trim() || null
    if (date && date !== tx.date.slice(0, 10)) body.date = date
    if (!Object.keys(body).length) { onClose(); return }
    setSaving(true); setFieldErr(null); setError(null)
    try {
      await updateTransaction(tx.id, body)
      haptic.success(); onSuccess()
    } catch (e: unknown) {
      haptic.error()
      const r = (e as ApiError)?.response
      const detail = r?.data?.detail
      const text = typeof detail === 'string' ? detail : undefined
      if (r?.status === 422 && Array.isArray(detail)) {
        // 422 — строка словаря у поля loc[-1]; msg сервера английский, не показывается
        const loc = (detail[0] as { loc?: unknown[] })?.loc
        const f = loc?.[loc.length - 1]
        setFieldErr(f === 'description' || f === 'date' ? f : 'amount')
      } else if (r?.status === 404) { onGone(); return }
      else if (r?.status === 409) setError({ text: ts.errRefused, detail: text })
      else setError({ text: t.errConn })
      setSaving(false)
    }
  }

  const invalid = (f: Field, id: string) => fieldErr === f ? { 'aria-invalid': true, 'aria-describedby': id } : {}
  const fieldMsg = (f: Field, id: string) => fieldErr === f &&
    <p id={id} className="err" role="alert">{f === 'amount' ? t.errAmount : ts.errField}</p>

  const footer = (
    <>
      {error && (
        <div className="foot-err" role="alert">
          <p className="err">{error.text}</p>
          {error.detail && <p className="err">{error.detail}</p>}
        </div>
      )}
      <button type="button" className="btn-main" data-act="save-op" onClick={submit} disabled={saving}>
        {saving ? t.saving : `✓ ${t.save}`}
      </button>
    </>
  )

  return (
    // пока запись идёт, лист не закрывается, как «Новый долг» и «Частично»
    <Sheet title={t.editTxTitle} closeLabel={ts.closeSheet} onClose={saving ? () => {} : onClose}
      footer={footer} initialFocus="f-eamount">
      <div className="field">
        <label htmlFor="f-eamount">{t.amountPlaceholder}</label>
        <div className="with-cur">
          <input id="f-eamount" className="inp big" type="number" inputMode="decimal" min="0" step="any" value={amount}
            {...invalid('amount', 'e-eamount')}
            onChange={e => { setAmount(e.target.value); setFieldErr(null) }} />
          <span className="cur-tag">{tx.currency}</span>
        </div>
        {fieldMsg('amount', 'e-eamount')}
      </div>
      <div className="field">
        <label htmlFor="f-edesc">{t.descOptional}</label>
        <input id="f-edesc" className="inp" autoComplete="off" value={desc} {...invalid('description', 'e-edesc')}
          onChange={e => { setDesc(e.target.value); setFieldErr(null) }} />
        {fieldMsg('description', 'e-edesc')}
      </div>
      <div className="field">
        <label htmlFor="f-edate">{tp.opDate}</label>
        <input id="f-edate" className="inp" type="date" value={date} {...invalid('date', 'e-edate')}
          onChange={e => { setDate(e.target.value); setFieldErr(null) }} />
        {fieldMsg('date', 'e-edate')}
      </div>
    </Sheet>
  )
}
