import { useCallback, useEffect, useMemo, useState } from "react";
import type { ReactNode } from "react";
import {
  AlertCircle, ArrowDown, ArrowUp, Boxes, CheckCircle2, ChevronRight,
  CircleAlert, Clock3, Database, Gauge, Loader2, PackageCheck,
  RefreshCw, Search, ShieldCheck, SlidersHorizontal, Truck,
} from "lucide-react";
import {
  Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis,
} from "recharts";
import type { Dataset } from "../../types";
import { inventoryApi } from "./api";
import type {
  InventoryItem, InventoryOverview, InventoryMovement, InventoryStatus,
} from "./types";
import "./inventory.css";

interface InventoryPageProps { datasets: Dataset[]; }

const currency = (value: number | null | undefined) => value == null
  ? "—" : new Intl.NumberFormat("en-IN", { style: "currency", currency: "INR", maximumFractionDigits: 0 }).format(value);
const number = (value: number | null | undefined, digits = 1) => value == null
  ? "—" : new Intl.NumberFormat("en-IN", { maximumFractionDigits: digits }).format(value);

function statusClass(status: InventoryStatus) {
  if (status === "Healthy") return "healthy";
  if (status === "Low stock") return "low";
  if (status === "Reorder now") return "reorder";
  if (status === "Out of stock") return "out";
  return "unknown";
}

function InventoryPage({ datasets }: InventoryPageProps) {
  const [datasetId, setDatasetId] = useState(datasets[0]?.id ?? "");
  const [overview, setOverview] = useState<InventoryOverview | null>(null);
  const [items, setItems] = useState<InventoryItem[]>([]);
  const [categories, setCategories] = useState<string[]>([]);
  const [selected, setSelected] = useState<InventoryItem | null>(null);
  const [movements, setMovements] = useState<InventoryMovement[]>([]);
  const [search, setSearch] = useState("");
  const [category, setCategory] = useState("");
  const [status, setStatus] = useState("");
  const [loading, setLoading] = useState(false);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [leadTime, setLeadTime] = useState(7);
  const [serviceLevel, setServiceLevel] = useState(0.95);
  const [reviewPeriod, setReviewPeriod] = useState(7);
  const [movementType, setMovementType] = useState<"receipt" | "issue" | "count_adjustment">("receipt");
  const [movementQuantity, setMovementQuantity] = useState("1");
  const [movementReason, setMovementReason] = useState("");

  const load = useCallback(async () => {
    if (!datasetId) return;
    setLoading(true);
    setError("");
    try {
      const [overviewResult, itemResult] = await Promise.all([
        inventoryApi.overview(datasetId),
        inventoryApi.items(datasetId, { search, category, status }),
      ]);
      setOverview(overviewResult);
      setItems(itemResult.items);
      setCategories(itemResult.categories);
      if (selected) {
        const updated = itemResult.items.find((item) => item.product_key === selected.product_key);
        if (updated) setSelected(updated);
      }
    } catch (requestError) {
      setError(requestError instanceof Error ? requestError.message : "Unable to load inventory.");
    } finally {
      setLoading(false);
    }
  }, [datasetId, search, category, status, selected]);

  useEffect(() => {
    if (!datasets.length) { setDatasetId(""); return; }
    if (!datasetId || !datasets.some((dataset) => dataset.id === datasetId)) setDatasetId(datasets[0].id);
  }, [datasets, datasetId]);

  useEffect(() => {
    setOverview(null); setItems([]); setSelected(null); setMovements([]);
    if (datasetId) void load();
  // load is intentionally refreshed when dataset or filter controls change.
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [datasetId, search, category, status]);

  useEffect(() => {
    if (!selected) return;
    setLeadTime(selected.policy.lead_time_days);
    setServiceLevel(selected.policy.service_level);
    setReviewPeriod(selected.policy.review_period_days);
    inventoryApi.movements(datasetId, selected.product_key)
      .then((result) => setMovements(result.movements))
      .catch(() => setMovements([]));
  }, [datasetId, selected?.product_key, selected?.updated_at]);

  const summary = overview?.summary;
  const selectedDataset = datasets.find((dataset) => dataset.id === datasetId);
  const categoryChart = useMemo(() => overview?.category_breakdown.map((item) => ({
    category: item.category,
    stock_value: item.stock_value,
    at_risk: item.risk_skus,
  })) ?? [], [overview]);

  const refresh = async () => { await load(); };
  const savePolicy = async () => {
    if (!selected) return;
    setSaving(true); setNotice(""); setError("");
    try {
      await inventoryApi.updatePolicy(datasetId, selected.product_key, {
        lead_time_days: leadTime,
        service_level: serviceLevel,
        review_period_days: reviewPeriod,
      });
      setNotice("Replenishment policy saved.");
      await load();
    } catch (requestError) {
      setError(requestError instanceof Error ? requestError.message : "Could not save policy.");
    } finally { setSaving(false); }
  };

  const saveMovement = async () => {
    if (!selected) return;
    const quantity = Number(movementQuantity);
    if (!Number.isFinite(quantity) || quantity < 0 || (movementType !== "count_adjustment" && quantity <= 0)) {
      setError("Enter a valid quantity. Receipts and issues must be greater than zero."); return;
    }
    if (movementReason.trim().length < 3) { setError("Enter a reason of at least 3 characters."); return; }
    setSaving(true); setNotice(""); setError("");
    try {
      await inventoryApi.createMovement(datasetId, selected.product_key, {
        movement_type: movementType, quantity, reason: movementReason.trim(),
      });
      setNotice("Stock movement recorded and inventory recalculated.");
      setMovementReason("");
      await load();
      const history = await inventoryApi.movements(datasetId, selected.product_key);
      setMovements(history.movements);
    } catch (requestError) {
      setError(requestError instanceof Error ? requestError.message : "Could not record stock movement.");
    } finally { setSaving(false); }
  };

  if (!datasets.length) {
    return <div className="inventory-empty"><Database size={28} /><h2>Import a dataset first</h2><p>Inventory intelligence needs an imported retail dataset with product and sales history.</p></div>;
  }

  return (
    <div className="inventory-page">
      <section className="inventory-heading">
        <div>
          <div className="inventory-eyebrow"><i /> INVENTORY INTELLIGENCE <b>·</b> MODULE 04</div>
          <h1>Keep every product <span>in balance.</span></h1>
          <p>Understand stock health, quantify replenishment risk, and manage product-level reorder policies.</p>
        </div>
        <div className="inventory-source"><span><ShieldCheck size={16} /></span><div><strong>PostgreSQL inventory</strong><small>Live stock positions and movement history</small></div></div>
      </section>

      <section className="inventory-toolbar">
        <div className="inventory-filter-label"><SlidersHorizontal size={15} /> INVENTORY FILTERS</div>
        <label><span>DATASET</span><select value={datasetId} onChange={(event) => setDatasetId(event.target.value)}>{datasets.map((dataset) => <option key={dataset.id} value={dataset.id}>{dataset.name}</option>)}</select></label>
        <label><span>CATEGORY</span><select value={category} onChange={(event) => setCategory(event.target.value)}><option value="">All categories</option>{categories.map((value) => <option key={value} value={value}>{value}</option>)}</select></label>
        <label><span>STOCK STATUS</span><select value={status} onChange={(event) => setStatus(event.target.value)}><option value="">All statuses</option><option>Out of stock</option><option>Reorder now</option><option>Low stock</option><option>Healthy</option><option>Stock unavailable</option></select></label>
        <button className="inventory-refresh" type="button" onClick={() => void refresh()} disabled={loading}>{loading ? <Loader2 size={15} className="inventory-spin" /> : <RefreshCw size={15} />} Refresh</button>
      </section>

      <div className="inventory-context"><span><i /> LIVE INVENTORY</span><strong>{selectedDataset?.name}</strong><b>/</b><span>{overview?.calendar_days ?? 0} days of sales history</span><em>{overview ? `Updated ${new Date(overview.computed_at).toLocaleTimeString("en-IN", { hour: "2-digit", minute: "2-digit" })}` : "Loading"}</em></div>

      {error && <div className="inventory-alert error"><AlertCircle size={17} /><span>{error}</span></div>}
      {notice && <div className="inventory-alert success"><CheckCircle2 size={17} /><span>{notice}</span></div>}
      {overview?.warnings.map((warning) => <div className="inventory-alert warning" key={warning}><CircleAlert size={17} /><span>{warning}</span></div>)}

      <section className="inventory-metrics">
        <InventoryMetric icon={<Boxes size={18} />} label="PRODUCT SKUS" value={number(summary?.sku_count, 0)} note="Tracked in this dataset" tone="purple" />
        <InventoryMetric icon={<PackageCheck size={18} />} label="STOCK VALUE" value={currency(summary?.stock_value)} note={`${number(summary?.stock_value_cost_coverage_pct, 0)}% cost coverage`} tone="green" />
        <InventoryMetric icon={<CircleAlert size={18} />} label="REORDER REQUIRED" value={number((summary?.out_of_stock_count ?? 0) + (summary?.reorder_now_count ?? 0), 0)} note={`${number(summary?.low_stock_count, 0)} additional low-stock SKUs`} tone="amber" />
        <InventoryMetric icon={<Truck size={18} />} label="SUGGESTED ORDER" value={number(summary?.recommended_order_units, 0)} note={`Est. ${currency(summary?.estimated_replenishment_cost)} where cost is known`} tone="blue" />
      </section>

      <section className="inventory-overview-grid">
        <div className="inventory-panel inventory-chart-panel">
          <div className="inventory-panel-heading"><div><div className="inventory-kicker">CAPITAL DISTRIBUTION</div><h2>Inventory value by category</h2><p>Current on-hand stock × latest recorded unit cost.</p></div><span className="inventory-chart-icon"><Gauge size={17} /></span></div>
          {categoryChart.length ? <div className="inventory-category-chart"><ResponsiveContainer width="100%" height="100%"><BarChart data={categoryChart} layout="vertical" margin={{ top: 3, right: 18, left: 12, bottom: 0 }}><CartesianGrid stroke="#edf0f5" strokeDasharray="3 4" horizontal={false} /><XAxis type="number" tick={{ fill: "#8994a5", fontSize: 9 }} axisLine={false} tickLine={false} tickFormatter={(value: number) => `₹${number(value / 1000, 0)}k`} /><YAxis type="category" dataKey="category" width={98} tick={{ fill: "#6f7b90", fontSize: 10 }} axisLine={false} tickLine={false} /><Tooltip formatter={(value) => currency(Number(value))} /><Bar dataKey="stock_value" name="Stock value" fill="#655be2" radius={[0, 6, 6, 0]} barSize={20} /></BarChart></ResponsiveContainer></div> : <div className="inventory-chart-empty">No category stock values available.</div>}
        </div>
        <div className="inventory-panel health-panel">
          <div className="inventory-panel-heading"><div><div className="inventory-kicker">STOCK HEALTH</div><h2>Inventory distribution</h2><p>Products classified against reorder policies.</p></div></div>
          <HealthRow label="Healthy" count={summary?.healthy_count ?? 0} total={summary?.sku_count ?? 0} tone="healthy" />
          <HealthRow label="Low stock" count={summary?.low_stock_count ?? 0} total={summary?.sku_count ?? 0} tone="low" />
          <HealthRow label="Reorder now" count={summary?.reorder_now_count ?? 0} total={summary?.sku_count ?? 0} tone="reorder" />
          <HealthRow label="Out of stock" count={summary?.out_of_stock_count ?? 0} total={summary?.sku_count ?? 0} tone="out" />
          <HealthRow label="Unavailable" count={summary?.stock_unavailable_count ?? 0} total={summary?.sku_count ?? 0} tone="unknown" />
        </div>
      </section>

      <section className="inventory-panel inventory-table-panel">
        <div className="inventory-table-heading"><div><div className="inventory-kicker">PRODUCT REPLENISHMENT</div><h2>Stock positions & reorder recommendations</h2><p>Calculated from daily sales history, inventory position, lead time and service level.</p></div><div className="inventory-search"><Search size={15} /><input value={search} onChange={(event) => setSearch(event.target.value)} placeholder="Search product or SKU" /></div></div>
        {loading ? <div className="inventory-loading"><Loader2 size={21} className="inventory-spin" />Calculating inventory positions…</div> : items.length === 0 ? <div className="inventory-loading">No products match the selected filters.</div> : (
          <div className="inventory-table-wrap"><table className="inventory-table"><thead><tr><th>PRODUCT</th><th>ON HAND</th><th>AVAILABLE</th><th>AVG. DAILY DEMAND</th><th>REORDER POINT</th><th>ORDER QTY</th><th>STATUS</th><th /></tr></thead><tbody>{items.map((item) => (
            <tr key={item.product_key} className={selected?.product_key === item.product_key ? "inventory-selected-row" : ""}>
              <td><button className="inventory-product-button" type="button" onClick={() => setSelected(item)}><span className="inventory-product-icon"><Boxes size={16} /></span><span><strong>{item.product}</strong><small>{item.product_key} · {item.category}</small></span></button></td>
              <td className="inventory-number">{number(item.on_hand_quantity, 0)}<small>{item.on_order_quantity > 0 ? `+ ${number(item.on_order_quantity, 0)} inbound` : "units"}</small></td>
              <td className="inventory-number">{number(item.available_quantity, 0)}</td>
              <td className="inventory-number">{number(item.average_daily_demand, 2)}<small>{number(item.sales_day_coverage_pct, 0)}% day coverage</small></td>
              <td className="inventory-number">{number(item.reorder_point, 1)}</td>
              <td className="inventory-order">{item.recommended_order_quantity == null ? "—" : number(item.recommended_order_quantity, 0)}</td>
              <td><span className={`inventory-status ${statusClass(item.status)}`}><i />{item.status}</span></td>
              <td><button className="inventory-open-button" type="button" onClick={() => setSelected(item)} aria-label={`Manage ${item.product}`}><ChevronRight size={16} /></button></td>
            </tr>
          ))}</tbody></table></div>
        )}
        <div className="inventory-table-foot"><span>Showing {items.length} product(s)</span><span>Stock value excludes products without recorded unit cost.</span></div>
      </section>

      {selected && (
        <section className="inventory-detail-grid">
          <div className="inventory-panel policy-panel">
            <div className="inventory-panel-heading"><div><div className="inventory-kicker">REPLENISHMENT CONFIGURATION</div><h2>{selected.product}</h2><p>Configure how StockSense calculates the reorder threshold.</p></div><span className={`inventory-status ${statusClass(selected.status)}`}><i />{selected.status}</span></div>
            <div className="policy-form-grid">
              <label><span>SUPPLIER LEAD TIME</span><div className="number-input-wrap"><input type="number" min="1" max="180" value={leadTime} onChange={(event) => setLeadTime(Number(event.target.value))} /><small>days</small></div></label>
              <label><span>SERVICE LEVEL</span><select value={serviceLevel} onChange={(event) => setServiceLevel(Number(event.target.value))}><option value={0.9}>90%</option><option value={0.95}>95%</option><option value={0.975}>97.5%</option><option value={0.99}>99%</option></select></label>
              <label><span>REVIEW PERIOD</span><div className="number-input-wrap"><input type="number" min="1" max="60" value={reviewPeriod} onChange={(event) => setReviewPeriod(Number(event.target.value))} /><small>days</small></div></label>
            </div>
            <div className="policy-formula"><Clock3 size={15} /><span>Safety stock = Z × daily demand standard deviation × √lead time. Target stock covers lead time plus review period.</span></div>
            <button className="inventory-primary-button" type="button" disabled={saving || leadTime < 1 || leadTime > 180 || reviewPeriod < 1 || reviewPeriod > 60} onClick={() => void savePolicy()}>{saving ? <Loader2 size={15} className="inventory-spin" /> : <ShieldCheck size={15} />} Save replenishment policy</button>
          </div>
          <div className="inventory-panel movement-panel">
            <div className="inventory-panel-heading"><div><div className="inventory-kicker">STOCK CONTROL</div><h2>Record a stock movement</h2><p>Changes are saved with an audit trail.</p></div></div>
            <div className="movement-form-grid">
              <label><span>MOVEMENT TYPE</span><select value={movementType} onChange={(event) => setMovementType(event.target.value as typeof movementType)}><option value="receipt">Stock receipt (+)</option><option value="issue">Stock issue (−)</option><option value="count_adjustment">Physical count</option></select></label>
              <label><span>{movementType === "count_adjustment" ? "COUNTED ON-HAND UNITS" : "QUANTITY"}</span><input type="number" min="0" step="0.01" value={movementQuantity} onChange={(event) => setMovementQuantity(event.target.value)} /></label>
            </div>
            <label className="movement-reason"><span>REASON / REFERENCE</span><input value={movementReason} onChange={(event) => setMovementReason(event.target.value)} placeholder="e.g. PO-1042 supplier delivery" maxLength={255} /></label>
            <button className="inventory-secondary-button" type="button" disabled={saving} onClick={() => void saveMovement()}>{movementType === "issue" ? <ArrowUp size={15} /> : <ArrowDown size={15} />} Record movement</button>
            <div className="movement-history-heading">RECENT MOVEMENTS <span>{movements.length}</span></div>
            {movements.length ? <div className="movement-list">{movements.slice(0, 5).map((movement) => <div key={movement.id} className="movement-row"><span className={`movement-icon ${movement.quantity_delta >= 0 ? "in" : "out"}`}>{movement.quantity_delta >= 0 ? <ArrowDown size={14} /> : <ArrowUp size={14} />}</span><span className="movement-copy"><strong>{movement.movement_type.replace("_", " ")}</strong><small>{movement.reason}</small></span><b className={movement.quantity_delta >= 0 ? "positive" : "negative"}>{movement.quantity_delta > 0 ? "+" : ""}{number(movement.quantity_delta, 1)}</b></div>)}</div> : <div className="movement-empty">No movement history recorded yet.</div>}
          </div>
        </section>
      )}

      <footer className="inventory-footer"><span>StockSense · Inventory Intelligence v1.0</span><span><ShieldCheck size={14} /> Calculations are recommendations, not automated purchase orders.</span></footer>
    </div>
  );
}

function InventoryMetric({ icon, label, value, note, tone }: { icon: ReactNode; label: string; value: string; note: string; tone: string }) {
  return <div className="inventory-metric"><div className={`inventory-metric-icon ${tone}`}>{icon}</div><div className="inventory-metric-label">{label}</div><strong>{value}</strong><small>{note}</small></div>;
}

function HealthRow({ label, count, total, tone }: { label: string; count: number; total: number; tone: string }) {
  const width = total > 0 ? Math.min(count / total * 100, 100) : 0;
  return <div className="health-row"><div><span>{label}</span><strong>{count}</strong></div><div className="health-track"><i className={tone} style={{ width: `${width}%` }} /></div></div>;
}

export default InventoryPage;
