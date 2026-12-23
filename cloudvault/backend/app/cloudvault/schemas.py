from pydantic import BaseModel, ConfigDict

from app.cloudvault.models import Document, DocumentStats, DocumentVersion


class DocumentResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    document_id: str
    original_filename: str
    extension: str
    mime_type: str
    file_size: int
    uploaded_at: str
    modified_at: str
    version: int
    version_count: int
    sha256: str
    status: str

    @classmethod
    def from_document(cls, document: Document) -> "DocumentResponse":
        return cls(
            document_id=document.document_id,
            original_filename=document.original_filename,
            extension=document.extension,
            mime_type=document.mime_type,
            file_size=document.file_size,
            uploaded_at=document.uploaded_at,
            modified_at=document.modified_at,
            version=document.version,
            version_count=document.version_count,
            sha256=document.sha256,
            status=document.status,
        )


class VersionResponse(BaseModel):
    document_id: str
    version: int
    original_filename: str
    extension: str
    mime_type: str
    file_size: int
    uploaded_at: str
    sha256: str

    @classmethod
    def from_version(cls, version: DocumentVersion) -> "VersionResponse":
        return cls(**version.__dict__)


class DocumentListResponse(BaseModel):
    documents: list[DocumentResponse]
    total: int


class StatsResponse(BaseModel):
    total_documents: int
    total_storage_bytes: int
    by_file_type: dict[str, int]
    recent_uploads: list[DocumentResponse]

    @classmethod
    def from_stats(cls, stats: DocumentStats) -> "StatsResponse":
        return cls(
            total_documents=stats.total_documents,
            total_storage_bytes=stats.total_storage_bytes,
            by_file_type=stats.by_file_type,
            recent_uploads=[DocumentResponse.from_document(item) for item in stats.recent_uploads],
        )


class HealthResponse(BaseModel):
    status: str
    storage: str
    database: str
    max_upload_bytes: int
