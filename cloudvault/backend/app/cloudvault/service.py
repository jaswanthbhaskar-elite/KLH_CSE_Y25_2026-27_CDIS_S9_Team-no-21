import logging
import re
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import BinaryIO, Iterator, Literal
from uuid import uuid4

from app.cloudvault.models import Document, DocumentStats, DocumentVersion
from app.cloudvault.storage import (
    LocalFileStorage,
    S3FileStorage,
    StorageBackend,
    StorageReference,
    StoredObject,
    UploadTooLargeError,
    VersionedStorageBackend,
    open_verified,
)

logger = logging.getLogger(__name__)

MIME_TYPES = {
    ".pdf": "application/pdf",
    ".txt": "text/plain",
    ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    ".xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    ".csv": "text/csv",
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
}


class DocumentNotFoundError(LookupError):
    pass


class InvalidDocumentError(ValueError):
    pass


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _safe_filename(filename: str | None) -> tuple[str, str]:
    if not filename:
        raise InvalidDocumentError("A filename is required.")
    name = filename.replace("\\", "/").rsplit("/", 1)[-1]
    name = re.sub(r"[\x00-\x1f\x7f]", "", name).strip()
    if name in {"", ".", ".."} or len(name) > 255:
        raise InvalidDocumentError("Filename must be between 1 and 255 characters.")
    extension = Path(name).suffix.lower()
    if extension not in MIME_TYPES:
        raise InvalidDocumentError("Unsupported file type. Use PDF, TXT, DOCX, XLSX, CSV, PNG, or JPG.")
    return name, extension


class CloudVaultService:
    def __init__(
        self,
        database_path: Path,
        storage: StorageBackend,
        max_file_size_bytes: int,
        storage_backend: Literal["local", "s3"] = "local",
        local_storage: StorageBackend | None = None,
        storage_backends: dict[str, StorageBackend] | None = None,
    ) -> None:
        self.database_path = database_path
        self.database_path.parent.mkdir(parents=True, exist_ok=True)
        self.storage = storage
        self.storage_backend = storage_backend
        self.storage_backends = dict(storage_backends or {})
        self.storage_backends[storage_backend] = storage
        if local_storage is not None:
            self.storage_backends["local"] = local_storage
        self.max_file_size_bytes = max_file_size_bytes
        self._initialize_database()

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        connection = sqlite3.connect(self.database_path, timeout=30)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        try:
            yield connection
        finally:
            connection.close()

    def _initialize_database(self) -> None:
        with self._connect() as connection:
            connection.executescript(
                """
                CREATE TABLE IF NOT EXISTS documents (
                    document_id TEXT PRIMARY KEY,
                    uploaded_at TEXT NOT NULL,
                    modified_at TEXT NOT NULL,
                    current_version INTEGER NOT NULL,
                    status TEXT NOT NULL CHECK (status IN ('active', 'deleted'))
                );
                CREATE TABLE IF NOT EXISTS document_versions (
                    document_id TEXT NOT NULL REFERENCES documents(document_id),
                    version INTEGER NOT NULL,
                    original_filename TEXT NOT NULL,
                    stored_filename TEXT NOT NULL UNIQUE,
                    extension TEXT NOT NULL,
                    mime_type TEXT NOT NULL,
                    file_size INTEGER NOT NULL CHECK (file_size > 0),
                    uploaded_at TEXT NOT NULL,
                    sha256 TEXT NOT NULL,
                    storage_location TEXT NOT NULL,
                    PRIMARY KEY (document_id, version)
                );
                CREATE INDEX IF NOT EXISTS idx_document_versions_uploaded_at
                    ON document_versions(uploaded_at);
                """
            )
            columns = {
                row["name"]
                for row in connection.execute("PRAGMA table_info(document_versions)").fetchall()
            }
            if "storage_version_id" not in columns:
                connection.execute(
                    "ALTER TABLE document_versions ADD COLUMN storage_version_id TEXT"
                )

    def _write_object(self, source: BinaryIO, extension: str) -> StoredObject:
        if isinstance(self.storage, VersionedStorageBackend):
            return self.storage.write_versioned(source, extension, self.max_file_size_bytes)
        storage_key, file_size, checksum = self.storage.write(
            source, extension, self.max_file_size_bytes
        )
        return StoredObject(storage_key, file_size, checksum)

    def _rollback_object(self, stored: StoredObject) -> None:
        if self.storage_backend == "local":
            self.storage.remove(stored.storage_key)
        else:
            logger.error(
                "S3 object was uploaded but its metadata transaction failed; "
                "the object is retained because permanent deletion is disabled."
            )

    @staticmethod
    def _document(row: sqlite3.Row) -> Document:
        return Document(
            document_id=row["document_id"],
            version=row["version"],
            original_filename=row["original_filename"],
            extension=row["extension"],
            mime_type=row["mime_type"],
            file_size=row["file_size"],
            uploaded_at=row["uploaded_at"],
            sha256=row["sha256"],
            modified_at=row["modified_at"],
            status=row["status"],
            version_count=row["version_count"],
        )

    @staticmethod
    def _version(row: sqlite3.Row) -> DocumentVersion:
        return DocumentVersion(
            document_id=row["document_id"],
            version=row["version"],
            original_filename=row["original_filename"],
            extension=row["extension"],
            mime_type=row["mime_type"],
            file_size=row["file_size"],
            uploaded_at=row["uploaded_at"],
            sha256=row["sha256"],
        )

    def _document_query(self) -> str:
        return """
            SELECT d.document_id, d.modified_at, d.status, v.version,
                   v.original_filename, v.extension, v.mime_type, v.file_size,
                   v.uploaded_at, v.sha256,
                   (SELECT COUNT(*) FROM document_versions all_versions
                    WHERE all_versions.document_id = d.document_id) AS version_count
            FROM documents d
            JOIN document_versions v
              ON v.document_id = d.document_id AND v.version = d.current_version
        """

    def upload(self, filename: str | None, source: BinaryIO) -> Document:
        original_filename, extension = _safe_filename(filename)
        document_id = str(uuid4())
        now = _now()
        stored = self._write_object(source, extension)
        try:
            with self._connect() as connection:
                connection.execute("BEGIN IMMEDIATE")
                connection.execute(
                    "INSERT INTO documents VALUES (?, ?, ?, 1, 'active')",
                    (document_id, now, now),
                )
                connection.execute(
                    """INSERT INTO document_versions
                       (document_id, version, original_filename, stored_filename, extension,
                        mime_type, file_size, uploaded_at, sha256, storage_location, storage_version_id)
                       VALUES (?, 1, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                    (
                        document_id,
                        original_filename,
                        stored.storage_key,
                        extension,
                        MIME_TYPES[extension],
                        stored.file_size,
                        now,
                        stored.sha256,
                        self.storage_backend,
                        stored.version_id,
                    ),
                )
                connection.commit()
            return Document(
                document_id=document_id,
                version=1,
                original_filename=original_filename,
                extension=extension,
                mime_type=MIME_TYPES[extension],
                file_size=stored.file_size,
                uploaded_at=now,
                sha256=stored.sha256,
                modified_at=now,
                status="active",
                version_count=1,
            )
        except Exception:
            self._rollback_object(stored)
            raise

    def upload_version(self, document_id: str, filename: str | None, source: BinaryIO) -> Document:
        original_filename, extension = _safe_filename(filename)
        stored: StoredObject | None = None
        try:
            with self._connect() as connection:
                connection.execute("BEGIN IMMEDIATE")
                current = connection.execute(
                    """SELECT v.extension FROM documents d
                       JOIN document_versions v
                         ON v.document_id = d.document_id AND v.version = d.current_version
                       WHERE d.document_id = ? AND d.status = 'active'""",
                    (document_id,),
                ).fetchone()
                if current is None:
                    raise DocumentNotFoundError(document_id)
                if current["extension"] != extension:
                    raise InvalidDocumentError("A new version must use the same file type as the document.")
                version = connection.execute(
                    "SELECT COALESCE(MAX(version), 0) + 1 FROM document_versions WHERE document_id = ?",
                    (document_id,),
                ).fetchone()[0]
                stored = self._write_object(source, extension)
                now = _now()
                connection.execute(
                    """INSERT INTO document_versions
                       (document_id, version, original_filename, stored_filename, extension,
                        mime_type, file_size, uploaded_at, sha256, storage_location, storage_version_id)
                       VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                    (
                        document_id,
                        version,
                        original_filename,
                        stored.storage_key,
                        extension,
                        MIME_TYPES[extension],
                        stored.file_size,
                        now,
                        stored.sha256,
                        self.storage_backend,
                        stored.version_id,
                    ),
                )
                connection.execute(
                    "UPDATE documents SET current_version = ?, modified_at = ? WHERE document_id = ?",
                    (version, now, document_id),
                )
                connection.commit()
            return Document(
                document_id=document_id,
                version=version,
                original_filename=original_filename,
                extension=extension,
                mime_type=MIME_TYPES[extension],
                file_size=stored.file_size,
                uploaded_at=now,
                sha256=stored.sha256,
                modified_at=now,
                status="active",
                version_count=version,
            )
        except Exception:
            if stored is not None:
                self._rollback_object(stored)
            raise

    def list_documents(self, search: str | None = None) -> list[Document]:
        query = self._document_query() + " WHERE d.status = 'active'"
        params: tuple[str, ...] = ()
        if search and search.strip():
            query += " AND v.original_filename LIKE ? ESCAPE '\\'"
            escaped = search.strip().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
            params = (f"%{escaped}%",)
        query += " ORDER BY d.modified_at DESC"
        with self._connect() as connection:
            rows = connection.execute(query, params).fetchall()
        return [self._document(row) for row in rows]

    def get(self, document_id: str) -> Document:
        with self._connect() as connection:
            row = connection.execute(
                self._document_query() + " WHERE d.document_id = ? AND d.status = 'active'",
                (document_id,),
            ).fetchone()
        if row is None:
            raise DocumentNotFoundError(document_id)
        return self._document(row)

    def get_version(self, document_id: str, version: int | None = None) -> tuple[DocumentVersion, str]:
        metadata, reference, _ = self._get_version_entry(document_id, version)
        return metadata, reference.storage_key

    def _get_version_entry(
        self, document_id: str, version: int | None = None
    ) -> tuple[DocumentVersion, StorageReference, int]:
        with self._connect() as connection:
            if version is None:
                row = connection.execute(
                    """SELECT v.*, d.current_version FROM documents d JOIN document_versions v
                       ON v.document_id = d.document_id AND v.version = d.current_version
                       WHERE d.document_id = ? AND d.status = 'active'""",
                    (document_id,),
                ).fetchone()
            else:
                row = connection.execute(
                    """SELECT v.*, d.current_version FROM documents d JOIN document_versions v
                       ON v.document_id = d.document_id
                       WHERE d.document_id = ? AND v.version = ? AND d.status = 'active'""",
                    (document_id, version),
                ).fetchone()
        if row is None:
            raise DocumentNotFoundError(document_id)
        location = row["storage_location"] or "local"
        backend = self.storage_backends.get(location)
        if backend is None:
            raise OSError(f"Storage backend '{location}' is not configured.")
        return (
            self._version(row),
            StorageReference(row["stored_filename"], location, row["storage_version_id"]),
            row["current_version"],
        )

    def open_document_version(
        self, document_id: str, version: int | None = None
    ) -> tuple[DocumentVersion, BinaryIO]:
        metadata, reference, _ = self._get_version_entry(document_id, version)
        backend = self.storage_backends[reference.location]
        return metadata, open_verified(backend, reference, metadata.sha256)

    def restore_version(self, document_id: str, version: int) -> Document:
        metadata, reference, current_version = self._get_version_entry(document_id, version)
        if version == current_version:
            raise InvalidDocumentError("The current version is already active.")
        backend = self.storage_backends[reference.location]
        source = open_verified(backend, reference, metadata.sha256)
        try:
            return self.upload_version(document_id, metadata.original_filename, source)
        finally:
            source.close()

    def versions(self, document_id: str) -> list[DocumentVersion]:
        self.get(document_id)
        with self._connect() as connection:
            rows = connection.execute(
                "SELECT * FROM document_versions WHERE document_id = ? ORDER BY version DESC",
                (document_id,),
            ).fetchall()
        return [self._version(row) for row in rows]

    def delete(self, document_id: str) -> None:
        with self._connect() as connection:
            cursor = connection.execute(
                "UPDATE documents SET status = 'deleted', modified_at = ? WHERE document_id = ? AND status = 'active'",
                (_now(), document_id),
            )
            if cursor.rowcount == 0:
                raise DocumentNotFoundError(document_id)
            connection.commit()

    def stats(self) -> DocumentStats:
        with self._connect() as connection:
            documents = connection.execute(
                self._document_query() + " WHERE d.status = 'active' ORDER BY d.modified_at DESC"
            ).fetchall()
            by_file_type = {
                row["extension"]: row["count"]
                for row in connection.execute(
                    """SELECT v.extension, COUNT(*) AS count
                       FROM documents d JOIN document_versions v
                         ON v.document_id = d.document_id AND v.version = d.current_version
                       WHERE d.status = 'active' GROUP BY v.extension ORDER BY v.extension"""
                )
            }
            total_storage_bytes = connection.execute(
                "SELECT COALESCE(SUM(file_size), 0) FROM document_versions"
            ).fetchone()[0]
        current_documents = [self._document(row) for row in documents]
        return DocumentStats(
            total_documents=len(current_documents),
            total_storage_bytes=total_storage_bytes,
            by_file_type=by_file_type,
            recent_uploads=current_documents[:5],
        )

    def health(self) -> None:
        with self._connect() as connection:
            connection.execute("SELECT 1").fetchone()

        self.storage.health()

    def open(self, storage_key: str) -> BinaryIO:
        return self.storage.open(storage_key)


def create_service(
    database_path: Path,
    storage_path: Path,
    max_file_size_bytes: int,
    storage_backend: Literal["local", "s3"] = "local",
    aws_region: str = "ap-south-1",
    s3_bucket_name: str = "cloudvault-backup-ap-south-1",
) -> CloudVaultService:
    local_storage = LocalFileStorage(storage_path)
    if storage_backend == "s3":
        storage: StorageBackend = S3FileStorage(s3_bucket_name, aws_region)
    else:
        storage = local_storage
    return CloudVaultService(
        database_path=database_path,
        storage=storage,
        max_file_size_bytes=max_file_size_bytes,
        storage_backend=storage_backend,
        local_storage=local_storage,
    )


def translate_upload_error(error: ValueError) -> tuple[int, str]:
    if isinstance(error, UploadTooLargeError):
        return 413, str(error)
    return 400, str(error)
