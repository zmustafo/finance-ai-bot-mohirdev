import axios from 'axios'
import type { TransactionCreate } from '../types'

const api = axios.create({
  baseURL: import.meta.env.DEV ? 'http://127.0.0.1:8000/api' : '/api',
  timeout: 15000,
})

// Каждый запрос добавляет Telegram initData для аутентификации на сервере — в любом режиме:
// без подписи Telegram API не пускает
api.interceptors.request.use(config => {
  const initData = (window as any).Telegram?.WebApp?.initData
  if (initData) {
    config.headers['X-Telegram-Init-Data'] = initData
  }
  return config
})

// Глобальный обработчик 401 — пользователь не зарегистрирован
// Закрываем мини-апп чтобы бот мог запустить регистрацию
api.interceptors.response.use(
  response => response,
  error => {
    if (error?.response?.status === 401) {
      // Помечаем флаг для App.tsx
      (window as any).__NEEDS_REGISTRATION = true
      // Диспатчим кастомное событие
      window.dispatchEvent(new CustomEvent('auth:unauthorized'))
    }
    return Promise.reject(error)
  }
)

/* ── Транзакции ── */
export const getDashboard = (year?: number, month?: number) =>
  api.get('/dashboard/', { params: year && month ? { year, month } : {} }).then(r => r.data)

export const getTransactions = (params?: {
  limit?: number
  offset?: number
  type_filter?: string
  date_from?: string
  date_to?: string
}) => api.get('/transactions/', { params: { limit: 100, ...params } }).then(r => r.data)

export const createTransaction = (body: TransactionCreate) =>
  api.post('/transactions/', body).then(r => r.data)

export const deleteTransaction = (id: number) =>
  api.delete(`/transactions/${id}`).then(r => r.data)

export const updateTransaction = (id: number, body: Partial<TransactionCreate>) =>
  api.put(`/transactions/${id}`, body).then(r => r.data)

export const getMonthlySummary = (year: number, month: number) =>
  api.get('/transactions/summary', { params: { year, month } }).then(r => r.data)

/* ── Долги ── */
export const getDebts = (status?: string) =>
  api.get('/debts/', { params: status ? { status } : {} }).then(r => r.data)

export const getPersons = () =>
  api.get('/debts/persons').then(r => r.data)

export const createPerson = (person_name: string) =>
  api.post('/debts/persons', { person_name }).then(r => r.data)

export const getPersonDetail = (name: string) =>
  api.get(`/debts/persons/${encodeURIComponent(name)}`).then(r => r.data)

export const createDebt = (body: {
  direction: 'i_owe' | 'they_owe'
  person_name: string
  amount: number
  currency?: string
  description?: string
  due_date?: string
}) => api.post('/debts/', body).then(r => r.data)

export const addDebtTx = (body: {
  person_name: string
  action: 'give' | 'take' | 'receive_return' | 'my_return'
  amount: number
  currency?: string
  description?: string
  date?: string
}) => api.post('/debts/add_tx', body).then(r => r.data)

export const payDebt = (id: number, amount?: number, personName?: string) =>
  api.post(`/debts/${id}/pay`, { amount: amount ?? null, person_name: personName ?? null }).then(r => r.data)

// «Закрыть» весь остаток пары одной операцией возврата; сумму считает сервер. «Отменить» — deleteTransaction(id)
export const closePersonDebts = (name: string, direction: 'i_owe' | 'they_owe', currency: string) =>
  api.post(`/debts/persons/${encodeURIComponent(name)}/close`, { direction, currency })
    .then(r => r.data as { id: number; amount: number; currency: string })

export const deleteDebt = (id: number) =>
  api.delete(`/debts/${id}`).then(r => r.data)

export const deletePerson = (person_name: string) =>
  api.delete(`/debts/persons/${encodeURIComponent(person_name)}`).then(r => r.data)

/* ── Кредиты ── */
export const getCredits = () =>
  api.get('/credits/').then(r => r.data)

export const createCredit = (body: {
  bank_name: string
  total_amount: number
  currency?: string
  monthly_payment?: number
  duration_months?: number
  interest_rate?: number
  start_date?: string
  description?: string
}) => api.post('/credits/', body).then(r => r.data)

export const payCredit = (id: number, amount: number) =>
  api.post(`/credits/${id}/pay`, { amount }).then(r => r.data)

export const deleteCredit = (id: number) =>
  api.delete(`/credits/${id}`).then(r => r.data)

/* ── Отчёты ── */
export const generateTransactionReport = (body: {
  date_from: string
  date_to: string
  period_label: string
  type_filter?: string | null
  categories?: string[]
}) => api.post('/reports/transactions', body).then(r => r.data)

export const generateDebtReport = (personName: string) =>
  api.post(`/reports/debts/${encodeURIComponent(personName)}`).then(r => r.data)

export const generateCreditReport = () =>
  api.post('/reports/credits').then(r => r.data)

export const getReportHistory = () =>
  api.get('/reports/').then(r => r.data)

/* ── AI чат ── */
export const askAi = (message: string) =>
  api.post('/ai/chat', { message }).then(r => r.data)

export const getChatHistory = () =>
  api.get('/ai/history').then(r => r.data)

export const clearChatHistory = () =>
  api.delete('/ai/history').then(r => r.data)

/* ── Прогноз ── */
export const getForecast = () =>
  api.get('/dashboard/forecast').then(r => r.data)

/* ── Вклады ── */
export const getDeposits = () =>
  api.get('/deposits/').then(r => r.data)

export const createDeposit = (body: {
  bank_name: string
  amount: number
  currency?: string
  rate: number
  term_months: number
  opened_at: string
  note?: string
}) => api.post('/deposits/', body).then(r => r.data)

export const deleteDeposit = (id: number) =>
  api.delete(`/deposits/${id}`).then(r => r.data)

/* ── Цели ── */
export const getGoals = () =>
  api.get('/goals/').then(r => r.data)

export const createGoal = (body: { title: string; emoji: string; target: number; currency?: string; deadline?: string }) =>
  api.post('/goals/', body).then(r => r.data)

export const addGoalSavings = (id: number, amount: number) =>
  api.post(`/goals/${id}/add`, { amount }).then(r => r.data)

export const deleteGoal = (id: number) =>
  api.delete(`/goals/${id}`).then(r => r.data)

/* ── Сохранённые платежи ── */
export const getSavedPayments = () =>
  api.get('/saved-payments/').then(r => r.data)

export const createSavedPayment = (body: {
  name: string
  amount: number
  category: string
  due_day: number
  note?: string
}) => api.post('/saved-payments/', body).then(r => r.data)

export const deleteSavedPayment = (id: number) =>
  api.delete(`/saved-payments/${id}`).then(r => r.data)

/* ── Настройки пользователя ── */
export const getUserSettings = () =>
  api.get('/users/settings').then(r => r.data)

export const updateUserSettings = (body: { pulse_enabled?: boolean; daily_report_enabled?: boolean; onboarding_done?: boolean; lang?: string }) =>
  api.patch('/users/settings', body).then(r => r.data)

/* ── Session tracking ── */
export const sessionStart = (entry_page = 'dashboard') =>
  api.post('/session/start', { entry_page }).then(r => r.data.session_id).catch(() => null)

export const sessionPing = (session_id: number) =>
  api.post(`/session/ping?session_id=${session_id}`).catch(() => {})

export const sessionEnd = (session_id: number) =>
  api.post(`/session/end?session_id=${session_id}`).catch(() => {})
export const getBudgets = () =>
  api.get('/budgets/').then(r => r.data)

export const setBudget = (category: string, limit_amount: number) =>
  api.post('/budgets/', { category, limit_amount }).then(r => r.data)

export const deleteBudget = (category: string) =>
  api.delete(`/budgets/${encodeURIComponent(category)}`).then(r => r.data)

/* ── Лидерборд ── */
export const getLeaderboard = (period = 'month') =>
  api.get('/leaderboard/', { params: { period } }).then(r => r.data)

export default api
