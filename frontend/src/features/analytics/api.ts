import { authFetch } from "../../auth";
import type {
  AnalyticsFilters,
  AnalyticsOverview,
  CategoryPerformanceResponse,
  ProductPerformanceResponse,
  TrendGranularity,
  TrendResponse,
} from "./types";

const API_BASE = (
  import.meta.env.VITE_API_BASE_URL || "http://localhost:8000/api/v1"
).replace(/\/$/, "");

export interface AnalyticsQuery {
  startDate?: string;
  endDate?: string;
  category?: string;
}

function buildQuery(query: AnalyticsQuery = {}): string {
  const params = new URLSearchParams();
  if (query.startDate) params.set("start_date", query.startDate);
  if (query.endDate) params.set("end_date", query.endDate);
  if (query.category) params.set("category", query.category);
  const value = params.toString();
  return value ? `?${value}` : "";
}

async function analyticsRequest<T>(path: string): Promise<T> {
  let response: Response;
  try {
    response = await authFetch(`${API_BASE}${path}`);
  } catch {
    throw new Error("Cannot reach the StockSense API. Check that FastAPI is running.");
  }

  if (!response.ok) {
    let message = `Analytics request failed (${response.status}).`;
    try {
      const body = await response.json();
      message = body.detail || body.message || message;
    } catch {
      // Retain the HTTP fallback message for non-JSON errors.
    }
    throw new Error(message);
  }
  return response.json() as Promise<T>;
}

const datasetPath = (datasetId: string) =>
  `/datasets/${encodeURIComponent(datasetId)}/analytics`;

export const analyticsApi = {
  filters: (datasetId: string) =>
    analyticsRequest<AnalyticsFilters>(`${datasetPath(datasetId)}/filters`),

  overview: (datasetId: string, query: AnalyticsQuery) =>
    analyticsRequest<AnalyticsOverview>(
      `${datasetPath(datasetId)}/overview${buildQuery(query)}`
    ),

  trends: (
    datasetId: string,
    query: AnalyticsQuery,
    granularity: TrendGranularity,
  ) => {
    const params = new URLSearchParams(buildQuery(query).replace(/^\?/, ""));
    params.set("granularity", granularity);
    return analyticsRequest<TrendResponse>(
      `${datasetPath(datasetId)}/trends?${params.toString()}`
    );
  },

  categories: (datasetId: string, query: AnalyticsQuery) =>
    analyticsRequest<CategoryPerformanceResponse>(
      `${datasetPath(datasetId)}/categories${buildQuery(query)}`
    ),

  products: (
    datasetId: string,
    query: AnalyticsQuery,
    sortBy: "revenue" | "units_sold" = "revenue",
  ) => {
    const params = new URLSearchParams(buildQuery(query).replace(/^\?/, ""));
    params.set("sort_by", sortBy);
    params.set("limit", "10");
    return analyticsRequest<ProductPerformanceResponse>(
      `${datasetPath(datasetId)}/products?${params.toString()}`
    );
  },
};
