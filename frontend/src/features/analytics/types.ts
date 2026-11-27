export interface MetricComparison {
  current: number | null;
  previous: number | null;
  change_pct: number | null;
}

export interface AnalyticsFilters {
  dataset_id: string;
  date_min: string | null;
  date_max: string | null;
  categories: string[];
}

export interface AnalyticsOverview {
  dataset_id: string;
  date_from: string;
  date_to: string;
  comparison_date_from: string;
  comparison_date_to: string;
  currency_code: string;
  revenue: MetricComparison;
  units_sold: MetricComparison;
  transactions: MetricComparison | null;
  average_order_value: MetricComparison | null;
  gross_profit: MetricComparison | null;
  sales_records: number;
  product_count: number;
  category_count: number;
  gross_margin_pct: number | null;
  transaction_count_available: boolean;
  transaction_count_note: string | null;
  gross_profit_available: boolean;
  gross_profit_note: string | null;
}

export type TrendGranularity = "daily" | "weekly" | "monthly";

export interface TrendPoint {
  period_start: string;
  revenue: number;
  units_sold: number;
  gross_profit: number | null;
}

export interface TrendResponse {
  dataset_id: string;
  granularity: TrendGranularity;
  points: TrendPoint[];
}

export interface CategoryPerformanceItem {
  category: string;
  revenue: number;
  units_sold: number;
  product_count: number;
  revenue_share_pct: number;
  gross_profit: number | null;
}

export interface CategoryPerformanceResponse {
  dataset_id: string;
  total_revenue: number;
  items: CategoryPerformanceItem[];
}

export interface ProductPerformanceItem {
  product: string;
  category: string;
  revenue: number;
  units_sold: number;
  average_selling_price: number;
  revenue_share_pct: number;
  gross_profit: number | null;
}

export interface ProductPerformanceResponse {
  dataset_id: string;
  total_count: number;
  limit: number;
  offset: number;
  sort_by: "revenue" | "units_sold";
  items: ProductPerformanceItem[];
}
