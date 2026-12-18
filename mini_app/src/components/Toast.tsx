import './toast.css'

/* Сообщение внизу экрана с одной кнопкой — по прототипу docs/design/dolgi-prototype.html (.toast, «Отменить»).
   low — над нижним меню (карточка человека), без него — над полосой «Новый долг» (список). Срок жизни держит родитель. */
export default function Toast({ text, action, onAction, busy, low }: {
  text: string
  action?: string
  onAction?: () => void
  busy?: boolean
  low?: boolean
}) {
  return (
    <div className={`app-toast${low ? ' low' : ''}`} role="status">
      <span>{text}</span>
      {action && <button type="button" onClick={onAction} disabled={busy}>{action}</button>}
    </div>
  )
}
