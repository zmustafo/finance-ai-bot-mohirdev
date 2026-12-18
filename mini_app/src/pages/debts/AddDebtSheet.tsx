import { useState } from 'react'
import { createDebt } from '../../api/client'
import { useAppContext } from '../../App'
import Sheet from '../../components/Sheet'
import { translations } from '../../i18n'
import { haptic } from '../../utils/haptic'
import { hasThirdDigit, isoDay, parseAmount } from './format'

/* Лист «Новый долг» по прототипу docs/design/dolgi-prototype.html (addBody, validate, save).
   Запись — POST /api/debts/ (договор API, 4.1): точное person_name из списка, новый человек появляется сам. */

export type Dir = 'they_owe' | 'i_owe'
type Field = 'name' | 'amount' | 'cur' | 'dir' | 'due' | 'desc'
type Errors = Partial<Record<Field, string>>

const CURS = ['UZS', 'USD', 'RUB'] as const
// поле сервера (loc[-1] у 422) → поле листа
const FIELD_OF: Record<string, Field> = {
  person_name: 'name', amount: 'amount', currency: 'cur', direction: 'dir', due_date: 'due', description: 'desc',
}

export default function AddDebtSheet({ names, name: name0 = '', dir: dir0 = 'they_owe', onClose, onSaved }: {
  names: string[]
  name?: string
  dir?: Dir
  onClose: () => void
  onSaved: () => void
}) {
  const { lang } = useAppContext()
  const t = translations[lang].debtsSheet
  const td = translations[lang].debts
  const [name, setName] = useState(name0)
  const [amount, setAmount] = useState('')
  const [cur, setCur] = useState<string>('UZS')
  const [dir, setDir] = useState<Dir>(dir0)
  const [due, setDue] = useState('')
  const [desc, setDesc] = useState('')
  const [err, setErr] = useState<Errors>({})
  const [fail, setFail] = useState<{ text: string; detail?: string } | null>(null)
  const [saving, setSaving] = useState(false)

  const key = name.trim().toLowerCase()
  const match = key ? names.find(n => n.toLowerCase() === key) ?? null : null
  const hint = key ? (match ? t.exists(match) : td.newPerson) : ''
  const dues: [string, string][] = [['', t.noDue], [isoDay(7), t.week], [isoDay(30), t.month]]
  const msgFor = (f: Field) => (f === 'amount' ? td.errAmount : f === 'name' ? td.errName : t.errField)
  const focus = (f: Field) => document.getElementById(`f-${f}`)?.focus()
  const clear = (f: Field) => { if (err[f]) setErr(e => ({ ...e, [f]: undefined })) }

  const submit = async () => {
    const a = parseAmount(amount)
    const e: Errors = {}
    if (!name.trim()) e.name = td.errName
    if (hasThirdDigit(amount)) e.amount = t.errCents
    else if (a === null || !(a > 0)) e.amount = td.errAmount
    setErr(e); setFail(null)
    if (e.name || e.amount) { focus(e.name ? 'name' : 'amount'); return }
    setSaving(true)
    try {
      await createDebt({
        direction: dir, person_name: match ?? name.trim(), amount: a as number, currency: cur,
        description: desc.trim() || undefined, due_date: due || undefined,
      })
      haptic.success()
      onSaved()
    } catch (ex: unknown) {
      haptic.error()
      const r = (ex as { response?: { status?: number; data?: { detail?: unknown } } })?.response
      const detail = r?.data?.detail
      if (r?.status === 409) {
        setFail({ text: t.errRefused, detail: typeof detail === 'string' ? detail : undefined })
      } else if (r?.status === 422 && Array.isArray(detail)) {
        // msg сервера (английский) не показываем — только строку словаря у поля loc[-1]
        const fe: Errors = {}
        for (const d of detail as { loc?: unknown[] }[]) {
          const f = FIELD_OF[String(d?.loc?.[d.loc.length - 1] ?? '')]
          if (f) fe[f] = msgFor(f)
        }
        const first = (Object.keys(fe) as Field[])[0]
        if (first) { setErr(fe); focus(first) } else setFail({ text: t.errRefused })
      } else {
        setFail({ text: td.errConn })
      }
    } finally {
      setSaving(false)
    }
  }

  const errP = (f: Field) => err[f] ? <p className="err" id={`e-${f}`}>{err[f]}</p> : null
  const inv = (f: Field) => err[f] ? { 'aria-invalid': true as const, 'aria-describedby': `e-${f}` } : {}

  const footer = (
    <>
      {fail && (
        <div className="foot-err" role="alert">
          <p className="err">{fail.text}</p>
          {fail.detail && <p className="err">{fail.detail}</p>}
        </div>
      )}
      <button type="button" className="btn-main" onClick={submit} disabled={saving}>
        {saving ? td.saving : `✓ ${td.save}`}
      </button>
    </>
  )

  return (
    // пока запись идёт, лист не закрывается (Esc, фон, «Закрыть»): иначе сбой не увидят, а новый лист отправит второй POST
    <Sheet title={td.newDebt} closeLabel={t.closeSheet} onClose={saving ? () => {} : onClose} footer={footer} initialFocus={name0 ? 'f-amount' : 'f-name'}>
      <div className="field">
        <label htmlFor="f-name">{td.personName}</label>
        <input id="f-name" className="inp" autoComplete="off" value={name} {...inv('name')}
          onChange={e => { setName(e.target.value); clear('name') }} />
        {errP('name')}
        <p className="hint" aria-live="polite">{hint}</p>
        {names.length > 0 && (
          <>
            <p className="lbl2">{t.pick}</p>
            <div className="chips scroll">
              {names.map(n => (
                <button key={n} type="button" className="chip" aria-pressed={match === n}
                  onClick={() => { setName(n); clear('name'); focus('amount') }}>{n}</button>
              ))}
            </div>
          </>
        )}
      </div>

      <div className="field">
        <label htmlFor="f-amount">{td.amountPlaceholder}</label>
        <input id="f-amount" className="inp big" inputMode="decimal" autoComplete="off" value={amount} {...inv('amount')}
          onChange={e => { setAmount(e.target.value); clear('amount') }} />
        {errP('amount')}
      </div>

      <div className="field" role="group" aria-labelledby="l-cur">
        <p className="lbl" id="l-cur">{t.cur}</p>
        <div className="seg3" id="f-cur" tabIndex={-1}>
          {CURS.map(c => (
            <button key={c} type="button" className="opt" aria-pressed={cur === c} onClick={() => { setCur(c); clear('cur') }}>{c}</button>
          ))}
        </div>
        {errP('cur')}
      </div>

      <div className="field" role="group" aria-labelledby="l-dir">
        <p className="lbl" id="l-dir">{t.dirLabel}</p>
        <div className="seg2" id="f-dir" tabIndex={-1}>
          <button type="button" className="opt they" data-dir="they_owe" aria-pressed={dir === 'they_owe'}
            onClick={() => { setDir('they_owe'); clear('dir') }}>{t.gave}</button>
          <button type="button" className="opt me" data-dir="i_owe" aria-pressed={dir === 'i_owe'}
            onClick={() => { setDir('i_owe'); clear('dir') }}>{t.took}</button>
        </div>
        <p className="hint"><span className={`dot ${dir === 'they_owe' ? 'they' : 'me'}`} aria-hidden="true" />{dir === 'they_owe' ? t.toThey : t.toMe}</p>
        {errP('dir')}
      </div>

      <div className="field" role="group" aria-labelledby="l-due">
        <p className="lbl" id="l-due">{td.dueDate}</p>
        <div className="chips">
          {dues.map(([v, l]) => (
            <button key={l} type="button" className="chip" data-due={v} aria-pressed={due === v}
              onClick={() => { setDue(v); clear('due') }}>{l}</button>
          ))}
        </div>
        <input id="f-due" className="inp" type="date" min={isoDay(0)} value={due} aria-labelledby="l-due" {...inv('due')}
          onChange={e => { setDue(e.target.value); clear('due') }} style={{ marginTop: 8 }} />
        {errP('due')}
      </div>

      <div className="field">
        <label htmlFor="f-desc">{td.descOptional}</label>
        <input id="f-desc" className="inp" autoComplete="off" value={desc} {...inv('desc')}
          onChange={e => { setDesc(e.target.value); clear('desc') }} />
        {errP('desc')}
      </div>
    </Sheet>
  )
}
