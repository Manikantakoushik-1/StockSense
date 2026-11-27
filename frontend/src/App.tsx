import { lazy, Suspense, useCallback, useEffect, useMemo, useRef, useState } from "react";
import type { DragEvent, ReactNode } from "react";
import {
  Activity, AlertCircle, ArrowDownToLine, ArrowRight, BarChart3, Check,
  CheckCircle2, ChevronDown, CircleHelp, CloudUpload, Database, FileBarChart2,
  FileCheck2, FileSpreadsheet, FolderOpen, HardDrive, LayoutDashboard, Loader2,
  RefreshCw, Search, Settings2, ShieldCheck, Sparkles, LogOut,
  Trash2, UploadCloud, X
} from "lucide-react";
import { api } from "./api";
import type { Account } from "./auth";
import { AccountPanel } from "./AccountPanel";
import type { Dataset, DatasetPreview, SalesRecord } from "./types";
const AnalyticsPage = lazy(() => import("./features/analytics/AnalyticsPage"));
const ForecastPage = lazy(() => import("./features/forecasting/ForecastPage"));
const InventoryPage = lazy(() => import("./features/inventory/InventoryPage"));
const MarketingPage = lazy(() => import("./features/marketing/MarketingPage"));
const InsightsPage = lazy(() => import("./features/insights/InsightsPage"));

const MAX_FILE_MB = 20;

function formatNumber(value: number): string {
  return new Intl.NumberFormat("en-IN", { maximumFractionDigits: 0 }).format(value);
}

function formatDate(value: string | null): string {
  if (!value) return "—";
  return new Date(`${value}T00:00:00`).toLocaleDateString("en-IN", {
    day: "2-digit", month: "short", year: "numeric"
  });
}

function formatTimestamp(value: string): string {
  return new Date(value).toLocaleString("en-IN", {
    day: "2-digit", month: "short", hour: "2-digit", minute: "2-digit"
  });
}

function formatCurrency(value: number): string {
  return new Intl.NumberFormat("en-IN", {
    style: "currency", currency: "INR", maximumFractionDigits: 0
  }).format(value);
}

function App({account,onLogout}: {account: Account; onLogout: () => void}) {
  const initials = account.username.slice(0,2).toUpperCase();
  const [datasets, setDatasets] = useState<Dataset[]>([]);
  const [isLoading, setIsLoading] = useState(true);
  const [isUploading, setIsUploading] = useState(false);
  const [isDragging, setIsDragging] = useState(false);
  const [apiError, setApiError] = useState("");
  const [toast, setToast] = useState("");
  const [selected, setSelected] = useState<Dataset | null>(null);
  const [preview, setPreview] = useState<DatasetPreview | null>(null);
  const [isPreviewLoading, setIsPreviewLoading] = useState(false);
  const [query, setQuery] = useState("");
  const [activeView, setActiveView] = useState<"data" | "analytics" | "forecast" | "inventory" | "marketing" | "insights" | "settings">("data");
  const fileInputRef = useRef<HTMLInputElement>(null);

  const refresh = useCallback(async () => {
    setIsLoading(true);
    try {
      const [health, rows] = await Promise.all([api.health(), api.listDatasets()]);
      if (health.status !== "ok") throw new Error("API health check failed.");
      setDatasets(rows);
      setApiError("");
    } catch (error) {
      setApiError(error instanceof Error ? error.message : "Unable to load datasets.");
    } finally {
      setIsLoading(false);
    }
  }, []);

  useEffect(() => {
    void refresh();
  }, [refresh]);

  const totalRows = useMemo(
    () => datasets.reduce((sum, item) => sum + item.accepted_rows, 0),
    [datasets]
  );
  const totalRejected = useMemo(
    () => datasets.reduce((sum, item) => sum + item.rejected_rows, 0),
    [datasets]
  );
  const filteredDatasets = useMemo(() => {
    const normalized = query.trim().toLowerCase();
    if (!normalized) return datasets;
    return datasets.filter((item) =>
      `${item.name} ${item.original_filename}`.toLowerCase().includes(normalized)
    );
  }, [datasets, query]);

  const showToast = (message: string) => {
    setToast(message);
    window.setTimeout(() => setToast(""), 4200);
  };

  const handleFile = async (file?: File) => {
    if (!file) return;
    if (!file.name.toLowerCase().endsWith(".csv")) {
      showToast("Please upload a .csv file.");
      return;
    }
    if (file.size > MAX_FILE_MB * 1024 * 1024) {
      showToast(`File exceeds the ${MAX_FILE_MB} MB limit.`);
      return;
    }
    if (file.size === 0) {
      showToast("This file is empty.");
      return;
    }

    setIsUploading(true);
    setApiError("");
    try {
      const result = await api.uploadDataset(file);
      await refresh();
      setSelected(result.dataset);
      setPreview(null);
      showToast(result.duplicate ? "This dataset was already imported." : result.message);
    } catch (error) {
      showToast(error instanceof Error ? error.message : "Upload failed.");
    } finally {
      setIsUploading(false);
      if (fileInputRef.current) fileInputRef.current.value = "";
    }
  };

  const chooseDataset = async (dataset: Dataset) => {
    setSelected(dataset);
    setPreview(null);
    setIsPreviewLoading(true);
    try {
      setPreview(await api.previewDataset(dataset.id));
    } catch (error) {
      showToast(error instanceof Error ? error.message : "Could not load preview.");
    } finally {
      setIsPreviewLoading(false);
    }
  };

  const removeDataset = async (dataset: Dataset) => {
    const confirmed = window.confirm(
      `Delete "${dataset.original_filename}" and its imported records? This cannot be undone.`
    );
    if (!confirmed) return;
    try {
      await api.deleteDataset(dataset.id);
      if (selected?.id === dataset.id) {
        setSelected(null);
        setPreview(null);
      }
      await refresh();
      showToast("Dataset deleted.");
    } catch (error) {
      showToast(error instanceof Error ? error.message : "Could not delete dataset.");
    }
  };

  const onDrop = (event: DragEvent<HTMLDivElement>) => {
    event.preventDefault();
    setIsDragging(false);
    void handleFile(event.dataTransfer.files?.[0]);
  };

  return (
    <div className="app-shell">
      <aside className="sidebar">
        <div className="brand-lockup">
          <div className="brand-mark"><BarChart3 size={22} strokeWidth={2.5} /></div>
          <div>
            <div className="brand-name">stocksense<span>.</span></div>
            <div className="brand-caption">RETAIL INTELLIGENCE</div>
          </div>
        </div>

        <div className="workspace-switch">
          <div className="workspace-icon"><Database size={17} /></div>
          <div className="workspace-copy">
            <span>WORKSPACE</span>
            <strong>Retail Operations</strong>
          </div>
          <ChevronDown size={15} className="muted-icon" />
        </div>

        <div className="nav-label">WORKSPACE</div>
        <nav className="side-nav">
          <button className={`nav-item ${activeView === "data" ? "active" : ""}`} type="button" onClick={() => setActiveView("data")}>
            <LayoutDashboard size={18} /><span>Data management</span>{activeView === "data" && <span className="nav-dot" />}
          </button>
          <button className={`nav-item ${activeView === "analytics" ? "active" : ""}`} type="button" onClick={() => setActiveView("analytics")}>
            <BarChart3 size={18} /><span>Sales analytics</span>{activeView === "analytics" && <span className="nav-dot" />}
          </button>
          <button className={`nav-item ${activeView === "forecast" ? "active" : ""}`} type="button" onClick={() => setActiveView("forecast")}>
            <Activity size={18} /><span>Demand forecasting</span>{activeView === "forecast" && <span className="nav-dot" />}
          </button>
          <button className={`nav-item ${activeView === "inventory" ? "active" : ""}`} type="button" onClick={() => setActiveView("inventory")}>
            <HardDrive size={18} /><span>Inventory</span>{activeView === "inventory" && <span className="nav-dot" />}
          </button>
          <button className={`nav-item ${activeView === "marketing" ? "active" : ""}`} type="button" onClick={() => setActiveView("marketing")}>
            <Sparkles size={18} /><span>Product growth</span>{activeView === "marketing" && <span className="nav-dot" />}
          </button>
          <button className={`nav-item ${activeView === "insights" ? "active" : ""}`} type="button" onClick={() => setActiveView("insights")}>
            <FileBarChart2 size={18} /><span>Business insights</span>{activeView === "insights" && <span className="nav-dot" />}
          </button>
        </nav>

        <div className="sidebar-bottom">
          <div className="help-card">
            <div className="help-icon"><CircleHelp size={18} /></div>
            <strong>Need a hand?</strong>
            <p>Explore the data import guide and supported CSV format.</p>
            <a href="#requirements">View requirements <ArrowRight size={13} /></a>
          </div>
          <button className={`nav-item bottom-link ${activeView === "settings" ? "active" : ""}`} type="button" onClick={() => setActiveView("settings")}>
            <Settings2 size={18} /><span>Settings</span>
          </button>
          <div className="profile-row">
            <div className="avatar">{initials}</div>
            <div className="profile-copy"><strong>{account.username}</strong><span>{account.role}</span></div>
            <button type="button" className="icon-button" onClick={onLogout} aria-label="Sign out"><LogOut size={16}/></button>
          </div>
        </div>
      </aside>

      <main className="main-area">
        <header className="topbar">
          <div className="breadcrumbs"><span>Workspace</span><span className="crumb-slash">/</span><strong>{activeView === "data" ? "Data management" : activeView === "analytics" ? "Sales analytics" : activeView === "forecast" ? "Demand forecasting" : activeView === "inventory" ? "Inventory" : activeView === "marketing" ? "Product growth" : activeView === "settings" ? "Account & security" : "Business insights"}</strong></div>
          <div className="topbar-actions">
            <div className={`connection-pill ${apiError ? "offline" : "online"}`}>
              <span className="connection-dot" />{apiError ? "API unavailable" : "API connected"}
            </div>
            <button className="icon-button" type="button" aria-label="Refresh datasets" onClick={() => void refresh()}>
              <RefreshCw size={17} />
            </button>
            <div className="top-avatar">{initials}</div>
          </div>
        </header>

        <div className="page-content">
          <Suspense fallback={<div className="module-loading"><Loader2 size={22} /> Loading StockSense module…</div>}>
          {activeView === "settings" ? (
            <AccountPanel account={account} onLogout={onLogout} />
          ) : activeView === "analytics" ? (
            <AnalyticsPage datasets={datasets} />
          ) : activeView === "forecast" ? (
            <ForecastPage datasets={datasets} />
          ) : activeView === "inventory" ? (
            <InventoryPage datasets={datasets} />
          ) : activeView === "marketing" ? (
            <MarketingPage datasets={datasets} />
          ) : activeView === "insights" ? (
            <InsightsPage datasets={datasets} />
          ) : (
          <>
          <section className="page-heading">
            <div>
              <div className="eyebrow"><span className="eyebrow-line" /> DATA FOUNDATION <span className="eyebrow-sep">·</span> MODULE 01</div>
              <h1>Your data, ready for <span>better decisions.</span></h1>
              <p>Bring your retail data together. Import, validate, and prepare your sales records in one place.</p>
            </div>
            <div className="heading-meta">
              <span className="meta-icon"><ShieldCheck size={16} /></span>
              <span><strong>Private by default</strong><small>Files stored in your local environment</small></span>
            </div>
          </section>

          {apiError && (
            <div className="alert-banner">
              <AlertCircle size={18} />
              <div><strong>Backend connection unavailable</strong><span>{apiError}</span></div>
              <button type="button" onClick={() => void refresh()}>Retry connection</button>
            </div>
          )}

          <section className="stats-grid">
            <StatCard icon={<Database size={18} />} label="DATASETS IMPORTED" value={formatNumber(datasets.length)} note="Available in this workspace" tone="violet" />
            <StatCard icon={<FileCheck2 size={18} />} label="VALID SALES RECORDS" value={formatNumber(totalRows)} note="Passed required-field checks" tone="green" />
            <StatCard icon={<AlertCircle size={18} />} label="ROWS FLAGGED" value={formatNumber(totalRejected)} note="Excluded from structured data" tone="amber" />
            <StatCard icon={<Activity size={18} />} label="PIPELINE STATUS" value={apiError ? "Offline" : "Operational"} note={apiError ? "Check backend services" : "API is responding"} tone="blue" status />
          </section>

          <section className="content-grid">
            <div className="panel upload-panel">
              <div className="panel-heading">
                <div><div className="section-kicker">GET STARTED</div><h2>Import your sales data</h2><p>Upload a CSV export from your point-of-sale or inventory system.</p></div>
                <div className="panel-icon"><CloudUpload size={20} /></div>
              </div>

              <div
                className={`drop-zone ${isDragging ? "dragging" : ""} ${isUploading ? "uploading" : ""}`}
                onDragOver={(event) => { event.preventDefault(); setIsDragging(true); }}
                onDragLeave={() => setIsDragging(false)}
                onDrop={onDrop}
                onClick={() => !isUploading && fileInputRef.current?.click()}
                role="button"
                tabIndex={0}
                onKeyDown={(event) => {
                  if ((event.key === "Enter" || event.key === " ") && !isUploading) fileInputRef.current?.click();
                }}
              >
                <input
                  ref={fileInputRef}
                  type="file"
                  accept=".csv,text/csv"
                  hidden
                  onChange={(event) => void handleFile(event.target.files?.[0])}
                />
                <div className="upload-cloud">
                  {isUploading ? <Loader2 size={25} className="spin" /> : <UploadCloud size={25} />}
                </div>
                <h3>{isUploading ? "Processing your dataset…" : "Drop your CSV file here"}</h3>
                <p>{isUploading ? "Validating columns and importing records" : "or click to browse from your computer"}</p>
                <button className="primary-button" type="button" disabled={isUploading} onClick={(event) => { event.stopPropagation(); fileInputRef.current?.click(); }}>
                  {isUploading ? "Importing…" : "Choose a file"} <ArrowRight size={15} />
                </button>
                <div className="file-hints"><span><FileSpreadsheet size={14} /> CSV format</span><i /> <span>Up to {MAX_FILE_MB} MB</span><i /> <span>UTF-8 supported</span></div>
              </div>

              <div className="requirements-row" id="requirements">
                <div className="requirements-icon"><FileBarChart2 size={17} /></div>
                <div><strong>Not sure about the format?</strong><span>Your file needs Date, Product, Quantity and Unit Price.</span></div>
                <a href="/sample_retail_upload.csv" download>Download sample <ArrowDownToLine size={14} /></a>
              </div>
            </div>

            <div className="panel pipeline-panel">
              <div className="panel-heading compact">
                <div><div className="section-kicker">DATA QUALITY</div><h2>Import pipeline</h2></div>
                <div className="quality-badge"><span /> READY</div>
              </div>
              <p className="pipeline-intro">Every upload passes through a consistent validation workflow before it becomes available to the application.</p>
              <div className="pipeline-steps">
                <PipelineStep number="01" title="File inspection" description="Format, size and encoding checks" />
                <PipelineStep number="02" title="Column mapping" description="Recognize common retail field names" />
                <PipelineStep number="03" title="Row validation" description="Dates, products, quantity and pricing" />
                <PipelineStep number="04" title="Database import" description="Persist accepted records in PostgreSQL" last />
              </div>
              <div className="pipeline-foot"><ShieldCheck size={15} /><span>Original CSV retained for traceability</span></div>
            </div>
          </section>

          <section className="panel datasets-panel">
            <div className="datasets-heading">
              <div><div className="section-kicker">YOUR WORKSPACE</div><h2>Imported datasets <span className="count-chip">{datasets.length}</span></h2><p>Review import history, data quality, and record previews.</p></div>
              <div className="dataset-tools">
                <div className="search-box"><Search size={16} /><input value={query} onChange={(event) => setQuery(event.target.value)} placeholder="Search datasets…" /></div>
                <button className="icon-button outlined" type="button" aria-label="Refresh dataset list" onClick={() => void refresh()}><RefreshCw size={16} /></button>
              </div>
            </div>

            {isLoading ? (
              <div className="empty-state"><Loader2 className="spin" size={22} /><span>Loading your datasets…</span></div>
            ) : filteredDatasets.length === 0 ? (
              <div className="empty-state">
                <div className="empty-icon"><FolderOpen size={22} /></div>
                <strong>{query ? "No matching datasets" : "No datasets imported yet"}</strong>
                <span>{query ? "Try a different search term." : "Your imported CSV files will appear here."}</span>
              </div>
            ) : (
              <div className="table-wrap">
                <table className="dataset-table">
                  <thead><tr><th>DATASET</th><th>IMPORTED</th><th>DATE COVERAGE</th><th>VALID ROWS</th><th>FLAGGED</th><th>STATUS</th><th /></tr></thead>
                  <tbody>
                    {filteredDatasets.map((dataset) => (
                      <tr key={dataset.id} className={selected?.id === dataset.id ? "selected-row" : ""}>
                        <td>
                          <button className="dataset-name-button" type="button" onClick={() => void chooseDataset(dataset)}>
                            <span className="file-badge"><FileSpreadsheet size={17} /></span>
                            <span><strong>{dataset.name}</strong><small>{dataset.original_filename}</small></span>
                          </button>
                        </td>
                        <td className="secondary-cell">{formatTimestamp(dataset.created_at)}</td>
                        <td className="secondary-cell">{formatDate(dataset.date_min)} – {formatDate(dataset.date_max)}</td>
                        <td className="number-cell">{formatNumber(dataset.accepted_rows)}</td>
                        <td className="number-cell">{formatNumber(dataset.rejected_rows)}</td>
                        <td><span className="status-tag"><CheckCircle2 size={13} /> Ready</span></td>
                        <td>
                          <button className="row-action" type="button" title="Delete dataset" onClick={() => void removeDataset(dataset)}><Trash2 size={15} /></button>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </section>

          {selected && (
            <section className="panel preview-panel">
              <div className="datasets-heading preview-heading">
                <div><div className="section-kicker">DATASET DETAILS</div><h2>{selected.name}</h2><p>{selected.accepted_rows.toLocaleString()} valid rows · {selected.rejected_rows.toLocaleString()} rejected rows</p></div>
                <button className="icon-button outlined" type="button" aria-label="Close preview" onClick={() => { setSelected(null); setPreview(null); }}><X size={17} /></button>
              </div>
              <div className="quality-summary">
                <div><span>Rows received</span><strong>{formatNumber(selected.rows_received)}</strong></div>
                <div><span>Accepted</span><strong className="positive">{formatNumber(selected.accepted_rows)}</strong></div>
                <div><span>Rejected</span><strong className="warning">{formatNumber(selected.rejected_rows)}</strong></div>
                <div><span>Normalized columns</span><strong>{selected.columns.length}</strong></div>
              </div>
              <div className="column-chips">{selected.columns.map((column) => <span key={column}>{column}</span>)}</div>
              {isPreviewLoading ? <div className="empty-state"><Loader2 className="spin" size={20} />Loading preview…</div> : preview && <PreviewTable records={preview.records} total={preview.total_rows} />}
              <details className="quality-details">
                <summary>View validation report</summary>
                <pre>{JSON.stringify(selected.quality_report, null, 2)}</pre>
              </details>
            </section>
          )}

          <footer className="page-footer">
            <span>StockSense <b>·</b> Data Foundation v1.0</span>
            <span><ShieldCheck size={14} /> Local development environment</span>
          </footer>
          </>
          )}
          </Suspense>
        </div>
      </main>

      {toast && <div className="toast"><CheckCircle2 size={17} /><span>{toast}</span><button type="button" onClick={() => setToast("")}><X size={15} /></button></div>}
    </div>
  );
}

function StatCard({ icon, label, value, note, tone, status = false }: {
  icon: ReactNode; label: string; value: string; note: string;
  tone: string; status?: boolean;
}) {
  return (
    <div className="stat-card">
      <div className={`stat-icon ${tone}`}>{icon}</div>
      <div className="stat-label">{label}</div>
      <div className="stat-value">{status && <span className={`status-light ${tone}`} />}{value}</div>
      <div className="stat-note">{note}</div>
    </div>
  );
}

function PipelineStep({ number, title, description, last = false }: {
  number: string; title: string; description: string; last?: boolean;
}) {
  return (
    <div className={`pipeline-step ${last ? "last" : ""}`}>
      <div className="step-number">{number}</div>
      <div className="step-copy"><strong>{title}</strong><span>{description}</span></div>
      <Check size={15} className="step-check" />
    </div>
  );
}

function PreviewTable({ records, total }: { records: SalesRecord[]; total: number }) {
  return (
    <div className="preview-table-area">
      <div className="preview-table-title"><strong>Record preview</strong><span>Showing {records.length} of {formatNumber(total)} records</span></div>
      <div className="table-wrap">
        <table className="dataset-table preview-table">
          <thead><tr><th>DATE</th><th>PRODUCT</th><th>CATEGORY</th><th>QTY</th><th>UNIT PRICE</th><th>REVENUE</th></tr></thead>
          <tbody>
            {records.map((record) => (
              <tr key={record.id}>
                <td className="secondary-cell">{formatDate(record.transaction_date)}</td>
                <td><strong>{record.product}</strong></td>
                <td className="secondary-cell">{record.category}</td>
                <td className="number-cell">{formatNumber(record.quantity)}</td>
                <td className="number-cell">{formatCurrency(record.unit_price)}</td>
                <td className="number-cell revenue-cell">{formatCurrency(record.revenue)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}

export default App;
