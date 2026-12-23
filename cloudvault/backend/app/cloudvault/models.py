from dataclasses import dataclass


@dataclass(frozen=True)
class DocumentVersion:
    document_id: str
    version: int
    original_filename: str
    extension: str
    mime_type: str
    file_size: int
    uploaded_at: str
    sha256: str


@dataclass(frozen=True)
class Document(DocumentVersion):
    modified_at: str
    status: str
    version_count: int


@dataclass(frozen=True)
class DocumentStats:
    total_documents: int
    total_storage_bytes: int
    by_file_type: dict[str, int]
    recent_uploads: list[Document]
