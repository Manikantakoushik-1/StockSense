import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import type { ReactNode } from "react";
import {
  AlertTriangle, Activity, BrainCircuit, CalendarDays,
  CheckCircle2, Clock3, Database, Gauge, Loader2, RefreshCw, Sparkles,
  TrendingUp, Waves,
} from "lucide-react";
import {
  CartesianGrid, Legend, Line, LineChart, ResponsiveContainer,
  Tooltip, XAxis, YAxis,
} from "recharts";
import type { Dataset } from "../../types";
import { forecastingApi } from "./api";
import type { ForecastProduct, ForecastResponse } from "./types";
import "./forecasting.css";

interface ForecastPageProps {
  datasets: Dataset[];
}

const numberFormat = new Intl.NumberFormat("en-IN", { maximumFractionDigits: 1 });

function formatDate(value: string, compact = false): string {
  const date = new Date(`${value}T00:00:00`);
  if (Number.isNaN(date.getTime())) return value;
  return date.toLocaleDateString("en-IN", compact
    ? { day: "2-digit", month: "short" }
    : { day: "2-digit", month: "short", year: "numeric" });
}

function formatDemand(value: number | null | undefined): string {
  return value === null || value === undefined || !Number.isFinite(value)
    ? "—"
    : `${numberFormat.format(value)} units`;
}

function ForecastPage({ datasets }: ForecastPageProps) {
  const [datasetId, setDatasetId] = useState(datasets[0]?.id ?? "");
  const [products, setProducts] = useState<ForecastProduct[]>([]);
  const [productsDatasetId, setProductsDatasetId] = useState("");
  const [product, setProduct] = useState("");
  const [horizon, setHorizon] = useState(7);
  const [forecast, setForecast] = useState<ForecastResponse | null>(null);
  const [isLoadingProducts, setIsLoadingProducts] = useState(false);
  const [isLoadingForecast, setIsLoadingForecast] = useState(false);
  const [error, setError] = useState("");
  const requestSequence = useRef(0);
  const forecastAbort = useRef<AbortController | null>(null);
  const [jobState, setJobState] = useState("");

  useEffect(() => {
    if (!datasets.length) {
      setDatasetId("");
      setProducts([]);
      setProductsDatasetId("");
      setProduct("");
      setForecast(null);
      return;
    }
    if (!datasetId || !datasets.some((dataset) => dataset.id === datasetId)) {
      setDatasetId(datasets[0].id);
    }
  }, [datasets, datasetId]);

  const selectedDataset = useMemo(
    () => datasets.find((dataset) => dataset.id === datasetId) ?? null,
    [datasets, datasetId],
  );
  const eligibleProducts = useMemo(
    () => products.filter((item) => item.eligible),
    [products],
  );
  const selectedProduct = useMemo(
    () => products.find((item) => item.product === product) ?? null,
    [products, product],
  );

  useEffect(() => {
    if (!datasetId) return;
    let cancelled = false;
    setIsLoadingProducts(true);
    setProducts([]);
    setProductsDatasetId("");
    setProduct("");
    setForecast(null);
    setError("");
    forecastingApi.products(datasetId)
      .then((result) => {
        if (cancelled) return;
        setProducts(result.products);
        setProductsDatasetId(datasetId);
        const firstEligible = result.products.find((item) => item.eligible);
        setProduct(firstEligible?.product ?? result.products[0]?.product ?? "");
      })
      .catch((requestError: unknown) => {
        if (!cancelled) setError(requestError instanceof Error ? requestError.message : "Unable to load forecast products.");
      })
      .finally(() => {
        if (!cancelled) setIsLoadingProducts(false);
      });
    return () => { cancelled = true; };
  }, [datasetId]);

  const loadForecast = useCallback(async (
    id: string,
    selectedProductName: string,
    horizonDays: number,
  ) => {
    if (!id || !selectedProductName) return;
    forecastAbort.current?.abort();
    const controller = new AbortController();
    forecastAbort.current = controller;
    const sequence = ++requestSequence.current;
    setJobState("queued");
    setIsLoadingForecast(true);
    setForecast(null);
    setError("");
    try {
      const result = await forecastingApi.forecast(id, selectedProductName, horizonDays, controller.signal, state => { if (sequence === requestSequence.current) setJobState(state); });
      if (sequence === requestSequence.current) setForecast(result);
    } catch (requestError) {
      if (sequence === requestSequence.current) {
        setForecast(null);
        setError(requestError instanceof Error ? requestError.message : "Unable to generate forecast.");
      }
    } finally {
      if (sequence === requestSequence.current) setIsLoadingForecast(false);
    }
  }, []);

  useEffect(() => {
    if (!datasetId || productsDatasetId !== datasetId || !product || !selectedProduct?.eligible) {
      setForecast(null);
      return;
    }
    void loadForecast(datasetId, product, horizon);
    return () => { requestSequence.current += 1; forecastAbort.current?.abort(); };
  }, [datasetId, productsDatasetId, product, horizon, selectedProduct, loadForecast]);

  const futureTotal = forecast?.future.reduce((sum, item) => sum + item.predicted_demand, 0) ?? null;
  const holdoutChartData = useMemo(() => forecast?.holdout.map((point) => ({
    ...point,
    label: formatDate(point.date, true),
  })) ?? [], [forecast]);
  const futureChartData = useMemo(() => forecast?.future.map((point) => ({
    date: point.date,
    label: formatDate(point.date, true),
    predicted_demand: point.predicted_demand,
  })) ?? [], [forecast]);

  if (!datasets.length) {
    return (
      <section className="forecast-empty-state">
        <div className="forecast-empty-icon"><Database size={25} /></div>
        <div className="forecast-eyebrow">MODULE 03 · DEMAND FORECASTING</div>
        <h1>Predict demand with <span>historical context.</span></h1>
        <p>Import a retail dataset in Data Management before generating a product forecast.</p>
      </section>
    );
  }

  return (
    <div className="forecast-page">
      <section className="forecast-heading">
        <div>
          <div className="forecast-eyebrow"><span /> PREDICTIVE INTELLIGENCE <i>·</i> MODULE 03</div>
          <h1>See demand <span>before it happens.</span></h1>
          <p>Model product-level demand, evaluate historical predictions, and estimate future daily units.</p>
        </div>
        <div className="forecast-model-badge"><BrainCircuit size={17} /><span><strong>Random Forest</strong><small>Supervised regression model</small></span></div>
      </section>

      <section className="forecast-control-panel">
        <div className="forecast-control-title"><div><div className="forecast-kicker">FORECAST CONFIGURATION</div><h2>Choose your prediction target</h2></div><span className="forecast-live"><i /> LIVE DATA FROM POSTGRESQL</span></div>
        <div className="forecast-controls">
          <label className="forecast-field dataset-control"><span>DATASET</span>
            <select value={datasetId} onChange={(event) => setDatasetId(event.target.value)}>
              {datasets.map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}
            </select>
          </label>
          <label className="forecast-field product-control"><span>PRODUCT</span>
            <select value={product} onChange={(event) => setProduct(event.target.value)} disabled={isLoadingProducts || products.length === 0}>
              {products.map((item) => <option key={item.product} value={item.product} disabled={!item.eligible}>
                {item.product}{item.eligible ? "" : " — insufficient history"}
              </option>)}
            </select>
          </label>
          <div className="forecast-field horizon-control"><span>FORECAST HORIZON</span>
            <div className="horizon-switch">
              {[7, 14, 30].map((days) => <button type="button" key={days} className={horizon === days ? "selected" : ""} onClick={() => setHorizon(days)}>{days} days</button>)}
            </div>
          </div>
          <button className="forecast-refresh-button" type="button" disabled={!selectedProduct?.eligible || isLoadingForecast} onClick={() => void loadForecast(datasetId, product, horizon)}>
            {isLoadingForecast ? <Loader2 size={15} className="forecast-spin" /> : <RefreshCw size={15} />} Generate
          </button>
        </div>
        {selectedDataset && <div className="forecast-dataset-context"><Database size={13} /> Using all available history from <strong>{selectedDataset.name}</strong>. Analytics date filters do not truncate the training history.</div>}
      </section>

      {isLoadingForecast && <div className="forecast-alert"><Clock3 size={17} /><div><strong>Background forecast: {jobState}</strong><span>Worker processes the job independently. Changing filters stops polling, not the submitted job.</span></div></div>}
      {error && <div className="forecast-alert error"><AlertTriangle size={17} /><div><strong>Forecast could not be generated</strong><span>{error}</span></div></div>}
      {isLoadingProducts && <div className="forecast-loading"><Loader2 size={22} className="forecast-spin" /><strong>Inspecting product history…</strong><span>Checking daily sales coverage and model eligibility.</span></div>}
      {!isLoadingProducts && products.length > 0 && eligibleProducts.length === 0 && (
        <div className="forecast-alert warning"><AlertTriangle size={18} /><div><strong>More historical data is required</strong><span>Forecasting requires at least 60 calendar days and 12 days with recorded sales for a product. Import a longer sales history.</span></div></div>
      )}
      {!isLoadingProducts && selectedProduct && !selectedProduct.eligible && (
        <div className="forecast-alert warning"><AlertTriangle size={18} /><div><strong>{selectedProduct.product} is not forecast-ready</strong><span>{selectedProduct.eligibility_message}</span></div></div>
      )}

      {forecast && (
        <>
          <div className="forecast-context-line"><span><i /> MODEL EVALUATED</span><strong>{forecast.product}</strong><b>/</b><span>{formatDate(forecast.coverage.first_sale_date)} – {formatDate(forecast.coverage.last_sale_date)}</span><em>Computed {new Date(forecast.computed_at).toLocaleTimeString("en-IN", { hour: "2-digit", minute: "2-digit" })}</em></div>

          <section className="forecast-metric-grid">
            <ForecastMetric icon={<Gauge size={18} />} label="MODEL MAE" value={formatDemand(forecast.evaluation.model_mae)} note="Average absolute holdout error" tone="purple" />
            <ForecastMetric icon={<Activity size={18} />} label="MODEL RMSE" value={formatDemand(forecast.evaluation.model_rmse)} note="Penalizes larger prediction errors" tone="blue" />
            <ForecastMetric icon={<Waves size={18} />} label="7-DAY BASELINE MAE" value={formatDemand(forecast.evaluation.baseline_mae)} note="Seasonal naive benchmark" tone="amber" />
            <ForecastMetric icon={<TrendingUp size={18} />} label={`NEXT ${horizon}-DAY DEMAND`} value={formatDemand(futureTotal)} note="Sum of recursive daily forecasts" tone="green" />
          </section>

          {forecast.warnings.map((warning) => <div className="forecast-alert warning" key={warning}><AlertTriangle size={17} /><div><strong>Forecast quality notice</strong><span>{warning}</span></div></div>)}

          <section className="forecast-chart-grid">
            <div className="forecast-card holdout-card">
              <div className="forecast-card-heading"><div><div className="forecast-kicker">MODEL VALIDATION</div><h2>Actual vs predicted demand</h2><p>Chronological holdout · Last 20% of feature-ready dates</p></div><span className="chart-period-tag">{forecast.evaluation.testing_observations} TEST DAYS</span></div>
              <div className="forecast-chart holdout-chart">
                <ResponsiveContainer width="100%" height="100%">
                  <LineChart data={holdoutChartData} margin={{ top: 12, right: 10, left: -14, bottom: 2 }}>
                    <CartesianGrid stroke="#edf0f5" strokeDasharray="3 4" vertical={false} />
                    <XAxis dataKey="label" tick={{ fill: "#8994a5", fontSize: 9 }} axisLine={false} tickLine={false} minTickGap={22} />
                    <YAxis tick={{ fill: "#8994a5", fontSize: 9 }} axisLine={false} tickLine={false} allowDecimals={false} />
                    <Tooltip content={<ForecastTooltip />} />
                    <Legend wrapperStyle={{ fontSize: 9, color: "#788398", paddingTop: 8 }} />
                    <Line type="monotone" dataKey="actual_demand" name="Actual" stroke="#24324a" strokeWidth={2.2} dot={{ r: 2.5, fill: "#24324a" }} activeDot={{ r: 4 }} />
                    <Line type="monotone" dataKey="model_prediction" name="Random Forest" stroke="#6a5ee4" strokeWidth={2.3} dot={false} />
                    <Line type="monotone" dataKey="seasonal_naive_prediction" name="7-day baseline" stroke="#d89a42" strokeWidth={1.7} strokeDasharray="5 4" dot={false} />
                  </LineChart>
                </ResponsiveContainer>
              </div>
              <div className={`baseline-verdict ${forecast.evaluation.model_beats_baseline ? "better" : "caution"}`}>
                {forecast.evaluation.model_beats_baseline ? <CheckCircle2 size={15} /> : <AlertTriangle size={15} />}
                <span>{forecast.evaluation.model_beats_baseline ? "Random Forest achieved lower MAE than the seasonal-naive baseline on this holdout." : "The seasonal-naive baseline performed as well as or better than Random Forest on this holdout."}</span>
              </div>
            </div>

            <div className="forecast-card future-card">
              <div className="forecast-card-heading"><div><div className="forecast-kicker">FORWARD ESTIMATE</div><h2>Future demand outlook</h2><p>Recursive daily forecast · {horizon} days ahead</p></div><span className="future-icon"><Sparkles size={17} /></span></div>
              <div className="forecast-chart future-chart">
                <ResponsiveContainer width="100%" height="100%">
                  <LineChart data={futureChartData} margin={{ top: 14, right: 10, left: -14, bottom: 2 }}>
                    <CartesianGrid stroke="#edf0f5" strokeDasharray="3 4" vertical={false} />
                    <XAxis dataKey="label" tick={{ fill: "#8994a5", fontSize: 9 }} axisLine={false} tickLine={false} minTickGap={20} />
                    <YAxis tick={{ fill: "#8994a5", fontSize: 9 }} axisLine={false} tickLine={false} allowDecimals={false} />
                    <Tooltip content={<ForecastTooltip />} />
                    <Line type="monotone" dataKey="predicted_demand" name="Forecast demand" stroke="#249b7b" strokeWidth={2.6} dot={{ r: 3, fill: "#249b7b", stroke: "#fff", strokeWidth: 2 }} activeDot={{ r: 5 }} />
                  </LineChart>
                </ResponsiveContainer>
              </div>
              <div className="future-total-row"><span>Total expected units</span><strong>{formatDemand(futureTotal)}</strong></div>
              <div className="future-table">
                {forecast.future.slice(0, 5).map((point) => <div key={point.date}><span>{formatDate(point.date)}</span><strong>{formatDemand(point.predicted_demand)}</strong></div>)}
                {forecast.future.length > 5 && <small>+ {forecast.future.length - 5} more forecast days</small>}
              </div>
            </div>
          </section>

          <section className="forecast-detail-grid">
            <div className="forecast-card coverage-card">
              <div className="forecast-card-heading"><div><div className="forecast-kicker">HISTORY QUALITY</div><h2>Training data coverage</h2><p>Coverage before lag feature generation</p></div><CalendarDays size={18} className="detail-heading-icon" /></div>
              <div className="coverage-stats">
                <div><span>Calendar days</span><strong>{numberFormat.format(forecast.coverage.calendar_days)}</strong></div>
                <div><span>Days with sales</span><strong>{numberFormat.format(forecast.coverage.sales_days)}</strong></div>
                <div><span>Zero-filled days</span><strong>{numberFormat.format(forecast.coverage.zero_filled_days)}</strong></div>
                <div><span>Sales-day coverage</span><strong>{forecast.coverage.sales_day_coverage_pct.toFixed(1)}%</strong></div>
              </div>
              <div className="coverage-bar"><span style={{ width: `${Math.min(100, forecast.coverage.sales_day_coverage_pct)}%` }} /></div>
              <div className="coverage-foot"><Clock3 size={14} /><span>Training rows: {forecast.evaluation.training_observations.toLocaleString("en-IN")} · Holdout rows: {forecast.evaluation.testing_observations.toLocaleString("en-IN")}</span></div>
            </div>

            <div className="forecast-card importance-card">
              <div className="forecast-card-heading"><div><div className="forecast-kicker">MODEL EXPLAINABILITY</div><h2>Feature importance</h2><p>Relative contribution to Random Forest splits</p></div><BrainCircuit size={18} className="detail-heading-icon" /></div>
              <div className="importance-list">
                {forecast.feature_importance.slice(0, 6).map((item) => <div className="importance-row" key={item.feature}><div><span>{item.feature.replaceAll("_", " ")}</span><strong>{(item.importance * 100).toFixed(1)}%</strong></div><div className="importance-track"><i style={{ width: `${Math.max(2, item.importance * 100)}%` }} /></div></div>)}
              </div>
            </div>
          </section>

          <div className="forecast-method-note"><AlertTriangle size={15} /><span><strong>Evaluation note:</strong> Holdout metrics are rolling one-step-ahead estimates using actual prior-day history. Future multi-day predictions are recursive, so earlier forecast values feed later forecasts. Missing dates within the observed product range are treated as zero demand.</span></div>
          <div className="forecast-footer"><span>StockSense · Demand Forecasting v1.0</span><span>Model: scikit-learn {forecast.model_version} · Random state 42</span></div>
        </>
      )}
      {isLoadingForecast && <div className="forecast-loading"><Loader2 size={22} className="forecast-spin" /><strong>Training Random Forest model…</strong><span>Building demand features, evaluating the holdout and generating future estimates.</span></div>}
      {!isLoadingProducts && !isLoadingForecast && !forecast && !error && selectedProduct?.eligible && (
        <div className="forecast-loading"><Activity size={22} /><strong>Preparing product forecast…</strong><span>The selected product is eligible for model training.</span></div>
      )}
    </div>
  );
}

function ForecastMetric({ icon, label, value, note, tone }: {
  icon: ReactNode; label: string; value: string; note: string; tone: string;
}) {
  return <div className="forecast-metric-card"><div className="forecast-metric-top"><span className={`forecast-metric-icon ${tone}`}>{icon}</span></div><div className="forecast-metric-label">{label}</div><div className="forecast-metric-value">{value}</div><div className="forecast-metric-note">{note}</div></div>;
}

function ForecastTooltip({ active, payload, label }: {
  active?: boolean; payload?: Array<{ name?: string; value?: number; color?: string }>; label?: string;
}) {
  if (!active || !payload?.length) return null;
  return <div className="forecast-chart-tooltip"><span>{label}</span>{payload.map((item) => <div key={item.name}><i style={{ background: item.color }} /><small>{item.name}</small><strong>{formatDemand(Number(item.value ?? 0))}</strong></div>)}</div>;
}

export default ForecastPage;
