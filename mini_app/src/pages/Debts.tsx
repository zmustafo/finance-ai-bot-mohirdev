import { useEffect, useState } from 'react'
import { motion, AnimatePresence } from 'framer-motion'
import { deleteTransaction } from '../api/client'
import { useAppContext } from '../App'
import Toast from '../components/Toast'
import { translations } from '../i18n'
import List from './debts/List'
import Person from './debts/Person'
import { fmtAmount } from './debts/format'

/* «Отменить» живёт 6 секунд (договор API, 4.3–4.4; ответ владельца, docs/design/README.md) */
const UNDO_MS = 6000

type Note = { text: string; undoId: number | null }

/* ═══════════════════════════════════════════════════════
   КОРНЕВОЙ КОМПОНЕНТ: переключает список / детальный вид.
   Держит сообщение «Долг закрыт» с «Отменить»: уход со страницы его не снимает.
═══════════════════════════════════════════════════════ */
export default function Debts() {
  const { lang } = useAppContext()
  const tp = translations[lang].debtsPerson
  const td = translations[lang].debts
  const [selected, setSelected] = useState<string | null>(null)
  const [note, setNote] = useState<Note | null>(null)
  const [undoing, setUndoing] = useState(false)
  const [reloadKey, setReloadKey] = useState(0)  // растёт — список и карточка загружаются заново

  // новое сообщение — новый объект: таймер перезапускается; при размонтировании снимается
  useEffect(() => {
    if (!note) return
    const id = setTimeout(() => setNote(null), UNDO_MS)
    return () => clearTimeout(id)
  }, [note])

  const onClosed = (res: { id: number; amount: number; currency: string }) =>
    setNote({ text: tp.closed(`${fmtAmount(res.amount)} ${res.currency}`), undoId: res.id })

  const undo = async () => {
    if (!note?.undoId) return
    setUndoing(true)
    let text: string | null = null
    try {
      const res = await deleteTransaction(note.undoId)
      if (!res?.deleted) text = tp.undoGone  // deleted:false — как 404 (договор API, раздел 2)
    } catch (ex: unknown) {
      const status = (ex as { response?: { status?: number } })?.response?.status
      text = status === 404 ? tp.undoGone : td.errConn
    } finally {
      setUndoing(false)
    }
    setNote(text ? { text, undoId: null } : null)
    setReloadKey(k => k + 1)
  }

  return (
    <>
      <AnimatePresence mode="wait">
        {selected === null ? (
          <motion.div
            key="list"
            initial={{ opacity: 0, x: -20 }}
            animate={{ opacity: 1, x: 0 }}
            exit={{ opacity: 0, x: -20 }}
            transition={{ duration: 0.2 }}
          >
            {/* лист «Новый долг» открывает сам список: pages/debts/AddDebtSheet.tsx */}
            <List onSelect={name => setSelected(name)} reloadKey={reloadKey} />
          </motion.div>
        ) : (
          <motion.div
            key={`detail-${selected}`}
            initial={{ opacity: 0, x: 20 }}
            animate={{ opacity: 1, x: 0 }}
            exit={{ opacity: 0, x: 20 }}
            transition={{ duration: 0.2 }}
          >
            <Person personName={selected} onBack={() => setSelected(null)} onClosed={onClosed} reloadKey={reloadKey} />
          </motion.div>
        )}
      </AnimatePresence>
      {note && (
        <Toast text={note.text} low={selected !== null}
          action={note.undoId ? tp.undo : undefined} onAction={undo} busy={undoing} />
      )}
    </>
  )
}
