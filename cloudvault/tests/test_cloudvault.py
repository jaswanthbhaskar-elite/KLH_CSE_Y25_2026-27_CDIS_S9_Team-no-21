import hashlib
import io
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.cloudvault.service import CloudVaultService, create_service
from app.cloudvault.storage import LocalFileStorage, S3FileStorage, StoredObject, UploadTooLargeError
from app.main import app


@pytest.fixture
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> TestClient:
    service = create_service(
        tmp_path / "metadata.sqlite3",
        tmp_path / "blobs",
        max_file_size_bytes=8,
    )
    monkeypatch.setattr("app.cloudvault.router.service", service)
    return TestClient(app)


def test_upload_list_download_and_checksum(client: TestClient) -> None:
    content = b"cloudvault"
    response = client.post(
        "/api/cloudvault/documents/upload",
        files={"file": ("notes.txt", content, "text/plain")},
    )

    assert response.status_code == 413
    assert client.get("/api/cloudvault/documents").json()["total"] == 0

    content = b"safe"
    response = client.post(
        "/api/cloudvault/documents/upload",
        files={"file": ("notes.txt", content, "text/plain")},
    )
    assert response.status_code == 201
    uploaded = response.json()
    assert uploaded["sha256"] == hashlib.sha256(content).hexdigest()
    assert "storage" not in response.text
    assert client.get(f"/api/cloudvault/documents/{uploaded['document_id']}").json()["document_id"] == uploaded["document_id"]

    listed = client.get("/api/cloudvault/documents?q=notes").json()
    assert listed["total"] == 1
    assert listed["documents"][0]["document_id"] == uploaded["document_id"]

    downloaded = client.get(f"/api/cloudvault/documents/{uploaded['document_id']}/download")
    assert downloaded.status_code == 200
    assert downloaded.content == content


def test_upload_rejects_unsupported_and_empty_files(client: TestClient) -> None:
    unsupported = client.post(
        "/api/cloudvault/documents/upload",
        files={"file": ("script.exe", b"no", "application/octet-stream")},
    )
    empty = client.post(
        "/api/cloudvault/documents/upload",
        files={"file": ("empty.pdf", b"", "application/pdf")},
    )

    assert unsupported.status_code == 400
    assert empty.status_code == 400
    assert client.get("/api/cloudvault/documents").json()["total"] == 0


def test_upload_sanitizes_path_traversal_filename(client: TestClient, tmp_path: Path) -> None:
    response = client.post(
        "/api/cloudvault/documents/upload",
        files={"file": ("../../private.txt", b"safe", "text/plain")},
    )

    assert response.status_code == 201
    assert response.json()["original_filename"] == "private.txt"
    assert "storage_location" not in response.json()
    blobs = list((tmp_path / "blobs").iterdir())
    assert len(blobs) == 1
    assert blobs[0].name != "private.txt"


def test_storage_uuid_collision_preserves_existing_blob(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    storage = LocalFileStorage(tmp_path / "blobs")
    key = f"{'0' * 32}.txt"
    existing = storage.path_for(key)
    existing.write_bytes(b"existing")
    monkeypatch.setattr("app.cloudvault.storage.uuid4", lambda: SimpleNamespace(hex="0" * 32))

    with pytest.raises(FileExistsError):
        storage.write(io.BytesIO(b"new"), ".txt", max_bytes=10)

    assert existing.read_bytes() == b"existing"


def test_versions_are_immutable_and_old_versions_downloadable(
    client: TestClient, tmp_path: Path
) -> None:
    first_content = b"first"
    created = client.post(
        "/api/cloudvault/documents/upload",
        files={"file": ("report.pdf", first_content, "application/pdf")},
    ).json()
    document_id = created["document_id"]

    updated = client.post(
        f"/api/cloudvault/documents/{document_id}/versions",
        files={"file": ("report-v2.pdf", b"second", "application/pdf")},
    )
    assert updated.status_code == 200
    assert updated.json()["document_id"] == document_id
    assert updated.json()["version"] == 2
    assert updated.json()["version_count"] == 2

    versions = client.get(f"/api/cloudvault/documents/{document_id}/versions").json()
    assert [version["version"] for version in versions] == [2, 1]
    assert client.get(
        f"/api/cloudvault/documents/{document_id}/versions/1/download"
    ).content == first_content
    assert client.get(f"/api/cloudvault/documents/{document_id}/download").content == b"second"

    invalid_version = client.post(
        f"/api/cloudvault/documents/{document_id}/versions",
        files={"file": ("report.txt", b"bad", "text/plain")},
    )
    assert invalid_version.status_code == 400
    assert len(list((tmp_path / "blobs").iterdir())) == 2
    assert client.get(f"/api/cloudvault/documents/{document_id}/versions").json()[0]["version"] == 2
    restored = client.post(
        f"/api/cloudvault/documents/{document_id}/versions/1/restore"
    )
    assert restored.status_code == 200
    assert restored.json()["version"] == 3
    assert client.get(f"/api/cloudvault/documents/{document_id}/download").content == first_content
    assert client.get(
        f"/api/cloudvault/documents/{document_id}/versions/2/download"
    ).content == b"second"
    assert len(list((tmp_path / "blobs").iterdir())) == 3


def test_delete_is_soft_and_missing_documents_return_404(client: TestClient, tmp_path: Path) -> None:
    uploaded = client.post(
        "/api/cloudvault/documents/upload",
        files={"file": ("delete.csv", b"a,b", "text/csv")},
    ).json()
    document_id = uploaded["document_id"]

    deleted = client.delete(f"/api/cloudvault/documents/{document_id}")
    assert deleted.status_code == 204
    assert client.get(f"/api/cloudvault/documents/{document_id}").status_code == 404
    assert client.get("/api/cloudvault/documents").json()["total"] == 0
    assert client.delete(f"/api/cloudvault/documents/{document_id}").status_code == 404
    assert len(list((tmp_path / "blobs").iterdir())) == 1
    assert client.get("/api/cloudvault/stats").json()["total_storage_bytes"] == 3


def test_stats_and_health(client: TestClient) -> None:
    client.post(
        "/api/cloudvault/documents/upload",
        files={"file": ("photo.png", b"pixels", "image/png")},
    )

    assert client.get("/api/cloudvault/health").json() == {
        "status": "ok",
        "storage": "local",
        "database": "ok",
        "max_upload_bytes": 8,
    }
    stats = client.get("/api/cloudvault/stats").json()
    assert stats["total_documents"] == 1
    assert stats["total_storage_bytes"] == 6
    assert stats["by_file_type"] == {".png": 1}


class FakeS3Storage:
    def __init__(self) -> None:
        self.objects: dict[tuple[str, str], bytes] = {}
        self.latest: dict[str, str] = {}
        self.fail_writes = False

    def write(self, source, extension, max_bytes):
        stored = self.write_versioned(source, extension, max_bytes)
        return stored.storage_key, stored.file_size, stored.sha256

    def write_versioned(self, source, extension, max_bytes):
        if self.fail_writes:
            raise OSError("fake S3 write failure")
        content = source.read()
        if len(content) > max_bytes:
            raise ValueError(f"File exceeds the {max_bytes}-byte upload limit.")
        if not content:
            raise ValueError("Empty files are not allowed.")
        key = f"documents/{uuid4().hex}/{uuid4().hex}{extension}"
        version_id = uuid4().hex
        self.objects[(key, version_id)] = content
        self.latest[key] = version_id
        return StoredObject(key, len(content), hashlib.sha256(content).hexdigest(), version_id)

    def remove(self, storage_key):
        raise RuntimeError("Permanent removal of S3 objects is disabled.")

    def open(self, storage_key):
        return self.open_version(storage_key, self.latest[storage_key])

    def open_version(self, storage_key, version_id):
        try:
            return io.BytesIO(self.objects[(storage_key, version_id)])
        except KeyError as error:
            raise FileNotFoundError(storage_key) from error

    def health(self):
        return None


@pytest.fixture
def s3_client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> tuple[TestClient, FakeS3Storage]:
    storage = FakeS3Storage()
    local = LocalFileStorage(tmp_path / "blobs")
    service = CloudVaultService(
        tmp_path / "metadata.sqlite3",
        storage,
        max_file_size_bytes=1024,
        storage_backend="s3",
        local_storage=local,
    )
    monkeypatch.setattr("app.cloudvault.router.service", service)
    return TestClient(app), storage


def test_s3_upload_download_restore_and_exact_history(s3_client) -> None:
    client, storage = s3_client
    created = client.post(
        "/api/cloudvault/documents/upload",
        files={"file": ("report.txt", b"first", "text/plain")},
    )
    assert created.status_code == 201
    document = created.json()

    updated = client.post(
        f"/api/cloudvault/documents/{document['document_id']}/versions",
        files={"file": ("report.txt", b"second", "text/plain")},
    )
    assert updated.status_code == 200
    versions = client.get(
        f"/api/cloudvault/documents/{document['document_id']}/versions"
    ).json()
    assert [version["version"] for version in versions] == [2, 1]
    assert client.get(
        f"/api/cloudvault/documents/{document['document_id']}/versions/1/download"
    ).content == b"first"

    restored = client.post(
        f"/api/cloudvault/documents/{document['document_id']}/versions/1/restore"
    )
    assert restored.status_code == 200
    assert restored.json()["version"] == 3
    assert client.get(
        f"/api/cloudvault/documents/{document['document_id']}/download"
    ).content == b"first"
    assert len(storage.objects) == 3
    assert client.get("/api/cloudvault/health").json()["storage"] == "s3"


def test_s3_download_verifies_checksum_and_missing_version(client: TestClient, tmp_path: Path, monkeypatch):
    storage = FakeS3Storage()
    service = CloudVaultService(
        tmp_path / "metadata.sqlite3",
        storage,
        max_file_size_bytes=1024,
        storage_backend="s3",
        local_storage=LocalFileStorage(tmp_path / "blobs"),
    )
    monkeypatch.setattr("app.cloudvault.router.service", service)
    uploaded = client.post(
        "/api/cloudvault/documents/upload",
        files={"file": ("report.txt", b"trusted", "text/plain")},
    ).json()
    key, version_id = next(iter(storage.objects))
    storage.objects[(key, version_id)] = b"corrupted"

    response = client.get(
        f"/api/cloudvault/documents/{uploaded['document_id']}/download"
    )
    assert response.status_code == 500
    assert response.json()["detail"] == "Document integrity verification failed."

    storage.objects.pop((key, version_id))
    missing = client.get(f"/api/cloudvault/documents/{uploaded['document_id']}/download")
    assert missing.status_code == 404


def test_s3_upload_failure_does_not_create_metadata(s3_client) -> None:
    client, storage = s3_client
    storage.fail_writes = True

    response = client.post(
        "/api/cloudvault/documents/upload",
        files={"file": ("report.txt", b"content", "text/plain")},
    )

    assert response.status_code == 503
    assert client.get("/api/cloudvault/documents").json()["total"] == 0


def test_s3_adapter_uses_sse_and_returns_version_id() -> None:
    from unittest.mock import Mock

    client = Mock()
    client.put_object.return_value = {"VersionId": "s3-version-1"}
    storage = S3FileStorage("test-bucket", "ap-south-1", client=client)

    stored = storage.write_versioned(io.BytesIO(b"payload"), ".txt", max_bytes=20)

    assert stored.version_id == "s3-version-1"
    assert stored.sha256 == hashlib.sha256(b"payload").hexdigest()
    request = client.put_object.call_args.kwargs
    assert request["Bucket"] == "test-bucket"
    assert request["ServerSideEncryption"] == "AES256"
    assert request["Key"].startswith("documents/")
    assert "report" not in request["Key"]


def test_s3_adapter_downloads_exact_object_version_and_enforces_limit() -> None:
    from unittest.mock import Mock

    client = Mock()
    body = io.BytesIO(b"historical")
    client.get_object.return_value = {"Body": body}
    storage = S3FileStorage("test-bucket", "ap-south-1", client=client)

    assert storage.open_version("documents/key", "version-7").read() == b"historical"
    assert client.get_object.call_args.kwargs == {
        "Bucket": "test-bucket",
        "Key": "documents/key",
        "VersionId": "version-7",
    }

    with pytest.raises(UploadTooLargeError):
        storage.write_versioned(io.BytesIO(b"too large"), ".txt", max_bytes=2)
    client.put_object.assert_not_called()


def test_legacy_database_migration_preserves_local_download(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    database_path = tmp_path / "legacy.sqlite3"
    blob_path = tmp_path / "blobs"
    local = LocalFileStorage(blob_path)
    storage_key = f"{'a' * 32}.txt"
    content = b"legacy"
    local.path_for(storage_key).write_bytes(content)
    now = datetime.now(timezone.utc).isoformat()
    document_id = str(uuid4())
    connection = sqlite3.connect(database_path)
    connection.executescript(
        """
        CREATE TABLE documents (
            document_id TEXT PRIMARY KEY, uploaded_at TEXT NOT NULL, modified_at TEXT NOT NULL,
            current_version INTEGER NOT NULL, status TEXT NOT NULL
        );
        CREATE TABLE document_versions (
            document_id TEXT NOT NULL REFERENCES documents(document_id), version INTEGER NOT NULL,
            original_filename TEXT NOT NULL, stored_filename TEXT NOT NULL UNIQUE,
            extension TEXT NOT NULL, mime_type TEXT NOT NULL, file_size INTEGER NOT NULL,
            uploaded_at TEXT NOT NULL, sha256 TEXT NOT NULL, storage_location TEXT NOT NULL,
            PRIMARY KEY (document_id, version)
        );
        """
    )
    connection.execute(
        "INSERT INTO documents VALUES (?, ?, ?, 1, 'active')", (document_id, now, now)
    )
    connection.execute(
        """INSERT INTO document_versions VALUES (?, 1, 'legacy.txt', ?, '.txt',
           'text/plain', ?, ?, ?, 'local')""",
        (document_id, storage_key, len(content), now, hashlib.sha256(content).hexdigest()),
    )
    connection.commit()
    connection.close()

    s3_storage = FakeS3Storage()
    service = CloudVaultService(
        database_path,
        s3_storage,
        max_file_size_bytes=1024,
        storage_backend="s3",
        local_storage=local,
    )
    monkeypatch.setattr("app.cloudvault.router.service", service)
    client = TestClient(app)
    downloaded = client.get(f"/api/cloudvault/documents/{document_id}/download")

    assert downloaded.status_code == 200
    assert downloaded.content == content
    assert local.path_for(storage_key).exists()
    updated = client.post(
        f"/api/cloudvault/documents/{document_id}/versions",
        files={"file": ("legacy.txt", b"new S3 version", "text/plain")},
    )
    assert updated.status_code == 200
    assert client.get(
        f"/api/cloudvault/documents/{document_id}/versions/1/download"
    ).content == content
    restored = client.post(
        f"/api/cloudvault/documents/{document_id}/versions/1/restore"
    )
    assert restored.status_code == 200
    assert restored.json()["version"] == 3
    assert client.get(f"/api/cloudvault/documents/{document_id}/download").content == content
    assert client.get(
        f"/api/cloudvault/documents/{document_id}/versions/2/download"
    ).content == b"new S3 version"
    with sqlite3.connect(database_path) as connection:
        columns = {row[1] for row in connection.execute("PRAGMA table_info(document_versions)")}
        location = connection.execute(
            "SELECT storage_location, storage_version_id FROM document_versions "
            "WHERE document_id = ? ORDER BY version",
            (document_id,),
        ).fetchall()
    assert "storage_version_id" in columns
    assert location[0][0] == "local"
    assert location[0][1] is None
    assert location[1][0] == "s3"
    assert location[1][1]
