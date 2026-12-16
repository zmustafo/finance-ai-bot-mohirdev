import { motion, AnimatePresence } from 'framer-motion'
import { useEffect, useState } from 'react'
import { useAppContext } from '../App'
import { translations } from '../i18n'
import { getReportHistory, getUserSettings, updateUserSettings } from '../api/client'
import type { Report } from '../types'
import BudgetSettings from './BudgetSettings'

const tgUser = () => (window as any).Telegram?.WebApp?.initDataUnsafe?.user

function Group({ children }: { children: React.ReactNode }) {
  return (
    <div style={{
      background: 'var(--surface)', border: '1px solid var(--border)',
      borderRadius: 20, overflow: 'hidden', marginBottom: 12,
    }}>
      {children}
    </div>
  )
}

function SectionLabel({ text }: { text: string }) {
  return (
    <p style={{
      fontSize: 11, fontWeight: 600, color: 'var(--text-3)',
      textTransform: 'uppercase', letterSpacing: 0.6,
      padding: '0 4px', marginBottom: 8, marginTop: 4,
    }}>{text}</p>
  )
}

function ToggleSwitch({ enabled, onToggle }: { enabled: boolean; onToggle: () => void }) {
  return (
    <button
      onClick={onToggle}
      style={{
        width: 44, height: 26, borderRadius: 13, border: '1.5px solid var(--border-2)',
        cursor: 'pointer', background: enabled ? 'var(--accent)' : 'var(--surface-3)',
        position: 'relative', transition: 'background 0.2s', flexShrink: 0,
      }}
    >
      <div style={{
        position: 'absolute', top: 3, width: 20, height: 20, borderRadius: '50%',
        background: '#fff', transition: 'left 0.2s',
        left: enabled ? 21 : 3,
      }} />
    </button>
  )
}

/* ── История отчётов — отдельная страница ── */
function ReportHistoryPage({ onBack }: { onBack: () => void }) {
  const { lang } = useAppContext()
  const tR = translations[lang].reports
  const [reports, setReports] = useState<Report[]>([])
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    getReportHistory()
      .then(setReports)
      .catch(() => {})
      .finally(() => setLoading(false))
  }, [])

  return (
    <motion.div
      initial={{ x: '100%' }} animate={{ x: 0 }} exit={{ x: '100%' }}
      transition={{ type: 'spring', damping: 30, stiffness: 300 }}
      style={{ position: 'fixed', inset: 0, background: 'var(--bg)', zIndex: 50, overflowY: 'auto' }}
    >
      <div style={{ padding: 'calc(var(--safe-top, 0px) + 16px) 20px 0' }}>
        <div style={{ display: 'flex', alignItems: 'center', gap: 12, marginBottom: 20 }}>
          <button onClick={onBack} style={{
            background: 'none', border: 'none', cursor: 'pointer',
            fontSize: 16, color: 'var(--accent)', fontWeight: 600, padding: 0,
          }}>
            {tR.back}
          </button>
          <p style={{ fontSize: 20, fontWeight: 700 }}>{tR.reportHistory}</p>
        </div>
      </div>

      <div style={{ padding: '0 16px 32px' }}>
        {loading ? (
          <div style={{ display: 'flex', justifyContent: 'center', paddingTop: 60 }}>
            <div style={{ width: 28, height: 28, border: '3px solid var(--border)', borderTop: '3px solid var(--accent)', borderRadius: '50%', animation: 'spin 0.7s linear infinite' }} />
          </div>
        ) : reports.length === 0 ? (
          <div style={{ textAlign: 'center', paddingTop: 80, color: 'var(--text-3)' }}>
            <div style={{ fontSize: 48, marginBottom: 12 }}>📊</div>
            <p style={{ fontSize: 16, fontWeight: 500 }}>{tR.noReports}</p>
          </div>
        ) : (
          <div style={{ background: 'var(--surface)', border: '1px solid var(--border)', borderRadius: 20, overflow: 'hidden' }}>
            {reports.map((r, idx) => (
              <div key={r.id} style={{
                display: 'flex', alignItems: 'center', gap: 12,
                padding: '13px 16px',
                borderBottom: idx < reports.length - 1 ? '1px solid var(--border)' : 'none',
              }}>
                <span style={{ fontSize: 20 }}>{r.type === 'transactions' ? '📊' : r.type === 'credits' ? '🏦' : '🤝'}</span>
                <div style={{ flex: 1, minWidth: 0 }}>
                  <p style={{ fontSize: 14, fontWeight: 500, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>{r.period_label}</p>
                  <p style={{ fontSize: 12, color: 'var(--text-3)', marginTop: 2 }}>
                    {new Date(r.created_at).toLocaleDateString('ru-RU', { day: '2-digit', month: 'short', year: 'numeric' })}
                  </p>
                </div>
                <span style={{ fontSize: 18 }}>{r.status === 'sent' ? '✅' : '❌'}</span>
              </div>
            ))}
          </div>
        )}
      </div>
    </motion.div>
  )
}

export default function Settings({ onBack }: { onBack?: () => void }) {
  const { lang, setLang, theme, setTheme } = useAppContext()
  const t = translations[lang].settings
  const tR = translations[lang].reports
  const [view, setView] = useState<'main' | 'history' | 'budget'>('main')
  const [pulseEnabled, setPulseEnabled] = useState(false)
  const [reportEnabled, setReportEnabled] = useState(false)

  // Загружаем настройки с сервера
  useEffect(() => {
    getUserSettings()
      .then((s: { pulse_enabled: boolean; daily_report_enabled: boolean }) => {
        setPulseEnabled(s.pulse_enabled)
        setReportEnabled(s.daily_report_enabled)
      })
      .catch(() => {})
  }, [])

  const togglePulse = () => {
    const next = !pulseEnabled
    setPulseEnabled(next)
    updateUserSettings({ pulse_enabled: next }).catch(() => setPulseEnabled(!next))
  }
  const toggleReport = () => {
    const next = !reportEnabled
    setReportEnabled(next)
    updateUserSettings({ daily_report_enabled: next }).catch(() => setReportEnabled(!next))
  }

  const user     = tgUser()
  const name     = user?.first_name ? `${user.first_name}${user.last_name ? ' ' + user.last_name : ''}` : 'Пользователь'
  const username = user?.username ? `@${user.username}` : 'Finance AI Bot'

  const SegmentBtn = ({ active, onClick, children }: { active: boolean; onClick: () => void; children: React.ReactNode }) => (
    <button onClick={onClick} style={{
      flex: 1, padding: '8px 0', borderRadius: 10, border: 'none',
      cursor: 'pointer', fontSize: 13, fontWeight: 500, transition: 'all 0.2s',
      background: active ? 'var(--accent)' : 'transparent',
      color: active ? '#fff' : 'var(--text-3)',
    }}>
      {children}
    </button>
  )

  return (
    <>
      <AnimatePresence>
        {view === 'history' && <ReportHistoryPage onBack={() => setView('main')} />}
        {view === 'budget' && (
          <motion.div
            initial={{ x: '100%' }} animate={{ x: 0 }} exit={{ x: '100%' }}
            transition={{ type: 'spring', damping: 30, stiffness: 300 }}
            style={{ position: 'fixed', inset: 0, background: 'var(--bg)', zIndex: 60, overflowY: 'auto' }}
          >
            <BudgetSettings onBack={() => setView('main')} />
          </motion.div>
        )}
      </AnimatePresence>

      <div style={{ paddingBottom: 80 }}>
        <div style={{ padding: 'calc(var(--safe-top, 0px) + 12px) 20px 16px' }}>
          {onBack && (
            <button onClick={onBack} style={{
              display: 'flex', alignItems: 'center', gap: 6, marginBottom: 14,
              background: 'var(--surface)', border: '1px solid var(--border)',
              borderRadius: 14, padding: '10px 16px', cursor: 'pointer',
              fontSize: 14, fontWeight: 600, color: 'var(--accent)',
            }}>
              <svg width="16" height="16" viewBox="0 0 24 24" fill="none">
                <path d="M15 18l-6-6 6-6" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" />
              </svg>
              {tR.back}
            </button>
          )}
          <p style={{ fontSize: 20, fontWeight: 700 }}>{t.settings}</p>
        </div>

        <div style={{ padding: '0 16px' }}>

          {/* Профиль */}
          <motion.div
            initial={{ opacity: 0, y: 14 }} animate={{ opacity: 1, y: 0 }}
            style={{
              background: 'linear-gradient(135deg, rgba(91,110,254,0.12), rgba(0,212,170,0.06))',
              border: '1px solid rgba(91,110,254,0.2)',
              borderRadius: 22, padding: '20px', marginBottom: 12,
              display: 'flex', alignItems: 'center', gap: 14,
            }}
          >
            <div style={{
              width: 60, height: 60, borderRadius: '50%',
              background: 'linear-gradient(135deg, #5B6EFE, #7C8FFE)',
              display: 'flex', alignItems: 'center', justifyContent: 'center',
              fontSize: 24, fontWeight: 700, color: '#fff', flexShrink: 0,
            }}>
              {name[0]?.toUpperCase() || 'U'}
            </div>
            <div>
              <p style={{ fontSize: 18, fontWeight: 700 }}>{name}</p>
              <p style={{ fontSize: 13, color: 'var(--text-3)', marginTop: 3 }}>{username}</p>
              <div style={{ display: 'flex', alignItems: 'center', gap: 6, marginTop: 6 }}>
                <div style={{ width: 6, height: 6, borderRadius: '50%', background: 'var(--green)' }} />
                <span style={{ fontSize: 11, color: 'var(--green)' }}>{t.botActive}</span>
              </div>
            </div>
          </motion.div>

          {/* Тема */}
          <motion.div initial={{ opacity: 0, y: 14 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: 0.05 }}>
            <SectionLabel text={t.appearance} />
            <Group>
              <div style={{ padding: '14px 16px' }}>
                <div style={{ display: 'flex', alignItems: 'center', gap: 10, marginBottom: 12 }}>
                  <div style={{ width: 36, height: 36, borderRadius: 10, background: 'rgba(91,110,254,0.12)', display: 'flex', alignItems: 'center', justifyContent: 'center' }}>
                    {theme === 'dark'
                      ? <svg width="18" height="18" viewBox="0 0 24 24" fill="none"><path d="M21 12.79A9 9 0 1111.21 3 7 7 0 0021 12.79z" stroke="#5B6EFE" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" /></svg>
                      : <svg width="18" height="18" viewBox="0 0 24 24" fill="none"><circle cx="12" cy="12" r="5" stroke="#5B6EFE" strokeWidth="2" /><path d="M12 2v2M12 20v2M4.22 4.22l1.42 1.42M18.36 18.36l1.42 1.42M2 12h2M20 12h2M4.22 19.78l1.42-1.42M18.36 5.64l1.42-1.42" stroke="#5B6EFE" strokeWidth="2" strokeLinecap="round" /></svg>
                    }
                  </div>
                  <p style={{ fontSize: 15, fontWeight: 500 }}>{t.theme}</p>
                </div>
                <div style={{ display: 'flex', gap: 4, background: 'var(--surface-2)', borderRadius: 12, padding: 4 }}>
                  <SegmentBtn active={theme === 'dark'}  onClick={() => setTheme('dark')}>🌙 {t.dark}</SegmentBtn>
                  <SegmentBtn active={theme === 'light'} onClick={() => setTheme('light')}>☀️ {t.light}</SegmentBtn>
                  <SegmentBtn active={theme === 'auto'}  onClick={() => setTheme('auto')}>⚙️ {t.auto}</SegmentBtn>
                </div>
              </div>
            </Group>
          </motion.div>

          {/* Язык */}
          <motion.div initial={{ opacity: 0, y: 14 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: 0.1 }}>
            <SectionLabel text={t.language} />
            <Group>
              <div style={{ padding: '14px 16px' }}>
                <div style={{ display: 'flex', alignItems: 'center', gap: 10, marginBottom: 12 }}>
                  <div style={{ width: 36, height: 36, borderRadius: 10, background: 'rgba(91,110,254,0.12)', display: 'flex', alignItems: 'center', justifyContent: 'center', fontSize: 18 }}>
                    🌐
                  </div>
                  <p style={{ fontSize: 15, fontWeight: 500 }}>{t.language}</p>
                </div>
                <div style={{ display: 'flex', gap: 4, background: 'var(--surface-2)', borderRadius: 12, padding: 4 }}>
                  <SegmentBtn active={lang === 'ru'} onClick={() => { setLang('ru'); updateUserSettings({ lang: 'ru' }).catch(() => {}) }}>🇷🇺 Русский</SegmentBtn>
                  <SegmentBtn active={lang === 'uz'} onClick={() => { setLang('uz'); updateUserSettings({ lang: 'uz' }).catch(() => {}) }}>🇺🇿 O'zbek</SegmentBtn>
                </div>
              </div>
            </Group>
          </motion.div>

          {/* Уведомления */}
          <motion.div initial={{ opacity: 0, y: 14 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: 0.12 }}>
            <SectionLabel text={t.notifications} />
            <Group>
              <div style={{ padding: '14px 16px', display: 'flex', alignItems: 'center', justifyContent: 'space-between' }}>
                <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
                  <div style={{ width: 36, height: 36, borderRadius: 10, background: 'rgba(0,212,170,0.12)', display: 'flex', alignItems: 'center', justifyContent: 'center', fontSize: 18 }}>
                    ☀️
                  </div>
                  <div>
                    <p style={{ fontSize: 15, fontWeight: 500 }}>{t.pulse}</p>
                    <p style={{ fontSize: 12, color: 'var(--text-3)', marginTop: 2 }}>{t.pulseHint}</p>
                  </div>
                </div>
                <ToggleSwitch enabled={pulseEnabled} onToggle={togglePulse} />
              </div>
              <div style={{ height: 1, background: 'var(--border)', margin: '0 16px' }} />
              <div style={{ padding: '14px 16px', display: 'flex', alignItems: 'center', justifyContent: 'space-between' }}>
                <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
                  <div style={{ width: 36, height: 36, borderRadius: 10, background: 'rgba(91,110,254,0.12)', display: 'flex', alignItems: 'center', justifyContent: 'center', fontSize: 18 }}>
                    📊
                  </div>
                  <div>
                    <p style={{ fontSize: 15, fontWeight: 500 }}>{t.dailyReport}</p>
                    <p style={{ fontSize: 12, color: 'var(--text-3)', marginTop: 2 }}>{t.dailyReportHint}</p>
                  </div>
                </div>
                <ToggleSwitch enabled={reportEnabled} onToggle={toggleReport} />
              </div>
            </Group>
          </motion.div>

          {/* История отчётов */}
          <motion.div initial={{ opacity: 0, y: 14 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: 0.15 }}>
            <SectionLabel text={tR.history} />
            <Group>
              <button
                onClick={() => setView('history')}
                style={{
                  width: '100%', padding: '14px 16px', background: 'none', border: 'none',
                  cursor: 'pointer', display: 'flex', alignItems: 'center', justifyContent: 'space-between',
                }}
              >
                <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
                  <div style={{ width: 36, height: 36, borderRadius: 10, background: 'rgba(91,110,254,0.12)', display: 'flex', alignItems: 'center', justifyContent: 'center', fontSize: 18 }}>
                    📊
                  </div>
                  <p style={{ fontSize: 15, fontWeight: 500, color: 'var(--text)' }}>{tR.reportHistory}</p>
                </div>
                <svg width="16" height="16" viewBox="0 0 24 24" fill="none" style={{ opacity: 0.4 }}>
                  <path d="M9 18l6-6-6-6" stroke="white" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" />
                </svg>
              </button>
            </Group>
          </motion.div>

          {/* О приложении */}
          <motion.div initial={{ opacity: 0, y: 14 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: 0.2 }}>
            <SectionLabel text={t.about} />
            <Group>
              <div style={{ padding: '14px 16px', display: 'flex', alignItems: 'center', gap: 12 }}>
                <div style={{ width: 36, height: 36, borderRadius: 10, background: 'rgba(91,110,254,0.12)', display: 'flex', alignItems: 'center', justifyContent: 'center' }}>
                  <svg width="18" height="18" viewBox="0 0 24 24" fill="none">
                    <circle cx="12" cy="12" r="10" stroke="#5B6EFE" strokeWidth="2" />
                    <path d="M12 8v4M12 16h.01" stroke="#5B6EFE" strokeWidth="2" strokeLinecap="round" />
                  </svg>
                </div>
                <div>
                  <p style={{ fontSize: 15, fontWeight: 500 }}>{t.version}</p>
                  <p style={{ fontSize: 12, color: 'var(--text-3)', marginTop: 2 }}>© 2025 Finance AI Bot</p>
                </div>
              </div>
            </Group>
          </motion.div>

          <p style={{ textAlign: 'center', fontSize: 12, color: 'var(--text-3)', marginTop: 8 }}>{t.made}</p>
        </div>
      </div>

    </>
  )
}
