import { useEffect, useState } from 'react'
import { getDashboard, getPersons } from '../../api/client'
import { useAppContext } from '../../App'
import DueBadge from '../../components/DueBadge'
import Toast from '../../components/Toast'
import { translations } from '../../i18n'
import type { DashboardData, PersonSummary } from '../../types'
import AddDebtSheet from './AddDebtSheet'
import type { Dir } from './AddDebtSheet'
import { fmtAmount, sortCurrencies } from './format'
import './debts.css'

/* Список вкладки «Долги» по прототипу docs/design/dolgi-prototype.html (listView).
   Суммы и итоги — числа сервера как пришли (договор API, 3.1–3.2): экран их не складывает и не пересчитывает. */

type Totals = NonNullable<DashboardData['debts']['by_currency']>
type Loaded = { persons: PersonSummary[]; totals: Totals | null }
type Status = { kind: 'loading' } | { kind: 'error' } | { kind: 'ready'; data: Loaded }

const DIRS: Dir[] = ['they_owe', 'i_owe']
const CLS: Record<Dir, string> = { they_owe: 'they', i_owe: 'me' }
const SIGN: Record<Dir, string> = { they_owe: '+', i_owe: '−' }

const initials = (name: string) => name.trim().split(/\s+/).map(w => w[0]).join('').slice(0, 2).toUpperCase()
const hasDebt = (p: PersonSummary, dir: Dir) => Object.values(p[dir]).some(v => v > 0)
// Ближайший срок пары; без срока — '9999', чтобы уйти в конец раздела
const nearestDue = (p: PersonSummary, dir: Dir) =>
  Object.values(p.due?.[dir] ?? {}).filter((d): d is string => !!d).sort()[0] ?? null
const sortKey = (p: PersonSummary, dir: Dir) => nearestDue(p, dir) ?? '9999'

function Money({ dir, amount, cur }: { dir: Dir; amount: number; cur: string }) {
  return <>{SIGN[dir]}{fmtAmount(amount)} <span className="cur">{cur}</span></>
}

const PlusIcon = () => (
  <svg width="20" height="20" viewBox="0 0 24 24" fill="none" aria-hidden="true">
    <path d="M12 5v14M5 12h14" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" />
  </svg>
)

// reloadKey — от корня (pages/Debts.tsx): после «Отменить» список загружается заново
export default function List({ onSelect, reloadKey = 0 }: { onSelect: (name: string) => void; reloadKey?: number }) {
  const { lang } = useAppContext()
  const t = translations[lang].debtsList
  const td = translations[lang].debts
  const ts = translations[lang].debtsSheet
  const [status, setStatus] = useState<Status>({ kind: 'loading' })
  const [attempt, setAttempt] = useState(0)
  const [sheet, setSheet] = useState<{ name?: string; dir?: Dir } | null>(null)
  const [saved, setSaved] = useState(0)  // номер записи для «Записано»; 0 — не показывать

  useEffect(() => {
    if (!saved) return
    const id = setTimeout(() => setSaved(0), 6000)  // как тост прототипа
    return () => clearTimeout(id)
  }, [saved])

  useEffect(() => {
    let alive = true
    Promise.all([getPersons(), getDashboard()])
      .then(([persons, dash]: [PersonSummary[], DashboardData]) => {
        if (alive) setStatus({ kind: 'ready', data: { persons, totals: dash?.debts?.by_currency ?? null } })
      })
      .catch(() => { if (alive) setStatus({ kind: 'error' }) })
    return () => { alive = false }
  }, [attempt, reloadKey])

  const retry = () => { setStatus({ kind: 'loading' }); setAttempt(a => a + 1) }
  const persons = status.kind === 'ready' ? status.data.persons : []
  const state = status.kind === 'ready' ? (persons.length ? 'list' : 'empty') : status.kind

  const row = (p: PersonSummary, dir: Dir | null) => {
    const due = dir && nearestDue(p, dir)
    const sub = dir ? (due ? <DueBadge due={due} /> : null) : (p.total_count > 0 ? td.allClosed : td.historyEmpty)
    return (
      <li key={p.person_name} className={`row ${dir ? CLS[dir] : 'zero'}`}>
        <button type="button" className="row-main" onClick={() => onSelect(p.person_name)}>
          <span className="ava" aria-hidden="true">{initials(p.person_name)}</span>
          <span className="name">{p.person_name}</span>
          <span className="amts">
            {dir && sortCurrencies(Object.keys(p[dir]).filter(c => p[dir][c] > 0)).map(c => (
              <span key={c} className="amt">
                <span className="sr-only">{dir === 'they_owe' ? t.theyOwe : t.iOwe}: </span>
                <Money dir={dir} amount={p[dir][c]} cur={c} />
              </span>
            ))}
          </span>
          {sub && <span className="sub">{sub}</span>}
        </button>
        <button type="button" className="row-add" aria-label={ts.addFor(p.person_name)}
          onClick={() => setSheet({ name: p.person_name, dir: dir ?? 'they_owe' })}><PlusIcon /></button>
      </li>
    )
  }

  const totalsCol = (dir: Dir, sums: Record<string, number>) => {
    const curs = sortCurrencies(Object.keys(sums).filter(c => sums[c] > 0))
    return (
      <div className={`tot ${CLS[dir]}`}>
        <p className="tot-h"><span className={`dot ${CLS[dir]}`} aria-hidden="true" />{dir === 'they_owe' ? t.theyOwe : t.iOwe}</p>
        {curs.length
          ? curs.map(c => <p key={c} className="tot-amt"><Money dir={dir} amount={sums[c]} cur={c} /></p>)
          : <p className="tot-none">{t.nothing}</p>}
      </div>
    )
  }

  let body: React.ReactNode
  if (status.kind === 'loading') {
    body = (
      <div className="sk-list" aria-busy="true">
        <p className="sr-only" role="status">{t.loading}</p>
        <div className="sk wide" /><div className="sk" /><div className="sk" /><div className="sk" /><div className="sk" />
      </div>
    )
  } else if (status.kind === 'error') {
    body = (
      <div className="center" role="alert">
        <p className="big" aria-hidden="true">⚠️</p>
        <h2>{t.errTitle}</h2>
        <p>{t.errHint}</p>
        <p className="code">{td.errConn}</p>
        <button type="button" className="btn-main inline" onClick={retry}>{t.retry}</button>
      </div>
    )
  } else if (!persons.length) {
    body = (
      <div className="center">
        <p className="big" aria-hidden="true">🤝</p>
        <h2>{t.emptyTitle}</h2>
        <p>{t.emptyHint}</p>
      </div>
    )
  } else {
    const { totals } = status.data
    const zero = persons.filter(p => !hasDebt(p, 'they_owe') && !hasDebt(p, 'i_owe'))
    body = (
      <>
        {totals && (
          <section className="totals" aria-label={t.totals}>
            {totalsCol('they_owe', totals.they_owe)}
            {totalsCol('i_owe', totals.i_owe)}
          </section>
        )}
        {DIRS.map(dir => {
          // долги в обе стороны — человек в обоих разделах, без взаимозачёта
          const ps = persons.filter(p => hasDebt(p, dir)).sort((a, b) => sortKey(a, dir).localeCompare(sortKey(b, dir)))
          if (!ps.length) return null
          return (
            <section key={dir} className="sec" aria-labelledby={`sec-${dir}`}>
              <h2 id={`sec-${dir}`}><span className={`dot ${CLS[dir]}`} aria-hidden="true" />{dir === 'they_owe' ? t.theyOwe : t.iOwe} · {ps.length}</h2>
              <ul className="rows">{ps.map(p => row(p, dir))}</ul>
            </section>
          )
        })}
        {zero.length > 0 && (
          <section className="sec" aria-labelledby="sec-zero">
            <h2 id="sec-zero">{t.noDebt} · {zero.length}</h2>
            <ul className="rows">{zero.map(p => row(p, null))}</ul>
          </section>
        )}
      </>
    )
  }

  return (
    <div className="debts-list" data-state={state}>
      <div className="top"><h1>{translations[lang].nav.debts}</h1></div>
      {body}
      <Toast text={saved > 0 ? ts.saved : null} />
      <div className="bar">
        <button type="button" className="btn-main" onClick={() => setSheet({})}><PlusIcon /><span>{td.newDebt}</span></button>
      </div>
      {sheet && (
        <AddDebtSheet
          names={persons.map(p => p.person_name)} name={sheet.name} dir={sheet.dir}
          onClose={() => setSheet(null)}
          // список загружается заново без заглушек: строки и кнопка, с которой открыли лист, остаются на месте
          onSaved={() => { setSheet(null); setSaved(n => n + 1); setAttempt(a => a + 1) }}
        />
      )}
    </div>
  )
}
