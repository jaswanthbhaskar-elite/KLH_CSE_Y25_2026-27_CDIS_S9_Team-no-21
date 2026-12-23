import { Download, FileText, MoreHorizontal, Trash2 } from "lucide-react";

const fileTones = {
  ".pdf": "pdf",
  ".docx": "word",
  ".xlsx": "sheet",
  ".csv": "sheet",
  ".png": "image",
  ".jpg": "image",
  ".jpeg": "image",
};

export function formatBytes(bytes) {
  if (bytes < 1024) return `${bytes} B`;
  const units = ["KB", "MB", "GB", "TB"];
  let value = bytes / 1024;
  let unit = 0;
  while (value >= 1024 && unit < units.length - 1) {
    value /= 1024;
    unit += 1;
  }
  return `${value.toFixed(value >= 10 ? 0 : 1)} ${units[unit]}`;
}

export function formatDate(value) {
  return new Intl.DateTimeFormat(undefined, { month: "short", day: "numeric", year: "numeric" }).format(new Date(value));
}

export function FileTypeIcon({ extension }) {
  return (
    <span className={`vault-file-icon vault-file-${fileTones[extension] || "text"}`}>
      <FileText size={17} />
    </span>
  );
}

export default function DocumentTable({ documents, selectedId, viewMode = "list", onSelect, onDownload, onDelete }) {
  if (!documents.length) {
    return (
      <div className="vault-empty">
        <div className="vault-empty-icon"><FileText size={19} /></div>
        <strong>No documents found</strong>
        <span>Upload a file or try another search.</span>
      </div>
    );
  }
  if (viewMode === "grid") {
    return (
      <div className="vault-document-grid">
        {documents.map((document) => (
          <article className={`vault-document-card ${selectedId === document.document_id ? "vault-document-selected" : ""}`} key={document.document_id}>
            <button className="vault-document-select" onClick={() => onSelect(document)} aria-pressed={selectedId === document.document_id}>
              <span className="vault-document-card-top"><FileTypeIcon extension={document.extension} /><span className="vault-version-pill">v{document.version}</span></span>
              <strong>{document.original_filename}</strong>
              <small>{document.extension.slice(1).toUpperCase()} <span>·</span> {formatBytes(document.file_size)}</small>
              <span className="vault-document-card-date">Modified {formatDate(document.modified_at)}</span>
            </button>
            <div className="vault-document-card-actions">
              <button className="vault-icon-button" aria-label={`Download ${document.original_filename}`} title="Download" onClick={() => onDownload(document)}><Download size={15} /></button>
              <button className="vault-icon-button vault-danger-button" aria-label={`Delete ${document.original_filename}`} title="Move to deleted items" onClick={() => onDelete(document)}><Trash2 size={15} /></button>
            </div>
          </article>
        ))}
      </div>
    );
  }
  return (
    <div className="vault-table-wrap">
      <table className="vault-table">
        <thead><tr><th>Name</th><th>File size</th><th>Modified</th><th>Version</th><th aria-label="Actions" /></tr></thead>
        <tbody>
          {documents.map((document) => (
            <tr key={document.document_id} className={selectedId === document.document_id ? "vault-row-selected" : ""} onClick={() => onSelect(document)}>
              <td>
                <div className="vault-name-cell">
                  <FileTypeIcon extension={document.extension} />
                  <div><strong>{document.original_filename}</strong><small>{document.extension.slice(1).toUpperCase()} · uploaded {formatDate(document.uploaded_at)}</small></div>
                </div>
              </td>
              <td>{formatBytes(document.file_size)}</td>
              <td>{formatDate(document.modified_at)}</td>
              <td><span className="vault-version-pill">v{document.version}</span></td>
              <td>
                <div className="vault-actions">
                  <button className="vault-icon-button" aria-label={`Download ${document.original_filename}`} title="Download" onClick={(event) => { event.stopPropagation(); onDownload(document); }}><Download size={15} /></button>
                  <button className="vault-icon-button vault-danger-button" aria-label={`Delete ${document.original_filename}`} title="Delete" onClick={(event) => { event.stopPropagation(); onDelete(document); }}><Trash2 size={15} /></button>
                  <MoreHorizontal className="vault-more-icon" size={16} />
                </div>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
