import './toast.css'

/* Сообщение внизу экрана с одной кнопкой — по прототипу docs/design/dolgi-prototype.html (.toast, «Отменить»).
   low — над нижним меню (карточка человека), без него — над полосой «Новый долг» (список). Срок жизни держит родитель.
   Родитель рендерит Toast всегда, а text = null — нет сообщения: живая область role="status" стоит в DOM заранее
   и только меняет текст (как #live прототипа) — созданную сразу с текстом многие экранные дикторы не объявляют. */
export default function Toast({ text, action, onAction, busy, low }: {
  text: string | null
  action?: string
  onAction?: () => void
  busy?: boolean
  low?: boolean
}) {
  return (
    <>
      <p className="app-toast-live" role="status">{text ?? ''}</p>
      {text && (
        <div className={`app-toast${low ? ' low' : ''}`}>
          <span aria-hidden="true">{text}</span>
          {action && <button type="button" onClick={onAction} disabled={busy}>{action}</button>}
        </div>
      )}
    </>
  )
}
