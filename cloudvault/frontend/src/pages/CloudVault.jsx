import { useCallback, useEffect, useMemo, useState } from "react";
import {
  ArrowDownToLine,
  Check,
  Clock3,
  FileStack,
  Files,
  HardDrive,
  LayoutGrid,
  List,
  PieChart,
  RotateCcw,
  Search,
  ShieldCheck,
  Trash2,
  Upload,
  X,
} from "lucide-react";
import DocumentTable, { FileTypeIcon, formatBytes, formatDate } from "../components/cloudvault/DocumentTable.jsx";
import UploadDropzone from "../components/cloudvault/UploadDropzone.jsx";
import "./cloudvault.css";

const API_BASE = import.meta.env.VITE_API_BASE_URL || "http://127.0.0.1:8001";

async function fetchJson(url) {
  const response = await fetch(url);
  const body = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(body.detail || "CloudVault request failed.");
  return body;
}

export default function CloudVault() {
  const [documents, setDocuments] = useState([]);
  const [stats, setStats] = useState(null);
  const [storageHealth, setStorageHealth] = useState(null);
  const [maxFileSize, setMaxFileSize] = useState(25 * 1024 * 1024);
  const [selected, setSelected] = useState(null);
  const [versions, setVersions] = useState([]);
  const [search, setSearch] = useState("");
  const [typeFilter, setTypeFilter] = useState("all");
  const [viewMode, setViewMode] = useState("list");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [busy, setBusy] = useState(false);
  const [progress, setProgress] = useState(0);
  const load = useCallback(async (query = search) => {
    setError("");
    try {
      const [list, overview, health] = await Promise.all([
        fetchJson(`${API_BASE}/api/cloudvault/documents${query ? `?q=${encodeURIComponent(query)}` : ""}`),
        fetchJson(`${API_BASE}/api/cloudvault/stats`),
        fetchJson(`${API_BASE}/api/cloudvault/health`),
      ]);
      setDocuments(list.documents);
      setStats(overview);
      setStorageHealth(health);
      setMaxFileSize(health.max_upload_bytes);
      setSelected((current) => list.documents.find((document) => document.document_id === current?.document_id) || null);
    } catch (requestError) {
      setError(requestError.message || "Unable to load CloudVault documents.");
    } finally {
      setLoading(false);
    }
  }, [search]);

  useEffect(() => {
    const timer = window.setTimeout(() => load(search), search ? 180 : 0);
    return () => window.clearTimeout(timer);
  }, [load, search]);

  useEffect(() => {
    if (!selected) {
      setVersions([]);
      return;
    }
    fetchJson(`${API_BASE}/api/cloudvault/documents/${selected.document_id}/versions`)
      .then(setVersions)
      .catch((requestError) => setError(requestError.message || "Unable to load version history."));
  }, [selected?.document_id, selected?.version]);

  function upload(file, documentId = null) {
    if (!file) return;
    setBusy(true);
    setProgress(0);
    setError("");
    setNotice("");
    const xhr = new XMLHttpRequest();
    xhr.open("POST", documentId
      ? `${API_BASE}/api/cloudvault/documents/${documentId}/versions`
      : `${API_BASE}/api/cloudvault/documents/upload`);
    xhr.upload.onprogress = (event) => {
      if (event.lengthComputable) setProgress(Math.round((event.loaded / event.total) * 100));
    };
    xhr.onload = async () => {
      setBusy(false);
      if (xhr.status < 200 || xhr.status >= 300) {
        try {
          setError(JSON.parse(xhr.responseText).detail || "Upload failed.");
        } catch {
          setError("Upload failed.");
        }
        return;
      }
      const result = JSON.parse(xhr.responseText);
      setSelected(result);
      setNotice(documentId ? "A new immutable version was added." : "Document uploaded and integrity checksum recorded.");
      await load(search);
    };
    xhr.onerror = () => {
      setBusy(false);
      setError("Upload failed. Check that the backend is reachable.");
    };
    const body = new FormData();
    body.append("file", file);
    xhr.send(body);
  }

  function download(document, version = null) {
    const url = version
      ? `${API_BASE}/api/cloudvault/documents/${document.document_id}/versions/${version}/download`
      : `${API_BASE}/api/cloudvault/documents/${document.document_id}/download`;
    const anchor = window.document.createElement("a");
    anchor.href = url;
    anchor.download = document.original_filename;
    anchor.rel = "noopener";
    anchor.click();
  }

  async function deleteDocument(document) {
    if (!window.confirm(`Move "${document.original_filename}" to deleted items? Its stored versions are retained for recovery.`)) return;
    setError("");
    setNotice("");
    try {
      const response = await fetch(`${API_BASE}/api/cloudvault/documents/${document.document_id}`, { method: "DELETE" });
      if (!response.ok) throw new Error((await response.json()).detail || "Delete failed.");
      if (selected?.document_id === document.document_id) setSelected(null);
      setNotice("Document moved to deleted items. Stored versions were retained.");
      await load(search);
    } catch (requestError) {
      setError(requestError.message || "Unable to delete document.");
    }
  }

  async function restoreVersion(version) {
    if (!selected || busy) return;
    setBusy(true);
    setError("");
    setNotice("");
    try {
      const response = await fetch(
        `${API_BASE}/api/cloudvault/documents/${selected.document_id}/versions/${version.version}/restore`,
        { method: "POST" },
      );
      const body = await response.json().catch(() => ({}));
      if (!response.ok) throw new Error(body.detail || "Restore failed.");
      setSelected(body);
      setNotice(`Version ${version.version} restored as new version ${body.version}.`);
      await load(search);
    } catch (requestError) {
      setError(requestError.message || "Unable to restore this version.");
    } finally {
      setBusy(false);
    }
  }

  const filteredDocuments = useMemo(
    () => typeFilter === "all" ? documents : documents.filter((document) => document.extension === typeFilter),
    [documents, typeFilter],
  );
  const fileTypes = useMemo(() => Object.keys(stats?.by_file_type || {}).sort(), [stats]);
  const typeEntries = Object.entries(stats?.by_file_type || {}).sort((left, right) => right[1] - left[1]);
  const maxTypeCount = Math.max(...typeEntries.map((entry) => entry[1]), 1);
  const typeColors = ["#628b83", "#738ba1", "#a57b55", "#789169", "#c0924f", "#aa7166"];
  const typeTotal = typeEntries.reduce((total, [, count]) => total + count, 0);
  let chartOffset = 0;
  const typeChart = typeEntries.map(([, count], index) => {
    const start = chartOffset;
    chartOffset += typeTotal ? (count / typeTotal) * 100 : 0;
    return `${typeColors[index % typeColors.length]} ${start}% ${chartOffset}%`;
  }).join(", ");

  return (
    <section className="vault">
      <div className="vault-intro">
        <div className="vault-intro-copy"><span className="vault-kicker"><span />PRIVATE DOCUMENT WORKSPACE</span><h2>Your files, in good order.</h2><p>Explore documents, review immutable versions, and verify recorded integrity checksums.</p></div>
        <div className={`vault-storage-status ${storageHealth?.status === "ok" ? "" : "vault-storage-offline"}`}><span className="vault-storage-indicator" /><div><strong>{storageHealth?.status === "ok" ? `${storageHealth.storage.toUpperCase()} storage online` : "Storage unavailable"}</strong><small>SQLite metadata · active backend</small></div></div>
        <div className="vault-hero-art" aria-hidden="true">
          <div className="vault-hero-orbit" />
          <div className="vault-art-card vault-art-card-back"><HardDrive size={19} /></div>
          <div className="vault-art-card vault-art-card-front"><Files size={21} /></div>
          <span className="vault-art-seal"><ShieldCheck size={15} /></span>
        </div>
      </div>

      {error && <div className="vault-alert vault-alert-error" role="alert"><X size={15} /><span>{error}</span><button aria-label="Dismiss error" onClick={() => setError("")}><X size={14} /></button></div>}
      {notice && <div className="vault-alert vault-alert-success" role="status"><Check size={15} /><span>{notice}</span><button aria-label="Dismiss message" onClick={() => setNotice("")}><X size={14} /></button></div>}

      <div className="vault-metrics">
        <article className="vault-metric"><div className="vault-metric-icon"><Files size={17} /></div><div><span>Total documents</span><strong>{stats?.total_documents ?? "—"}</strong><small>Active in this workspace</small></div></article>
        <article className="vault-metric"><div className="vault-metric-icon vault-metric-green"><HardDrive size={17} /></div><div><span>Retained storage</span><strong>{stats ? formatBytes(stats.total_storage_bytes) : "—"}</strong><small>All versions · no quota</small></div></article>
        <article className="vault-metric"><div className="vault-metric-icon vault-metric-purple"><FileStack size={17} /></div><div><span>File types</span><strong>{fileTypes.length}</strong><small>Supported formats in use</small></div></article>
        <article className="vault-metric"><div className="vault-metric-icon vault-metric-orange"><ShieldCheck size={17} /></div><div><span>Checksums</span><strong>SHA-256</strong><small>Recorded for every version</small></div></article>
      </div>

      <div className="vault-layout">
        <div className="vault-main-column">
          <section className="vault-card">
            <header className="vault-card-heading"><div><h3>Upload documents</h3><p>Files are validated and stored in the configured CloudVault backend.</p></div><Upload size={17} /></header>
            <UploadDropzone onUpload={(file) => upload(file)} progress={progress} busy={busy} maxFileSize={maxFileSize} />
          </section>

          <section className="vault-card vault-explorer">
            <header className="vault-card-heading"><div><h3>Document explorer</h3><p>{loading ? "Loading library…" : `${filteredDocuments.length} document${filteredDocuments.length === 1 ? "" : "s"}`}</p></div><span className="vault-live-label"><span />Active library</span></header>
            <div className="vault-toolbar">
              <label className="vault-search"><Search size={16} /><input value={search} onChange={(event) => setSearch(event.target.value)} placeholder="Search documents…" aria-label="Search documents" /></label>
              <select aria-label="Filter by file type" value={typeFilter} onChange={(event) => setTypeFilter(event.target.value)}>
                <option value="all">All types</option>
                {fileTypes.map((extension) => <option key={extension} value={extension}>{extension.slice(1).toUpperCase()}</option>)}
              </select>
              <div className="vault-view-switch" role="group" aria-label="Document view">
                <button type="button" className={viewMode === "list" ? "vault-view-active" : ""} aria-label="List view" aria-pressed={viewMode === "list"} onClick={() => setViewMode("list")}><List size={15} /></button>
                <button type="button" className={viewMode === "grid" ? "vault-view-active" : ""} aria-label="Grid view" aria-pressed={viewMode === "grid"} onClick={() => setViewMode("grid")}><LayoutGrid size={15} /></button>
              </div>
            </div>
            {loading ? <div className="vault-loading"><span className="spin" />Loading your documents…</div> : (
              <DocumentTable documents={filteredDocuments} selectedId={selected?.document_id} viewMode={viewMode} onSelect={setSelected} onDownload={download} onDelete={deleteDocument} />
            )}
          </section>

          <section className="vault-card vault-type-card">
            <header className="vault-card-heading"><div><h3>Library composition</h3><p>Active documents by file format</p></div><PieChart size={16} /></header>
            {typeEntries.length ? <div className="vault-profile">
              <div className="vault-donut-wrap"><div className="vault-donut" style={{ background: `conic-gradient(${typeChart})` }}><div><strong>{stats?.total_documents ?? typeTotal}</strong><span>documents</span></div></div></div>
              <div className="vault-type-list">{typeEntries.map(([extension, count], index) => (
                <div className="vault-type-row" key={extension} style={{ "--type-color": typeColors[index % typeColors.length] }}>
                  <FileTypeIcon extension={extension} /><span>{extension.slice(1).toUpperCase()}</span>
                  <div className="vault-type-track"><div style={{ width: `${(count / maxTypeCount) * 100}%` }} /></div>
                  <strong>{count}</strong><small>{typeTotal ? Math.round((count / typeTotal) * 100) : 0}%</small>
                </div>
              ))}</div>
            </div> : <div className="vault-inline-empty">Your file format profile will appear here after the first upload.</div>}
          </section>
        </div>

        <aside className="vault-side-column">
          <section className="vault-card vault-details-card">
            <header className="vault-card-heading"><div><h3>Document details</h3><p>{selected ? "Metadata and version history" : "Select a document to inspect"}</p></div>{selected && <button className="vault-icon-button" aria-label="Clear selection" onClick={() => setSelected(null)}><X size={15} /></button>}</header>
            {selected ? (
              <>
                <div className="vault-detail-file"><FileTypeIcon extension={selected.extension} /><div><strong>{selected.original_filename}</strong><small>{selected.extension.slice(1).toUpperCase()} document</small></div></div>
                <div className="vault-detail-grid"><div><span>File size</span><strong>{formatBytes(selected.file_size)}</strong></div><div><span>Current / total versions</span><strong>v{selected.version} / {selected.version_count}</strong></div><div><span>Uploaded</span><strong>{formatDate(selected.uploaded_at)}</strong></div><div><span>Last modified</span><strong>{formatDate(selected.modified_at)}</strong></div></div>
                <div className="vault-checksum"><span>SHA-256 checksum</span><code>{selected.sha256}</code></div>
                <div className="vault-detail-actions">
                  <button className="vault-button vault-button-primary" onClick={() => download(selected)}><ArrowDownToLine size={15} /> Download</button>
                  <button className="vault-button vault-button-secondary" onClick={() => document.getElementById("vault-version-upload")?.click()}><Upload size={15} /> New version</button>
                  <input id="vault-version-upload" type="file" accept=".pdf,.txt,.docx,.xlsx,.csv,.png,.jpg,.jpeg" hidden onChange={(event) => { upload(event.target.files?.[0], selected.document_id); event.target.value = ""; }} />
                </div>
                <div className="vault-version-heading"><div><h4>Version history</h4><small>{versions.length} saved version{versions.length === 1 ? "" : "s"}</small></div><Clock3 size={15} /></div>
                <div className="vault-version-list">{versions.map((version) => (
                  <div className="vault-version-row" key={version.version}>
                    <span className={`vault-version-dot ${version.version === selected.version ? "vault-version-current" : ""}`} />
                    <div className="vault-version-info"><strong>Version {version.version}<span>{version.version === selected.version ? "Current" : "Historical"}</span></strong><small>{formatDate(version.uploaded_at)} · {formatBytes(version.file_size)}</small></div>
                    <button className="vault-icon-button" aria-label={`Download version ${version.version}`} title="Download this version" onClick={() => download(version, version.version)}><ArrowDownToLine size={14} /></button>
                    {version.version !== selected.version && <button className="vault-icon-button" aria-label={`Restore version ${version.version}`} title="Restore as a new version" disabled={busy} onClick={() => restoreVersion(version)}><RotateCcw size={14} /></button>}
                  </div>
                ))}</div>
                <button className="vault-delete-link" onClick={() => deleteDocument(selected)}><Trash2 size={14} /> Move to deleted items</button>
              </>
            ) : <div className="vault-details-empty"><FileStack size={22} /><span>Choose a document from your library to see its checksum, details and saved versions.</span></div>}
          </section>

          <section className="vault-card vault-recent-card">
            <header className="vault-card-heading"><div><h3>Recent uploads</h3><p>Latest activity in this workspace</p></div><Clock3 size={16} /></header>
            {stats?.recent_uploads?.length ? <div className="vault-recent-list">{stats.recent_uploads.map((document) => (
              <button key={document.document_id} className="vault-recent-row" onClick={() => setSelected(document)}><FileTypeIcon extension={document.extension} /><span><strong>{document.original_filename}</strong><small>{formatDate(document.uploaded_at)}</small></span></button>
            ))}</div> : <div className="vault-inline-empty">No uploads yet. Your recent files will appear here.</div>}
          </section>
        </aside>
      </div>
    </section>
  );
}
