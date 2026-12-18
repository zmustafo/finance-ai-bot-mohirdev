/* Форматы списка «Долги»: сумма, порядок валют, дни до срока, склонение.
   Без импортов — самопроверка format.test.mjs запускает файл прямо в Node. */

// Разряды через пробел, как в прототипе (ru-RU); до двух знаков без округления до целых: 12.5 → «12,5»
const money = new Intl.NumberFormat('ru-RU', { maximumFractionDigits: 2 })
export const fmtAmount = (n: number): string => money.format(n)

// Сначала UZS, USD, RUB, затем прочие коды по алфавиту (старые EUR и т.п.)
const CURRENCY_ORDER = ['UZS', 'USD', 'RUB']
export function sortCurrencies(codes: string[]): string[] {
  const rank = (c: string) => {
    const i = CURRENCY_ORDER.indexOf(c)
    return i < 0 ? CURRENCY_ORDER.length : i
  }
  return [...codes].sort((a, b) => rank(a) - rank(b) || a.localeCompare(b))
}

// Дни от сегодняшнего дня (по местному календарю) до даты срока; срок — "ГГГГ-ММ-ДД" или isoformat сервера
export function daysUntil(due: string, today: Date = new Date()): number {
  const [y, m, d] = due.slice(0, 10).split('-').map(Number)
  const dueDay = Date.UTC(y, m - 1, d)
  const todayDay = Date.UTC(today.getFullYear(), today.getMonth(), today.getDate())
  return Math.round((dueDay - todayDay) / 86_400_000)
}

// Русское склонение: 1 день, 2 дня, 5 дней, 11 дней, 21 день
export function plural(n: number, one: string, few: string, many: string): string {
  const a = n % 10, b = n % 100
  if (a === 1 && b !== 11) return one
  if (a >= 2 && a <= 4 && (b < 12 || b > 14)) return few
  return many
}

// Сумма из поля листа: запятая как точка, не больше двух знаков после неё; иначе null (договор API, 1: третий знак — 422)
export function parseAmount(text: string): number | null {
  const s = text.trim().replace(/\s/g, '').replace(',', '.')
  return /^\d+(\.\d{1,2})?$/.test(s) ? Number(s) : null
}
export const hasThirdDigit = (text: string): boolean => /[.,]\d{3,}$/.test(text.trim())

// Дата "ГГГГ-ММ-ДД" через n дней от сегодня по местному календарю — для срока и min поля даты
export function isoDay(n = 0, today: Date = new Date()): string {
  const d = new Date(today.getFullYear(), today.getMonth(), today.getDate() + n)
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`
}
