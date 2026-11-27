export interface MarketingFilters {
  dataset_id: string;
  date_min: string | null;
  date_max: string | null;
  categories: string[];
  products: { product_key: string; product: string; category: string }[];
  transaction_id_column_available: boolean;
  identified_basket_count: number;
}

export type GrowthMetric = "revenue" | "units_sold";
export type GrowthClassification = "Growing" | "Stable" | "Declining" | "New / non-comparable";

export interface GrowthProduct {
  product_key: string;
  product: string;
  category: string;
  current_revenue: number;
  previous_revenue: number;
  current_units: number;
  previous_units: number;
  current_value: number;
  previous_value: number;
  change_pct: number | null;
  classification: GrowthClassification;
}

export interface ProductGrowth {
  dataset_id: string;
  metric: GrowthMetric;
  threshold_pct: number;
  current_date_from: string;
  current_date_to: string;
  comparison_date_from: string;
  comparison_date_to: string;
  current_total: number;
  previous_total: number;
  overall_change_pct: number | null;
  growing_count: number;
  stable_count: number;
  declining_count: number;
  new_count: number;
  items: GrowthProduct[];
}

export interface DiscountSimulation {
  dataset_id: string;
  product_key: string;
  product: string;
  date_from: string;
  date_to: string;
  discount_pct: number;
  baseline_units: number;
  average_selling_price: number;
  discounted_unit_price: number;
  baseline_revenue: number;
  discounted_revenue_same_volume: number;
  unit_cost_available: boolean;
  average_unit_cost: number | null;
  baseline_gross_profit: number | null;
  projected_gross_profit_same_volume: number | null;
  baseline_gross_margin_pct: number | null;
  projected_gross_margin_pct: number | null;
  break_even_volume_units: number | null;
  required_volume_uplift_pct: number | null;
  break_even_possible: boolean;
  warnings: string[];
}

export interface ProductAssociation {
  product_a_key: string;
  product_a: string;
  product_b_key: string;
  product_b: string;
  pair_count: number;
  support_pct: number;
  confidence_a_to_b_pct: number;
  confidence_b_to_a_pct: number;
  lift: number;
  strength: "Strong" | "Moderate" | "Weak";
}

export interface ProductAssociations {
  dataset_id: string;
  available: boolean;
  identified_basket_count: number;
  product_count_in_baskets: number;
  min_support_pct: number;
  min_confidence_pct: number;
  pairs: ProductAssociation[];
  note: string | null;
}
