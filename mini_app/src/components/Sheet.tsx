import { useEffect, useRef, useState } from 'react'
import { createPortal } from 'react-dom'
import './sheet.css'

/* Общий лист снизу по прототипу docs/design/dolgi-prototype.html (sheetLayer) и README дизайна, раздел «Лист снизу»:
   диалог aria-modal; пока открыт, приложение под ним inert; Esc и «Закрыть» закрывают;
   после закрытия фокус возвращается на кнопку, с которой лист открыли. */
export default function Sheet({ title, closeLabel, onClose, footer, initialFocus, children }: {
  title: string
  initialFocus?: string  // id поля, на котором фокус при открытии; без него — кнопка «Закрыть»
  closeLabel: string
  onClose: () => void
  footer: React.ReactNode
  children: React.ReactNode
}) {
  const closeRef = useRef(onClose)
  useEffect(() => { closeRef.current = onClose })
  // кнопка, с которой открыли: запоминается при первой отрисовке, до того как фокус уйдёт в лист
  const [opener] = useState(() => document.activeElement as HTMLElement | null)
  const [focusId] = useState(initialFocus)

  useEffect(() => {
    const app = document.getElementById('root')
    if (app) app.inert = true
    ;(document.getElementById(focusId ?? '') ?? document.querySelector<HTMLElement>('.sheet-layer .icon-btn'))?.focus()
    const onKey = (e: KeyboardEvent) => { if (e.key === 'Escape') { e.preventDefault(); closeRef.current() } }
    document.addEventListener('keydown', onKey)
    return () => {
      document.removeEventListener('keydown', onKey)
      if (app) app.inert = false
      opener?.focus?.()
    }
  }, [opener, focusId])

  return createPortal(
    <div className="sheet-layer">
      <div className="scrim" onClick={onClose} />
      <div className="sheet" role="dialog" aria-modal="true" aria-labelledby="sheet-title">
        <div className="sheet-head">
          <h2 id="sheet-title">{title}</h2>
          <button type="button" className="icon-btn" onClick={onClose} aria-label={closeLabel}>
            <svg width="20" height="20" viewBox="0 0 24 24" fill="none" aria-hidden="true">
              <path d="M6 6l12 12M6 18L18 6" stroke="currentColor" strokeWidth="2" strokeLinecap="round" />
            </svg>
          </button>
        </div>
        <div className="sheet-body">{children}</div>
        <div className="sheet-foot">{footer}</div>
      </div>
    </div>,
    document.body,
  )
}
