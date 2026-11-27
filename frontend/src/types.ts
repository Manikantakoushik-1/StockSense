export interface QualityReport {
  schema_version: string;
  required_columns: string[];
  optional_columns_present: string[];
  optional_columns_missing: string[];
  row_rejection_reasons: Record<string, number>;
  optional_value_warnings: Record<string, number>;
  duplicate_looking_rows_policy: string;
}

export interface Dataset {
  id: string;
  name: string;
  original_filename: string;
  status: string;
  rows_received: number;
  accepted_rows: number;
  rejected_rows: number;
  columns: string[];
  quality_report: QualityReport;
  date_min: string | null;
  date_max: string | null;
  created_at: string;
}

export interface DatasetUploadResponse {
  dataset: Dataset;
  duplicate: boolean;
  message: string;
}

export interface SalesRecord {
  id: number;
  source_row_number: number;
  transaction_date: string;
  transaction_id: string | null;
  product_id: string | null;
  product: string;
  category: string;
  quantity: number;
  unit_price: number;
  unit_cost: number | null;
  current_stock: number | null;
  revenue: number;
}

export interface DatasetPreview {
  dataset_id: string;
  total_rows: number;
  limit: number;
  records: SalesRecord[];
}
