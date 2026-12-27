from datetime import datetime
from typing import Any, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field


DocumentStatus = Literal[
    "pending",
    "extracting",
    "chunking",
    "embedding",
    "indexing",
    "indexed",
    "failed",
]
LlmMode = Literal["gemini", "ollama", "ollama_fallback"]


class DocumentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    title: str
    filename: str
    file_type: str
    language: str
    historical_period: Optional[str]
    source_url: Optional[str]
    status: DocumentStatus
    progress_percent: int
    progress_detail: Optional[str]
    error: Optional[str]
    num_pages: int
    num_chunks: int
    created_at: datetime


class ConversationTurn(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(min_length=1, max_length=2000)
    source_chunk_ids: list[int] = Field(default_factory=list, max_length=8)


class QueryRequest(BaseModel):
    question: str = Field(min_length=1, max_length=10_000)
    answer_language: Optional[str] = Field(default=None, max_length=64)
    history: list[ConversationTurn] = Field(default_factory=list, max_length=6)
    llm_mode: LlmMode = "ollama_fallback"
    book_number: Optional[str] = Field(default=None, pattern=r"^\d{2}$")
    parvan: Optional[int] = Field(default=None, ge=0, le=99)
    line_id: Optional[str] = Field(default=None, pattern=r"^\d{8}[A-Za-z]$")
    section_header: Optional[str] = Field(default=None, max_length=256)


class Citation(BaseModel):
    chunk_db_id: int
    document_id: str
    title: str
    page_start: int
    page_end: int
    excerpt: str


class FusedHit(BaseModel):
    chunk_id: int
    score: float


class RetrievalDiagnostics(BaseModel):
    dense_hits: list[int]
    sparse_hits: list[int]
    fused: list[FusedHit]
    reranked: list[FusedHit]
    chunk_ids: list[int]


class QueryResponse(BaseModel):
    answer: str
    answer_language: str
    citations: list[Citation]
    used_chunk_ids: list[int]
    retrieval: RetrievalDiagnostics


class HealthResponse(BaseModel):
    status: str
    dense_vectors: int
    sparse_docs: int

class HomeResponse(BaseModel):
    status: str
    message: str


class Credentials(BaseModel):
    username: str = Field(min_length=3, max_length=32, pattern=r"^[A-Za-z0-9_.-]+$")
    password: str = Field(min_length=8, max_length=128)


class UserOut(BaseModel):
    id: str
    username: str


class AuthTokenOut(BaseModel):
    access_token: str
    token_type: Literal["bearer"] = "bearer"
    user: UserOut


class ChatMessageData(BaseModel):
    id: str = Field(min_length=1, max_length=128)
    conversationId: str = Field(min_length=1, max_length=128)
    role: Literal["user", "assistant"]
    content: str = Field(max_length=100_000)
    timestamp: int = Field(ge=0)
    status: Literal[
        "pending", "uploading", "indexing", "querying",
        "completed", "stopped", "failed",
    ]
    sources: list[dict[str, Any]] = Field(default_factory=list, max_length=50)
    language: str = Field(min_length=1, max_length=32)
    errorDetails: Optional[str] = Field(default=None, max_length=2_000)
    progressDetail: Optional[str] = Field(default=None, max_length=500)
    responseTimeMs: Optional[int] = Field(default=None, ge=0)
    attachment: Optional[dict[str, Any]] = None
    feedback: Optional[Literal["up", "down"]] = None


class ChatUpsertRequest(BaseModel):
    title: str = Field(min_length=1, max_length=80)
    pinned: bool = False
    saved: bool = False
    timestamp: int = Field(ge=0)
    messages: list[ChatMessageData] = Field(max_length=500)


class ChatConversationOut(ChatUpsertRequest):
    id: str
