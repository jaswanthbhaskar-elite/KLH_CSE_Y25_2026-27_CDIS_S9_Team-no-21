import hashlib
import hmac
import logging
import os
import re
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import BinaryIO, Protocol, runtime_checkable
from uuid import uuid4

import boto3
from botocore.exceptions import BotoCoreError, ClientError

logger = logging.getLogger(__name__)


class UploadTooLargeError(ValueError):
    pass


class IntegrityCheckError(OSError):
    pass


class StorageObjectNotFoundError(FileNotFoundError):
    pass


@dataclass(frozen=True)
class StoredObject:
    storage_key: str
    file_size: int
    sha256: str
    version_id: str | None = None


@dataclass(frozen=True)
class StorageReference:
    storage_key: str
    location: str
    version_id: str | None = None


class StorageBackend(Protocol):
    def write(self, source: BinaryIO, extension: str, max_bytes: int) -> tuple[str, int, str]: ...

    def remove(self, storage_key: str) -> None: ...

    def open(self, storage_key: str) -> BinaryIO: ...

    def health(self) -> None: ...


@runtime_checkable
class VersionedStorageBackend(StorageBackend, Protocol):
    def write_versioned(self, source: BinaryIO, extension: str, max_bytes: int) -> StoredObject: ...

    def open_version(self, storage_key: str, version_id: str | None) -> BinaryIO: ...


class LocalFileStorage:
    def __init__(self, root: Path) -> None:
        self.root = root.resolve()
        self.root.mkdir(parents=True, exist_ok=True)

    def write(self, source: BinaryIO, extension: str, max_bytes: int) -> tuple[str, int, str]:
        storage_key = f"{uuid4().hex}{extension}"
        destination = self.path_for(storage_key)
        digest = hashlib.sha256()
        size = 0
        created = False
        try:
            with destination.open("xb") as target:
                created = True
                while chunk := source.read(1024 * 1024):
                    size += len(chunk)
                    if size > max_bytes:
                        raise UploadTooLargeError(f"File exceeds the {max_bytes}-byte upload limit.")
                    digest.update(chunk)
                    target.write(chunk)
                target.flush()
                os.fsync(target.fileno())
        except Exception:
            if created:
                destination.unlink(missing_ok=True)
            raise
        if size == 0:
            destination.unlink(missing_ok=True)
            raise ValueError("Empty files are not allowed.")
        return storage_key, size, digest.hexdigest()

    def path_for(self, storage_key: str) -> Path:
        if not re.fullmatch(r"[a-f0-9]{32}\.[a-z0-9]{1,10}", storage_key):
            raise ValueError("Invalid storage key.")
        candidate = (self.root / storage_key).resolve()
        if candidate.parent != self.root:
            raise ValueError("Invalid storage key.")
        return candidate

    def remove(self, storage_key: str) -> None:
        self.path_for(storage_key).unlink(missing_ok=True)

    def open(self, storage_key: str) -> BinaryIO:
        return self.path_for(storage_key).open("rb")

    def health(self) -> None:
        self.root.stat()


class S3FileStorage:
    def __init__(self, bucket_name: str, region: str, client=None) -> None:
        self.bucket_name = bucket_name
        self.region = region
        self.client = client if client is not None else boto3.client("s3", region_name=region)

    def write(self, source: BinaryIO, extension: str, max_bytes: int) -> tuple[str, int, str]:
        stored = self.write_versioned(source, extension, max_bytes)
        return stored.storage_key, stored.file_size, stored.sha256

    def write_versioned(self, source: BinaryIO, extension: str, max_bytes: int) -> StoredObject:
        storage_key = f"documents/{uuid4().hex}/{uuid4().hex}{extension}"
        digest = hashlib.sha256()
        size = 0
        with tempfile.SpooledTemporaryFile(max_size=8 * 1024 * 1024, mode="w+b") as body:
            while chunk := source.read(1024 * 1024):
                size += len(chunk)
                if size > max_bytes:
                    raise UploadTooLargeError(f"File exceeds the {max_bytes}-byte upload limit.")
                digest.update(chunk)
                body.write(chunk)
            if size == 0:
                raise ValueError("Empty files are not allowed.")
            body.seek(0)
            try:
                response = self.client.put_object(
                    Bucket=self.bucket_name,
                    Key=storage_key,
                    Body=body,
                    ServerSideEncryption="AES256",
                )
            except (BotoCoreError, ClientError) as error:
                raise OSError("S3 storage request failed.") from error
        version_id = response.get("VersionId")
        if not version_id:
            logger.error(
                "S3 upload returned no VersionId; the object is retained. "
                "Confirm that bucket versioning is enabled."
            )
            raise OSError("S3 did not return an object version ID; verify bucket versioning is enabled.")
        return StoredObject(storage_key, size, digest.hexdigest(), version_id)

    def remove(self, storage_key: str) -> None:
        raise RuntimeError("Permanent removal of S3 objects is disabled.")

    def open(self, storage_key: str) -> BinaryIO:
        return self.open_version(storage_key, None)

    def open_version(self, storage_key: str, version_id: str | None) -> BinaryIO:
        try:
            request = {"Bucket": self.bucket_name, "Key": storage_key}
            if version_id:
                request["VersionId"] = version_id
            response = self.client.get_object(**request)
            return response["Body"]
        except ClientError as error:
            code = error.response.get("Error", {}).get("Code")
            if code in {"NoSuchKey", "NoSuchVersion", "404", "NotFound"}:
                raise StorageObjectNotFoundError("Stored S3 object was not found.") from error
            raise OSError("S3 storage request failed.") from error
        except BotoCoreError as error:
            raise OSError("S3 storage request failed.") from error

    def health(self) -> None:
        try:
            self.client.head_bucket(Bucket=self.bucket_name)
        except (BotoCoreError, ClientError) as error:
            raise OSError("S3 storage is unavailable.") from error


def open_verified(
    backend: StorageBackend,
    reference: StorageReference,
    expected_sha256: str,
) -> BinaryIO:
    if reference.location == "s3":
        if not reference.version_id:
            raise StorageObjectNotFoundError("Stored S3 object version is missing.")
        if not isinstance(backend, VersionedStorageBackend):
            raise OSError("The configured S3 backend cannot open object versions.")
        source = backend.open_version(reference.storage_key, reference.version_id)
    else:
        source = backend.open(reference.storage_key)

    verified = tempfile.SpooledTemporaryFile(max_size=8 * 1024 * 1024, mode="w+b")
    digest = hashlib.sha256()
    try:
        while chunk := source.read(1024 * 1024):
            digest.update(chunk)
            verified.write(chunk)
        if not hmac.compare_digest(digest.hexdigest(), expected_sha256):
            raise IntegrityCheckError("Stored document integrity verification failed.")
        verified.seek(0)
        return verified
    except Exception:
        verified.close()
        raise
    finally:
        source.close()
