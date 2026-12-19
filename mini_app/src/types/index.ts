export interface Transaction {
  id: number
  type: 'income' | 'expense'
  amount: number
  currency: string
  category: string | null
  description: string | null
  date: string
}

export interface TransactionCreate {
  type: 'income' | 'expense'
  amount: number
  currency: string
  category?: string
  description?: string | null
  date?: string
}

export interface Debt {
  id: number
  direction: 'i_owe' | 'they_owe'
  person_name: string
  amount: number
  paid_amount: number
  currency: string
  due_date: string | null
  status: string
  description?: string | null
}

export interface Credit {
  id: number
  bank_name: string
  total_amount: number
  paid_amount: number
  remaining: number
  currency: string
  monthly_payment: number | null
  next_payment_date: string | null
  is_active: boolean
  description?: string | null
  duration_months?: number
  interest_rate?: number | null
}

export interface DashboardData {
  month: { year: number; month: number }
  summary: {
    income: Record<string, number>
    expense: Record<string, number>
  }
  top_categories: Array<{ category: string; currency: string; total: number }>
  debts: {
    they_owe_me: number
    i_owe: number
    // итоги по валютам из сервиса (договор API, 3.2); старый сервер поля не отдаёт
    by_currency?: { they_owe: Record<string, number>; i_owe: Record<string, number> }
  }
  credits: { total_remaining: number; count: number }
}

export interface DateRange {
  from: Date
  to: Date
}

export interface PersonSummary {
  person_name: string
  they_owe: Record<string, number>
  i_owe: Record<string, number>
  // ближайший срок открытых долгов пары направление–валюта (договор API, 3.1); null — без срока
  due?: { they_owe: Record<string, string | null>; i_owe: Record<string, string | null> }
  total_count: number
  active_count: number
}

export interface PersonTx {
  id: number
  type: 'income' | 'expense'
  amount: number
  currency: string
  category: string | null
  description: string | null
  source: string | null
  date: string
}

export interface PersonDetailData {
  person_name: string
  // остатки и сроки по парам направление–валюта, как у человека в списке (договор API, 3.3); старый сервер их не отдаёт
  they_owe?: PersonSummary['they_owe']
  i_owe?: PersonSummary['i_owe']
  due?: PersonSummary['due']
  debts: Debt[]
  transactions: PersonTx[]
}

export interface Report {
  id: number
  type: 'transactions' | 'debts' | 'credits'
  period_label: string
  person_name: string | null
  status: 'sent' | 'error'
  created_at: string
}
