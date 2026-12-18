import { useEffect, useState, useCallback } from 'react'
import { motion } from 'framer-motion'
import { haptic } from '../../utils/haptic'
import { ListSkeleton } from '../../components/Skeleton'
import DueBadge from '../../components/DueBadge'
import { getPersonDetail, deleteTransaction, updateTransaction, deletePerson, generateDebtReport } from '../../api/client'
import { useAppContext } from '../../App'
import { translations } from '../../i18n'
import type { PersonDetailData, PersonTx } from '../../types'
import AddDebtSheet from './AddDebtSheet'
import type { Dir } from './AddDebtSheet'
import PartialSheet from './PartialSheet'
import { fmtAmount, sortCurrencies } from './format'
import './debts.css'

/* Карточка человека по прототипу docs/design/dolgi-prototype.html (personView, bal).
   Остатки и сроки — из ответа GET /api/debts/persons/{имя} (договор API, 3.3) как пришли: экран их не считает.
   История операций, правка, удаление человека и отчёт — прежние, перенесены из pages/Debts.tsx. */

const DIRS: Dir[] = ['they_owe', 'i_owe']
const CLS: Record<Dir, string> = { they_owe: 'they', i_owe: 'me' }
const SIGN: Record<Dir, string> = { they_owe: '+', i_owe: '−' }
const fmt = (n: number) => new Intl.NumberFormat('ru-RU').format(Math.round(n))

const PlusIcon = () => (
  <svg width="20" height="20" viewBox="0 0 24 24" fill="none" aria-hidden="true">
    <path d="M12 5v14M5 12h14" stroke="currentColor" strokeWidth="2.5" strokeLinecap="round" />
  </svg>
)

export default function Person({ personName, onBack }: { personName: string; onBack: () => void }) {
  const { lang } = useAppContext()
  const t = translations[lang].debts
  const tp = translations[lang].debtsPerson
  const tl = translations[lang].debtsList
  const [data, setData] = useState<PersonDetailData | null>(null)
  const [loading, setLoading] = useState(true)
  const [addDir, setAddDir] = useState<Dir | null>(null)
  const [partial, setPartial] = useState<{ dir: Dir; cur: string; rest: number } | null>(null)
  const [editTx, setEditTx]               = useState<PersonTx | null>(null)
  const [deletingPerson, setDeletingPerson] = useState(false)
  const [reportOpen, setReportOpen]       = useState(false)
  const [reportSending, setReportSending] = useState(false)
  const [reportDone, setReportDone]       = useState(false)
  const [reportError, setReportError]     = useState('')
  const tReports = translations[lang].reports
  const tTx = translations[lang].transactions

  const load = useCallback((silent = false) => {
    if (!silent) setLoading(true)
    getPersonDetail(personName).then(setData).finally(() => setLoading(false))
  }, [personName])

  useEffect(() => { load() }, [load])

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
        <EditTxSheet
          tx={editTx}
          onClose={() => setEditTx(null)}
          onSuccess={() => { setEditTx(null); load(true) }}
        />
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
          <motion.button whileTap={{ scale: 0.9 }} onClick={handleDeletePerson} disabled={deletingPerson} style={{
            background: 'var(--red-bg)', border: '1px solid rgba(255,71,87,0.3)',
            borderRadius: 12, padding: '8px 10px', cursor: 'pointer', flexShrink: 0,
          }}>
            <svg width="15" height="15" viewBox="0 0 24 24" fill="none">
              <path d="M3 6h18M8 6V4h8v2M19 6l-1 14H6L5 6" stroke="var(--red)" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"/>
            </svg>
          </motion.button>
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
              {/* «Закрыть» — шаг B4 */}
              <div className="bal-act">
                <button type="button" className="btn btn-2" aria-label={tp.partialAria(sum)}
                  onClick={() => setPartial({ dir, cur, rest })}>{tp.partial}</button>
              </div>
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
        <button type="button" className="btn btn-2 wide"
          onClick={() => { setReportDone(false); setReportError(''); setReportOpen(true) }}>{tReports.reportBtn}</button>
      </div>

      {/* ── DebtReportSheet ── */}
      {reportOpen && (
        <>
          <div onClick={() => setReportOpen(false)} style={{ position: 'fixed', inset: 0, background: 'rgba(0,0,0,0.45)', zIndex: 200 }} />
          <div style={{
            position: 'fixed', bottom: 0, left: 0, right: 0, zIndex: 201,
            background: 'var(--surface)', borderRadius: '20px 20px 0 0',
            padding: '20px 20px 36px', boxShadow: '0 -8px 40px rgba(0,0,0,0.3)',
          }}>
            <div style={{ width: 36, height: 4, borderRadius: 2, background: 'var(--border)', margin: '0 auto 18px' }} />
            <p style={{ fontSize: 17, fontWeight: 700, marginBottom: 16 }}>{tReports.debtReport} {personName}</p>

            {reportDone ? (
              <div style={{ background: 'rgba(0,212,170,0.1)', border: '1px solid rgba(0,212,170,0.25)', borderRadius: 14, padding: 16, textAlign: 'center' }}>
                <p style={{ fontSize: 15, fontWeight: 600, color: 'var(--green)' }}>{tReports.sent}</p>
              </div>
            ) : (
              <>
                <div style={{ background: 'var(--surface-2)', borderRadius: 14, padding: '12px 16px', marginBottom: 16 }}>
                  <p style={{ fontSize: 14, fontWeight: 600 }}>👤 {personName}</p>
                  <p style={{ fontSize: 12, color: 'var(--text-3)', marginTop: 4 }}>
                    {tTx.txCount(data?.transactions.length ?? 0)}
                  </p>
                </div>
                {reportError && <p style={{ color: 'var(--red)', fontSize: 13, marginBottom: 10, textAlign: 'center' }}>{reportError}</p>}
                <button
                  disabled={reportSending}
                  onClick={async () => {
                    setReportSending(true); setReportError('')
                    try {
                      await generateDebtReport(personName)
                      setReportDone(true)
                      setTimeout(() => setReportOpen(false), 2000)
                    } catch {
                      setReportError(tReports.errSend)
                    } finally {
                      setReportSending(false)
                    }
                  }}
                  style={{
                    width: '100%', padding: '14px 0', borderRadius: 14, border: 'none',
                    background: reportSending ? 'var(--surface-2)' : 'var(--accent)',
                    color: reportSending ? 'var(--text-3)' : '#fff',
                    fontSize: 15, fontWeight: 700, cursor: reportSending ? 'default' : 'pointer',
                  }}
                >{reportSending ? tReports.creating : tReports.createBtn}</button>
              </>
            )}
          </div>
        </>
      )}

      {loading ? (
        <ListSkeleton rows={3} />
      ) : (
        <div style={{ padding: '0 16px' }}>
          {/* ── История транзакций ── */}
          {data && data.transactions.length > 0 ? (
            <div style={{ marginBottom: 24 }}>
              <SectionLabel label={t.history} />
              <div style={{ display: 'flex', flexDirection: 'column', gap: 6 }}>
                {data.transactions.map(tx => (
                  <TxRow
                    key={tx.id}
                    tx={tx}
                    onEdit={() => setEditTx(tx)}
                    onDelete={() => handleDeleteTx(tx.id)}
                  />
                ))}
              </div>
            </div>
          ) : data ? (
            <Empty icon="📋" text={t.historyEmpty} />
          ) : null}
        </div>
      )}
    </div>
  )
}

/* ─── Строка транзакции в истории ─── */
function TxRow({ tx, onEdit, onDelete }: { tx: PersonTx; onEdit: () => void; onDelete: () => void }) {
  const { lang } = useAppContext()
  const t = translations[lang].debts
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

  return (
    <div style={{
      background: 'var(--surface)', border: '1px solid var(--border)', borderRadius: 14,
      padding: '12px 14px', display: 'flex', alignItems: 'center', gap: 12,
    }}>
      <div style={{
        width: 38, height: 38, borderRadius: 11, flexShrink: 0,
        background: isIncome ? 'var(--green-bg)' : 'var(--red-bg)',
        display: 'flex', alignItems: 'center', justifyContent: 'center', fontSize: 16,
      }}>
        {icon}
      </div>
      <div style={{ flex: 1, minWidth: 0 }}>
        <p style={{ fontSize: 14, fontWeight: 600, color: 'var(--text)', marginBottom: 2 }}>{label}</p>
        {tx.description && (
          <p style={{ fontSize: 11, color: 'var(--text-3)', marginBottom: 2, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>{tx.description}</p>
        )}
        <p style={{ fontSize: 11, color: 'var(--text-3)' }}>{date}</p>
      </div>
      <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
        <p style={{ fontSize: 16, fontWeight: 700, color: isIncome ? 'var(--green)' : 'var(--red)', whiteSpace: 'nowrap' }}>
          {isIncome ? '+' : '-'}{fmt(tx.amount)} {tx.currency}
        </p>
        <button onClick={onEdit} style={{
          background: 'var(--surface-2)', border: '1px solid var(--border)',
          borderRadius: 9, padding: '6px 8px', cursor: 'pointer', flexShrink: 0,
        }}>
          <svg width="13" height="13" viewBox="0 0 24 24" fill="none">
            <path d="M11 4H4a2 2 0 00-2 2v14a2 2 0 002 2h14a2 2 0 002-2v-7" stroke="var(--text-3)" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"/>
            <path d="M18.5 2.5a2.121 2.121 0 013 3L12 15l-4 1 1-4 9.5-9.5z" stroke="var(--text-3)" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"/>
          </svg>
        </button>
        <button onClick={onDelete} style={{
          background: 'var(--red-bg)', border: '1px solid var(--border)',
          borderRadius: 9, padding: '6px 8px', cursor: 'pointer', flexShrink: 0,
        }}>
          <svg width="13" height="13" viewBox="0 0 24 24" fill="none">
            <polyline points="3 6 5 6 21 6" stroke="var(--red)" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"/>
            <path d="M19 6l-1 14a2 2 0 01-2 2H8a2 2 0 01-2-2L5 6" stroke="var(--red)" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"/>
            <path d="M10 11v6M14 11v6" stroke="var(--red)" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"/>
          </svg>
        </button>
      </div>
    </div>
  )
}

/* ─── Лист редактирования транзакции ─── */
function EditTxSheet({ tx, onClose, onSuccess }: { tx: PersonTx; onClose: () => void; onSuccess: () => void }) {
  const { lang } = useAppContext()
  const t = translations[lang].debts
  const [amount, setAmount]   = useState(String(tx.amount))
  const [desc, setDesc]       = useState(tx.description ?? '')
  const [date, setDate]       = useState(tx.date.slice(0, 10))
  const [saving, setSaving]   = useState(false)
  const [error, setError]     = useState('')

  const submit = async () => {
    const val = Number(amount)
    if (!val || val <= 0) { setError(t.errAmount); return }
    setSaving(true); setError('')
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

  return (
    <>
      {/* Backdrop */}
      <div
        onClick={onClose}
        style={{ position: 'fixed', inset: 0, background: 'rgba(0,0,0,0.6)', zIndex: 200, backdropFilter: 'blur(4px)' }}
      />
      {/* Sheet */}
      <div style={{
        position: 'fixed', bottom: 0, left: 0, right: 0,
        background: 'var(--surface)', borderRadius: '24px 24px 0 0',
        padding: '0 0 env(safe-area-inset-bottom)', zIndex: 201,
        maxHeight: '90vh', overflowY: 'auto',
      }}>
        <div style={{ display: 'flex', justifyContent: 'center', padding: '12px 0 4px' }}>
          <div style={{ width: 36, height: 4, borderRadius: 2, background: 'rgba(255,255,255,0.15)' }} />
        </div>
        <div style={{ padding: '8px 20px 24px' }}>
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 20 }}>
            <p style={{ fontSize: 18, fontWeight: 700 }}>{t.editTxTitle}</p>
            <button onClick={onClose} style={{ background: 'none', border: 'none', cursor: 'pointer', padding: 4 }}>
              <svg width="20" height="20" viewBox="0 0 24 24" fill="none">
                <path d="M6 6l12 12M6 18L18 6" stroke="rgba(255,255,255,0.5)" strokeWidth="2" strokeLinecap="round" />
              </svg>
            </button>
          </div>

          <div style={{ display: 'flex', gap: 8, alignItems: 'center', marginBottom: 12 }}>
            <input
              type="number" inputMode="decimal" value={amount}
              onChange={e => setAmount(e.target.value)}
              autoFocus
              style={{ flex: 1, padding: '13px 16px', borderRadius: 14, border: '1px solid var(--border)', background: 'var(--surface-2)', color: 'var(--text)', fontSize: 22, fontWeight: 700, outline: 'none' }}
            />
            <span style={{ fontSize: 14, fontWeight: 600, color: 'var(--text-3)', paddingRight: 4 }}>{tx.currency}</span>
          </div>
          <input
            value={desc} onChange={e => setDesc(e.target.value)}
            placeholder={t.descOptional}
            style={{ width: '100%', padding: '12px 16px', borderRadius: 14, border: '1px solid var(--border)', background: 'var(--surface-2)', color: 'var(--text)', fontSize: 14, marginBottom: 12, outline: 'none' }}
          />
          <div style={{ marginBottom: 16 }}>
            <p style={{ fontSize: 12, color: 'var(--text-3)', marginBottom: 6 }}>{t.dueDate.replace('возврата', 'операции')}</p>
            <input type="date" value={date} onChange={e => setDate(e.target.value)}
              style={{ width: '100%', boxSizing: 'border-box', padding: '12px 16px', borderRadius: 14, border: '1px solid var(--border)', background: 'var(--surface-2)', color: 'var(--text)', fontSize: 14, outline: 'none' }} />
          </div>
          {error && <p style={{ color: 'var(--red)', fontSize: 13, marginBottom: 10, textAlign: 'center' }}>{error}</p>}
          <SaveBtn loading={saving} onClick={submit} />
        </div>
      </div>
    </>
  )
}

/* ─── Вспомогательные компоненты (прежние, из pages/Debts.tsx) ─── */

function SaveBtn({ loading, onClick, label }: { loading: boolean; onClick: () => void; label?: string }) {
  const { lang } = useAppContext()
  const t = translations[lang].debts
  return (
    <motion.button whileTap={{ scale: 0.97 }} onClick={onClick} disabled={loading} style={{
      width: '100%', padding: '16px', borderRadius: 16, border: 'none',
      background: loading ? 'rgba(91,110,254,0.4)' : 'var(--accent)',
      color: '#fff', fontSize: 16, fontWeight: 700, cursor: loading ? 'not-allowed' : 'pointer',
      display: 'flex', alignItems: 'center', justifyContent: 'center', gap: 8,
    }}>
      {loading ? <><Spin /> {t.saving}</> : `✓ ${label ?? t.save}`}
    </motion.button>
  )
}

function SectionLabel({ label }: { label: string }) {
  return (
    <p style={{ fontSize: 12, color: 'var(--text-3)', marginBottom: 10, textTransform: 'uppercase', letterSpacing: 0.5, fontWeight: 600 }}>
      {label}
    </p>
  )
}

function Spin() {
  return <div style={{ width: 18, height: 18, border: '2px solid rgba(255,255,255,0.3)', borderTop: '2px solid #fff', borderRadius: '50%', animation: 'spin 0.7s linear infinite' }} />
}

function Empty({ icon, text }: { icon: string; text: string }) {
  return (
    <div style={{ textAlign: 'center', paddingTop: 80, color: 'var(--text-3)' }}>
      <div style={{ fontSize: 52, marginBottom: 12 }}>{icon}</div>
      <p style={{ fontSize: 16, fontWeight: 500 }}>{text}</p>
    </div>
  )
}
