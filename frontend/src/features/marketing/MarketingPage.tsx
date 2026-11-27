import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import type { ReactNode } from "react";
import {
  AlertCircle, BadgePercent, BarChart3, Boxes, CircleHelp, Loader2, RefreshCw,
  ShoppingBasket, Sparkles, Target, TrendingDown, TrendingUp,
} from "lucide-react";
import {
  Bar, BarChart, CartesianGrid, Cell, ReferenceLine, ResponsiveContainer,
  Tooltip, XAxis, YAxis,
} from "recharts";
import type { Dataset } from "../../types";
import { marketingApi } from "./api";
import type {
  DiscountSimulation, GrowthMetric, MarketingFilters, ProductAssociations, ProductGrowth,
} from "./types";
import "./marketing.css";

interface MarketingPageProps {
  datasets: Dataset[];
}

const GROWTH_COLORS: Record<string, string> = {
  Growing: "#269b72",
  Stable: "#6487bd",
  Declining: "#d36c6c",
  "New / non-comparable": "#a08bd8",
};

function formatCurrency(value: number | null | undefined): string {
  if (value === null || value === undefined || !Number.isFinite(value)) return "—";
  return new Intl.NumberFormat("en-IN", {
    style: "currency", currency: "INR", maximumFractionDigits: 0,
  }).format(value);
}

function formatNumber(value: number | null | undefined, digits = 1): string {
  if (value === null || value === undefined || !Number.isFinite(value)) return "—";
  return new Intl.NumberFormat("en-IN", { maximumFractionDigits: digits }).format(value);
}

function formatDate(value: string | null | undefined): string {
  if (!value) return "—";
  return new Date(`${value}T00:00:00`).toLocaleDateString("en-IN", {
    day: "2-digit", month: "short", year: "numeric",
  });
}

function formatPct(value: number | null | undefined): string {
  if (value === null || value === undefined || !Number.isFinite(value)) return "No baseline";
  return `${value > 0 ? "+" : ""}${value.toFixed(1)}%`;
}

export default function MarketingPage({ datasets }: MarketingPageProps) {
  const [datasetId, setDatasetId] = useState(datasets[0]?.id ?? "");
  const [filters, setFilters] = useState<MarketingFilters | null>(null);
  const [startDate, setStartDate] = useState("");
  const [endDate, setEndDate] = useState("");
  const [category, setCategory] = useState("");
  const [metric, setMetric] = useState<GrowthMetric>("revenue");
  const [thresholdPct, setThresholdPct] = useState(10);
  const [growth, setGrowth] = useState<ProductGrowth | null>(null);
  const [discountPct, setDiscountPct] = useState(10);
  const [discountProduct, setDiscountProduct] = useState("");
  const [discount, setDiscount] = useState<DiscountSimulation | null>(null);
  const [associations, setAssociations] = useState<ProductAssociations | null>(null);
  const [minSupport, setMinSupport] = useState(1);
  const [minConfidence, setMinConfidence] = useState(5);
  const [isLoadingFilters, setIsLoadingFilters] = useState(false);
  const [isLoadingGrowth, setIsLoadingGrowth] = useState(false);
  const [isLoadingDiscount, setIsLoadingDiscount] = useState(false);
  const [isLoadingAssociations, setIsLoadingAssociations] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [lastUpdated, setLastUpdated] = useState<Date | null>(null);
  const requestSequence = useRef(0);
  const discountSequence = useRef(0);

  useEffect(() => {
    if (!datasets.length) {
      setDatasetId("");
      setFilters(null);
      setGrowth(null);
      return;
    }
    if (!datasetId || !datasets.some((dataset) => dataset.id === datasetId)) {
      setDatasetId(datasets[0].id);
    }
  }, [datasets, datasetId]);

  useEffect(() => {
    ++requestSequence.current;
    setIsLoadingGrowth(false);
    setLastUpdated(null);
    if (!datasetId) return;
    let cancelled = false;
    setIsLoadingFilters(true);
    setError("");
    setFilters(null);
    setGrowth(null);
    setDiscount(null);
    setAssociations(null);
    marketingApi.filters(datasetId)
      .then((result) => {
        if (cancelled) return;
        setFilters(result);
        // Start with the latest 30 days so the default view usually has a
        // preceding equal-length window available for comparison.
        const defaultEnd = result.date_max ?? "";
        const defaultStartCandidate = defaultEnd
          ? (() => {
              const parsed = new Date(`${defaultEnd}T00:00:00`);
              parsed.setDate(parsed.getDate() - 29);
              const year = parsed.getFullYear();
              const month = String(parsed.getMonth() + 1).padStart(2, "0");
              const day = String(parsed.getDate()).padStart(2, "0");
              return `${year}-${month}-${day}`;
            })()
          : (result.date_min ?? "");
        const defaultStart = result.date_min && defaultStartCandidate < result.date_min
          ? result.date_min
          : defaultStartCandidate;
        setStartDate(defaultStart);
        setEndDate(defaultEnd);
        setCategory("");
        setDiscountProduct(result.products[0]?.product_key ?? "");
      })
      .catch((cause: unknown) => {
        if (!cancelled) setError(cause instanceof Error ? cause.message : "Could not load marketing filters.");
      })
      .finally(() => {
        if (!cancelled) setIsLoadingFilters(false);
      });
    return () => { cancelled = true; };
  }, [datasetId]);

  const loadGrowth = useCallback(async () => {
    if (!datasetId || filters?.dataset_id !== datasetId || !startDate || !endDate) return;
    if (startDate > endDate) {
      ++requestSequence.current;
      setGrowth(null);
      setIsLoadingGrowth(false);
      setError("Start date must be on or before end date.");
      return;
    }
    const sequence = ++requestSequence.current;
    setIsLoadingGrowth(true);
    setError("");
    setNotice("");
    try {
      const result = await marketingApi.growth(datasetId, {
        startDate, endDate, category: category || undefined, metric, thresholdPct,
      });
      if (sequence !== requestSequence.current) return;
      setGrowth(result);
      setLastUpdated(new Date());
    } catch (cause) {
      if (sequence === requestSequence.current) {
        setGrowth(null);
        setError(cause instanceof Error ? cause.message : "Could not calculate product growth.");
      }
    } finally {
      if (sequence === requestSequence.current) setIsLoadingGrowth(false);
    }
  }, [datasetId, filters, startDate, endDate, category, metric, thresholdPct]);

  useEffect(() => {
    if (filters?.dataset_id === datasetId && startDate && endDate) void loadGrowth();
  }, [datasetId, filters, loadGrowth, startDate, endDate]);

  useEffect(() => {
    if (!datasetId) return;
    let cancelled = false;
    setIsLoadingAssociations(true);
    setAssociations(null);
    marketingApi.associations(datasetId, minSupport, minConfidence)
      .then((result) => { if (!cancelled) setAssociations(result); })
      .catch((cause: unknown) => {
        if (!cancelled) setNotice(cause instanceof Error ? cause.message : "Basket analysis unavailable.");
      })
      .finally(() => { if (!cancelled) setIsLoadingAssociations(false); });
    return () => { cancelled = true; };
  }, [datasetId, minSupport, minConfidence]);

  const selectedDataset = datasets.find((item) => item.id === datasetId);
  const productOptions = filters?.products ?? [];
  const selectedProduct = productOptions.find((item) => item.product_key === discountProduct);
  const chartItems = useMemo(() => {
    if (!growth) return [];
    return [...growth.items]
      .filter((item) => item.change_pct !== null)
      .sort((a, b) => Math.abs(b.change_pct ?? 0) - Math.abs(a.change_pct ?? 0))
      .slice(0, 10)
      .map((item) => ({
        product: item.product.length > 22 ? `${item.product.slice(0, 20)}…` : item.product,
        fullProduct: item.product,
        change: item.change_pct ?? 0,
        classification: item.classification,
      }));
  }, [growth]);

  useEffect(() => {
    ++discountSequence.current;
    setDiscount(null);
    setIsLoadingDiscount(false);
    return () => { ++discountSequence.current; };
  }, [datasetId, discountProduct, discountPct, startDate, endDate]);

  const runDiscount = async () => {
    if (!datasetId || !discountProduct || !startDate || !endDate || startDate > endDate) return;
    const sequence = ++discountSequence.current;
    setDiscount(null);
    setIsLoadingDiscount(true);
    setNotice("");
    try {
      const result = await marketingApi.discountSimulation(datasetId, {
        product_key: discountProduct,
        discount_pct: discountPct,
        start_date: startDate,
        end_date: endDate,
      });
      if (sequence === discountSequence.current) setDiscount(result);
    } catch (cause) {
      if (sequence === discountSequence.current) setNotice(cause instanceof Error ? cause.message : "Discount simulation failed.");
    } finally {
      if (sequence === discountSequence.current) setIsLoadingDiscount(false);
    }
  };

  return (
    <div className="marketing-page">
      <section className="page-heading marketing-heading">
        <div>
          <div className="eyebrow"><span className="eyebrow-line" /> PRODUCT INTELLIGENCE <span className="eyebrow-sep">·</span> MODULE 05</div>
          <h1>Turn product signals into <span>growth opportunities.</span></h1>
          <p>Understand product momentum, evaluate discount trade-offs, and discover items purchased together.</p>
        </div>
        <div className="marketing-model-chip">
          <span><Sparkles size={17} /></span>
          <div><strong>Marketing intelligence</strong><small>Rule-based analysis from sales history</small></div>
        </div>
      </section>

      {error && <div className="marketing-alert error"><AlertCircle size={17} /><span>{error}</span><button type="button" onClick={() => setError("")}>Dismiss</button></div>}
      {notice && <div className="marketing-alert info"><CircleHelp size={17} /><span>{notice}</span><button type="button" onClick={() => setNotice("")}>Dismiss</button></div>}

      <section className="marketing-toolbar">
        <div className="marketing-filter-label"><BarChart3 size={15} /> ANALYSIS FILTERS</div>
        <label><span>DATASET</span>
          <select value={datasetId} onChange={(event) => setDatasetId(event.target.value)}>
            {datasets.map((dataset) => <option key={dataset.id} value={dataset.id}>{dataset.name}</option>)}
          </select>
        </label>
        <label><span>FROM</span><input type="date" value={startDate} min={filters?.date_min ?? undefined} max={endDate || filters?.date_max || undefined} onChange={(event) => setStartDate(event.target.value)} /></label>
        <label><span>TO</span><input type="date" value={endDate} min={startDate || filters?.date_min || undefined} max={filters?.date_max ?? undefined} onChange={(event) => setEndDate(event.target.value)} /></label>
        <label><span>CATEGORY</span>
          <select value={category} onChange={(event) => setCategory(event.target.value)}>
            <option value="">All categories</option>
            {(filters?.categories ?? []).map((item) => <option key={item} value={item}>{item}</option>)}
          </select>
        </label>
        <button className="marketing-apply" type="button" onClick={() => void loadGrowth()} disabled={!filters || isLoadingGrowth}>
          {isLoadingGrowth ? <Loader2 size={14} className="spin" /> : <RefreshCw size={14} />} Apply
        </button>
      </section>

      <div className="marketing-context">
        <span><i /> LIVE FROM POSTGRESQL</span>
        <strong>{selectedDataset?.name ?? "No dataset selected"}</strong>
        <b>/</b>
        <span>{startDate && endDate ? `${formatDate(startDate)} – ${formatDate(endDate)}` : "Choose a date range"}</span>
        <em>{isLoadingGrowth ? "Updating — previous results shown" : lastUpdated ? `Updated ${lastUpdated.toLocaleTimeString("en-IN", { hour: "2-digit", minute: "2-digit" })}` : "Waiting for data"}</em>
      </div>

      {isLoadingFilters ? (
        <div className="marketing-loading"><Loader2 size={22} className="spin" /> Loading product intelligence filters…</div>
      ) : !datasets.length ? (
        <div className="marketing-empty"><Boxes size={24} /><strong>No datasets available</strong><span>Import a retail CSV in Data Management first.</span></div>
      ) : growth && growth.dataset_id === datasetId ? (
        <>
          <section className="marketing-summary-grid">
            <SummaryCard icon={<TrendingUp size={18} />} tone="green" label="GROWING PRODUCTS" value={formatNumber(growth.growing_count, 0)} helper={`Above +${growth.threshold_pct}% threshold`} />
            <SummaryCard icon={<TrendingDown size={18} />} tone="red" label="DECLINING PRODUCTS" value={formatNumber(growth.declining_count, 0)} helper={`Below −${growth.threshold_pct}% threshold`} />
            <SummaryCard icon={<Boxes size={18} />} tone="blue" label="STABLE PRODUCTS" value={formatNumber(growth.stable_count, 0)} helper="Within the growth band" />
            <SummaryCard icon={<BadgePercent size={18} />} tone="purple" label="NEW / NO BASELINE" value={formatNumber(growth.new_count, 0)} helper="No prior-period sales baseline" />
          </section>

          <section className="marketing-overview-grid">
            <div className="marketing-panel">
              <div className="marketing-panel-heading">
                <div><div className="marketing-kicker">PRODUCT MOMENTUM</div><h2>Growth by product</h2><p>{growth.metric === "revenue" ? "Revenue" : "Units sold"} · Current period vs equal-length previous period</p></div>
                <div className="marketing-chart-icon"><TrendingUp size={18} /></div>
              </div>
              <div className="marketing-chart-range">
                <span>Current: {formatDate(growth.current_date_from)} – {formatDate(growth.current_date_to)}</span>
                <span>Previous: {formatDate(growth.comparison_date_from)} – {formatDate(growth.comparison_date_to)}</span>
              </div>
              {chartItems.length ? (
                <div className="marketing-growth-chart">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={chartItems} layout="vertical" margin={{ top: 8, right: 22, left: 8, bottom: 4 }}>
                      <CartesianGrid stroke="#edf0f5" horizontal={false} />
                      <ReferenceLine x={0} stroke="#c9cfda" />
                      <XAxis type="number" tickFormatter={(value: number) => `${value}%`} tick={{ fill: "#8f9aad", fontSize: 9 }} axisLine={false} tickLine={false} />
                      <YAxis type="category" dataKey="product" width={112} tick={{ fill: "#647189", fontSize: 9 }} axisLine={false} tickLine={false} />
                      <Tooltip formatter={(value) => [`${formatNumber(Number(value), 1)}%`, "Growth"]} labelFormatter={(_, payload) => payload?.[0]?.payload?.fullProduct ?? ""} />
                      <Bar dataKey="change" radius={[0, 5, 5, 0]} maxBarSize={22}>
                        {chartItems.map((item) => <Cell key={item.fullProduct} fill={GROWTH_COLORS[item.classification] ?? "#64748b"} />)}
                      </Bar>
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              ) : (
                <div className="marketing-chart-empty"><BarChart3 size={22} /><span>No comparable product baseline is available for this period.</span></div>
              )}
            </div>

            <div className="marketing-panel growth-mix-panel">
              <div className="marketing-panel-heading">
                <div><div className="marketing-kicker">PERIOD PERFORMANCE</div><h2>Overall movement</h2><p>Selected metric across the filtered dataset</p></div>
                <div className="marketing-chart-icon"><ActivityIcon /></div>
              </div>
              <div className="growth-total-block">
                <span>CURRENT PERIOD</span>
                <strong>{growth.metric === "revenue" ? formatCurrency(growth.current_total) : `${formatNumber(growth.current_total)} units`}</strong>
                <div className={`growth-change ${growth.overall_change_pct === null ? "neutral" : growth.overall_change_pct >= 0 ? "positive" : "negative"}`}>
                  {growth.overall_change_pct === null ? "No previous-period baseline" : `${formatPct(growth.overall_change_pct)} vs previous period`}
                </div>
              </div>
              <div className="growth-period-compare">
                <div><span>PREVIOUS PERIOD</span><strong>{growth.metric === "revenue" ? formatCurrency(growth.previous_total) : `${formatNumber(growth.previous_total)} units`}</strong></div>
                <div><span>COMPARISON WINDOW</span><strong>{formatDate(growth.comparison_date_from)} – {formatDate(growth.comparison_date_to)}</strong></div>
              </div>
              <div className="growth-threshold-control">
                <label htmlFor="growth-threshold">Classification threshold</label>
                <div><input id="growth-threshold" type="range" min="0" max="50" step="5" value={thresholdPct} onChange={(event) => setThresholdPct(Number(event.target.value))} /><strong>±{thresholdPct}%</strong></div>
              </div>
              <div className="growth-metric-toggle">
                <button type="button" className={metric === "revenue" ? "selected" : ""} onClick={() => setMetric("revenue")}>Revenue growth</button>
                <button type="button" className={metric === "units_sold" ? "selected" : ""} onClick={() => setMetric("units_sold")}>Unit growth</button>
              </div>
            </div>
          </section>

          <section className="marketing-panel marketing-products-panel">
            <div className="marketing-panel-heading">
              <div><div className="marketing-kicker">PRODUCT SCORECARD</div><h2>Product growth breakdown</h2><p>Every classification is calculated from the selected equal-length comparison windows.</p></div>
              <span className="marketing-record-count">{growth.items.length} products</span>
            </div>
            <div className="marketing-table-wrap">
              <table className="marketing-table">
                <thead><tr><th>PRODUCT</th><th>CATEGORY</th><th>CURRENT</th><th>PREVIOUS</th><th>CHANGE</th><th>STATUS</th></tr></thead>
                <tbody>
                  {growth.items.map((item) => (
                    <tr key={item.product_key}>
                      <td><strong>{item.product}</strong><small>{item.product_key}</small></td>
                      <td>{item.category}</td>
                      <td>{growth.metric === "revenue" ? formatCurrency(item.current_value) : formatNumber(item.current_value)}</td>
                      <td>{growth.metric === "revenue" ? formatCurrency(item.previous_value) : formatNumber(item.previous_value)}</td>
                      <td className={item.change_pct === null ? "muted-growth" : item.change_pct >= 0 ? "positive-growth" : "negative-growth"}>{formatPct(item.change_pct)}</td>
                      <td><span className={`growth-status ${statusClass(item.classification)}`}>{item.classification}</span></td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </section>

          <section className="marketing-lower-grid">
            <div className="marketing-panel discount-panel">
              <div className="marketing-panel-heading">
                <div><div className="marketing-kicker">PRICING WHAT-IF</div><h2>Discount impact simulator</h2><p>Estimate the financial effect of a price reduction at unchanged sales volume.</p></div>
                <div className="marketing-chart-icon"><BadgePercent size={18} /></div>
              </div>
              <div className="discount-controls">
                <label><span>PRODUCT</span>
                  <select value={discountProduct} onChange={(event) => { setDiscountProduct(event.target.value); setDiscount(null); }}>
                    {productOptions.map((item) => <option key={item.product_key} value={item.product_key}>{item.product}</option>)}
                  </select>
                </label>
                <div className="discount-slider-label"><span>PROPOSED DISCOUNT</span><strong>{discountPct}%</strong></div>
                <input className="discount-range" type="range" min="0" max="60" step="1" value={discountPct} onChange={(event) => setDiscountPct(Number(event.target.value))} />
                <button className="marketing-primary" type="button" onClick={() => void runDiscount()} disabled={!discountProduct || isLoadingDiscount}>
                  {isLoadingDiscount ? <Loader2 size={14} className="spin" /> : <Target size={14} />} Run simulation
                </button>
              </div>
              {selectedProduct && <div className="discount-selection-note">Selected SKU: <strong>{selectedProduct.product_key}</strong></div>}
              {discount && discount.dataset_id === datasetId && discount.product_key === discountProduct && discount.discount_pct === discountPct && discount.date_from === startDate && discount.date_to === endDate && (
                <div className="discount-results">
                  <div className="discount-result-grid">
                    <div><span>AVERAGE SELLING PRICE</span><strong>{formatCurrency(discount.average_selling_price)}</strong></div>
                    <div><span>DISCOUNTED PRICE</span><strong>{formatCurrency(discount.discounted_unit_price)}</strong></div>
                    <div><span>REVENUE AT SAME VOLUME</span><strong>{formatCurrency(discount.discounted_revenue_same_volume)}</strong></div>
                    <div><span>PROJECTED GROSS PROFIT</span><strong>{formatCurrency(discount.projected_gross_profit_same_volume)}</strong></div>
                  </div>
                  {discount.unit_cost_available ? (
                    <div className={`break-even-note ${discount.break_even_possible ? "available" : "unavailable"}`}>
                      {discount.break_even_possible
                        ? `You would need approximately ${formatNumber(discount.break_even_volume_units, 1)} units (${formatPct(discount.required_volume_uplift_pct)} volume uplift) to maintain baseline gross profit.`
                        : "Break-even volume cannot be calculated: discounted unit margin is non-positive or baseline gross profit is unavailable."}
                    </div>
                  ) : (
                    <div className="break-even-note unavailable">Unit Cost is incomplete. Revenue can be simulated, but gross profit and break-even volume are unavailable.</div>
                  )}
                  {discount.warnings.map((warning) => <p className="discount-warning" key={warning}><CircleHelp size={13} />{warning}</p>)}
                </div>
              )}
            </div>

            <div className="marketing-panel basket-panel">
              <div className="marketing-panel-heading">
                <div><div className="marketing-kicker">MARKET BASKET ANALYSIS</div><h2>Products purchased together</h2><p>Association rules across the entire dataset, independent of the selected date and category filters.</p></div>
                <div className="marketing-chart-icon"><ShoppingBasket size={18} /></div>
              </div>
              <div className="basket-controls">
                <label><span>MINIMUM SUPPORT</span><select value={minSupport} onChange={(event) => setMinSupport(Number(event.target.value))}><option value={0}>0%</option><option value={1}>1%</option><option value={2}>2%</option><option value={5}>5%</option><option value={10}>10%</option></select></label>
                <label><span>MINIMUM CONFIDENCE</span><select value={minConfidence} onChange={(event) => setMinConfidence(Number(event.target.value))}><option value={0}>0%</option><option value={5}>5%</option><option value={10}>10%</option><option value={20}>20%</option><option value={50}>50%</option></select></label>
              </div>
              <p className="basket-metric-help">Support measures how often a pair appears in all identified baskets. Lift above 1 indicates positive co-occurrence relative to independence.</p>
              {isLoadingAssociations ? (
                <div className="marketing-chart-empty"><Loader2 size={18} className="spin" /><span>Analyzing transaction baskets…</span></div>
              ) : associations?.available ? (
                <>
                  <div className="basket-summary">{formatNumber(associations.identified_basket_count, 0)} identified baskets · {associations.product_count_in_baskets} products in baskets</div>
                  {associations.pairs.length ? (
                    <div className="association-list">
                      {associations.pairs.slice(0, 5).map((pair) => (
                        <div className="association-row" key={`${pair.product_a_key}-${pair.product_b_key}`}>
                          <div className="association-products"><strong>{pair.product_a}</strong><span>+</span><strong>{pair.product_b}</strong></div>
                          <div className="association-meta"><span>{pair.support_pct.toFixed(1)}% support</span><span>{pair.confidence_a_to_b_pct.toFixed(1)}% confidence</span><b>{pair.lift.toFixed(2)}× lift</b></div>
                          <span className={`association-strength ${pair.strength.toLowerCase()}`}>{pair.strength}</span>
                        </div>
                      ))}
                    </div>
                  ) : (
                    <div className="basket-empty"><ShoppingBasket size={20} /><span>{associations.note ?? "No qualifying product pairs found."}</span></div>
                  )}
                </>
              ) : (
                <div className="basket-empty"><AlertCircle size={20} /><span>{associations?.note ?? "Basket analysis is unavailable for this dataset."}</span></div>
              )}
            </div>
          </section>
        </>
      ) : (
        <div className="marketing-loading">{error ? "Analysis unavailable. Check the error above and retry." : <><Loader2 size={22} className="spin" /> Preparing product growth analysis…</>}</div>
      )}

      <footer className="marketing-footer">
        <span>StockSense · Product Growth v1.0</span>
        <span><CircleHelp size={13} /> Growth labels are descriptive comparisons, not proof of a marketing cause.</span>
      </footer>
    </div>
  );
}

function SummaryCard({ icon, tone, label, value, helper }: {
  icon: ReactNode; tone: string; label: string; value: string; helper: string;
}) {
  return (
    <div className="marketing-summary-card">
      <div className={`marketing-summary-icon ${tone}`}>{icon}</div>
      <span>{label}</span>
      <strong>{value}</strong>
      <small>{helper}</small>
    </div>
  );
}

function statusClass(value: string): string {
  if (value === "Growing") return "growing";
  if (value === "Declining") return "declining";
  if (value === "Stable") return "stable";
  return "new";
}

function ActivityIcon() {
  return <BarChart3 size={18} />;
}
