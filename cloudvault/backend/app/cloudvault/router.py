import sqlite3
from urllib.parse import quote

from fastapi import APIRouter, File, HTTPException, Query, UploadFile
from fastapi.responses import StreamingResponse

from app.cloudvault.models import Document
from app.cloudvault.schemas import (
    DocumentListResponse,
    DocumentResponse,
    HealthResponse,
    StatsResponse,
    VersionResponse,
)
from app.cloudvault.service import (
    CloudVaultService,
    DocumentNotFoundError,
    InvalidDocumentError,
    create_service,
    translate_upload_error,
)
from app.cloudvault.storage import IntegrityCheckError
from app.config import get_settings

settings = get_settings()
service: CloudVaultService = create_service(
    settings.cloudvault_database_path,
    settings.cloudvault_storage_path,
    settings.cloudvault_max_file_size_bytes,
    settings.storage_backend,
    settings.aws_region,
    settings.s3_bucket_name,
)
router = APIRouter(tags=["CloudVault"])


def _document_response(document: Document) -> DocumentResponse:
    return DocumentResponse.from_document(document)


def _not_found() -> HTTPException:
    return HTTPException(status_code=404, detail="Document not found.")


def _file_chunks(source):
    try:
        while chunk := source.read(1024 * 1024):
            yield chunk
    finally:
        source.close()


@router.get("/health", response_model=HealthResponse)
def cloudvault_health() -> HealthResponse:
    try:
        service.health()
    except (OSError, RuntimeError, sqlite3.Error) as error:
        raise HTTPException(status_code=503, detail="CloudVault storage is unavailable.") from error
    return HealthResponse(
        status="ok",
        storage=service.storage_backend,
        database="ok",
        max_upload_bytes=service.max_file_size_bytes,
    )


@router.get("/stats", response_model=StatsResponse)
def cloudvault_stats() -> StatsResponse:
    return StatsResponse.from_stats(service.stats())


@router.get("/documents", response_model=DocumentListResponse)
def list_documents(q: str | None = Query(default=None, max_length=255)) -> DocumentListResponse:
    documents = service.list_documents(q)
    return DocumentListResponse(
        documents=[_document_response(document) for document in documents],
        total=len(documents),
    )


@router.post("/documents/upload", response_model=DocumentResponse, status_code=201)
def upload_document(file: UploadFile = File(...)) -> DocumentResponse:
    try:
        return _document_response(service.upload(file.filename, file.file))
    except ValueError as error:
        status_code, detail = translate_upload_error(error)
        raise HTTPException(status_code=status_code, detail=detail) from error
    except (OSError, RuntimeError) as error:
        raise HTTPException(status_code=503, detail="CloudVault storage is unavailable.") from error
    finally:
        file.file.close()


@router.get("/documents/{document_id}", response_model=DocumentResponse)
def get_document(document_id: str) -> DocumentResponse:
    try:
        return _document_response(service.get(document_id))
    except DocumentNotFoundError as error:
        raise _not_found() from error


@router.get("/documents/{document_id}/versions", response_model=list[VersionResponse])
def list_document_versions(document_id: str) -> list[VersionResponse]:
    try:
        return [VersionResponse.from_version(version) for version in service.versions(document_id)]
    except DocumentNotFoundError as error:
        raise _not_found() from error


@router.post("/documents/{document_id}/versions", response_model=DocumentResponse)
def upload_document_version(document_id: str, file: UploadFile = File(...)) -> DocumentResponse:
    try:
        return _document_response(service.upload_version(document_id, file.filename, file.file))
    except DocumentNotFoundError as error:
        raise _not_found() from error
    except ValueError as error:
        status_code, detail = translate_upload_error(error)
        raise HTTPException(status_code=status_code, detail=detail) from error
    except (OSError, RuntimeError) as error:
        raise HTTPException(status_code=503, detail="CloudVault storage is unavailable.") from error
    finally:
        file.file.close()


@router.post(
    "/documents/{document_id}/versions/{version}/restore",
    response_model=DocumentResponse,
)
def restore_document_version(document_id: str, version: int) -> DocumentResponse:
    try:
        return _document_response(service.restore_version(document_id, version))
    except DocumentNotFoundError as error:
        raise _not_found() from error
    except InvalidDocumentError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error
    except IntegrityCheckError as error:
        raise HTTPException(status_code=500, detail="Document integrity verification failed.") from error
    except FileNotFoundError as error:
        raise HTTPException(status_code=404, detail="Document content not found.") from error
    except (OSError, RuntimeError) as error:
        raise HTTPException(status_code=503, detail="CloudVault storage is unavailable.") from error


@router.get("/documents/{document_id}/download")
@router.get("/documents/{document_id}/versions/{version}/download")
def download_document(document_id: str, version: int | None = None) -> StreamingResponse:
    try:
        metadata, source = service.open_document_version(document_id, version)
        return StreamingResponse(
            _file_chunks(source),
            media_type=metadata.mime_type,
            headers={
                "Content-Disposition": f"attachment; filename*=UTF-8''{quote(metadata.original_filename)}"
            },
        )
    except DocumentNotFoundError as error:
        raise _not_found() from error
    except IntegrityCheckError as error:
        raise HTTPException(status_code=500, detail="Document integrity verification failed.") from error
    except FileNotFoundError as error:
        raise HTTPException(status_code=404, detail="Document content not found.") from error
    except ValueError as error:
        raise HTTPException(status_code=400, detail="Invalid document version.") from error
    except (OSError, RuntimeError) as error:
        raise HTTPException(status_code=503, detail="Document storage is unavailable.") from error


@router.delete("/documents/{document_id}", status_code=204)
def delete_document(document_id: str) -> None:
    try:
        service.delete(document_id)
    except DocumentNotFoundError as error:
        raise _not_found() from error
