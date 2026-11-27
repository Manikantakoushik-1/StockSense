import { authFetch } from "./auth";
import type { Dataset, DatasetPreview, DatasetUploadResponse } from "./types";

const API_BASE = (
  import.meta.env.VITE_API_BASE_URL || "http://localhost:8000/api/v1"
).replace(/\/$/, "");

async function request<T>(path: string, options: RequestInit = {}): Promise<T> {
  let response: Response;
  try {
    response = await authFetch(`${API_BASE}${path}`, options);
  } catch {
    throw new Error(
      "Cannot reach the StockSense API. Start the backend and PostgreSQL, then retry."
    );
  }

  if (!response.ok) {
    let message = `Request failed (${response.status}).`;
    try {
      const body = await response.json();
      message = body.detail || body.message || message;
    } catch {
      // Keep the HTTP fallback message when the response is not JSON.
    }
    throw new Error(message);
  }

  if (response.status === 204) return undefined as T;
  return response.json() as Promise<T>;
}

export const api = {
  health: () => request<{ status: string }>("/health/live"),
  listDatasets: () => request<Dataset[]>("/datasets"),
  uploadDataset: (file: File) => {
    const form = new FormData();
    form.append("file", file);
    return request<DatasetUploadResponse>("/datasets/upload", {
      method: "POST",
      body: form
    });
  },
  previewDataset: (id: string) =>
    request<DatasetPreview>(`/datasets/${encodeURIComponent(id)}/preview?limit=25`),
  deleteDataset: (id: string) =>
    request<void>(`/datasets/${encodeURIComponent(id)}`, { method: "DELETE" })
};
