import { authFetch } from "../../auth";
import type {
  DiscountSimulation,
  GrowthMetric,
  MarketingFilters,
  ProductAssociations,
  ProductGrowth,
} from "./types";

const API_BASE = (
  import.meta.env.VITE_API_BASE_URL || "http://localhost:8000/api/v1"
).replace(/\/$/, "");

async function request<T>(path: string, options: RequestInit = {}): Promise<T> {
  let response: Response;
  try {
    response = await authFetch(`${API_BASE}${path}`, {
      ...options,
      headers: {
        ...(options.body ? { "Content-Type": "application/json" } : {}),
        ...options.headers,
      },
    });
  } catch {
    throw new Error("Cannot reach the StockSense API. Check that FastAPI is running.");
  }
  if (!response.ok) {
    let message = `Marketing request failed (${response.status}).`;
    try {
      const body = await response.json();
      message = body.detail || body.message || message;
    } catch {
      // Keep fallback message for non-JSON errors.
    }
    throw new Error(message);
  }
  return response.json() as Promise<T>;
}

const base = (datasetId: string) =>
  `/datasets/${encodeURIComponent(datasetId)}/marketing`;

export interface GrowthQuery {
  startDate: string;
  endDate: string;
  category?: string;
  metric: GrowthMetric;
  thresholdPct: number;
}

export const marketingApi = {
  filters: (datasetId: string) =>
    request<MarketingFilters>(`${base(datasetId)}/filters`),

  growth: (datasetId: string, query: GrowthQuery) => {
    const params = new URLSearchParams({
      start_date: query.startDate,
      end_date: query.endDate,
      metric: query.metric,
      threshold_pct: String(query.thresholdPct),
    });
    if (query.category) params.set("category", query.category);
    return request<ProductGrowth>(`${base(datasetId)}/growth?${params.toString()}`);
  },

  discountSimulation: (
    datasetId: string,
    payload: {
      product_key: string;
      discount_pct: number;
      start_date: string;
      end_date: string;
    },
  ) =>
    request<DiscountSimulation>(`${base(datasetId)}/discount-simulation`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  associations: (
    datasetId: string,
    minSupportPct = 1,
    minConfidencePct = 5,
  ) => {
    const params = new URLSearchParams({
      min_support_pct: String(minSupportPct),
      min_confidence_pct: String(minConfidencePct),
      limit: "25",
    });
    return request<ProductAssociations>(`${base(datasetId)}/associations?${params.toString()}`);
  },
};
