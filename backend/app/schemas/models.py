from __future__ import annotations

from typing import Any, Dict, List, Optional
from pydantic import BaseModel, EmailStr, Field


# ==============================================================================
# Auth
# ==============================================================================
class UserRegisterRequest(BaseModel):
    full_name: str = Field(..., min_length=2, max_length=100)
    email: EmailStr
    password: str = Field(..., min_length=8, max_length=128)


class UserLoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(..., min_length=1, max_length=128)


class UserResponse(BaseModel):
    id: str
    full_name: str
    email: str
    created_at: str
    role: str = "user"


class AuthTokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int
    user: UserResponse


class ProfileUpdateRequest(BaseModel):
    full_name: str = Field(..., min_length=2, max_length=100)


# ==============================================================================
# Documents
# ==============================================================================
class DocumentStatusResponse(BaseModel):
    id: str
    status: str
    progress: int
    current_stage: str
    error_message: Optional[str] = None
    updated_at: str
    chunk_count: int = 0
    entity_count: int = 0
    relationship_count: int = 0


class DocumentResponse(BaseModel):
    id: str
    filename: str
    original_filename: str
    file_type: str
    file_size: int
    page_count: int = 0
    word_count: int = 0
    chunk_count: int = 0
    entity_count: int = 0
    relationship_count: int = 0
    status: str
    progress: int = 0
    current_stage: str = "Uploaded"
    ocr_used: bool = False
    error_message: Optional[str] = None
    tags: List[str] = Field(default_factory=list)
    created_at: str
    updated_at: str


# ==============================================================================
# Knowledge Graph
# ==============================================================================
ENTITY_CATEGORIES = [
    "Person",
    "Organization",
    "Company",
    "Technology",
    "Research Topic",
    "Scientific Concept",
    "Project",
    "Location",
    "Event",
    "Product",
    "Keyword",
]

RELATIONSHIP_TYPES = [
    "works_for",
    "developed_by",
    "related_to",
    "depends_on",
    "part_of",
    "uses",
    "collaborates_with",
    "causes",
    "influences",
    "studies",
    "belongs_to",
]


class NodeCreateRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=160)
    category: str = Field(default="Keyword", max_length=60)
    description: str = Field(default="", max_length=2000)
    tags: List[str] = Field(default_factory=list)
    source_document_id: Optional[str] = None


class NodeUpdateRequest(BaseModel):
    name: Optional[str] = Field(default=None, min_length=1, max_length=160)
    category: Optional[str] = Field(default=None, max_length=60)
    description: Optional[str] = Field(default=None, max_length=2000)
    tags: Optional[List[str]] = None


class RelationshipCreateRequest(BaseModel):
    source_entity_id: str
    target_entity_id: str
    relationship_type: str = Field(default="related_to", max_length=60)
    description: str = Field(default="", max_length=1000)
    confidence: float = Field(default=1.0, ge=0.0, le=1.0)


class RelationshipUpdateRequest(BaseModel):
    relationship_type: Optional[str] = Field(default=None, max_length=60)
    description: Optional[str] = Field(default=None, max_length=1000)
    confidence: Optional[float] = Field(default=None, ge=0.0, le=1.0)


class MergeEntitiesRequest(BaseModel):
    source_entity_id: str
    target_entity_id: str
    merged_name: Optional[str] = None
    merged_description: Optional[str] = None


# ==============================================================================
# Search
# ==============================================================================
class SemanticSearchRequest(BaseModel):
    query: str = Field(..., min_length=1, max_length=1000)
    top_k: int = Field(default=8, ge=1, le=30)
    document_ids: Optional[List[str]] = None
    file_types: Optional[List[str]] = None
    min_score: float = Field(default=0.05, ge=0.0, le=1.0)


# ==============================================================================
# RAG Chat
# ==============================================================================
class ChatRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=4000)
    conversation_id: Optional[str] = None
    document_ids: Optional[List[str]] = None
    top_k: int = Field(default=6, ge=1, le=15)


# ==============================================================================
# Insights & Summaries
# ==============================================================================
class SummaryGenerateRequest(BaseModel):
    summary_type: str = Field(
        default="document",
        pattern="^(document|topic|cross_document)$",
    )
    target_id: Optional[str] = None
    topic: Optional[str] = None
    document_ids: Optional[List[str]] = None
    force_regenerate: bool = False


# ==============================================================================
# Audio
# ==============================================================================
class AudioSynthesizeRequest(BaseModel):
    text: str = Field(..., min_length=1, max_length=5000)
    language: str = Field(default="en", pattern="^(en|te)$")
    source_id: Optional[str] = None


# ==============================================================================
# Study (Flashcards & Quiz)
# ==============================================================================
class FlashcardsRequest(BaseModel):
    document_ids: List[str] = Field(default_factory=list)
    topic: Optional[str] = Field(default=None, max_length=200)
    count: int = Field(default=10, ge=1, le=30)


class QuizRequest(BaseModel):
    document_ids: List[str] = Field(default_factory=list)
    topic: Optional[str] = Field(default=None, max_length=200)
    question_count: int = Field(default=10, ge=1, le=25)
