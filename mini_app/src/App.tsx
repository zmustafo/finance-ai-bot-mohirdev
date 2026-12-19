import React, { useEffect, useState, createContext, useContext } from 'react'
import { haptic } from './utils/haptic'
import { motion, AnimatePresence, MotionConfig } from 'framer-motion'
import Dashboard from './pages/Dashboard'
import Debts from './pages/Debts'
import Transactions from './pages/Transactions'
import AiChat from './pages/AiChat'
import AddTransactionSheet from './components/AddTransactionSheet'
import NeedsRegistration from './components/NeedsRegistration'
import Onboarding from './components/Onboarding'
import SplashScreen from './components/SplashScreen'
import { getUserSettings, sessionStart, sessionPing, sessionEnd } from './api/client'
import { translations } from './i18n'
import type { Lang } from './i18n'
import './index.css'

type Tab = 'dashboard' | 'debts' | 'transactions' | 'chat'

/* ── Контекст ── */
interface AppCtx {
  refreshKey: number
  triggerRefresh: () => void
  lang: Lang
  setLang: (l: Lang) => void
  theme: string
  setTheme: (t: string) => void
}
export const AppContext = createContext<AppCtx>({
  refreshKey: 0, triggerRefresh: () => {},
  lang: 'ru', setLang: () => {},
  theme: 'dark', setTheme: () => {},
})
export const useAppContext = () => useContext(AppContext)

/* ── SVG иконки ── */
const iconColor = (active: boolean, theme: string) =>
  active ? '#5B6EFE' : theme === 'light' ? 'rgba(0,0,0,0.35)' : 'rgba(255,255,255,0.35)'

const Icons: Record<Tab, (a: boolean, theme: string) => React.ReactElement> = {
  dashboard: (a, th) => (
    <svg width="22" height="22" viewBox="0 0 24 24" fill="none">
      <rect x="3" y="3" width="8" height="8" rx="2" fill={iconColor(a, th)} />
      <rect x="13" y="3" width="8" height="8" rx="2" fill={iconColor(a, th)} opacity={a ? 0.6 : 1} />
      <rect x="3" y="13" width="8" height="8" rx="2" fill={iconColor(a, th)} opacity={a ? 0.6 : 1} />
      <rect x="13" y="13" width="8" height="8" rx="2" fill={iconColor(a, th)} />
    </svg>
  ),
  debts: (a, th) => (
    <svg width="22" height="22" viewBox="0 0 24 24" fill="none">
      <circle cx="9" cy="7" r="4" stroke={iconColor(a, th)} strokeWidth="2" />
      <circle cx="17" cy="9" r="3" stroke={iconColor(a, th)} strokeWidth="2" opacity={a ? 0.6 : 1} />
      <path d="M2 21v-1a7 7 0 0114 0v1" stroke={iconColor(a, th)} strokeWidth="2" strokeLinecap="round" />
    </svg>
  ),
  transactions: (a, th) => (
    <svg width="22" height="22" viewBox="0 0 24 24" fill="none">
      <circle cx="12" cy="12" r="9" stroke={iconColor(a, th)} strokeWidth="2" />
      <path d="M4.5 12h2l2.5-4 3 8 2-5 1.5 1h2.5" stroke={iconColor(a, th)} strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  ),
  chat: (a, th) => (
    <svg width="22" height="22" viewBox="0 0 24 24" fill="none">
      <path d="M21 15a2 2 0 01-2 2H7l-4 4V5a2 2 0 012-2h14a2 2 0 012 2z"
        stroke={iconColor(a, th)} strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" />
      <circle cx="9" cy="10" r="1" fill={iconColor(a, th)} opacity={a ? 0.8 : 1} />
      <circle cx="12" cy="10" r="1" fill={iconColor(a, th)} />
      <circle cx="15" cy="10" r="1" fill={iconColor(a, th)} opacity={a ? 0.8 : 1} />
    </svg>
  ),
}

const TAB_IDS: Tab[] = ['dashboard', 'debts', 'transactions', 'chat']
// кнопка «＋» главной: отступ от низа экрана и размер, px
const FAB_BOTTOM = 80
const FAB_SIZE = 52

const pageVariants = {
  initial: { opacity: 0, y: 12 },
  animate: { opacity: 1, y: 0, transition: { duration: 0.25, ease: [0.25, 0.46, 0.45, 0.94] as [number,number,number,number] } },
  exit:    { opacity: 0, y: -8, transition: { duration: 0.15 } },
}

export default function App() {
  const [tab, setTab]           = useState<Tab>('dashboard')
  const [addOpen, setAddOpen]   = useState(false)
  const [refreshKey, setRefreshKey] = useState(0)

  const [lang, setLangState]    = useState<Lang>(() => (localStorage.getItem('lang') as Lang) || 'ru')
  const [theme, setThemeState]  = useState(() => localStorage.getItem('theme') || 'dark')
  const [showSplash, setShowSplash]               = useState(true)
  const [showOnboarding, setShowOnboarding]       = useState(false)
  const [pendingOnboarding, setPendingOnboarding] = useState(false)
  const [needsRegistration, setNeedsRegistration] = useState(false)

  const resolveTheme = (t: string): string => {
    if (t !== 'auto') return t
    const tgScheme = (window as any).Telegram?.WebApp?.colorScheme
    if (tgScheme === 'dark' || tgScheme === 'light') return tgScheme
    return window.matchMedia?.('(prefers-color-scheme: dark)').matches ? 'dark' : 'light'
  }

  const setLang = (l: Lang) => { setLangState(l); localStorage.setItem('lang', l) }
  const setTheme = (t: string) => {
    setThemeState(t)
    localStorage.setItem('theme', t)
    document.documentElement.setAttribute('data-theme', resolveTheme(t))
  }

  useEffect(() => {
    const tg = (window as any).Telegram?.WebApp
    if (tg) {
      tg.ready()
      tg.expand()
      const updateSafeArea = () => {
        const top = (tg.safeAreaInset?.top ?? 0) + (tg.contentSafeAreaInset?.top ?? 0)
        document.documentElement.style.setProperty('--safe-top', `${top}px`)
      }
      updateSafeArea()
      tg.onEvent('safeAreaChanged', updateSafeArea)
      tg.onEvent('contentSafeAreaChanged', updateSafeArea)
    }
    document.documentElement.setAttribute('data-theme', resolveTheme(theme))

    // При auto-теме — слушаем системную смену темы
    const mq = window.matchMedia?.('(prefers-color-scheme: dark)')
    const onSystemChange = () => {
      if (localStorage.getItem('theme') === 'auto') {
        document.documentElement.setAttribute('data-theme', resolveTheme('auto'))
      }
    }
    mq?.addEventListener('change', onSystemChange)
    return () => mq?.removeEventListener('change', onSystemChange)
  }, []) // eslint-disable-line

  // Слушаем 401 от API — пользователь не зарегистрирован
  useEffect(() => {
    const handler = () => setNeedsRegistration(true)
    window.addEventListener('auth:unauthorized', handler)
    return () => window.removeEventListener('auth:unauthorized', handler)
  }, [])

  // Session tracking — запускаем ПОСЛЕ splash (нужна auth)
  useEffect(() => {
    if (showSplash) return
    let sessionId: number | null = null
    let pingInterval: ReturnType<typeof setInterval>

    const initData = (window as any).Telegram?.WebApp?.initData || ''

    const start = async () => {
      const id = await sessionStart('dashboard')
      sessionId = id
      if (id) {
        // ping каждые 10 секунд — быстрее исчезает из онлайна (таймаут 45 сек)
        pingInterval = setInterval(() => sessionPing(id), 10000)
      }
    }
    start()

    // fetch с keepalive доходит и после закрытия вкладки; initData — только в заголовке:
    // адреса запросов попадают в журналы
    const handleClose = () => {
      if (sessionId && initData) {
        fetch(`/api/session/end?session_id=${sessionId}`, {
          method: 'POST',
          keepalive: true,
          headers: { 'X-Telegram-Init-Data': initData },
        }).catch(() => {})
      }
    }

    window.addEventListener('beforeunload', handleClose)
    window.addEventListener('pagehide', handleClose) // iOS Safari

    const tg = (window as any).Telegram?.WebApp
    if (tg) {
      tg.onEvent('viewportChanged', () => { if (sessionId) sessionPing(sessionId) })
    }

    return () => {
      // Cleanup при размонтировании компонента
      if (sessionId) { sessionEnd(sessionId); sessionId = null }
      clearInterval(pingInterval)
      window.removeEventListener('beforeunload', handleClose)
      window.removeEventListener('pagehide', handleClose)
    }
  }, [showSplash]) // eslint-disable-line

  // Загружаем настройки параллельно со splash (сеть успевает за 2s)
  useEffect(() => {
    const initData = (window as any).Telegram?.WebApp?.initData
    if (!initData) return
    getUserSettings()
      .then((s: { onboarding_done: boolean; lang: string }) => {
        if (!s.onboarding_done) setPendingOnboarding(true)
        // Берём язык из БД (выбранный в боте) и сохраняем в localStorage
        if (s.lang) {
          setLang(s.lang as Lang)
        }
      })
      .catch(() => {})
  }, [])

  // После splash: показываем онбординг если нужен
  const handleSplashDone = () => {
    setShowSplash(false)
    if (pendingOnboarding) setShowOnboarding(true)
  }

  const triggerRefresh = () => setRefreshKey(k => k + 1)
  const t = translations[lang]

  const initData = (window as any).Telegram?.WebApp?.initData
  const isLocal = window.location.hostname === 'localhost' || window.location.hostname === '127.0.0.1'
  if (!initData && !isLocal) {
    return (
      <div style={{ minHeight:'100vh',background:'#0f0f13',display:'flex',flexDirection:'column',alignItems:'center',justifyContent:'center',padding:24,textAlign:'center' }}>
        <div style={{ fontSize:64,marginBottom:20 }}>📱</div>
        <p style={{ fontSize:20,fontWeight:700,color:'#fff',marginBottom:12 }}>Откройте через Telegram</p>
        <p style={{ fontSize:14,color:'rgba(255,255,255,0.5)',lineHeight:1.5 }}>
          Это приложение работает только внутри Telegram.<br/>
          Найдите бота и нажмите кнопку <b style={{ color:'rgba(255,255,255,0.8)' }}>«Открыть приложение»</b>.
        </p>
      </div>
    )
  }

  // Если получили 401 — показываем экран незарегистрированного пользователя
  if (needsRegistration) {
    return <NeedsRegistration lang={lang} />
  }

  const renderPage = () => {
    switch (tab) {
      case 'dashboard':     return <Dashboard key={refreshKey} />
      case 'debts':         return <Debts />
      case 'transactions':  return <Transactions />
      case 'chat':          return <AiChat />
    }
  }

  return (
    <AppContext.Provider value={{ refreshKey, triggerRefresh, lang, setLang, theme, setTheme }}>
      {/* prefers-reduced-motion: анимации framer-motion (вкладки, полоска меню, экраны долгов) без движения */}
      <MotionConfig reducedMotion="user">
      <AnimatePresence>
        {showSplash && <SplashScreen key="splash" onDone={handleSplashDone} lang={lang} />}
      </AnimatePresence>
      {!showSplash && showOnboarding && <Onboarding onDone={() => setShowOnboarding(false)} />}
      {/* на главной поверх страницы — кнопка «＋»: снизу место под неё, при прокрутке до конца последний блок выше кнопки */}
      <div style={{ minHeight: '100vh', background: 'var(--bg)', paddingBottom: tab === 'chat' ? 0 : tab === 'dashboard' ? FAB_BOTTOM + FAB_SIZE : 72 }}>

        <AnimatePresence mode="wait">
          <motion.div key={tab} variants={pageVariants} initial="initial" animate="animate" exit="exit">
            {renderPage()}
          </motion.div>
        </AnimatePresence>

        {/* ── FAB кнопка «+» — только на главной ── */}
        {tab === 'dashboard' && (
          <motion.button
            whileTap={{ scale: 0.9 }}
            onClick={() => setAddOpen(true)}
            style={{
              position: 'fixed', bottom: FAB_BOTTOM, right: 20,
              width: FAB_SIZE, height: FAB_SIZE, borderRadius: '50%',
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
        )}

        {/* ── Нижнее меню ── */}
        <nav style={{
          position: 'fixed', bottom: 0, left: 0, right: 0,
          background: 'var(--nav-bg)',
          backdropFilter: 'blur(24px)',
          borderTop: '1px solid var(--border)',
          display: 'flex',
          paddingBottom: 'env(safe-area-inset-bottom)',
          zIndex: 100,
          height: 64,
        }}>
          {TAB_IDS.map(id => {
            const active = tab === id
            const label  = t.nav[id]
            return (
              <button key={id} onClick={() => { haptic.select(); setTab(id) }} style={{
                flex: 1, border: 'none', background: 'none',
                cursor: 'pointer', display: 'flex', flexDirection: 'column',
                alignItems: 'center', justifyContent: 'center', gap: 3,
                position: 'relative', padding: '6px 0 4px',
              }}>
                {active && (
                  <motion.div
                    layoutId="nav-indicator"
                    style={{
                      // по центру без transform: layoutId framer-motion перезаписывает transform, и полоска съезжала вправо
                      position: 'absolute', top: 0, left: 0, right: 0, margin: '0 auto',
                      width: 32, height: 2, background: 'var(--accent)',
                      borderRadius: '0 0 2px 2px',
                    }}
                    transition={{ type: 'spring', stiffness: 380, damping: 30 }}
                  />
                )}
                <div style={{ transform: active ? 'scale(1.1)' : 'scale(1)', transition: 'transform 0.2s' }}>
                  {/* «Авто» — тема Telegram или системы, как у data-theme: иначе на светлом меню значки белые */}
                  {Icons[id](active, resolveTheme(theme))}
                </div>
                <span style={{
                  fontSize: 10, fontWeight: active ? 600 : 400,
                  color: active ? 'var(--accent)' : 'var(--text-3)',
                  transition: 'color 0.2s',
                }}>{label}</span>
              </button>
            )
          })}
        </nav>

        {/* ── Лист добавления транзакции ── */}
        <AddTransactionSheet
          open={addOpen}
          onClose={() => setAddOpen(false)}
          onSuccess={() => { setAddOpen(false); triggerRefresh() }}
        />
      </div>
      </MotionConfig>
    </AppContext.Provider>
  )
}
