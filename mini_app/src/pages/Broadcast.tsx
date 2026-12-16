import { useEffect, useState } from 'react'
import { motion, AnimatePresence } from 'framer-motion'
import api from '../api/client'

interface Broadcast {
  id: number
  title: string
  target: string
  status: string
  total: number
  sent: number
  failed: number
  delivery_rate: number
  created_at: string
  started_at: string | null
  finished_at: string | null
  duration_sec: number | null
  created_by: string
}

interface BroadcastDetail extends Broadcast {
  text: string
  photo_url: string | null
  sent_users: { telegram_id: number; name: string; username: string | null }[]
  failed_users: { telegram_id: number; name: string; username: string | null }[]
}

const TARGET_LABELS: Record<string, string> = {
  all: '👥 Все пользователи',
  registered: '✅ Зарегистрированные',
  active7d: '🔥 Активные 7 дней',
  active30d: '📅 Активные 30 дней',
}

const STATUS_COLORS: Record<string, string> = {
  draft: '#94a3b8',
  sending: '#f59e0b',
  done: '#22c55e',
  failed: '#ef4444',
}

export default function BroadcastPage() {
  const [broadcasts, setBroadcasts] = useState<Broadcast[]>([])
  const [loading, setLoading] = useState(true)
  const [showCreate, setShowCreate] = useState(false)
  const [detail, setDetail] = useState<BroadcastDetail | null>(null)
  const [detailView, setDetailView] = useState<'sent' | 'failed'>('sent')
  const [polling, setPolling] = useState(false)

  // Форма создания
  const [form, setForm] = useState({ title: '', text: '', photo_url: '', target: 'all' })
  const [audienceCount, setAudienceCount] = useState<number | null>(null)
  const [sending, setSending] = useState(false)

  const load = async () => {
    try {
      const r = await api.get('/broadcast/')
      setBroadcasts(r.data.broadcasts)
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => { load() }, [])

  // Автообновление если есть рассылка в статусе "sending"
  useEffect(() => {
    const hasSending = broadcasts.some(b => b.status === 'sending')
    if (hasSending && !polling) {
      setPolling(true)
      const interval = setInterval(() => load(), 3000)
      return () => { clearInterval(interval); setPolling(false) }
    }
  }, [broadcasts])

  // Считаем аудиторию при смене target
  useEffect(() => {
    setAudienceCount(null)
    api.get(`/broadcast/audience/count?target=${form.target}`)
      .then(r => setAudienceCount(r.data.count))
      .catch(() => {})
  }, [form.target])

  const handleCreate = async () => {
    if (!form.title || !form.text) return
    setSending(true)
    try {
      await api.post('/broadcast/', form)
      setShowCreate(false)
      setForm({ title: '', text: '', photo_url: '', target: 'all' })
      load()
    } finally { setSending(false) }
  }

  const handleSend = async (id: number) => {
    if (!confirm('Запустить рассылку?')) return
    await api.post(`/broadcast/${id}/send`)
    load()
  }

  const openDetail = async (id: number) => {
    const r = await api.get(`/broadcast/${id}`)
    setDetail(r.data)
    setDetailView('sent')
  }

  const fmtDate = (s: string | null) => {
    if (!s) return '—'
    return new Date(s).toLocaleString('ru-RU', { day: '2-digit', month: '2-digit', hour: '2-digit', minute: '2-digit' })
  }

  const fmtDur = (sec: number | null) => {
    if (!sec) return '—'
    if (sec < 60) return `${sec}с`
    return `${Math.floor(sec / 60)}м ${sec % 60}с`
  }

  return (
    <div style={{ padding: '16px', maxWidth: 600, margin: '0 auto' }}>
      {/* Заголовок */}
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 16 }}>
        <div>
          <h2 style={{ margin: 0, fontSize: 20, fontWeight: 700 }}>📢 Рассылки</h2>
          <p style={{ margin: '2px 0 0', fontSize: 13, color: 'var(--text-secondary)' }}>
            Отправка сообщений пользователям
          </p>
        </div>
        <button
          onClick={() => setShowCreate(true)}
          style={{ background: 'var(--accent)', color: '#fff', border: 'none', borderRadius: 10, padding: '8px 16px', fontWeight: 600, cursor: 'pointer', fontSize: 14 }}
        >
          + Создать
        </button>
      </div>

      {/* Список рассылок */}
      {loading ? (
        <div style={{ textAlign: 'center', padding: 40, color: 'var(--text-secondary)' }}>Загрузка...</div>
      ) : broadcasts.length === 0 ? (
        <div style={{ textAlign: 'center', padding: 60, color: 'var(--text-secondary)' }}>
          <div style={{ fontSize: 48, marginBottom: 12 }}>📭</div>
          <div>Рассылок пока нет</div>
          <div style={{ fontSize: 13, marginTop: 4 }}>Создайте первую рассылку</div>
        </div>
      ) : (
        <div style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
          {broadcasts.map(b => (
            <motion.div
              key={b.id}
              initial={{ opacity: 0, y: 8 }}
              animate={{ opacity: 1, y: 0 }}
              style={{ background: 'var(--surface-1)', borderRadius: 14, padding: 16, cursor: 'pointer' }}
              onClick={() => openDetail(b.id)}
            >
              {/* Заголовок карточки */}
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', marginBottom: 10 }}>
                <div style={{ flex: 1 }}>
                  <div style={{ fontWeight: 600, fontSize: 15 }}>{b.title}</div>
                  <div style={{ fontSize: 12, color: 'var(--text-secondary)', marginTop: 2 }}>
                    {TARGET_LABELS[b.target] || b.target} · {fmtDate(b.created_at)}
                  </div>
                </div>
                <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                  <span style={{
                    background: STATUS_COLORS[b.status] + '22',
                    color: STATUS_COLORS[b.status],
                    borderRadius: 6, padding: '2px 8px', fontSize: 12, fontWeight: 600
                  }}>
                    {b.status === 'draft' ? 'Черновик' : b.status === 'sending' ? '⏳ Отправка...' : b.status === 'done' ? 'Готово' : 'Ошибка'}
                  </span>
                </div>
              </div>

              {/* Статистика */}
              {b.status !== 'draft' && (
                <div style={{ display: 'grid', gridTemplateColumns: 'repeat(4, 1fr)', gap: 8, marginBottom: 10 }}>
                  {[
                    { label: 'Всего', value: b.total, color: '#64748b' },
                    { label: 'Отправлено', value: b.sent, color: '#22c55e' },
                    { label: 'Не дошло', value: b.failed, color: '#ef4444' },
                    { label: 'Доставка', value: `${b.delivery_rate}%`, color: b.delivery_rate >= 90 ? '#22c55e' : b.delivery_rate >= 70 ? '#f59e0b' : '#ef4444' },
                  ].map(s => (
                    <div key={s.label} style={{ background: 'var(--surface-2)', borderRadius: 10, padding: '8px 6px', textAlign: 'center' }}>
                      <div style={{ fontSize: 16, fontWeight: 700, color: s.color }}>{s.value}</div>
                      <div style={{ fontSize: 11, color: 'var(--text-secondary)', marginTop: 2 }}>{s.label}</div>
                    </div>
                  ))}
                </div>
              )}

              {/* Прогресс бар для отправки */}
              {b.status === 'sending' && b.total > 0 && (
                <div style={{ background: 'var(--surface-2)', borderRadius: 4, height: 4, marginBottom: 10, overflow: 'hidden' }}>
                  <motion.div
                    animate={{ width: `${Math.round((b.sent + b.failed) / b.total * 100)}%` }}
                    style={{ height: '100%', background: 'var(--accent)', borderRadius: 4 }}
                    transition={{ duration: 0.5 }}
                  />
                </div>
              )}

              {/* Кнопки */}
              <div style={{ display: 'flex', gap: 8 }}>
                {b.status === 'draft' && (
                  <button
                    onClick={e => { e.stopPropagation(); handleSend(b.id) }}
                    style={{ flex: 1, background: '#22c55e', color: '#fff', border: 'none', borderRadius: 8, padding: '8px', fontWeight: 600, cursor: 'pointer', fontSize: 13 }}
                  >
                    🚀 Запустить рассылку
                  </button>
                )}
                {b.status === 'done' && (
                  <div style={{ flex: 1, fontSize: 12, color: 'var(--text-secondary)', display: 'flex', alignItems: 'center', gap: 4 }}>
                    ✅ Завершено за {fmtDur(b.duration_sec)} · {fmtDate(b.finished_at)}
                  </div>
                )}
              </div>
            </motion.div>
          ))}
        </div>
      )}

      {/* Модал создания рассылки */}
      <AnimatePresence>
        {showCreate && (
          <motion.div
            initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }}
            style={{ position: 'fixed', inset: 0, background: 'rgba(0,0,0,0.6)', zIndex: 100, display: 'flex', alignItems: 'flex-end' }}
            onClick={() => setShowCreate(false)}
          >
            <motion.div
              initial={{ y: '100%' }} animate={{ y: 0 }} exit={{ y: '100%' }}
              transition={{ type: 'spring', damping: 30, stiffness: 300 }}
              style={{ background: 'var(--bg)', borderRadius: '20px 20px 0 0', padding: 20, width: '100%', maxHeight: '90vh', overflowY: 'auto' }}
              onClick={e => e.stopPropagation()}
            >
              <div style={{ width: 36, height: 4, background: 'var(--surface-2)', borderRadius: 2, margin: '0 auto 20px' }} />
              <h3 style={{ margin: '0 0 16px', fontSize: 18 }}>📢 Новая рассылка</h3>

              <div style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
                <input
                  placeholder="Название (для вас, не видят пользователи)"
                  value={form.title}
                  onChange={e => setForm(f => ({ ...f, title: e.target.value }))}
                  style={{ background: 'var(--surface-1)', border: '1px solid var(--surface-2)', borderRadius: 10, padding: '10px 14px', color: 'var(--text)', fontSize: 14, width: '100%', boxSizing: 'border-box' }}
                />

                <textarea
                  placeholder="Текст сообщения (поддерживает HTML: <b>, <i>, <a href='...'>)"
                  value={form.text}
                  onChange={e => setForm(f => ({ ...f, text: e.target.value }))}
                  rows={5}
                  style={{ background: 'var(--surface-1)', border: '1px solid var(--surface-2)', borderRadius: 10, padding: '10px 14px', color: 'var(--text)', fontSize: 14, width: '100%', boxSizing: 'border-box', resize: 'vertical', fontFamily: 'inherit' }}
                />

                <input
                  placeholder="URL фотографии (необязательно)"
                  value={form.photo_url}
                  onChange={e => setForm(f => ({ ...f, photo_url: e.target.value }))}
                  style={{ background: 'var(--surface-1)', border: '1px solid var(--surface-2)', borderRadius: 10, padding: '10px 14px', color: 'var(--text)', fontSize: 14, width: '100%', boxSizing: 'border-box' }}
                />

                {/* Выбор аудитории */}
                <div>
                  <div style={{ fontSize: 13, color: 'var(--text-secondary)', marginBottom: 8 }}>Аудитория</div>
                  <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 8 }}>
                    {Object.entries(TARGET_LABELS).map(([key, label]) => (
                      <button
                        key={key}
                        onClick={() => setForm(f => ({ ...f, target: key }))}
                        style={{
                          background: form.target === key ? 'var(--accent)' : 'var(--surface-1)',
                          color: form.target === key ? '#fff' : 'var(--text)',
                          border: `1px solid ${form.target === key ? 'var(--accent)' : 'var(--surface-2)'}`,
                          borderRadius: 10, padding: '10px 8px', cursor: 'pointer', fontSize: 13, fontWeight: 500,
                          textAlign: 'left',
                        }}
                      >
                        {label}
                      </button>
                    ))}
                  </div>
                  {audienceCount !== null && (
                    <div style={{ fontSize: 13, color: 'var(--text-secondary)', marginTop: 8, textAlign: 'center' }}>
                      👥 Получателей: <strong style={{ color: 'var(--accent)' }}>{audienceCount}</strong>
                    </div>
                  )}
                </div>

                {/* Предпросмотр */}
                {form.text && (
                  <div>
                    <div style={{ fontSize: 13, color: 'var(--text-secondary)', marginBottom: 6 }}>Предпросмотр:</div>
                    <div style={{ background: 'var(--surface-1)', borderRadius: 12, padding: 12, fontSize: 14, borderLeft: '3px solid var(--accent)' }}
                      dangerouslySetInnerHTML={{ __html: form.text.replace(/\n/g, '<br/>') }}
                    />
                  </div>
                )}

                <button
                  onClick={handleCreate}
                  disabled={sending || !form.title || !form.text}
                  style={{
                    background: sending || !form.title || !form.text ? 'var(--surface-2)' : 'var(--accent)',
                    color: '#fff', border: 'none', borderRadius: 12, padding: '14px',
                    fontWeight: 700, fontSize: 16, cursor: 'pointer', marginTop: 4,
                  }}
                >
                  {sending ? '⏳ Создание...' : '✅ Создать черновик'}
                </button>
              </div>
            </motion.div>
          </motion.div>
        )}
      </AnimatePresence>

      {/* Модал деталей рассылки */}
      <AnimatePresence>
        {detail && (
          <motion.div
            initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }}
            style={{ position: 'fixed', inset: 0, background: 'rgba(0,0,0,0.6)', zIndex: 100, display: 'flex', alignItems: 'flex-end' }}
            onClick={() => setDetail(null)}
          >
            <motion.div
              initial={{ y: '100%' }} animate={{ y: 0 }} exit={{ y: '100%' }}
              transition={{ type: 'spring', damping: 30, stiffness: 300 }}
              style={{ background: 'var(--bg)', borderRadius: '20px 20px 0 0', padding: 20, width: '100%', maxHeight: '90vh', overflowY: 'auto' }}
              onClick={e => e.stopPropagation()}
            >
              <div style={{ width: 36, height: 4, background: 'var(--surface-2)', borderRadius: 2, margin: '0 auto 16px' }} />
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', marginBottom: 16 }}>
                <h3 style={{ margin: 0, fontSize: 17 }}>{detail.title}</h3>
                <span style={{ background: STATUS_COLORS[detail.status] + '22', color: STATUS_COLORS[detail.status], borderRadius: 6, padding: '2px 8px', fontSize: 12, fontWeight: 600 }}>
                  {detail.status}
                </span>
              </div>

              {/* Статистика */}
              <div style={{ display: 'grid', gridTemplateColumns: 'repeat(4, 1fr)', gap: 8, marginBottom: 16 }}>
                {[
                  { label: 'Всего', value: detail.total, color: '#64748b' },
                  { label: 'Доставлено', value: detail.sent, color: '#22c55e' },
                  { label: 'Не дошло', value: detail.failed, color: '#ef4444' },
                  { label: 'Доставка', value: `${detail.delivery_rate}%`, color: detail.delivery_rate >= 90 ? '#22c55e' : '#f59e0b' },
                ].map(s => (
                  <div key={s.label} style={{ background: 'var(--surface-1)', borderRadius: 10, padding: '10px 6px', textAlign: 'center' }}>
                    <div style={{ fontSize: 18, fontWeight: 700, color: s.color }}>{s.value}</div>
                    <div style={{ fontSize: 11, color: 'var(--text-secondary)', marginTop: 2 }}>{s.label}</div>
                  </div>
                ))}
              </div>

              {/* Мета */}
              <div style={{ background: 'var(--surface-1)', borderRadius: 12, padding: 12, marginBottom: 14, fontSize: 13 }}>
                <div style={{ display: 'flex', justifyContent: 'space-between', marginBottom: 6 }}>
                  <span style={{ color: 'var(--text-secondary)' }}>Аудитория</span>
                  <span>{TARGET_LABELS[detail.target] || detail.target}</span>
                </div>
                <div style={{ display: 'flex', justifyContent: 'space-between', marginBottom: 6 }}>
                  <span style={{ color: 'var(--text-secondary)' }}>Создано</span>
                  <span>{fmtDate(detail.created_at)}</span>
                </div>
                {detail.started_at && (
                  <div style={{ display: 'flex', justifyContent: 'space-between', marginBottom: 6 }}>
                    <span style={{ color: 'var(--text-secondary)' }}>Запущено</span>
                    <span>{fmtDate(detail.started_at)}</span>
                  </div>
                )}
                {detail.finished_at && (
                  <div style={{ display: 'flex', justifyContent: 'space-between', marginBottom: 6 }}>
                    <span style={{ color: 'var(--text-secondary)' }}>Завершено</span>
                    <span>{fmtDate(detail.finished_at)}</span>
                  </div>
                )}
                {detail.duration_sec && (
                  <div style={{ display: 'flex', justifyContent: 'space-between' }}>
                    <span style={{ color: 'var(--text-secondary)' }}>Длительность</span>
                    <span>{fmtDur(detail.duration_sec)}</span>
                  </div>
                )}
              </div>

              {/* Текст сообщения */}
              <div style={{ marginBottom: 16 }}>
                <div style={{ fontSize: 13, color: 'var(--text-secondary)', marginBottom: 6 }}>Текст сообщения:</div>
                <div style={{ background: 'var(--surface-1)', borderRadius: 12, padding: 12, fontSize: 14, borderLeft: '3px solid var(--accent)' }}
                  dangerouslySetInnerHTML={{ __html: detail.text.replace(/\n/g, '<br/>') }}
                />
              </div>

              {/* Переключатель доставлено/не дошло */}
              {(detail.sent_users.length > 0 || detail.failed_users.length > 0) && (
                <div>
                  <div style={{ display: 'flex', gap: 8, marginBottom: 12 }}>
                    {(['sent', 'failed'] as const).map(tab => (
                      <button
                        key={tab}
                        onClick={() => setDetailView(tab)}
                        style={{
                          flex: 1, padding: '8px', borderRadius: 10, border: 'none', cursor: 'pointer', fontSize: 13, fontWeight: 600,
                          background: detailView === tab ? (tab === 'sent' ? '#22c55e' : '#ef4444') : 'var(--surface-1)',
                          color: detailView === tab ? '#fff' : 'var(--text)',
                        }}
                      >
                        {tab === 'sent' ? `✅ Доставлено (${detail.sent})` : `❌ Не дошло (${detail.failed})`}
                      </button>
                    ))}
                  </div>
                  <div style={{ display: 'flex', flexDirection: 'column', gap: 6, maxHeight: 250, overflowY: 'auto' }}>
                    {(detailView === 'sent' ? detail.sent_users : detail.failed_users).map(u => (
                      <div key={u.telegram_id} style={{ background: 'var(--surface-1)', borderRadius: 10, padding: '8px 12px', display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                        <div>
                          <div style={{ fontSize: 14, fontWeight: 500 }}>{u.name}</div>
                          {u.username && <div style={{ fontSize: 12, color: 'var(--text-secondary)' }}>@{u.username}</div>}
                        </div>
                        <div style={{ fontSize: 12, color: 'var(--text-secondary)' }}>#{u.telegram_id}</div>
                      </div>
                    ))}
                  </div>
                </div>
              )}
            </motion.div>
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  )
}
