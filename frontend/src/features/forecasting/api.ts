import { authFetch } from "../../auth";
import type { ForecastProductsResponse, ForecastResponse } from "./types";

const API_BASE = (
  import.meta.env.VITE_API_BASE_URL || "http://localhost:8000/api/v1"
).replace(/\/$/, "");

async function forecastRequest<T>(path: string): Promise<T> {
  let response: Response;
  try {
    response = await authFetch(`${API_BASE}${path}`);
  } catch {
    throw new Error("Cannot reach the StockSense API. Check that FastAPI is running.");
  }

  if (!response.ok) {
    let message = `Forecast request failed (${response.status}).`;
    try {
      const body = await response.json();
      message = body.detail || body.message || message;
    } catch {
      // Keep the HTTP fallback when the server response is not JSON.
    }
    throw new Error(message);
  }
  return response.json() as Promise<T>;
}

const datasetPath = (datasetId: string) =>
  `/datasets/${encodeURIComponent(datasetId)}/forecast`;

export const forecastingApi = {
  products: (datasetId: string) =>
    forecastRequest<ForecastProductsResponse>(`${datasetPath(datasetId)}/products`),

  forecast: async (datasetId: string, product: string, horizonDays: number, signal?: AbortSignal, onState?: (state: string) => void): Promise<ForecastResponse> => {
    type Job = { id: string; state: string; result: ForecastResponse | null; error: string | null };
    const path = `${datasetPath(datasetId)}/jobs`;
    const read = async (response: Response): Promise<Job> => {
      const body = await response.json().catch(() => null);
      if (!response.ok) throw new Error(typeof body?.detail === 'string' ? body.detail : `Forecast request failed (${response.status}).`);
      return body as Job;
    };
    let job = await read(await authFetch(`${API_BASE}${path}`, {method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify({product, horizon_days:horizonDays}), signal}));
    const deadline = Date.now() + 180_000;
    for (;;) {
      signal?.throwIfAborted();
      onState?.(job.state);
      if (job.state === 'completed' && job.result) return job.result;
      if (job.state === 'failed') throw new Error(job.error || 'Forecast failed.');
      if (Date.now() >= deadline) throw new Error('Forecast is still queued or running. Check the worker terminal; Refresh to reconnect or retry.');
      await new Promise<void>(resolve => window.setTimeout(resolve, 1200));
      signal?.throwIfAborted();
      job = await read(await authFetch(`${API_BASE}${path}/${encodeURIComponent(job.id)}`, {signal}));
    }
  },
};
