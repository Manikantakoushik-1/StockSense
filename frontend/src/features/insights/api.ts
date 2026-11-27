import { authFetch } from "../../auth";
import type { InsightsReport } from './types';
const API_BASE = (import.meta.env.VITE_API_BASE_URL || 'http://localhost:8000/api/v1').replace(/\/$/, '');

export async function getInsights(datasetId: string, days: number, forecasts: boolean, signal: AbortSignal): Promise<InsightsReport> {
  const params = new URLSearchParams({ window_days: String(days), include_forecasts: String(forecasts) });
  const response = await authFetch(`${API_BASE}/datasets/${encodeURIComponent(datasetId)}/insights?${params}`, { signal });
  if (!response.ok) {
    const body = await response.json().catch(() => null);
    throw new Error(typeof body?.detail === 'string' ? body.detail : `Insights request failed (${response.status}).`);
  }
  return response.json() as Promise<InsightsReport>;
}

// Neutralize spreadsheet formula prefixes in any user-provided text before CSV quoting.
function csvCell(value: string | number | null | undefined): string {
  let text = String(value ?? '');
  if (typeof value === 'string' && /^[\s\uFEFF]*[=+\-@\t\r\n]/.test(text)) text = `'${text}`;
  return `"${text.replace(/"/g, '""')}"`;
}

export function downloadInsights(report: InsightsReport): void {
  const rows: (string | number | null | undefined)[][] = [
    ['StockSense business insights', report.dataset_name],
    ['Dataset ID', report.dataset_id], ['Generated', report.generated_at], ['Rules version', report.rules_version],
    ['Current sales window', report.sales.date_from, report.sales.date_to],
    ['Comparison window', report.sales.comparison_date_from, report.sales.comparison_date_to], ['Comparison available', String(report.comparison_available)],
    ['Revenue (INR)', report.sales.revenue.current], ['Gross profit (INR)', report.sales.gross_profit?.current],
    ['Units sold', report.sales.units_sold.current], ['Stock value (INR, known costs only)', report.inventory.stock_value], ['Stock valuation cost coverage (%)', report.inventory.stock_value_cost_coverage_pct],
    [], ['Priority', 'Area', 'Finding', 'Reason', 'Suggested action', 'SKU', 'Evidence'],
    ...report.recommendations.map(r => [r.priority, r.area, r.title, r.reason, r.action, r.product_key, r.evidence.map(e => `${e.label}: ${e.value}`).join(' | ')]),
    [], ['Product', 'SKU', 'Revenue (INR)', 'Revenue share (%)', 'Growth (%)', 'Inventory status'],
    ...report.products.map(p => [p.product, p.product_key, p.revenue, p.revenue_share_pct, p.growth_pct, p.inventory_status]),
    [], ['Forecast product', 'SKU', 'From', 'To', 'Predicted units', 'Available units', 'Coverage (%)', 'Model MAE', 'Baseline MAE', 'Status', 'Note'],
    ...report.forecasts.map(f => [f.product, f.product_key, f.forecast_from, f.forecast_to, f.predicted_units, f.available_units, f.coverage_pct, f.model_mae, f.baseline_mae, f.status, f.note]),
    [], ['Scope and limitations'], ...report.warnings.map(w => [w]),
  ];
  const url = URL.createObjectURL(new Blob(['\uFEFF' + rows.map(row => row.map(csvCell).join(',')).join('\r\n')], { type: 'text/csv;charset=utf-8' }));
  const anchor = document.createElement('a');
  anchor.href = url; anchor.download = `stocksense-insights-${report.sales.date_to}.csv`;
  document.body.appendChild(anchor); anchor.click(); anchor.remove();
  window.setTimeout(() => URL.revokeObjectURL(url), 1000);
}
