import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import type { ReactNode } from "react";
import {
  Activity, AlertCircle, ArrowDownRight, ArrowUpRight, BarChart3, CalendarDays,
  CheckCircle2, ChevronDown, Database, Download, Filter, Loader2, RefreshCw,
  ShoppingBag, TrendingUp, Wallet, X,
} from "lucide-react";
import {
  Area, AreaChart, Bar, BarChart, CartesianGrid, Cell, Pie, PieChart,
  ResponsiveContainer, Tooltip, XAxis, YAxis,
} from "recharts";
import type { Dataset } from "../../types";
import { analyticsApi } from "./api";
import type {
  AnalyticsFilters, AnalyticsOverview, CategoryPerformanceResponse,
  ProductPerformanceResponse, TrendGranularity, TrendResponse,
} from "./types";
import "./analytics.css";

interface AnalyticsPageProps {
  datasets: Dataset[];
}

const CHART_COLORS = ["#635bdb", "#1d9a78", "#e4a64c", "#4b8acb", "#d47a9b", "#8a78c9"];

function formatCurrency(value: number | null | undefined): string {
  if (value === null || value === undefined || !Number.isFinite(value)) return "—";
  return new Intl.NumberFormat("en-IN", {
    style: "currency", currency: "INR", maximumFractionDigits: 0,
  }).format(value);
}

function formatNumber(value: number | null | undefined): string {
  if (value === null || value === undefined || !Number.isFinite(value)) return "—";
  return new Intl.NumberFormat("en-IN", { maximumFractionDigits: 0 }).format(value);
}

function formatAxisDate(value: string, granularity: TrendGranularity): string {
  const parsed = new Date(`${value}T00:00:00`);
  if (Number.isNaN(parsed.getTime())) return value;
  if (granularity === "monthly") {
    return parsed.toLocaleDateString("en-IN", { month: "short", year: "2-digit" });
  }
  return parsed.toLocaleDateString("en-IN", { day: "2-digit", month: "short" });
}

function formatPercent(value: number | null | undefined): string {
  if (value === null || value === undefined || !Number.isFinite(value)) return "No baseline";
  return `${value > 0 ? "+" : ""}${value.toFixed(1)}%`;
}

function queryKey(startDate: string, endDate: string, category: string) {
  return { startDate, endDate, category: category || undefined };
}

export default function AnalyticsPage({ datasets }: AnalyticsPageProps) {
  const [datasetId, setDatasetId] = useState("");
  const [filters, setFilters] = useState<AnalyticsFilters | null>(null);
  const [startDate, setStartDate] = useState("");
  const [endDate, setEndDate] = useState("");
  const [category, setCategory] = useState("");
  const [granularity, setGranularity] = useState<TrendGranularity>("daily");
  const [sortBy, setSortBy] = useState<"revenue" | "units_sold">("revenue");
  const [overview, setOverview] = useState<AnalyticsOverview | null>(null);
  const [trends, setTrends] = useState<TrendResponse | null>(null);
  const [categories, setCategories] = useState<CategoryPerformanceResponse | null>(null);
  const [products, setProducts] = useState<ProductPerformanceResponse | null>(null);
  const [isLoadingFilters, setIsLoadingFilters] = useState(false);
  const [isLoadingAnalytics, setIsLoadingAnalytics] = useState(false);
  const [error, setError] = useState("");
  const [lastUpdated, setLastUpdated] = useState<Date | null>(null);
  const requestSequence = useRef(0);

  useEffect(() => {
    if (!datasetId && datasets.length > 0) setDatasetId(datasets[0].id);
    if (datasetId && !datasets.some((item) => item.id === datasetId)) {
      setDatasetId(datasets[0]?.id ?? "");
    }
  }, [datasets, datasetId]);

  const loadAnalytics = useCallback(async (
    id: string,
    from: string,
    to: string,
    selectedCategory: string,
    selectedGranularity: TrendGranularity,
    selectedSort: "revenue" | "units_sold",
  ) => {
    if (!id || !from || !to) return;
    if (from > to) {
      setError("Start date must be on or before end date.");
      return;
    }
    const requestId = ++requestSequence.current;
    setIsLoadingAnalytics(true);
    setError("");
    const query = queryKey(from, to, selectedCategory);
    try {
      const [summary, trendData, categoryData, productData] = await Promise.all([
        analyticsApi.overview(id, query),
        analyticsApi.trends(id, query, selectedGranularity),
        analyticsApi.categories(id, query),
        analyticsApi.products(id, query, selectedSort),
      ]);
      if (requestId !== requestSequence.current) return;
      setOverview(summary);
      setTrends(trendData);
      setCategories(categoryData);
      setProducts(productData);
      setLastUpdated(new Date());
    } catch (requestError) {
      if (requestId === requestSequence.current) {
        setError(requestError instanceof Error ? requestError.message : "Unable to load analytics.");
      }
    } finally {
      if (requestId === requestSequence.current) setIsLoadingAnalytics(false);
    }
  }, []);

  useEffect(() => {
    if (!datasetId) {
      setFilters(null);
      setOverview(null);
      setTrends(null);
      setCategories(null);
      setProducts(null);
      return;
    }
    let cancelled = false;
    setIsLoadingFilters(true);
    setError("");
    setFilters(null);
    analyticsApi.filters(datasetId)
      .then((result) => {
        if (cancelled) return;
        setFilters(result);
        const from = result.date_min ?? "";
        const to = result.date_max ?? "";
        setStartDate(from);
        setEndDate(to);
        setCategory("");
        if (from && to) {
          void loadAnalytics(datasetId, from, to, "", granularity, sortBy);
        }
      })
      .catch((requestError: unknown) => {
        if (!cancelled) {
          setError(requestError instanceof Error ? requestError.message : "Unable to load dataset filters.");
        }
      })
      .finally(() => {
        if (!cancelled) setIsLoadingFilters(false);
      });
    return () => {
      cancelled = true;
      requestSequence.current += 1;
    };
  }, [datasetId, loadAnalytics]);

  const selectedDataset = useMemo(
    () => datasets.find((item) => item.id === datasetId) ?? null,
    [datasets, datasetId],
  );

  const applyFilters = () => {
    void loadAnalytics(datasetId, startDate, endDate, category, granularity, sortBy);
  };

  const changeGranularity = (value: TrendGranularity) => {
    setGranularity(value);
    void loadAnalytics(datasetId, startDate, endDate, category, value, sortBy);
  };

  const changeSort = (value: "revenue" | "units_sold") => {
    setSortBy(value);
    void loadAnalytics(datasetId, startDate, endDate, category, granularity, value);
  };

  const exportProducts = () => {
    if (!products?.items.length) return;
    const columns = ["Product", "Category", "Revenue (INR)", "Units Sold", "Average Selling Price (INR)", "Revenue Share (%)"];
    const rows = products.items.map((item) => [
      item.product, item.category, item.revenue, item.units_sold,
      item.average_selling_price, item.revenue_share_pct,
    ]);
    const csv = [columns, ...rows].map((row) => row.map((value) => {
      const raw = String(value ?? "");
      // Prevent spreadsheet formula execution when user-controlled text is exported.
      const safe = typeof value === "string" && /^[=+\-@]/.test(raw) ? `'${raw}` : raw;
      return `"${safe.replaceAll('"', '""')}"`;
    }).join(",")).join("\r\n");
    const url = URL.createObjectURL(new Blob([csv], { type: "text/csv;charset=utf-8" }));
    const anchor = document.createElement("a");
    anchor.href = url;
    anchor.download = "stocksense-product-performance.csv";
    anchor.click();
    URL.revokeObjectURL(url);
  };

  const currentRangeLabel = overview
    ? `${formatAxisDate(overview.date_from, "daily")} – ${formatAxisDate(overview.date_to, "daily")}`
    : "Choose a dataset";

  if (datasets.length === 0) {
    return (
      <section className="analytics-empty-shell">
        <div className="analytics-empty-icon"><Database size={25} /></div>
        <div className="analytics-eyebrow">MODULE 02 · SALES ANALYTICS</div>
        <h1>Turn transactions into <span>business clarity.</span></h1>
        <p>Import a sales dataset in Data Management before opening analytics.</p>
      </section>
    );
  }

  return (
    <div className="analytics-page">
      <section className="analytics-heading">
        <div>
          <div className="analytics-eyebrow"><span /> INTELLIGENCE WORKSPACE <i>·</i> MODULE 02</div>
          <h1>Understand what drives <span>your sales.</span></h1>
          <p>Explore revenue performance, demand movement, and product contribution from your imported retail data.</p>
        </div>
        <div className="analytics-updated">
          <div className="updated-icon"><Activity size={16} /></div>
          <div><strong>Live from PostgreSQL</strong><small>{lastUpdated ? `Updated ${lastUpdated.toLocaleTimeString("en-IN", { hour: "2-digit", minute: "2-digit" })}` : "Waiting for analytics"}</small></div>
          <button type="button" className="analytics-refresh" aria-label="Refresh analytics" onClick={applyFilters} disabled={isLoadingAnalytics}><RefreshCw size={15} className={isLoadingAnalytics ? "spin" : ""} /></button>
        </div>
      </section>

      {error && <div className="analytics-alert"><AlertCircle size={17} /><span>{error}</span><button type="button" onClick={() => setError("")}><X size={14} /></button></div>}

      <section className="analytics-filterbar">
        <div className="filter-title"><Filter size={16} /><span>ANALYSIS FILTERS</span></div>
        <label className="analytics-field dataset-field">
          <span>DATASET</span>
          <div className="select-wrap"><Database size={14} /><select value={datasetId} onChange={(event) => setDatasetId(event.target.value)}>
            {datasets.map((dataset) => <option key={dataset.id} value={dataset.id}>{dataset.name}</option>)}
          </select><ChevronDown size={14} /></div>
        </label>
        <label className="analytics-field">
          <span>FROM</span>
          <div className="date-wrap"><CalendarDays size={14} /><input type="date" value={startDate} min={filters?.date_min ?? undefined} max={endDate || filters?.date_max || undefined} onChange={(event) => setStartDate(event.target.value)} /></div>
        </label>
        <label className="analytics-field">
          <span>TO</span>
          <div className="date-wrap"><CalendarDays size={14} /><input type="date" value={endDate} min={startDate || filters?.date_min || undefined} max={filters?.date_max ?? undefined} onChange={(event) => setEndDate(event.target.value)} /></div>
        </label>
        <label className="analytics-field category-field">
          <span>CATEGORY</span>
          <div className="select-wrap"><select value={category} onChange={(event) => setCategory(event.target.value)}><option value="">All categories</option>{filters?.categories.map((name) => <option value={name} key={name}>{name}</option>)}</select><ChevronDown size={14} /></div>
        </label>
        <button className="apply-analytics-button" type="button" onClick={applyFilters} disabled={isLoadingAnalytics || isLoadingFilters}>
          {isLoadingAnalytics ? <Loader2 size={15} className="spin" /> : <Filter size={15} />} Apply
        </button>
      </section>

      {isLoadingFilters || (isLoadingAnalytics && !overview) ? (
        <div className="analytics-loading"><Loader2 size={24} className="spin" /><strong>Preparing your sales intelligence…</strong><span>Querying the selected dataset and aggregating records.</span></div>
      ) : !overview ? (
        <div className="analytics-loading"><Database size={24} /><strong>No analytics available</strong><span>Check the selected dataset or widen the date range.</span></div>
      ) : (
        <>
          <div className="analytics-context-row">
            <div><span className="context-dot" /> ANALYZING <strong>{selectedDataset?.name ?? "Selected dataset"}</strong><span className="context-divider">/</span>{currentRangeLabel}</div>
            <div>{formatNumber(overview.sales_records)} records <span className="context-divider">·</span> {formatNumber(overview.transactions?.current)} transactions <span className="context-divider">·</span> {overview.product_count} products <span className="context-divider">·</span> {overview.category_count} categories</div>
          </div>

          <section className="analytics-kpi-grid">
            <MetricCard label="TOTAL REVENUE" value={formatCurrency(overview.revenue.current)} comparison={overview.revenue.change_pct} icon={<Wallet size={18} />} tone="purple" helper="Compared with previous equal-length period" />
            <MetricCard label="GROSS PROFIT" value={formatCurrency(overview.gross_profit?.current)} comparison={overview.gross_profit?.change_pct ?? null} icon={<TrendingUp size={18} />} tone="green" helper={overview.gross_profit_available ? "After recorded unit costs" : "Unit cost data is incomplete"} />
            <MetricCard label="UNITS SOLD" value={formatNumber(overview.units_sold.current)} comparison={overview.units_sold.change_pct} icon={<ShoppingBag size={18} />} tone="orange" helper="Total quantity across selected records" />
            <MetricCard label="AVERAGE ORDER VALUE" value={formatCurrency(overview.average_order_value?.current)} comparison={overview.average_order_value?.change_pct ?? null} icon={<BarChart3 size={18} />} tone="blue" helper={overview.average_order_value ? "Revenue divided by distinct orders" : "Transaction IDs required"} />
          </section>

          <section className="analytics-main-grid">
            <div className="analytics-card trend-card">
              <div className="analytics-card-head">
                <div><div className="analytics-card-kicker">SALES PERFORMANCE</div><h2>Revenue over time</h2><p>Track how sales move across the selected period.</p></div>
                <div className="granularity-switch" role="group" aria-label="Trend granularity">
                  {(["daily", "weekly", "monthly"] as const).map((value) => <button type="button" key={value} className={granularity === value ? "selected" : ""} onClick={() => changeGranularity(value)}>{value[0].toUpperCase() + value.slice(1)}</button>)}
                </div>
              </div>
              {trends?.points.length ? (
                <div className="chart-area trend-chart"><ResponsiveContainer width="100%" height="100%"><AreaChart data={trends.points} margin={{ top: 10, right: 12, left: 0, bottom: 0 }}>
                  <defs><linearGradient id="revenueFill" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stopColor="#7067e8" stopOpacity={0.25} /><stop offset="95%" stopColor="#7067e8" stopOpacity={0.015} /></linearGradient></defs>
                  <CartesianGrid stroke="#edf0f5" vertical={false} />
                  <XAxis dataKey="period_start" tickFormatter={(value: string) => formatAxisDate(value, granularity)} tickLine={false} axisLine={false} tick={{ fill: "#929caf", fontSize: 10 }} minTickGap={22} />
                  <YAxis tickFormatter={(value: number) => value >= 100000 ? `₹${(value / 100000).toFixed(1)}L` : value >= 1000 ? `₹${(value / 1000).toFixed(0)}k` : `₹${value}`} tickLine={false} axisLine={false} tick={{ fill: "#929caf", fontSize: 10 }} width={58} />
                  <Tooltip content={<RevenueTooltip />} />
                  <Area type="monotone" dataKey="revenue" stroke="#675de1" strokeWidth={2.6} fill="url(#revenueFill)" activeDot={{ r: 5, strokeWidth: 0, fill: "#675de1" }} />
                </AreaChart></ResponsiveContainer></div>
              ) : <ChartEmpty label="No sales recorded in this date range." />}
              <div className="chart-legend"><span><i className="legend-revenue" /> Revenue</span><span className="chart-data-note">Aggregated from transaction records</span></div>
            </div>

            <div className="analytics-card category-card">
              <div className="analytics-card-head"><div><div className="analytics-card-kicker">REVENUE MIX</div><h2>Category contribution</h2><p>How each category contributes to sales.</p></div></div>
              {categories?.items.length ? <>
                <div className="donut-wrap"><ResponsiveContainer width="100%" height="100%"><PieChart><Pie data={categories.items} dataKey="revenue" nameKey="category" innerRadius="63%" outerRadius="86%" paddingAngle={3} stroke="none">{categories.items.map((item, index) => <Cell key={item.category} fill={CHART_COLORS[index % CHART_COLORS.length]} />)}</Pie><Tooltip content={<CategoryTooltip />} /></PieChart></ResponsiveContainer><div className="donut-center"><strong>{formatCurrency(categories.total_revenue)}</strong><span>TOTAL REVENUE</span></div></div>
                <div className="category-legend">{categories.items.map((item, index) => <div key={item.category}><i style={{ background: CHART_COLORS[index % CHART_COLORS.length] }} /><span>{item.category}</span><strong>{item.revenue_share_pct.toFixed(1)}%</strong></div>)}</div>
              </> : <ChartEmpty label="No category contribution available." />}
            </div>
          </section>

          <section className="analytics-card product-card">
            <div className="analytics-card-head product-head">
              <div><div className="analytics-card-kicker">PRODUCT INTELLIGENCE</div><h2>Top-performing products</h2><p>Identify the products contributing most to your selected-period results.</p></div>
              <div className="product-actions"><div className="sort-control"><span>RANK BY</span><select value={sortBy} onChange={(event) => changeSort(event.target.value as "revenue" | "units_sold")}><option value="revenue">Revenue</option><option value="units_sold">Units sold</option></select><ChevronDown size={13} /></div><button className="export-button" type="button" onClick={exportProducts} disabled={!products?.items.length}><Download size={14} /> Export CSV</button></div>
            </div>
            <div className="product-content-grid">
              <div className="product-chart"><ResponsiveContainer width="100%" height="100%"><BarChart data={products?.items ?? []} layout="vertical" margin={{ top: 3, right: 14, bottom: 3, left: 4 }}>
                <CartesianGrid stroke="#eff1f6" horizontal={false} />
                <XAxis type="number" hide />
                <YAxis type="category" dataKey="product" width={125} tickLine={false} axisLine={false} tick={{ fill: "#667288", fontSize: 10 }} />
                <Tooltip content={<ProductTooltip metric={sortBy} />} />
                <Bar dataKey={sortBy === "revenue" ? "revenue" : "units_sold"} radius={[0, 6, 6, 0]} barSize={17} fill="#6b61df" />
              </BarChart></ResponsiveContainer></div>
              <div className="product-table-wrap"><table className="analytics-table"><thead><tr><th>PRODUCT</th><th>REVENUE</th><th>UNITS</th><th>SHARE</th></tr></thead><tbody>{products?.items.map((product, index) => <tr key={`${product.product}-${product.category}`}><td><span className="rank-number">{String(index + 1).padStart(2, "0")}</span><span className="product-cell"><strong>{product.product}</strong><small>{product.category}</small></span></td><td>{formatCurrency(product.revenue)}</td><td>{formatNumber(product.units_sold)}</td><td><span className="share-value">{product.revenue_share_pct.toFixed(1)}%</span></td></tr>)}</tbody></table>{products?.items.length === 0 && <ChartEmpty label="No products in this selection." />}</div>
            </div>
          </section>

          <div className="analytics-footnotes">
            {overview.gross_profit_note && <span><AlertCircle size={14} /> {overview.gross_profit_note}</span>}
            {overview.transaction_count_note && <span><AlertCircle size={14} /> {overview.transaction_count_note}</span>}
            <span><CheckCircle2 size={14} /> Metrics are calculated from the selected PostgreSQL dataset. Percentage comparisons use the immediately preceding period of equal length.</span>
          </div>
        </>
      )}
    </div>
  );
}

function MetricCard({ label, value, comparison, icon, tone, helper }: {
  label: string; value: string; comparison: number | null; icon: ReactNode;
  tone: string; helper: string;
}) {
  const hasComparison = comparison !== null && Number.isFinite(comparison);
  const positive = comparison !== null && comparison >= 0;
  return (
    <div className="analytics-metric-card">
      <div className="metric-card-top"><div className={`analytics-metric-icon ${tone}`}>{icon}</div>{hasComparison && <span className={`metric-change ${positive ? "positive" : "negative"}`}>{positive ? <ArrowUpRight size={13} /> : <ArrowDownRight size={13} />}{formatPercent(comparison)}</span>}</div>
      <div className="metric-name">{label}</div><div className="metric-number">{value}</div><div className="metric-helper">{helper}{!hasComparison && value !== "—" ? " · No comparison baseline" : ""}</div>
    </div>
  );
}

function RevenueTooltip({ active, payload, label }: { active?: boolean; payload?: Array<{ value: number }>; label?: string }) {
  if (!active || !payload?.length) return null;
  return <div className="chart-tooltip"><span>{label}</span><strong>{formatCurrency(payload[0].value)}</strong><small>Revenue</small></div>;
}

function CategoryTooltip({ active, payload }: { active?: boolean; payload?: Array<{ name: string; value: number }> }) {
  if (!active || !payload?.length) return null;
  return <div className="chart-tooltip"><span>{payload[0].name}</span><strong>{formatCurrency(payload[0].value)}</strong></div>;
}

function ProductTooltip({ active, payload, metric }: { active?: boolean; payload?: Array<{ value: number }>; metric: "revenue" | "units_sold" }) {
  if (!active || !payload?.length) return null;
  return <div className="chart-tooltip"><strong>{metric === "revenue" ? formatCurrency(payload[0].value) : `${formatNumber(payload[0].value)} units`}</strong></div>;
}

function ChartEmpty({ label }: { label: string }) {
  return <div className="chart-empty"><BarChart3 size={22} /><span>{label}</span></div>;
}
