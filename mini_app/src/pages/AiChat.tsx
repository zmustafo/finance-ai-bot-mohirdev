import React, { useState, useRef, useEffect } from 'react'
import { motion, AnimatePresence } from 'framer-motion'
import { useAppContext } from '../App'
import { translations } from '../i18n'
import { askAi, getChatHistory, clearChatHistory } from '../api/client'

/* ── Анимация точек печати (CSS инжектируется один раз) ── */
const TYPING_STYLE = `
@keyframes typingBounce {
  0%, 60%, 100% { transform: translateY(0); }
  30% { transform: translateY(-6px); }
}
`

/* ── Markdown-рендер ── */
function renderMarkdown(text: string): React.ReactNode {
  const lines = text.split('\n')
  const result: React.ReactNode[] = []
  let listBuffer: string[] = []

  const flushList = (key: string) => {
    if (listBuffer.length === 0) return
    result.push(
      <ul key={key} style={{ margin: '4px 0 4px 16px', padding: 0 }}>
        {listBuffer.map((item, i) => (
          <li key={i} style={{ fontSize: 14, lineHeight: 1.5, marginBottom: 2 }}>{inlineMarkdown(item)}</li>
        ))}
      </ul>
    )
    listBuffer = []
  }

  lines.forEach((line, idx) => {
    if (/^###\s/.test(line)) {
      flushList(`list-${idx}`)
      result.push(<p key={idx} style={{ fontSize: 13, fontWeight: 700, color: 'var(--text-3)', textTransform: 'uppercase', letterSpacing: 0.5, margin: '8px 0 2px' }}>{inlineMarkdown(line.replace(/^###\s/, ''))}</p>)
    } else if (/^##\s/.test(line)) {
      flushList(`list-${idx}`)
      result.push(<p key={idx} style={{ fontSize: 15, fontWeight: 700, margin: '8px 0 4px' }}>{inlineMarkdown(line.replace(/^##\s/, ''))}</p>)
    } else if (/^#\s/.test(line)) {
      flushList(`list-${idx}`)
      result.push(<p key={idx} style={{ fontSize: 16, fontWeight: 800, margin: '8px 0 4px' }}>{inlineMarkdown(line.replace(/^#\s/, ''))}</p>)
    } else if (/^[-*]\s/.test(line)) {
      listBuffer.push(line.replace(/^[-*]\s/, ''))
    } else if (line.trim() === '') {
      flushList(`list-${idx}`)
      result.push(<br key={idx} />)
    } else {
      flushList(`list-${idx}`)
      result.push(<p key={idx} style={{ margin: '2px 0', lineHeight: 1.5 }}>{inlineMarkdown(line)}</p>)
    }
  })
  flushList('list-end')
  return <>{result}</>
}

function inlineMarkdown(text: string): React.ReactNode {
  const parts = text.split(/(\*\*[^*]+\*\*|__[^_]+__|`[^`]+`|\*[^*]+\*|_[^_]+_)/)
  return parts.map((part, i) => {
    if (/^\*\*(.+)\*\*$/.test(part) || /^__(.+)__$/.test(part))
      return <strong key={i}>{part.slice(2, -2)}</strong>
    if (/^`(.+)`$/.test(part))
      return <code key={i} style={{ background: 'rgba(255,255,255,0.1)', borderRadius: 4, padding: '1px 5px', fontSize: 13, fontFamily: 'monospace' }}>{part.slice(1, -1)}</code>
    if (/^\*(.+)\*$/.test(part) || /^_(.+)_$/.test(part))
      return <em key={i}>{part.slice(1, -1)}</em>
    return part
  })
}

/* ── Helpers ── */
const RU_MONTHS = ['января','февраля','марта','апреля','мая','июня','июля','августа','сентября','октября','ноября','декабря']

function formatTime(iso: string): string {
  const d = new Date(iso)
  return `${String(d.getHours()).padStart(2,'0')}:${String(d.getMinutes()).padStart(2,'0')}`
}

function formatDateLabel(iso: string): string {
  const d = new Date(iso)
  const today = new Date()
  const yesterday = new Date(); yesterday.setDate(today.getDate() - 1)
  if (d.toDateString() === today.toDateString()) return 'Сегодня'
  if (d.toDateString() === yesterday.toDateString()) return 'Вчера'
  return `${d.getDate()} ${RU_MONTHS[d.getMonth()]}`
}

function isoDatePart(iso: string): string {
  return new Date(iso).toDateString()
}

function nowIso(): string {
  return new Date().toISOString()
}

interface Message {
  role: 'user' | 'assistant'
  text: string
  created_at: string
}

export default function AiChat() {
  const { lang } = useAppContext()
  const t = translations[lang].chat
  const [messages, setMessages] = useState<Message[]>([])
  const [input, setInput] = useState('')
  const [loading, setLoading] = useState(false)
  const [historyLoading, setHistoryLoading] = useState(true)
  const [showClearConfirm, setShowClearConfirm] = useState(false)
  const bottomRef = useRef<HTMLDivElement>(null)
  const scrollContainerRef = useRef<HTMLDivElement>(null)

  // Инжектируем CSS для анимации точек
  useEffect(() => {
    if (document.getElementById('typing-style')) return
    const style = document.createElement('style')
    style.id = 'typing-style'
    style.textContent = TYPING_STYLE
    document.head.appendChild(style)
  }, [])

  useEffect(() => {
    getChatHistory()
      .then((data: { role: string; text: string; created_at: string }[]) => {
        setMessages(data.map(m => ({
          role: m.role as 'user' | 'assistant',
          text: m.text,
          created_at: m.created_at,
        })))
      })
      .catch(() => {})
      .finally(() => setHistoryLoading(false))
  }, [])

  useEffect(() => {
    const el = scrollContainerRef.current
    if (!el) return
    const isNearBottom = el.scrollHeight - el.scrollTop - el.clientHeight < 120
    if (isNearBottom) bottomRef.current?.scrollIntoView({ behavior: 'smooth' })
  }, [messages, loading])

  const send = async () => {
    const text = input.trim()
    if (!text || loading) return
    setInput('')
    const userMsg: Message = { role: 'user', text, created_at: nowIso() }
    setMessages(prev => [...prev, userMsg])
    setLoading(true)
    try {
      const res = await askAi(text)
      setMessages(prev => [...prev, { role: 'assistant', text: res.reply, created_at: nowIso() }])
    } catch {
      setMessages(prev => [...prev, { role: 'assistant', text: t.errConn, created_at: nowIso() }])
    } finally {
      setLoading(false)
    }
  }

  const handleClear = async () => {
    await clearChatHistory().catch(() => {})
    setMessages([])
    setShowClearConfirm(false)
  }

  const handleKey = (e: React.KeyboardEvent) => {
    if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); send() }
  }

  return (
    <div style={{ display: 'flex', flexDirection: 'column', height: '100vh', paddingBottom: 64 }}>
      {/* Шапка */}
      <div style={{ padding: 'calc(var(--safe-top, 0px) + 16px) 20px 12px', borderBottom: '1px solid var(--border)', flexShrink: 0 }}>
        <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
          <div style={{ width: 40, height: 40, borderRadius: '50%', background: 'linear-gradient(135deg, #5B6EFE, #7C8FFE)', display: 'flex', alignItems: 'center', justifyContent: 'center', fontSize: 20 }}>🤖</div>
          <div style={{ flex: 1 }}>
            <p style={{ fontSize: 17, fontWeight: 700 }}>{t.title}</p>
            <p style={{ fontSize: 11, color: loading ? 'var(--accent)' : 'var(--green)', marginTop: 1 }}>
              {loading ? '● Печатает...' : '● Online'}
            </p>
          </div>
          {messages.length > 0 && (
            <button onClick={() => setShowClearConfirm(true)} style={{ background: 'none', border: 'none', cursor: 'pointer', padding: 8, opacity: 0.5 }}>
              <svg width="18" height="18" viewBox="0 0 24 24" fill="none">
                <path d="M3 6h18M8 6V4h8v2M19 6l-1 14H6L5 6" stroke="var(--text)" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" />
              </svg>
            </button>
          )}
        </div>
      </div>

      {/* Сообщения */}
      <div ref={scrollContainerRef} style={{ flex: 1, overflowY: 'auto', padding: '16px 16px 90px' }}>
        {historyLoading ? (
          <div style={{ textAlign: 'center', paddingTop: 60, color: 'var(--text-3)', fontSize: 14 }}>...</div>
        ) : messages.length === 0 ? (
          <div style={{ textAlign: 'center', paddingTop: 60 }}>
            <div style={{ fontSize: 52, marginBottom: 16 }}>💬</div>
            <p style={{ fontSize: 15, fontWeight: 500, color: 'var(--text-2)', marginBottom: 8 }}>{t.empty}</p>
            <p style={{ fontSize: 13, color: 'var(--text-3)' }}>{t.emptyHint}</p>
          </div>
        ) : null}

        <AnimatePresence initial={false}>
          {messages.map((msg, i) => {
            const showDateSep = i === 0 || isoDatePart(msg.created_at) !== isoDatePart(messages[i - 1].created_at)
            return (
              <React.Fragment key={i}>
                {/* Разделитель даты */}
                {showDateSep && (
                  <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'center', margin: '12px 0 8px' }}>
                    <span style={{
                      fontSize: 12, fontWeight: 500, color: 'var(--text-3)',
                      background: 'var(--surface-2)', borderRadius: 20,
                      padding: '3px 12px', border: '1px solid var(--border)',
                    }}>
                      {formatDateLabel(msg.created_at)}
                    </span>
                  </div>
                )}

                {/* Сообщение */}
                <motion.div
                  initial={{ opacity: 0, y: 10 }}
                  animate={{ opacity: 1, y: 0 }}
                  style={{
                    display: 'flex',
                    flexDirection: 'column',
                    alignItems: msg.role === 'user' ? 'flex-end' : 'flex-start',
                    marginBottom: 10,
                  }}
                >
                  <div style={{
                    maxWidth: '78%',
                    padding: '10px 14px',
                    borderRadius: msg.role === 'user' ? '18px 18px 4px 18px' : '18px 18px 18px 4px',
                    background: msg.role === 'user'
                      ? 'linear-gradient(135deg, #5B6EFE, #7C8FFE)'
                      : 'var(--surface)',
                    border: msg.role === 'assistant' ? '1px solid var(--border)' : 'none',
                    color: msg.role === 'user' ? '#fff' : 'var(--text)',
                    fontSize: 14,
                    lineHeight: 1.5,
                    wordBreak: 'break-word',
                  }}>
                    {msg.role === 'assistant' ? renderMarkdown(msg.text) : msg.text}
                  </div>
                  {/* Время */}
                  <span style={{
                    fontSize: 11, color: 'var(--text-3)', marginTop: 3,
                    paddingLeft: msg.role === 'user' ? 0 : 4,
                    paddingRight: msg.role === 'user' ? 4 : 0,
                  }}>
                    {formatTime(msg.created_at)}
                  </span>
                </motion.div>
              </React.Fragment>
            )
          })}
        </AnimatePresence>

        {/* Индикатор печати — три точки прыгают по очереди */}
        {loading && (
          <motion.div
            initial={{ opacity: 0, y: 6 }}
            animate={{ opacity: 1, y: 0 }}
            style={{
              display: 'inline-flex', alignItems: 'center', gap: 5,
              background: 'var(--surface)', border: '1px solid var(--border)',
              borderRadius: '18px 18px 18px 4px',
              padding: '10px 16px', marginBottom: 10,
            }}
          >
            {[0, 1, 2].map(i => (
              <span key={i} style={{
                display: 'block', width: 7, height: 7, borderRadius: '50%',
                background: 'var(--accent)',
                animation: `typingBounce 1.1s ease-in-out ${i * 0.18}s infinite`,
              }} />
            ))}
          </motion.div>
        )}

        <div ref={bottomRef} />
      </div>

      {/* Диалог подтверждения очистки */}
      <AnimatePresence>
        {showClearConfirm && (
          <motion.div
            initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }}
            onClick={() => setShowClearConfirm(false)}
            style={{ position: 'fixed', inset: 0, background: 'rgba(0,0,0,0.5)', zIndex: 200, display: 'flex', alignItems: 'center', justifyContent: 'center', padding: 24 }}
          >
            <motion.div
              initial={{ scale: 0.9, opacity: 0 }} animate={{ scale: 1, opacity: 1 }} exit={{ scale: 0.9, opacity: 0 }}
              onClick={e => e.stopPropagation()}
              style={{ background: 'var(--surface)', borderRadius: 20, padding: 24, width: '100%', maxWidth: 320 }}
            >
              <p style={{ fontSize: 17, fontWeight: 700, marginBottom: 8 }}>Очистить историю?</p>
              <p style={{ fontSize: 14, color: 'var(--text-3)', marginBottom: 20 }}>Все сообщения будут удалены безвозвратно.</p>
              <div style={{ display: 'flex', gap: 10 }}>
                <button onClick={() => setShowClearConfirm(false)} style={{ flex: 1, padding: '12px', borderRadius: 14, border: '1px solid var(--border)', background: 'var(--surface-2)', fontSize: 15, cursor: 'pointer', color: 'var(--text)' }}>
                  Отмена
                </button>
                <button onClick={handleClear} style={{ flex: 1, padding: '12px', borderRadius: 14, border: 'none', background: 'var(--red)', fontSize: 15, fontWeight: 600, cursor: 'pointer', color: '#fff' }}>
                  Удалить
                </button>
              </div>
            </motion.div>
          </motion.div>
        )}
      </AnimatePresence>

      {/* Поле ввода */}
      <div style={{
        padding: '10px 12px calc(env(safe-area-inset-bottom) + 10px)',
        borderTop: '1px solid var(--border)',
        background: 'var(--nav-bg)',
        backdropFilter: 'blur(24px)',
        display: 'flex', gap: 8, alignItems: 'flex-end',
        position: 'fixed', bottom: 64, left: 0, right: 0,
      }}>
        <textarea
          value={input}
          onChange={e => setInput(e.target.value)}
          onKeyDown={handleKey}
          placeholder={t.placeholder}
          rows={1}
          style={{
            flex: 1, padding: '10px 14px', borderRadius: 20,
            border: '1px solid var(--border)', background: 'var(--surface-2)',
            color: 'var(--text)', fontSize: 14, outline: 'none',
            resize: 'none', maxHeight: 120, lineHeight: 1.4,
            fontFamily: 'inherit',
          }}
        />
        <motion.button
          whileTap={{ scale: 0.9 }}
          onClick={send}
          disabled={!input.trim() || loading}
          style={{
            width: 42, height: 42, borderRadius: '50%', border: 'none',
            background: input.trim() && !loading ? 'var(--accent)' : 'var(--surface-3)',
            cursor: input.trim() && !loading ? 'pointer' : 'default',
            display: 'flex', alignItems: 'center', justifyContent: 'center',
            flexShrink: 0, transition: 'background 0.2s',
          }}
        >
          <svg width="18" height="18" viewBox="0 0 24 24" fill="none">
            <path d="M22 2L11 13M22 2L15 22l-4-9-9-4 20-7z" stroke="#fff" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" />
          </svg>
        </motion.button>
      </div>
    </div>
  )
}
