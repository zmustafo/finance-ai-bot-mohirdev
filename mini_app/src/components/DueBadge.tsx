import { useAppContext } from '../App'
import { translations } from '../i18n'
import { daysUntil } from '../pages/debts/format'

/* Метка срока: «осталось N дней», «срок сегодня», «просрочено на N дней».
   Смысл несёт текст; фон и значок только дублируют его. Стили — .due в pages/debts/debts.css. */
export default function DueBadge({ due }: { due: string }) {
  const { lang } = useAppContext()
  const t = translations[lang].debtsList
  const n = daysUntil(due)
  if (n > 0) return <span className="due">{t.dueLeft(n)}</span>
  if (n === 0) return <span className="due due-today"><span aria-hidden="true">⏰ </span>{t.dueToday}</span>
  return <span className="due due-over"><span aria-hidden="true">⚠ </span>{t.dueOver(-n)}</span>
}
