import { useRef, useState } from 'react'

interface Props {
  onDelete: () => void
  children: React.ReactNode
}

const THRESHOLD = 72  // px — сколько нужно свайпнуть чтобы показать кнопку

export default function SwipeRow({ onDelete, children }: Props) {
  const [offset, setOffset] = useState(0)
  const [swiped, setSwiped] = useState(false)
  const startX = useRef<number | null>(null)
  const startOffset = useRef(0)

  const onTouchStart = (e: React.TouchEvent) => {
    startX.current = e.touches[0].clientX
    startOffset.current = offset
  }

  const onTouchMove = (e: React.TouchEvent) => {
    if (startX.current === null) return
    const dx = e.touches[0].clientX - startX.current
    const next = Math.max(-THRESHOLD, Math.min(0, startOffset.current + dx))
    setOffset(next)
  }

  const onTouchEnd = () => {
    startX.current = null
    if (offset < -THRESHOLD / 2) {
      setOffset(-THRESHOLD)
      setSwiped(true)
    } else {
      setOffset(0)
      setSwiped(false)
    }
  }

  const close = () => { setOffset(0); setSwiped(false) }

  const handleDelete = () => {
    close()
    onDelete()
  }

  return (
    <div style={{ position: 'relative', overflow: 'hidden', borderRadius: 16 }}>
      {/* Красная кнопка удаления */}
      <div style={{
        position: 'absolute', right: 0, top: 0, bottom: 0,
        width: THRESHOLD, background: 'var(--red)',
        display: 'flex', alignItems: 'center', justifyContent: 'center',
        borderRadius: 16, opacity: swiped ? 1 : Math.min(1, -offset / THRESHOLD),
      }}>
        <button onClick={handleDelete} style={{
          background: 'none', border: 'none', cursor: 'pointer',
          display: 'flex', flexDirection: 'column', alignItems: 'center', gap: 3,
        }}>
          <svg width="18" height="18" viewBox="0 0 24 24" fill="none">
            <path d="M3 6h18M8 6V4h8v2M19 6l-1 14H6L5 6" stroke="#fff" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" />
          </svg>
        </button>
      </div>

      {/* Контент */}
      <div
        onTouchStart={onTouchStart}
        onTouchMove={onTouchMove}
        onTouchEnd={onTouchEnd}
        onClick={swiped ? close : undefined}
        style={{
          transform: `translateX(${offset}px)`,
          transition: startX.current === null ? 'transform 0.25s ease' : 'none',
          willChange: 'transform',
        }}
      >
        {children}
      </div>
    </div>
  )
}
