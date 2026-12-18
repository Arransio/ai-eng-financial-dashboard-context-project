export type OperationType = 'income' | 'outcome'
export type Category = 'suppliers' | 'sales' | 'operational' | 'administrative' | 'others'
export type BusinessType = 'B2B' | 'B2C'

// Mirrors `MovementListItem` in backend/app/schemas.py: the listing endpoints
// return only the fields the dashboard reads.
export interface FinancialMovement {
  create_date: string // ISO date
  amount: number
  operation_type: OperationType
}

export interface KPIMetrics {
  totalIncome: number
  totalOutcome: number
  profit: number
  profitPercent: number
}

export interface MonthlyDataPoint {
  month: string
  income: number
  outcome: number
  profitPercent: number
}
