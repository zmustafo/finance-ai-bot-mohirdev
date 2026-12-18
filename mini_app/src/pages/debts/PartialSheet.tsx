import { useState } from 'react'
import { addDebtTx } from '../../api/client'
import { useAppContext } from '../../App'
import Sheet from '../../components/Sheet'
import { translations } from '../../i18n'
import { haptic } from '../../utils/haptic'
import type { Dir } from './AddDebtSheet'
import { fmtAmount, hasThirdDigit, parseAmount } from './format'

/* Лист «Частично» по прототипу docs/design/dolgi-prototype.html (partBody, validate, save).
   Запись — POST /api/debts/add_tx (договор API, 4.2); остаток — число карточки из ответа сервера (3.3), экран его не считает. */

const ACTION: Record<Dir, 'receive_return' | 'my_return'> = { they_owe: 'receive_return', i_owe: 'my_return' }
const PCTS = [25, 50, 75, 100]

export default function PartialSheet({ personName, dir, cur, rest, onClose, onSaved }: {
  personName: string
  dir: Dir
  cur: string
  rest: number
  onClose: () => void
  onSaved: () => void
}) {
  const { lang } = useAppContext()
  const t = translations[lang].debtsPerson
  const td = translations[lang].debts
  const ts = translations[lang].debtsSheet
  const [amount, setAmount] = useState('')
  const [desc, setDesc] = useState('')
  const [err, setErr] = useState<{ text: string; detail?: string } | null>(null)
  const [saving, setSaving] = useState(false)
  const restText = `${fmtAmount(rest)} ${cur}`

  const submit = async () => {
    const a = parseAmount(amount)
    const e = hasThirdDigit(amount) ? ts.errCents
      : a === null || !(a > 0) ? td.errAmount
        : a > rest ? t.tooMuch(restText) : null
    setErr(e ? { text: e } : null)
    if (e) { document.getElementById('f-pamount')?.focus(); return }
    setSaving(true)
    try {
      await addDebtTx({
        person_name: personName, action: ACTION[dir], amount: a as number, currency: cur,
        description: desc.trim() || undefined,
      })
      haptic.success()
      onSaved()
    } catch (ex: unknown) {
      haptic.error()
      const r = (ex as { response?: { status?: number; data?: { detail?: unknown } } })?.response
      const detail = r?.data?.detail
      // 409 — правило сервиса: строка словаря и текст сервиса как есть; 422 — только строка словаря (msg английский)
      setErr(r?.status === 409 ? { text: ts.errRefused, detail: typeof detail === 'string' ? detail : undefined }
        : r?.status === 422 ? { text: td.errAmount } : { text: td.errConn })
    } finally {
      setSaving(false)
    }
  }

  const footer = (
    <button type="button" className="btn-main" onClick={submit} disabled={saving}>
      {saving ? td.saving : `✓ ${td.save}`}
    </button>
  )

  return (
    // пока запись идёт, лист не закрывается: иначе сбой не увидят, а новый лист отправит второй POST
    <Sheet title={dir === 'they_owe' ? t.partThey : t.partMe} closeLabel={ts.closeSheet}
      onClose={saving ? () => {} : onClose} footer={footer} initialFocus="f-pamount">
      <p className="sub-head">{personName} · {t.rest(restText)}</p>
      <div className="field">
        <label htmlFor="f-pamount">{td.amountPlaceholder}</label>
        <div className="with-cur">
          <input id="f-pamount" className="inp big" inputMode="decimal" autoComplete="off" value={amount}
            {...(err ? { 'aria-invalid': true, 'aria-describedby': 'e-pamount' } : {})}
            onChange={e => { setAmount(e.target.value); setErr(null) }} />
          <span className="cur-tag">{cur}</span>
        </div>
        {err && (
          <div id="e-pamount" role="alert">
            <p className="err">{err.text}</p>
            {err.detail && <p className="err">{err.detail}</p>}
          </div>
        )}
        <div className="chips">
          {PCTS.map(p => (
            // доля остатка сервера, до копеек; 100 % — ровно остаток
            <button key={p} type="button" className="chip" data-pct={p}
              onClick={() => { setAmount(String(p === 100 ? rest : Math.round(rest * p) / 100)); setErr(null) }}>{p}%</button>
          ))}
        </div>
      </div>
      <div className="field">
        <label htmlFor="f-pdesc">{td.descOptional}</label>
        <input id="f-pdesc" className="inp" autoComplete="off" value={desc} onChange={e => setDesc(e.target.value)} />
      </div>
    </Sheet>
  )
}
