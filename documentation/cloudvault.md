# CloudVault

CloudVault is an independent document-management application in the repository. It has its own FastAPI backend, React/Vite frontend, dependencies, environment files, and local data under `cloudvault/storage/`. It does not import from or run inside `application/`, and it requires no AWS resources.

## Architecture

```text
Browser :5174 --> CloudVault React/Vite frontend
                       |
                       v
               CloudVault FastAPI :8001
                    /         \
                   v           v
           SQLite metadata   Local document blobs
```

Default ports are `8001` for the backend and `5174` for the frontend. The Cloud Recovery Dashboard remains an independent application on its existing ports and retains its own APIs, infrastructure pages, and `DEMO_MODE`.

## Local setup

From the repository root, start the CloudVault backend:

```powershell
cd cloudvault\backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
uvicorn app.main:app --reload --host 127.0.0.1 --port 8001
```

In another terminal:

```powershell
cd cloudvault\frontend
npm install
Copy-Item .env.example .env
npm run dev
```

Open `http://localhost:5174`. The backend serves the API at `http://127.0.0.1:8001`; no AWS credentials or paid services are required.

### Configuration and data

The backend reads `cloudvault/backend/.env`; the frontend reads `cloudvault/frontend/.env`. Example values are in the corresponding `.env.example` files.

| Backend setting | Default | Purpose |
|---|---|---|
| `APP_TITLE` | `CloudVault` | API title |
| `CORS_ORIGINS` | `http://localhost:5174,http://127.0.0.1:5174` | Allowed browser origins |
| `CLOUDVAULT_STORAGE_PATH` | `cloudvault/storage/blobs` | Document binary storage |
| `CLOUDVAULT_DATABASE_PATH` | `cloudvault/storage/cloudvault.sqlite3` | SQLite metadata database |
| `CLOUDVAULT_MAX_FILE_SIZE_BYTES` | `26214400` | Per-upload limit (25 MiB) |

`VITE_API_BASE_URL` configures the frontend API base URL and defaults to `http://127.0.0.1:8001`. The backend creates its configured local directories when it starts.

CloudVault currently has no authentication or per-user authorization. Keep it on a trusted local network; do not expose it publicly as-is.

## Storage and metadata

The storage adapter interface is in `cloudvault/backend/app/cloudvault/storage.py`; its local implementation assigns UUID-based blob names and streams file writes and reads. Original filenames are metadata only. Files are stored outside the static frontend and are never executed. The adapter can later be replaced with an object-storage implementation without changing the document API.

SQLite schema:

- `documents`: document ID, first upload time, last modified time, current version, and active/deleted status.
- `document_versions`: document ID and version, original filename, generated stored filename, extension, MIME type, size, upload time, SHA-256, and storage location.

Uploads accept PDF, TXT, DOCX, XLSX, CSV, PNG, JPG, and JPEG; empty and unsupported files are rejected. The default maximum upload size is 25 MiB. SHA-256 is calculated in bounded 1 MiB chunks. Each version is stored as a separate immutable blob. Metadata commits only after the blob write succeeds; a failed metadata transaction removes the newly written blob.

Delete is a controlled soft deletion: it hides an item from active listing, details, and download endpoints but retains metadata and all version blobs. No purge or restore API is implemented yet.

## Workspace interface

The CloudVault workspace presents active documents in list or grid view, upload progress, recent uploads, selected-document metadata, and immutable version history. The library composition chart shows the **share of active documents by file type**; it is not a storage-capacity chart. The retained-storage metric reports the API's byte total across stored versions, and no quota is configured. Storage availability reflects the local SQLite and blob-storage health check only; it does not indicate cloud backup or disaster-recovery readiness.

## API

All endpoints are prefixed with `/api/cloudvault`. Uploads use multipart form field `file`.

| Method | Path | Purpose |
|---|---|---|
| `GET` | `/health` | Check local storage and SQLite availability; returns maximum upload size |
| `GET` | `/stats` | Active document count, retained version bytes, file-type counts, recent uploads |
| `GET` | `/documents?q={text}` | List active documents; optional filename search |
| `POST` | `/documents/upload` | Create a document with version 1 (201) |
| `GET` | `/documents/{document_id}` | Get current document metadata |
| `GET` | `/documents/{document_id}/download` | Download the current version |
| `POST` | `/documents/{document_id}/versions` | Add an immutable new version of the same file type |
| `GET` | `/documents/{document_id}/versions` | List version metadata (newest first) |
| `GET` | `/documents/{document_id}/versions/{version}/download` | Download a specific version |
| `DELETE` | `/documents/{document_id}` | Soft-delete the document (204) |

Document responses contain ID, filename, extension, MIME type, size, upload and modified timestamps, current and total version numbers, SHA-256, and status. They do not expose filesystem paths or generated blob identifiers. Missing or soft-deleted documents return 404, invalid uploads return 400, and oversize uploads return 413.

## Tests and build

From `cloudvault/`, after creating the backend virtual environment and installing its requirements:

```powershell
.\backend\.venv\Scripts\python.exe -m pytest -c pytest.ini -q
cd frontend
npm install
npm run build
```

Backend tests use temporary SQLite databases and storage paths and do not call AWS. The dashboard test suite and build are independent; see [testing.md](testing.md).

## Disaster-recovery milestones

- **Current application:** local document upload, search, download, metadata/statistics, SHA-256 checksums, immutable version history, and controlled soft deletion. The application is standalone and ready to provide local data for later demonstrations.
- **Deferred to M4–M6:** S3 backup integration, scheduling and retention, backup metadata, data-loss simulation, restoration/reactivation, recovery verification, RPO/RTO measurements, and automated failover.
