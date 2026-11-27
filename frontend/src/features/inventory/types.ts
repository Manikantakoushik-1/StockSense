export type InventoryStatus =
  | "Stock unavailable"
  | "Out of stock"
  | "Reorder now"
  | "Low stock"
  | "Healthy";

export interface InventoryPolicy {
  lead_time_days: number;
  service_level: number;
  review_period_days: number;
  z_score: number;
}

export interface InventoryItem {
  product_key: string;
  product: string;
  category: string;
  on_hand_quantity: number | null;
  reserved_quantity: number;
  on_order_quantity: number;
  available_quantity: number | null;
  inventory_position: number | null;
  unit_cost: number | null;
  stock_value: number | null;
  average_daily_demand: number;
  daily_demand_std: number;
  sales_days: number;
  calendar_days: number;
  sales_day_coverage_pct: number;
  safety_stock: number;
  reorder_point: number;
  target_stock: number;
  recommended_order_quantity: number | null;
  estimated_replenishment_cost: number | null;
  days_of_cover: number | null;
  status: InventoryStatus;
  policy: InventoryPolicy;
  updated_at: string | null;
}

export interface InventoryOverview {
  dataset_id: string;
  demand_window_start: string | null;
  demand_window_end: string | null;
  calendar_days: number;
  summary: {
    sku_count: number;
    on_hand_units: number;
    available_units: number;
    stock_value: number;
    stock_value_cost_coverage_pct: number;
    out_of_stock_count: number;
    reorder_now_count: number;
    low_stock_count: number;
    healthy_count: number;
    stock_unavailable_count: number;
    recommended_order_units: number;
    estimated_replenishment_cost: number;
    demand_day_coverage_pct: number;
  };
  category_breakdown: {
    category: string;
    sku_count: number;
    stock_value: number;
    cost_known_skus: number;
    risk_skus: number;
  }[];
  warnings: string[];
  computed_at: string;
}

export interface InventoryItemsResponse {
  dataset_id: string;
  total: number;
  page: number;
  page_size: number;
  categories: string[];
  items: InventoryItem[];
}

export interface InventoryMovement {
  id: number;
  product_key: string;
  movement_type: string;
  quantity_delta: number;
  quantity_before: number;
  quantity_after: number;
  reason: string;
  created_at: string;
}

export interface InventoryMovementsResponse {
  dataset_id: string;
  product_key: string;
  movements: InventoryMovement[];
}

export interface InventoryFilters {
  search?: string;
  category?: string;
  status?: string;
}
