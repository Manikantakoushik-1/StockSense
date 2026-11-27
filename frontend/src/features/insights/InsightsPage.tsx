import { useEffect, useMemo, useState } from 'react';
import { Activity, AlertCircle, ArrowDownToLine, BarChart3, CheckCircle2, ClipboardList, Database, Loader2, RefreshCw, ShieldCheck, Sparkles, TrendingUp } from 'lucide-react';
import type { Dataset } from '../../types';
import { downloadInsights, getInsights } from './api';
import type { Area, InsightsReport, Priority } from './types';
import './insights.css';

const money = (n: number | null | undefined) => n == null ? '—' : new Intl.NumberFormat('en-IN', { style: 'currency', currency: 'INR', maximumFractionDigits: 0 }).format(n);
const num = (n: number | null | undefined) => n == null ? '—' : new Intl.NumberFormat('en-IN', { maximumFractionDigits: 2 }).format(n);
const pct = (n: number | null | undefined) => n == null ? '—' : `${n > 0 ? '+' : ''}${num(n)}%`;
const areas: Area[] = ['Sales', 'Inventory', 'Forecast', 'Marketing', 'Data quality'];
const priorities: Priority[] = ['High', 'Medium', 'Low'];

export default function InsightsPage({ datasets }: { datasets: Dataset[] }) {
  const [selectedId, setSelectedId] = useState(datasets[0]?.id ?? '');
  const datasetId = datasets.some(d => d.id === selectedId) ? selectedId : datasets[0]?.id ?? '';
  const [days, setDays] = useState(30);
  const [forecasts, setForecasts] = useState(true);
  const [revision, setRevision] = useState(0);
  const [result, setResult] = useState<{ key: string; report: InsightsReport } | null>(null);
  const [failure, setFailure] = useState<{ key: string; message: string } | null>(null);
  const [priority, setPriority] = useState<Priority | 'All'>('All');
  const [area, setArea] = useState<Area | 'All'>('All');
  const [page, setPage] = useState(1);
  const [productLimit, setProductLimit] = useState(10);
  const requestKey = `${datasetId}:${days}:${forecasts}:${revision}`;
  const report = result?.key === requestKey ? result.report : null;
  const error = failure?.key === requestKey ? failure.message : '';
  const loading = Boolean(datasetId && !report && !error);

  useEffect(() => {
    if (!datasetId) return;
    const controller = new AbortController();
    getInsights(datasetId, days, forecasts, controller.signal)
      .then(value => { if (!controller.signal.aborted) setResult({ key: requestKey, report: value }); })
      .catch((cause: unknown) => {
        if (!controller.signal.aborted) setFailure({ key: requestKey, message: cause instanceof Error ? cause.message : 'Unable to load business insights.' });
      });
    return () => controller.abort();
  }, [datasetId, days, forecasts, requestKey]);

  const visible = useMemo(() => (report?.recommendations ?? []).filter(r => (priority === 'All' || r.priority === priority) && (area === 'All' || r.area === area)), [report, priority, area]);
  const pageCount = Math.max(1, Math.ceil(visible.length / 8));
  const currentPage = Math.min(page, pageCount);
  const changeDataset = (id: string) => { setSelectedId(id); setPage(1); setProductLimit(10); setRevision(v => v+1); };

  return <div className="insights-page">
    <section className="page-heading insights-heading">
      <div><div className="eyebrow"><span className="eyebrow-line" /> DECISION SUPPORT <span className="eyebrow-sep">·</span> MODULE 06</div>
        <h1>Know what needs <span>your attention.</span></h1><p>Connect sales, inventory, demand forecasts and marketing evidence into a prioritized action plan.</p></div>
      <div className="insights-chip"><ShieldCheck size={19} /><div><strong>Explainable intelligence</strong><small>Rule-based · human review required</small></div></div>
    </section>
    <section className="insights-toolbar">
      <label><span>DATASET</span><select value={datasetId} onChange={e => changeDataset(e.target.value)} disabled={!datasets.length}>{datasets.map(d => <option key={d.id} value={d.id}>{d.name}</option>)}</select></label>
      <label><span>HISTORICAL WINDOW</span><select value={days} onChange={e => { setDays(Number(e.target.value)); setPage(1); setRevision(v => v+1); }}><option value={7}>Last 7 days</option><option value={14}>Last 14 days</option><option value={30}>Last 30 days</option><option value={90}>Last 90 days</option></select></label>
      <label className="insights-check"><input type="checkbox" checked={forecasts} onChange={e => { setForecasts(e.target.checked); setRevision(v => v+1); }} /><span>Screen 3 SKUs with ML</span></label>
      <button type="button" className="insights-secondary" onClick={() => setRevision(v => v+1)} disabled={!datasetId || loading}><RefreshCw size={15}/> Refresh</button>
      <button type="button" className="insights-primary" onClick={() => report && downloadInsights(report)} disabled={!report}><ArrowDownToLine size={15}/> Export CSV</button>
    </section>
    {!datasetId ? <div className="insights-state"><Database size={28}/><strong>No dataset yet</strong><p>Import a retail CSV from Data management.</p></div> : loading ? <div className="insights-state"><Loader2 size={28} className="insights-spin"/><strong>Analyzing retail signals…</strong><p>{forecasts ? 'Training up to three product forecasts and evaluating business rules.' : 'Aggregating sales, stock and marketing evidence.'}</p></div> : error ? <div className="insights-state insights-error" role="alert"><AlertCircle size={25}/><strong>Analysis unavailable</strong><p>{error}</p><button type="button" className="insights-primary" onClick={() => setRevision(v => v+1)}>Retry</button></div> : report && <>
      <div className="insights-meta"><span><i/> {report.dataset_name}</span><span>Sales: {report.sales.date_from} – {report.sales.date_to} ({report.window_days} days)</span><span>{report.comparison_available ? `Prior: ${report.sales.comparison_date_from} – ${report.sales.comparison_date_to}` : 'Prior baseline unavailable'}</span><span>Rules v{report.rules_version}</span></div>
      <section className="insights-kpis">
        <Kpi icon={<TrendingUp size={19}/>} label="WINDOW REVENUE" value={money(report.sales.revenue.current)} detail={report.comparison_available ? `${pct(report.sales.revenue.change_pct)} vs prior period` : 'No comparison baseline'}/>
        <Kpi icon={<BarChart3 size={19}/>} label="GROSS PROFIT" value={money(report.sales.gross_profit?.current)} detail={report.sales.gross_margin_pct == null ? 'Cost / margin unavailable' : `${num(report.sales.gross_margin_pct)}% gross margin`}/>
        <Kpi icon={<Activity size={19}/>} label="STOCK RISK SKUS" value={num((report.inventory.out_of_stock_count ?? 0)+(report.inventory.reorder_now_count ?? 0)+(report.inventory.low_stock_count ?? 0))} detail={`${num(report.inventory.stock_unavailable_count)} SKUs with unknown stock`}/>
        <Kpi icon={<ClipboardList size={19}/>} label="HIGH PRIORITY ACTIONS" value={num(report.counts.High)} detail={`${report.recommendations.length} total findings`}/>
      </section>
      <section className="insights-panel insights-actions">
        <div className="insights-panel-head"><div><div className="insights-kicker">RECOMMENDATION ENGINE</div><h2>Prioritized action center</h2><p>Review evidence before making business decisions. No actions are executed automatically.</p></div><Sparkles size={24}/></div>
        <div className="insights-priority-strip">{priorities.map(p => <button type="button" key={p} className={`insights-priority ${p.toLowerCase()} ${priority === p ? 'selected' : ''}`} onClick={() => { setPriority(priority === p ? 'All' : p); setPage(1); }} aria-pressed={priority === p}><span>{p} priority</span><strong>{report.counts[p]}</strong></button>)}</div>
        <div className="insights-filter-row"><label>Priority <select value={priority} onChange={e => { setPriority(e.target.value as Priority | 'All'); setPage(1); }}><option>All</option>{priorities.map(p => <option key={p}>{p}</option>)}</select></label><label>Area <select value={area} onChange={e => { setArea(e.target.value as Area | 'All'); setPage(1); }}><option>All</option>{areas.map(a => <option key={a}>{a}</option>)}</select></label><span>{visible.length} findings</span></div>
        {visible.length === 0 ? <div className="insights-empty"><CheckCircle2 size={22}/> No findings match these filters. This does not guarantee absence of business risk.</div> : <div className="insights-rec-list">{visible.slice((currentPage-1)*8,currentPage*8).map(r => <article key={r.id} className="insights-rec">
          <div className="insights-rec-top"><span className={`insights-tag ${r.priority.toLowerCase()}`}>{r.priority} priority</span><span className="insights-area">{r.area}</span></div><h3>{r.title}</h3><p>{r.reason}</p><div className="insights-evidence">{r.evidence.map((e,i) => <div key={`${e.label}-${i}`}><span>{e.label}</span><strong>{e.value}</strong></div>)}</div><div className="insights-action"><strong>Suggested next step</strong><p>{r.action}</p></div>
        </article>)}</div>}
        {pageCount > 1 && <div className="insights-pagination"><button className="insights-secondary" type="button" disabled={currentPage === 1} onClick={() => setPage(currentPage-1)}>Previous</button><span>{currentPage} / {pageCount}</span><button className="insights-secondary" type="button" disabled={currentPage === pageCount} onClick={() => setPage(currentPage+1)}>Next</button></div>}
      </section>
      <section className="insights-panel"><div className="insights-panel-head"><div><div className="insights-kicker">PRODUCT PERFORMANCE</div><h2>SKU contribution and stock health</h2><p>Ranked by recorded revenue in the selected window. Stock reflects the latest recorded position.</p></div><BarChart3 size={22}/></div>
        <div className="insights-table-wrap"><table><thead><tr><th>Product / SKU</th><th>Revenue</th><th>Share of revenue</th><th>Growth</th><th>Inventory status</th></tr></thead><tbody>{report.products.slice(0,productLimit).map(p => <tr key={p.product_key}><td><strong>{p.product}</strong><small>{p.product_key} · {p.category}</small></td><td>{money(p.revenue)}</td><td><div className="insights-share"><span>{num(p.revenue_share_pct)}{p.revenue_share_pct != null ? '%' : ''}</span><div><i style={{width: `${Math.max(0, Math.min(100, p.revenue_share_pct ?? 0))}%`}}/></div></div></td><td className={p.growth_pct == null ? '' : p.growth_pct < 0 ? 'insights-negative' : 'insights-positive'}>{pct(p.growth_pct)}</td><td>{p.inventory_status ?? 'Unavailable'}</td></tr>)}</tbody></table></div>{report.products.length === 0 && <div className="insights-empty">No products in these windows.</div>}{report.products.length > productLimit && <button className="insights-secondary insights-more" type="button" onClick={() => setProductLimit(v => v+20)}>Show more products ({report.products.length-productLimit} remaining)</button>}
      </section>
      <section className="insights-panel"><div className="insights-panel-head"><div><div className="insights-kicker">PREDICTIVE SIGNALS</div><h2>Seven-day demand screening</h2><p>Up to three products, prioritizing stock risks and revenue. Forecasts begin after each product’s last recorded sale.</p></div><Activity size={22}/></div>
        {!report.forecast_enabled ? <div className="insights-empty">Forecast screening is disabled. Enable the checkbox above to run it.</div> : report.forecasts.length === 0 ? <div className="insights-empty">No forecast candidates.</div> : <div className="insights-forecast-grid">{report.forecasts.map(f => <article key={f.product_key} className="insights-forecast"><div className="insights-rec-top"><strong>{f.product}</strong><span className="insights-area">{f.status}</span></div><small>{f.forecast_from ? `${f.forecast_from} – ${f.forecast_to}` : 'No forecast window'}</small><div className="insights-evidence"><div><span>Predicted units</span><strong>{num(f.predicted_units)}</strong></div><div><span>Available units</span><strong>{num(f.available_units)}</strong></div><div><span>Sales-day coverage</span><strong>{f.coverage_pct == null ? '—' : `${num(f.coverage_pct)}%`}</strong></div><div><span>Model / baseline MAE</span><strong>{num(f.model_mae)} / {num(f.baseline_mae)}</strong></div></div><p>{f.note}</p></article>)}</div>}
      </section>
      <section className="insights-panel insights-notes"><div className="insights-panel-head"><div><div className="insights-kicker">TRANSPARENCY</div><h2>Data scope and limitations</h2></div><ShieldCheck size={22}/></div><ul>{report.warnings.map((w,i) => <li key={i}>{w}</li>)}</ul><small>Generated {new Date(report.generated_at).toLocaleString('en-IN')} · Read-only analysis · Thresholds are configurable in source, not learned probabilities.</small></section>
    </>}
  </div>;
}

function Kpi({icon,label,value,detail}: {icon: React.ReactNode; label: string; value: string; detail: string}) {
  return <div className="insights-kpi"><div className="insights-kpi-icon">{icon}</div><span>{label}</span><strong>{value}</strong><small>{detail}</small></div>;
}
