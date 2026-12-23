import { CloudUpload, FileUp, LoaderCircle } from "lucide-react";
import { useRef, useState } from "react";
import { formatBytes } from "./DocumentTable.jsx";

export default function UploadDropzone({ onUpload, progress, busy, maxFileSize }) {
  const inputRef = useRef(null);
  const [dragging, setDragging] = useState(false);

  function chooseFiles(files) {
    if (files?.length) onUpload(files[0]);
  }

  return (
    <div
      className={`vault-dropzone ${dragging ? "vault-dropzone-active" : ""}`}
      onDragOver={(event) => {
        event.preventDefault();
        setDragging(true);
      }}
      onDragLeave={() => setDragging(false)}
      onDrop={(event) => {
        event.preventDefault();
        setDragging(false);
        chooseFiles(event.dataTransfer.files);
      }}
    >
      <input
        ref={inputRef}
        type="file"
        accept=".pdf,.txt,.docx,.xlsx,.csv,.png,.jpg,.jpeg"
        hidden
        onChange={(event) => {
          chooseFiles(event.target.files);
          event.target.value = "";
        }}
      />
      <div className="vault-drop-icon">{busy ? <LoaderCircle className="spin" /> : <CloudUpload />}</div>
      <strong>{busy ? "Uploading document…" : "Drop a document to upload"}</strong>
      <span>PDF, TXT, DOCX, XLSX, CSV, PNG or JPG · {formatBytes(maxFileSize)} max</span>
      {busy ? (
        <div className="vault-progress" role="progressbar" aria-valuenow={progress} aria-valuemin="0" aria-valuemax="100">
          <div style={{ width: `${progress}%` }} />
          <small>{progress}%</small>
        </div>
      ) : (
        <button className="vault-button vault-button-secondary" onClick={() => inputRef.current?.click()}>
          <FileUp size={15} /> Browse files
        </button>
      )}
    </div>
  );
}
