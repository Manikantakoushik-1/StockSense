export type Priority = 'High' | 'Medium' | 'Low';
export type Area = 'Sales' | 'Inventory' | 'Forecast' | 'Marketing' | 'Data quality';
export interface Evidence { label: string; value: string }
export interface Recommendation { id: string; priority: Priority; area: Area; title: string; reason: string; action: string; evidence: Evidence[]; product_key: string | null }
export interface Metric { current: number | null; previous: number | null; change_pct: number | null }
export interface ProductSignal { product_key: string; product: string; category: string; revenue: number; revenue_share_pct: number | null; growth_pct: number | null; inventory_status: string | null }
export interface ForecastSignal { product: string; product_key: string; forecast_from: string | null; forecast_to: string | null; predicted_units: number | null; available_units: number | null; coverage_pct: number | null; model_mae: number | null; baseline_mae: number | null; status: 'Review risk' | 'No modeled shortfall' | 'Caution' | 'Unavailable'; note: string }
export interface InsightsReport {
  dataset_id: string; dataset_name: string; generated_at: string; rules_version: string; window_days: number; comparison_available: boolean;
  sales: { date_from: string; date_to: string; comparison_date_from: string; comparison_date_to: string; revenue: Metric; units_sold: Metric; gross_profit: Metric | null; gross_margin_pct: number | null; transactions: Metric | null; average_order_value: Metric | null; sales_records: number; product_count: number };
  inventory: Record<string, number>; products: ProductSignal[]; forecast_enabled: boolean; forecasts: ForecastSignal[];
  recommendations: Recommendation[]; counts: Record<Priority, number>; warnings: string[];
}
