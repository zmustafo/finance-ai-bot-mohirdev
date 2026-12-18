import { useEffect, useState, useCallback } from 'react'
import { haptic } from '../../utils/haptic'
import { ListSkeleton } from '../../components/Skeleton'
import DueBadge from '../../components/DueBadge'
import Sheet from '../../components/Sheet'
import { getPersonDetail, deleteTransaction, updateTransaction, deletePerson, generateDebtReport, closePersonDebts } from '../../api/client'
import { useAppContext } from '../../App'
import { translations } from '../../i18n'
import type { PersonDetailData, PersonTx } from '../../types'
import AddDebtSheet from './AddDebtSheet'
import type { Dir } from './AddDebtSheet'
import PartialSheet from './PartialSheet'
import { fmtAmount, sortCurrencies } from './format'
import './debts.css'

/* Карточка человека по прототипу docs/design/dolgi-prototype.html (personView, bal, tx, editBody, reportBody).
   Остатки и сроки — из ответа GET /api/debts/persons/{имя} (договор API, 3.3) как пришли: экран их не считает.
   Удаление человека, правка и удаление операции, отчёт — прежние запросы; листы — на общем components/Sheet. */

const DIRS: Dir[] = ['they_owe', 'i_owe']
const CLS: Record<Dir, string> = { they_owe: 'they', i_owe: 'me' }
const SIGN: Record<Dir, string> = { they_owe: '+', i_owe: '−' }

const PlusIcon = () => (
  <svg width="20" height="20" viewBox="0 0 24 24" fill="none" aria-hidden="true">
    <path d="M12 5v14M5 12h14" stroke="currentColor" strokeWidth="2.5" strokeLinecap="round" />
  </svg>
)
const TrashIcon = () => (
  <svg width="18" height="18" viewBox="0 0 24 24" fill="none" aria-hidden="true" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
    <path d="M3 6h18M8 6V4h8v2M19 6l-1 14a2 2 0 01-2 2H8a2 2 0 01-2-2L5 6M10 11v6M14 11v6" />
  </svg>
)
const EditIcon = () => (
  <svg width="18" height="18" viewBox="0 0 24 24" fill="none" aria-hidden="true" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
    <path d="M11 4H4a2 2 0 00-2 2v14a2 2 0 002 2h14a2 2 0 002-2v-7" />
    <path d="M18.5 2.5a2.121 2.121 0 013 3L12 15l-4 1 1-4 9.5-9.5z" />
  </svg>
)

type Closed = { id: number; amount: number; currency: string }

export default function Person({ personName, onBack, onClosed, reloadKey = 0 }: {
  personName: string
  onBack: () => void
  onClosed?: (res: Closed) => void  // ответ «Закрыть» — корню (pages/Debts.tsx): он держит «Отменить» 6 секунд
  reloadKey?: number                // растёт у корня после «Отменить» — карточка загружается заново
}) {
  const { lang } = useAppContext()
  const t = translations[lang].debts
  const tp = translations[lang].debtsPerson
  const tl = translations[lang].debtsList
  const [data, setData] = useState<PersonDetailData | null>(null)
  const [loading, setLoading] = useState(true)
  const [addDir, setAddDir] = useState<Dir | null>(null)
  const [partial, setPartial] = useState<{ dir: Dir; cur: string; rest: number } | null>(null)
  const [editTx, setEditTx] = useState<PersonTx | null>(null)
  const [deletingPerson, setDeletingPerson] = useState(false)
  const [reportOpen, setReportOpen] = useState(false)
  const [closing, setClosing] = useState(false)
  const [closeErr, setCloseErr] = useState<{ key: string; text: string; detail?: string } | null>(null)
  const ts = translations[lang].debtsSheet
  const tReports = translations[lang].reports

  const load = useCallback((silent = false) => {
    if (!silent) setLoading(true)
    getPersonDetail(personName).then(setData).finally(() => setLoading(false))
  }, [personName])

  // первая загрузка — с заглушками (loading с начала true), повторные по reloadKey — без них
  useEffect(() => { load(true) }, [load, reloadKey])

  const hasTx = (data?.transactions.length ?? 0) > 0
  // пары направление–валюта с остатком > 0; старый сервер остатков не отдаёт — тогда карточек нет
  const hasRest = !!data?.they_owe && !!data?.i_owe
  const pairs = hasRest ? DIRS.flatMap(dir => {
    const sums = data?.[dir] ?? {}
    return sortCurrencies(Object.keys(sums).filter(c => sums[c] > 0))
      .map(cur => ({ dir, cur, rest: sums[cur], due: data?.due?.[dir]?.[cur] ?? null }))
  }) : []

  const handleDeletePerson = async () => {
    if (!confirm(t.confirmDelete)) return
    setDeletingPerson(true)
    try {
      await deletePerson(personName)
      onBack()
    } catch { /* ignore */ } finally { setDeletingPerson(false) }
  }

  // без вопроса «вы уверены?» (ответ владельца, docs/design/README.md); сумму считает сервер, число — из ответа
  const handleClose = async (dir: Dir, cur: string) => {
    if (closing) return
    const key = `${dir}-${cur}`
    setClosing(true); setCloseErr(null)
    try {
      const res: Closed = await closePersonDebts(personName, dir, cur)
      haptic.success()
      onClosed?.(res)
      load(true)
    } catch (ex: unknown) {
      haptic.error()
      const r = (ex as { response?: { status?: number; data?: { detail?: unknown } } })?.response
      const detail = r?.data?.detail
      // 409 — правило сервиса: строка словаря и текст сервиса как есть; карточка не меняется
      setCloseErr(r ? { key, text: ts.errRefused, detail: r.status === 409 && typeof detail === 'string' ? detail : undefined }
        : { key, text: t.errConn })
    } finally {
      setClosing(false)
    }
  }

  const handleDeleteTx = async (id: number) => {
    if (!confirm(t.confirmDelete)) return
    try {
      await deleteTransaction(id)
      load()
    } catch { /* ignore */ }
  }

  return (
    <div className="debts-person" data-state={loading ? 'loading' : data ? 'ready' : 'error'}>
      {addDir && (
        <AddDebtSheet names={[personName]} name={personName} dir={addDir}
          onClose={() => setAddDir(null)}
          onSaved={() => { setAddDir(null); load(true) }} />
      )}
      {partial && (
        <PartialSheet personName={personName} dir={partial.dir} cur={partial.cur} rest={partial.rest}
          onClose={() => setPartial(null)}
          onSaved={() => { setPartial(null); load(true) }} />
      )}
      {editTx !== null && (
        <EditTxSheet tx={editTx} onClose={() => setEditTx(null)}
          onSuccess={() => { setEditTx(null); load(true) }} />
      )}
      {reportOpen && (
        <ReportSheet personName={personName} txCount={data?.transactions.length ?? 0} onClose={() => setReportOpen(false)} />
      )}

      <div className="top">
        <button type="button" className="back" onClick={onBack}>
          <svg width="18" height="18" viewBox="0 0 24 24" fill="none" aria-hidden="true">
            <path d="M15 18l-6-6 6-6" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" />
          </svg>
          <span>{t.back}</span>
        </button>
        <h1>{personName}</h1>
        {/* Удалить человека — только если нет ни одной транзакции */}
        {!hasTx && !loading && (
          <button type="button" className="icon-btn danger" data-act="del-person" aria-label={tp.delPerson}
            onClick={handleDeletePerson} disabled={deletingPerson}><TrashIcon /></button>
        )}
      </div>

      {pairs.map(({ dir, cur, rest, due }) => {
        const sum = `${fmtAmount(rest)} ${cur}`
        return (
          <div key={`${dir}-${cur}`} className={`bal ${CLS[dir]}`} data-dir={dir} data-cur={cur}>
            <div className="bal-in">
              <div className="bal-top">
                <p className="bal-dir"><span className={`dot ${CLS[dir]}`} aria-hidden="true" />{dir === 'they_owe' ? tl.theyOwe : tl.iOwe}</p>
                <p className="bal-amt">{SIGN[dir]}{fmtAmount(rest)} <span className="cur">{cur}</span></p>
              </div>
              {due && <p className="bal-due"><DueBadge due={due} /></p>}
              <div className="bal-act">
                <button type="button" className="btn btn-2" aria-label={tp.partialAria(sum)}
                  onClick={() => setPartial({ dir, cur, rest })}>{tp.partial}</button>
                <button type="button" className="btn btn-main" data-act="close-debt" aria-label={tp.closeAria(sum)}
                  onClick={() => handleClose(dir, cur)} disabled={closing}>✓ {tp.close}</button>
              </div>
              {closeErr?.key === `${dir}-${cur}` && (
                <div className="bal-err" role="alert">
                  <p className="err">{closeErr.text}</p>
                  {closeErr.detail && <p className="err">{closeErr.detail}</p>}
                </div>
              )}
            </div>
          </div>
        )
      })}
      {hasRest && !pairs.length && (
        <div className="bal"><div className="bal-in"><p className="bal-dir">{t.allClosed}</p></div></div>
      )}

      <div className="acts">
        <button type="button" className="btn btn-2" data-dir="they_owe" onClick={() => setAddDir('they_owe')}><PlusIcon /><span>{tp.gaveBtn}</span></button>
        <button type="button" className="btn btn-2" data-dir="i_owe" onClick={() => setAddDir('i_owe')}><PlusIcon /><span>{tp.tookBtn}</span></button>
        <button type="button" className="btn btn-2 wide" data-act="open-report" onClick={() => setReportOpen(true)}>{tReports.reportBtn}</button>
      </div>

      {loading ? (
        <ListSkeleton rows={3} />
      ) : (
        <div style={{ padding: '0 16px' }}>
          {/* ── История транзакций ── */}
          {data && data.transactions.length > 0 ? (
            <div style={{ marginBottom: 24 }}>
              <SectionLabel label={t.history} />
              <ul className="txs">
                {data.transactions.map(tx => (
                  <TxRow key={tx.id} tx={tx} onEdit={() => setEditTx(tx)} onDelete={() => handleDeleteTx(tx.id)} />
                ))}
              </ul>
            </div>
          ) : data ? (
            <Empty icon="📋" text={t.historyEmpty} />
          ) : null}
        </div>
      )}
    </div>
  )
}

/* ─── Строка операции в истории — по прототипу (tx): сумма под подписью, кнопки 44×44 с подписью и суммой ─── */
function TxRow({ tx, onEdit, onDelete }: { tx: PersonTx; onEdit: () => void; onDelete: () => void }) {
  const { lang } = useAppContext()
  const t = translations[lang].debts
  const tTx = translations[lang].transactions
  const isIncome = tx.type === 'income'
  const locale = lang === 'uz' ? 'uz-UZ' : 'ru-RU'
  const date = new Date(tx.date).toLocaleDateString(locale, { day: '2-digit', month: 'short', year: 'numeric' })

  const sourceLabel: Record<string, string> = {
    debt_given:    t.debtGiven,
    debt_taken:    t.debtTaken,
    debt_returned: t.debtReturned,
    debt_paid:     t.debtPaid,
  }
  const sourceIcon: Record<string, string> = {
    debt_given:    '📤',
    debt_taken:    '📥',
    debt_returned: '📥',
    debt_paid:     '📤',
  }

  const label = tx.source ? (sourceLabel[tx.source] ?? tx.category ?? '') : (tx.category ?? '')
  const icon  = tx.source ? (sourceIcon[tx.source] ?? (isIncome ? '📥' : '📤')) : (isIncome ? '📥' : '📤')
  const amt = `${isIncome ? '+' : '−'}${fmtAmount(tx.amount)} ${tx.currency}`

  return (
    <li className="tx" data-tx={tx.id}>
      <span className={`tx-ico ${isIncome ? 'in' : 'out'}`} aria-hidden="true">{icon}</span>
      <span className="tx-main">
        <span className="tx-label">{label}</span>
        <span className="tx-amt">{amt}</span>
        <span className="tx-meta">{tx.description ? `${tx.description} · ` : ''}{date}</span>
      </span>
      <button type="button" className="icon-btn" data-act="edit-op" aria-label={`${tTx.edit}: ${label}, ${amt}`} onClick={onEdit}><EditIcon /></button>
      <button type="button" className="icon-btn danger" data-act="del-op" aria-label={`${tTx.delete}: ${label}, ${amt}`} onClick={onDelete}><TrashIcon /></button>
    </li>
  )
}

/* ─── Лист правки операции — по прототипу (editBody); запрос прежний: updateTransaction ─── */
function EditTxSheet({ tx, onClose, onSuccess }: { tx: PersonTx; onClose: () => void; onSuccess: () => void }) {
  const { lang } = useAppContext()
  const t = translations[lang].debts
  const tp = translations[lang].debtsPerson
  const ts = translations[lang].debtsSheet
  const [amount, setAmount] = useState(String(tx.amount))
  const [desc, setDesc] = useState(tx.description ?? '')
  const [date, setDate] = useState(tx.date.slice(0, 10))
  const [saving, setSaving] = useState(false)
  const [amountErr, setAmountErr] = useState(false)
  const [error, setError] = useState('')

  const submit = async () => {
    const val = Number(amount)
    if (!val || val <= 0) { setAmountErr(true); setError(''); document.getElementById('f-eamount')?.focus(); return }
    setSaving(true); setAmountErr(false); setError('')
    try {
      await updateTransaction(tx.id, {
        amount: val,
        description: desc.trim() || null,
        date: date || undefined,
      })
      haptic.success(); onSuccess()
    } catch (e: unknown) {
      haptic.error()
      const err = e as { message?: string; response?: { data?: { detail?: unknown } } }
      const detail = err?.response?.data?.detail
      const msg = Array.isArray(detail)
        ? detail.map((d: { msg?: string }) => d.msg ?? JSON.stringify(d)).join('; ')
        : (typeof detail === 'string' ? detail : null)
      setError(msg || err?.message || t.errConn)
      setSaving(false)
    }
  }

  const footer = (
    <>
      {error && <div className="foot-err" role="alert"><p className="err">{error}</p></div>}
      <button type="button" className="btn-main" onClick={submit} disabled={saving}>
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
            {...(amountErr ? { 'aria-invalid': true, 'aria-describedby': 'e-eamount' } : {})}
            onChange={e => { setAmount(e.target.value); setAmountErr(false) }} />
          <span className="cur-tag">{tx.currency}</span>
        </div>
        {amountErr && <p id="e-eamount" className="err" role="alert">{t.errAmount}</p>}
      </div>
      <div className="field">
        <label htmlFor="f-edesc">{t.descOptional}</label>
        <input id="f-edesc" className="inp" autoComplete="off" value={desc} onChange={e => setDesc(e.target.value)} />
      </div>
      <div className="field">
        <label htmlFor="f-edate">{tp.opDate}</label>
        <input id="f-edate" className="inp" type="date" value={date} onChange={e => setDate(e.target.value)} />
      </div>
    </Sheet>
  )
}

/* ─── Лист отчёта — по прототипу (reportBody, okmsg); запрос прежний: generateDebtReport ─── */
const REPORT_DONE_CLOSE_MS = 2000

function ReportSheet({ personName, txCount, onClose }: { personName: string; txCount: number; onClose: () => void }) {
  const { lang } = useAppContext()
  const tReports = translations[lang].reports
  const tTx = translations[lang].transactions
  const ts = translations[lang].debtsSheet
  const [sending, setSending] = useState(false)
  const [done, setDone] = useState(false)
  const [error, setError] = useState('')

  const send = async () => {
    setSending(true); setError('')
    try {
      await generateDebtReport(personName)
      setDone(true)
      setTimeout(onClose, REPORT_DONE_CLOSE_MS)
    } catch {
      setError(tReports.errSend)
    } finally {
      setSending(false)
    }
  }

  const footer = done ? <p className="okmsg" role="status">{tReports.sent}</p> : (
    <>
      {error && <div className="foot-err" role="alert"><p className="err">{error}</p></div>}
      <button type="button" className="btn-main" data-act="send-report" onClick={send} disabled={sending}>
        {sending ? tReports.creating : tReports.createBtn}
      </button>
    </>
  )

  return (
    <Sheet title={`${tReports.debtReport} ${personName}`} closeLabel={ts.closeSheet}
      onClose={sending ? () => {} : onClose} footer={footer}>
      <div className="card">
        <p><b>👤 {personName}</b></p>
        <p className="meta">{tTx.txCount(txCount)}</p>
      </div>
    </Sheet>
  )
}

/* ─── Вспомогательные компоненты (прежние, из pages/Debts.tsx) ─── */

function SectionLabel({ label }: { label: string }) {
  return (
    <p style={{ fontSize: 12, color: 'var(--text-3)', marginBottom: 10, textTransform: 'uppercase', letterSpacing: 0.5, fontWeight: 600 }}>
      {label}
    </p>
  )
}

function Empty({ icon, text }: { icon: string; text: string }) {
  return (
    <div style={{ textAlign: 'center', paddingTop: 80, color: 'var(--text-3)' }}>
      <div style={{ fontSize: 52, marginBottom: 12 }}>{icon}</div>
      <p style={{ fontSize: 16, fontWeight: 500 }}>{text}</p>
    </div>
  )
}
