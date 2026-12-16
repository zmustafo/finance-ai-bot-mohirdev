/**
 * Экран когда пользователь открыл мини-апп но не прошёл регистрацию в боте.
 * Закрывает мини-апп и просит вернуться к боту для регистрации.
 */
export default function NeedsRegistration({ lang }: { lang: string }) {
  const isRu = lang !== 'uz'

  const handleRegister = () => {
    const tg = (window as any).Telegram?.WebApp
    // Закрываем мини-апп — пользователь вернётся в чат с ботом
    // Бот автоматически покажет кнопку отправки контакта
    if (tg) {
      tg.close()
    }
  }

  return (
    <div style={{
      minHeight: '100vh',
      background: 'var(--bg)',
      display: 'flex',
      flexDirection: 'column',
      alignItems: 'center',
      justifyContent: 'center',
      padding: 32,
      textAlign: 'center',
    }}>
      {/* Иконка */}
      <div style={{
        width: 88, height: 88, borderRadius: '50%',
        background: 'linear-gradient(135deg, rgba(91,110,254,0.15), rgba(0,212,170,0.1))',
        border: '1px solid rgba(91,110,254,0.2)',
        display: 'flex', alignItems: 'center', justifyContent: 'center',
        fontSize: 40, marginBottom: 24,
      }}>
        🔐
      </div>

      <p style={{ fontSize: 22, fontWeight: 700, marginBottom: 10, color: 'var(--text)' }}>
        {isRu ? 'Требуется регистрация' : 'Ro\'yxatdan o\'tish kerak'}
      </p>

      <p style={{
        fontSize: 14, color: 'var(--text-2)', lineHeight: 1.6,
        maxWidth: 280, marginBottom: 32,
      }}>
        {isRu
          ? 'Для использования приложения необходимо завершить регистрацию в боте. Нажмите кнопку ниже и поделитесь номером телефона.'
          : 'Ilovadan foydalanish uchun botda ro\'yxatdan o\'tishni yakunlashingiz kerak. Quyidagi tugmani bosing va telefon raqamingizni ulashing.'}
      </p>

      {/* Кнопка */}
      <button
        onClick={handleRegister}
        style={{
          width: '100%', maxWidth: 280,
          padding: '16px', borderRadius: 18, border: 'none',
          background: 'linear-gradient(135deg, #5B6EFE, #7C8FFE)',
          color: '#fff', fontSize: 16, fontWeight: 700,
          cursor: 'pointer', marginBottom: 16,
          boxShadow: '0 4px 20px rgba(91,110,254,0.35)',
        }}
      >
        {isRu ? '📱 Перейти в бот' : '📱 Botga o\'tish'}
      </button>

      <p style={{ fontSize: 12, color: 'var(--text-3)' }}>
        {isRu
          ? 'После отправки номера приложение откроется автоматически'
          : 'Raqam yuborgandan keyin ilova avtomatik ochiladi'}
      </p>
    </div>
  )
}
