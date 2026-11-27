import { authFetch } from "../../auth";
import type {
  InventoryFilters, InventoryItemsResponse, InventoryMovementsResponse,
  InventoryOverview, InventoryMovement,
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
    let message = `Inventory request failed (${response.status}).`;
    try {
      const body = await response.json();
      message = body.detail || body.message || message;
    } catch {
      // Keep fallback HTTP message.
    }
    throw new Error(message);
  }
  if (response.status === 204) return undefined as T;
  return response.json() as Promise<T>;
}

const basePath = (datasetId: string) =>
  `/datasets/${encodeURIComponent(datasetId)}/inventory`;

export const inventoryApi = {
  overview: (datasetId: string) =>
    request<InventoryOverview>(`${basePath(datasetId)}/overview`),
  items: (datasetId: string, filters: InventoryFilters = {}) => {
    const params = new URLSearchParams({ page: "1", page_size: "100" });
    if (filters.search) params.set("search", filters.search);
    if (filters.category) params.set("category", filters.category);
    if (filters.status) params.set("stock_status", filters.status);
    return request<InventoryItemsResponse>(`${basePath(datasetId)}/items?${params.toString()}`);
  },
  updatePolicy: (
    datasetId: string,
    productKey: string,
    policy: { lead_time_days: number; service_level: number; review_period_days: number },
  ) => request<{ message: string; product_key: string; lead_time_days: number; service_level: number; review_period_days: number }>(
    `${basePath(datasetId)}/items/${encodeURIComponent(productKey)}/policy`,
    { method: "PUT", body: JSON.stringify(policy) },
  ),
  createMovement: (
    datasetId: string,
    productKey: string,
    payload: { movement_type: "receipt" | "issue" | "count_adjustment"; quantity: number; reason: string },
  ) => request<InventoryMovement>(
    `${basePath(datasetId)}/items/${encodeURIComponent(productKey)}/movements`,
    { method: "POST", body: JSON.stringify(payload) },
  ),
  movements: (datasetId: string, productKey: string) =>
    request<InventoryMovementsResponse>(
      `${basePath(datasetId)}/items/${encodeURIComponent(productKey)}/movements?limit=10`,
    ),
};
