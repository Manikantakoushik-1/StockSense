export interface ForecastProduct {
  product: string;
  first_sale_date: string;
  last_sale_date: string;
  calendar_days: number;
  sales_days: number;
  zero_filled_days: number;
  sales_day_coverage_pct: number;
  total_units_sold: number;
  eligible: boolean;
  eligibility_message: string | null;
}

export interface ForecastProductsResponse {
  dataset_id: string;
  minimum_calendar_days: number;
  minimum_sales_days: number;
  products: ForecastProduct[];
}

export interface ForecastHistoryPoint {
  date: string;
  actual_demand: number;
  zero_filled: boolean;
}

export interface ForecastEvaluationPoint {
  date: string;
  actual_demand: number;
  model_prediction: number;
  seasonal_naive_prediction: number;
}

export interface FutureForecastPoint {
  date: string;
  predicted_demand: number;
}

export interface ForecastResponse {
  dataset_id: string;
  product: string;
  model_name: string;
  model_version: string;
  horizon_days: number;
  computed_at: string;
  target: string;
  granularity: string;
  coverage: {
    first_sale_date: string;
    last_sale_date: string;
    calendar_days: number;
    sales_days: number;
    zero_filled_days: number;
    sales_day_coverage_pct: number;
    total_units_sold: number;
  };
  evaluation: {
    strategy: string;
    training_observations: number;
    testing_observations: number;
    split_date: string;
    model_mae: number;
    model_rmse: number;
    baseline_name: string;
    baseline_mae: number;
    baseline_rmse: number;
    model_mae_skill_pct: number | null;
    model_beats_baseline: boolean;
  };
  recent_history: ForecastHistoryPoint[];
  holdout: ForecastEvaluationPoint[];
  future: FutureForecastPoint[];
  feature_importance: { feature: string; importance: number }[];
  warnings: string[];
}
