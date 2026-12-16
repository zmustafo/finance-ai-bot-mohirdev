import { useEffect, useState, useCallback } from 'react'
import { haptic } from '../utils/haptic'
import { ListSkeleton } from '../components/Skeleton'
import { motion, AnimatePresence } from 'framer-motion'
import { getPersons, getPersonDetail, addDebtTx, createPerson, deleteTransaction, updateTransaction, deletePerson, generateDebtReport } from '../api/client'
import { useAppContext } from '../App'
import { translations } from '../i18n'
import type { PersonSummary, PersonDetailData, PersonTx } from '../types'

const fmt = (n: number) => new Intl.NumberFormat('ru-RU').format(Math.round(n))

/* ═══════════════════════════════════════════════════════
   ГЛАВНАЯ СТРАНИЦА: Список уникальных должников
═══════════════════════════════════════════════════════ */
function PersonListPage({ onSelect }: { onSelect: (name: string) => void }) {
  const { lang } = useAppContext()
  const t = translations[lang].debts
  const [persons, setPersons] = useState<PersonSummary[]>([])
  const [loading, setLoading] = useState(true)
  const [sheet, setSheet] = useState(false)

  const load = useCallback(() => {
    setLoading(true)
    getPersons().then(setPersons).finally(() => setLoading(false))
  }, [])

  useEffect(() => { load() }, [load])

  // Итоги по всем
  const totals: Record<string, { they_owe: number; i_owe: number }> = {}
  persons.forEach(p => {
    Object.entries(p.they_owe).forEach(([cur, amt]) => {
      if (!totals[cur]) totals[cur] = { they_owe: 0, i_owe: 0 }
      totals[cur].they_owe += amt
    })
    Object.entries(p.i_owe).forEach(([cur, amt]) => {
      if (!totals[cur]) totals[cur] = { they_owe: 0, i_owe: 0 }
      totals[cur].i_owe += amt
    })
  })

  const mainCur    = Object.keys(totals)[0] || 'UZS'
  const totalTheyOwe = totals[mainCur]?.they_owe ?? 0
  const totalIOwe    = totals[mainCur]?.i_owe ?? 0
  const netTotal     = totalTheyOwe - totalIOwe

  return (
    <div style={{ paddingBottom: 8 }}>
      <AnimatePresence>
        {sheet && (
          <AddDebtSheet
            onClose={() => setSheet(false)}
            onSuccess={() => { setSheet(false); load() }}
          />
        )}
      </AnimatePresence>

      {/* Шапка */}
      <div style={{ padding: 'calc(var(--safe-top, 0px) + 16px) 20px 12px' }}>
        <div style={{ marginBottom: 16 }}>
          <p style={{ fontSize: 20, fontWeight: 700 }}>{t.title}</p>
        </div>

        {/* FAB — добавить долг */}
        <motion.button
          whileTap={{ scale: 0.9 }}
          onClick={() => setSheet(true)}
          style={{
            position: 'fixed', bottom: 80, right: 20,
            width: 52, height: 52, borderRadius: '50%',
            background: 'linear-gradient(135deg, #5B6EFE, #7C8FFE)',
            border: 'none', cursor: 'pointer',
            display: 'flex', alignItems: 'center', justifyContent: 'center',
            boxShadow: '0 4px 20px rgba(91,110,254,0.5)',
            zIndex: 90,
          }}
        >
          <svg width="22" height="22" viewBox="0 0 24 24" fill="none">
            <path d="M12 5v14M5 12h14" stroke="#fff" strokeWidth="2.5" strokeLinecap="round" />
          </svg>
        </motion.button>

        {/* Единый чистый баланс */}
        <div style={{
          background: netTotal >= 0 ? 'var(--green-bg)' : 'var(--red-bg)',
          border: `1px solid ${netTotal >= 0 ? 'rgba(0,212,170,0.2)' : 'rgba(255,71,87,0.2)'}`,
          borderRadius: 16, padding: '16px 18px', marginBottom: 8,
          display: 'flex', alignItems: 'center', justifyContent: 'space-between',
        }}>
          <div>
            <p style={{ fontSize: 12, color: netTotal >= 0 ? 'rgba(0,212,170,0.7)' : 'rgba(255,71,87,0.7)', marginBottom: 4, fontWeight: 600 }}>
              {netTotal >= 0 ? t.theyOweMe : t.iOwe}
            </p>
            <p style={{ fontSize: 28, fontWeight: 800, color: netTotal >= 0 ? 'var(--green)' : 'var(--red)' }}>
              {fmt(Math.abs(netTotal))}
            </p>
            <p style={{ fontSize: 11, color: 'var(--text-3)', marginTop: 3 }}>{mainCur}</p>
          </div>
          {totalTheyOwe > 0 && totalIOwe > 0 && (
            <div style={{ textAlign: 'right', fontSize: 12, color: 'var(--text-3)' }}>
              <p>+{fmt(totalTheyOwe)} {t.meHint}</p>
              <p style={{ marginTop: 4 }}>−{fmt(totalIOwe)} {t.themHint}</p>
            </div>
          )}
        </div>
      </div>

      <div style={{ padding: '0 16px' }}>
        {loading ? (
          <ListSkeleton rows={4} />
        ) : persons.length === 0 ? (
          <Empty icon="🤝" text={t.noDebtors} />
        ) : (
          <div style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
            {persons.map(p => {
              const theyOweUZS = p.they_owe['UZS'] ?? p.they_owe[Object.keys(p.they_owe)[0]] ?? 0
              const iOweUZS    = p.i_owe['UZS']    ?? p.i_owe[Object.keys(p.i_owe)[0]]       ?? 0
              const net        = theyOweUZS - iOweUZS
              const netCur     = Object.keys(p.they_owe)[0] || Object.keys(p.i_owe)[0] || 'UZS'
              const isPositive = net >= 0
              const initials   = p.person_name.split(' ').map(w => w[0]).join('').slice(0, 2).toUpperCase()

              return (
                <motion.button
                  key={p.person_name}
                  whileTap={{ scale: 0.97 }}
                  onClick={() => onSelect(p.person_name)}
                  style={{
                    width: '100%', background: 'var(--surface)',
                    border: '1px solid var(--border)', borderRadius: 18,
                    padding: '14px 16px', cursor: 'pointer', textAlign: 'left',
                    display: 'flex', alignItems: 'center', gap: 12,
                  }}
                >
                  {/* Аватар с инициалами */}
                  <div style={{
                    width: 46, height: 46, borderRadius: 14, flexShrink: 0,
                    background: isPositive ? 'var(--green-bg)' : 'var(--red-bg)',
                    border: `1px solid ${isPositive ? 'rgba(0,212,170,0.3)' : 'rgba(255,71,87,0.3)'}`,
                    display: 'flex', alignItems: 'center', justifyContent: 'center',
                    fontSize: 16, fontWeight: 700,
                    color: isPositive ? 'var(--green)' : 'var(--red)',
                  }}>
                    {initials}
                  </div>

                  <div style={{ flex: 1, minWidth: 0 }}>
                    <p style={{ fontSize: 15, fontWeight: 600, color: 'var(--text)', marginBottom: 3 }}>
                      {p.person_name}
                    </p>
                    <p style={{ fontSize: 12, color: 'var(--text-3)' }}>
                      {p.active_count > 0 ? t.activeCount(p.active_count) : t.allClosed}
                    </p>
                  </div>

                  <div style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
                    {net !== 0 && (
                      <div style={{ textAlign: 'right' }}>
                        <p style={{ fontSize: 15, fontWeight: 700, color: isPositive ? 'var(--green)' : 'var(--red)' }}>
                          {isPositive ? '+' : ''}{fmt(net)}
                        </p>
                        <p style={{ fontSize: 10, color: 'var(--text-3)' }}>{netCur}</p>
                      </div>
                    )}
                    <svg width="16" height="16" viewBox="0 0 24 24" fill="none" style={{ opacity: 0.35, flexShrink: 0 }}>
                      <path d="M9 18l6-6-6-6" stroke="white" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" />
                    </svg>
                  </div>
                </motion.button>
              )
            })}
          </div>
        )}
      </div>
    </div>
  )
}

/* ═══════════════════════════════════════════════════════
   ДЕТАЛЬНАЯ СТРАНИЦА: История с конкретным человеком
═══════════════════════════════════════════════════════ */
function PersonDetailPage({ personName, onBack }: { personName: string; onBack: () => void }) {
  const { lang } = useAppContext()
  const t = translations[lang].debts
  const [data, setData] = useState<PersonDetailData | null>(null)
  const [loading, setLoading] = useState(true)
  const [sheet, setSheet] = useState<null | 'give' | 'take' | 'receive_return' | 'my_return'>(null)
  const [editTx, setEditTx]               = useState<import('../types').PersonTx | null>(null)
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

  // Баланс считается из транзакций — так edit/delete автоматически меняют сумму
  let netPerson = 0
  ;(data?.transactions ?? []).forEach(tx => {
    if (tx.source === 'debt_given')    netPerson += tx.amount
    else if (tx.source === 'debt_returned') netPerson -= tx.amount
    else if (tx.source === 'debt_taken')    netPerson -= tx.amount
    else if (tx.source === 'debt_paid')     netPerson += tx.amount
  })

  const hasTx = (data?.transactions.length ?? 0) > 0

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
    <div style={{ paddingBottom: 8 }}>
      <AnimatePresence>
        {sheet !== null && (
          <AddPersonTxSheet
            key="add-tx"
            personName={personName}
            action={sheet}
            currentBalance={netPerson}
            onClose={() => setSheet(null)}
            onSuccess={() => { setSheet(null); load() }}
          />
        )}
      </AnimatePresence>
      {editTx !== null && (
        <EditTxSheet
          tx={editTx}
          onClose={() => setEditTx(null)}
          onSuccess={() => { setEditTx(null); load(true) }}
        />
      )}

      {/* Шапка с кнопкой назад */}
      <div style={{ padding: 'calc(var(--safe-top, 0px) + 16px) 20px 12px' }}>
        <div style={{ display: 'flex', alignItems: 'center', gap: 10, marginBottom: 16 }}>
          <motion.button whileTap={{ scale: 0.9 }} onClick={onBack} style={{
            background: 'var(--surface)', border: '1px solid var(--border)',
            borderRadius: 12, padding: '8px 12px', cursor: 'pointer',
            display: 'flex', alignItems: 'center', gap: 4, color: 'var(--text-3)',
          }}>
            <svg width="16" height="16" viewBox="0 0 24 24" fill="none">
              <path d="M15 18l-6-6 6-6" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" />
            </svg>
            <span style={{ fontSize: 13 }}>{t.back}</span>
          </motion.button>

          <p style={{ fontSize: 18, fontWeight: 700, flex: 1, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
            {personName}
          </p>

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

        {/* Единый чистый баланс по человеку */}
        <div style={{
          background: netPerson >= 0 ? 'var(--green-bg)' : 'var(--red-bg)',
          border: `1px solid ${netPerson >= 0 ? 'rgba(0,212,170,0.2)' : 'rgba(255,71,87,0.2)'}`,
          borderRadius: 16, padding: '14px 16px',
          display: 'flex', alignItems: 'center', justifyContent: 'space-between',
        }}>
          <div>
            <p style={{ fontSize: 12, fontWeight: 600, marginBottom: 4, color: netPerson >= 0 ? 'rgba(0,212,170,0.7)' : 'rgba(255,71,87,0.7)' }}>
              {netPerson >= 0 ? t.theyOweMe : t.iOwe}
            </p>
            <p style={{ fontSize: 26, fontWeight: 800, color: netPerson >= 0 ? 'var(--green)' : 'var(--red)' }}>
              {fmt(Math.abs(netPerson))}
            </p>
            <p style={{ fontSize: 10, color: 'var(--text-3)', marginTop: 2 }}>UZS</p>
          </div>
        </div>

        {/* Кнопки — контекстно зависимые от направления баланса */}
        <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 8, marginTop: 10 }}>
          {netPerson === 0 ? (
            // Нулевой баланс: первичные действия
            <>
              <button onClick={() => setSheet('give')} style={{
                padding: '11px 0', borderRadius: 12, border: 'none', cursor: 'pointer',
                background: 'var(--red-bg)', color: 'var(--red)', fontSize: 14, fontWeight: 700,
                outline: '1px solid rgba(255,71,87,0.25)',
              }}>{t.giveDebt}</button>
              <button onClick={() => setSheet('take')} style={{
                padding: '11px 0', borderRadius: 12, border: 'none', cursor: 'pointer',
                background: 'var(--green-bg)', color: 'var(--green)', fontSize: 14, fontWeight: 700,
                outline: '1px solid rgba(0,212,170,0.25)',
              }}>{t.takeDebt}</button>
            </>
          ) : netPerson > 0 ? (
            // Они должны мне: "Дать ещё" | "Вернуть долг"
            <>
              <button onClick={() => setSheet('give')} style={{
                padding: '11px 0', borderRadius: 12, border: 'none', cursor: 'pointer',
                background: 'var(--red-bg)', color: 'var(--red)', fontSize: 14, fontWeight: 700,
                outline: '1px solid rgba(255,71,87,0.25)',
              }}>{t.giveMore}</button>
              <button onClick={() => setSheet('receive_return')} style={{
                padding: '11px 0', borderRadius: 12, border: 'none', cursor: 'pointer',
                background: 'var(--green-bg)', color: 'var(--green)', fontSize: 14, fontWeight: 700,
                outline: '1px solid rgba(0,212,170,0.25)',
              }}>{t.returnDebt}</button>
            </>
          ) : (
            // Я должен им: "Взять ещё" | "Вернуть долг"
            <>
              <button onClick={() => setSheet('take')} style={{
                padding: '11px 0', borderRadius: 12, border: 'none', cursor: 'pointer',
                background: 'var(--green-bg)', color: 'var(--green)', fontSize: 14, fontWeight: 700,
                outline: '1px solid rgba(0,212,170,0.25)',
              }}>{t.takeMore}</button>
              <button onClick={() => setSheet('my_return')} style={{
                padding: '11px 0', borderRadius: 12, border: 'none', cursor: 'pointer',
                background: 'var(--red-bg)', color: 'var(--red)', fontSize: 14, fontWeight: 700,
                outline: '1px solid rgba(255,71,87,0.25)',
              }}>{t.returnDebt}</button>
            </>
          )}
        </div>

        {/* Кнопка отчёта */}
        <button
          onClick={() => { setReportDone(false); setReportError(''); setReportOpen(true) }}
          style={{
            width: '100%', marginTop: 8, padding: '10px 0', borderRadius: 12,
            border: '1px solid rgba(91,110,254,0.3)', background: 'rgba(91,110,254,0.07)',
            color: 'var(--accent)', fontSize: 13, fontWeight: 600, cursor: 'pointer',
          }}
        >{tReports.reportBtn}</button>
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
    } catch (e: any) {
      haptic.error()
      const detail = e?.response?.data?.detail
      const msg = Array.isArray(detail)
        ? detail.map((d: any) => d.msg ?? JSON.stringify(d)).join('; ')
        : (typeof detail === 'string' ? detail : null)
      setError(msg || e?.message || t.errConn)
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

/* ═══════════════════════════════════════════════════════
   КОРНЕВОЙ КОМПОНЕНТ: переключает список / детальный вид
═══════════════════════════════════════════════════════ */
export default function Debts() {
  const [selected, setSelected] = useState<string | null>(null)

  return (
    <AnimatePresence mode="wait">
      {selected === null ? (
        <motion.div
          key="list"
          initial={{ opacity: 0, x: -20 }}
          animate={{ opacity: 1, x: 0 }}
          exit={{ opacity: 0, x: -20 }}
          transition={{ duration: 0.2 }}
        >
          <PersonListPage onSelect={name => setSelected(name)} />
        </motion.div>
      ) : (
        <motion.div
          key={`detail-${selected}`}
          initial={{ opacity: 0, x: 20 }}
          animate={{ opacity: 1, x: 0 }}
          exit={{ opacity: 0, x: 20 }}
          transition={{ duration: 0.2 }}
        >
          <PersonDetailPage personName={selected} onBack={() => setSelected(null)} />
        </motion.div>
      )}
    </AnimatePresence>
  )
}

/* ═══════════════════════════════════════════════════════
   ЛИСТЫ (BottomSheets)
═══════════════════════════════════════════════════════ */

/* ─── Лист прихода/расхода с человеком ───
 * Одна транзакция на любое действие. Баланс пересчитывается из транзакций на фронте.
 */
type TxAction = 'give' | 'take' | 'receive_return' | 'my_return'

function AddPersonTxSheet({
  personName,
  action,
  currentBalance,
  onClose,
  onSuccess,
}: {
  personName: string
  action: TxAction
  currentBalance: number   // netPerson: >0 = они должны мне, <0 = я должен им
  onClose: () => void
  onSuccess: () => void
}) {
  const { lang } = useAppContext()
  const t = translations[lang].debts
  const currency = 'UZS'
  const [amount, setAmount] = useState('')
  const [desc, setDesc]     = useState('')
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')

  const isGreen = action === 'give' || action === 'receive_return'

  const title = action === 'give'
    ? t.giveMoreTitle(personName)
    : action === 'take'
      ? t.takeMoreTitle(personName)
      : action === 'receive_return'
        ? t.returnFromTitle(personName)
        : t.returnToTitle(personName)

  const hint = action === 'give'
    ? t.hintGive(personName)
    : action === 'take'
      ? t.hintTake(personName)
      : action === 'receive_return'
        ? t.hintReturnFrom(personName)
        : t.hintReturnTo(personName)

  const submit = async () => {
    const val = Number(amount)
    if (!val || val <= 0) { setError(t.errAmount); return }
    setLoading(true); setError('')
    try {
      await addDebtTx({
        person_name: personName,
        action,
        amount: val,
        currency,
        description: desc.trim() || undefined,
      })
      haptic.success(); onSuccess()
    } catch (e: any) {
      haptic.error()
      const msg = e?.response?.data?.detail || e?.message || t.errConn
      setError(typeof msg === 'string' ? msg : JSON.stringify(msg))
    } finally { setLoading(false) }
  }

  // Быстрые % от текущего остатка
  const quickBase = action === 'receive_return' ? Math.max(0, currentBalance)
    : action === 'my_return' ? Math.max(0, -currentBalance) : 0

  return (
    <BottomSheet onClose={onClose} title={title}>
      {/* Подсказка */}
      <div style={{
        background: isGreen ? 'var(--green-bg)' : 'var(--red-bg)',
        borderRadius: 12, padding: '10px 14px', marginBottom: 14,
      }}>
        <p style={{ fontSize: 12, color: isGreen ? 'var(--green)' : 'var(--red)' }}>{hint}</p>
      </div>

      {/* Сумма */}
      <div style={{ display: 'flex', gap: 8, alignItems: 'center', marginBottom: 16 }}>
        <input
          type="number" inputMode="decimal" value={amount}
          onChange={e => setAmount(e.target.value)} placeholder={t.amountPlaceholder}
          autoFocus
          style={{ flex: 1, padding: '14px 16px', borderRadius: 14, border: '1px solid var(--border)', background: 'var(--surface-2)', color: 'var(--text)', fontSize: 24, fontWeight: 700, outline: 'none' }}
        />
        <span style={{ fontSize: 14, fontWeight: 600, color: 'var(--text-3)', paddingRight: 4 }}>UZS</span>
      </div>

      {/* Описание (необязательно) */}
      <input
        value={desc} onChange={e => setDesc(e.target.value)}
        placeholder={t.descOptional}
        style={{ width: '100%', padding: '12px 16px', borderRadius: 14, border: '1px solid var(--border)', background: 'var(--surface-2)', color: 'var(--text)', fontSize: 14, marginBottom: 12, outline: 'none' }}
      />

      {/* Быстрые % — только для возврата */}
      {quickBase > 0 && (
        <div style={{ display: 'flex', gap: 8, marginBottom: 16 }}>
          {[25, 50, 75, 100].map(pct => (
            <button key={pct} onClick={() => setAmount(String(Math.round(quickBase * pct / 100)))}
              style={{ flex: 1, padding: '8px 0', borderRadius: 10, fontSize: 12, fontWeight: 600, border: 'none', cursor: 'pointer', background: 'var(--surface-2)', color: 'var(--text-3)' }}>
              {pct}%
            </button>
          ))}
        </div>
      )}

      {error && <p style={{ color: 'var(--red)', fontSize: 13, marginBottom: 10, textAlign: 'center' }}>{error}</p>}
      <SaveBtn loading={loading} onClick={submit} label={action === 'receive_return' || action === 'my_return' ? t.received : t.gave} />
    </BottomSheet>
  )
}

function AddDebtSheet({
  onClose,
  onSuccess,
}: {
  onClose: () => void
  onSuccess: () => void
}) {
  const { lang } = useAppContext()
  const t = translations[lang].debts
  const [name, setName]       = useState('')
  const [loading, setLoading] = useState(false)
  const [error, setError]     = useState('')

  const submit = async () => {
    if (!name.trim()) { setError(t.errName); return }
    setLoading(true); setError('')
    try {
      await createPerson(name.trim())
      haptic.success(); onSuccess()
    } catch (e: any) {
      haptic.error()
      const msg = e?.response?.data?.detail || e?.message || t.errConn
      setError(typeof msg === 'string' ? msg : JSON.stringify(msg))
    } finally { setLoading(false) }
  }

  return (
    <BottomSheet onClose={onClose} title={t.newPerson}>
      <input
        value={name}
        onChange={e => setName(e.target.value)}
        onKeyDown={e => e.key === 'Enter' && submit()}
        placeholder={t.personName}
        autoFocus
        style={{
          width: '100%', padding: '14px 16px', borderRadius: 14,
          border: '1px solid var(--border)', background: 'var(--surface-2)',
          color: 'var(--text)', fontSize: 18, marginBottom: 16, outline: 'none',
        }}
      />
      {error && <p style={{ color: 'var(--red)', fontSize: 13, marginBottom: 10, textAlign: 'center' }}>{error}</p>}
      <SaveBtn loading={loading} onClick={submit} />
    </BottomSheet>
  )
}

/* ═══════════════════════════════════════════════════════
   ВСПОМОГАТЕЛЬНЫЕ КОМПОНЕНТЫ
═══════════════════════════════════════════════════════ */

function BottomSheet({ children, onClose, title }: { children: React.ReactNode; onClose: () => void; title: string }) {
  return (
    <>
      <motion.div initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }} onClick={onClose}
        style={{ position: 'fixed', inset: 0, background: 'rgba(0,0,0,0.6)', zIndex: 200, backdropFilter: 'blur(4px)' }} />
      <motion.div
        initial={{ y: '100%' }} animate={{ y: 0 }} exit={{ y: '100%' }}
        transition={{ type: 'spring', damping: 30, stiffness: 300 }}
        style={{ position: 'fixed', bottom: 0, left: 0, right: 0, background: 'var(--surface)', borderRadius: '24px 24px 0 0', padding: '0 0 env(safe-area-inset-bottom)', zIndex: 201, maxHeight: '90vh', overflowY: 'auto' }}
      >
        <div style={{ display: 'flex', justifyContent: 'center', padding: '12px 0 4px' }}>
          <div style={{ width: 36, height: 4, borderRadius: 2, background: 'rgba(255,255,255,0.15)' }} />
        </div>
        <div style={{ padding: '8px 20px 24px' }}>
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 20 }}>
            <p style={{ fontSize: 18, fontWeight: 700 }}>{title}</p>
            <button onClick={onClose} style={{ background: 'none', border: 'none', cursor: 'pointer', padding: 4 }}>
              <svg width="20" height="20" viewBox="0 0 24 24" fill="none">
                <path d="M6 6l12 12M6 18L18 6" stroke="rgba(255,255,255,0.5)" strokeWidth="2" strokeLinecap="round" />
              </svg>
            </button>
          </div>
          {children}
        </div>
      </motion.div>
    </>
  )
}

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
