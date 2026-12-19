from typing import Any, Literal
from pydantic import BaseModel, Field


class CaseCreate(BaseModel):
    title: str = Field(..., min_length=2, max_length=200)
    case_number: str | None = Field(default=None, max_length=64)
    description: str = Field(default="", max_length=2000)
    investigator: str = Field(default="Lead Investigator", max_length=120)


class CaseUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=2, max_length=200)
    description: str | None = Field(default=None, max_length=2000)
    investigator: str | None = Field(default=None, max_length=120)
    status: Literal["OPEN", "UNDER_REVIEW", "CLOSED"] | None = None


class CaseResponse(BaseModel):
    id: str
    case_number: str
    title: str
    description: str
    investigator: str
    status: str
    created_at: str
    updated_at: str
    evidence_count: int = 0
    duplicate_count: int = 0
    chunk_count: int = 0


class EvidenceResponse(BaseModel):
    id: str
    case_id: str
    original_filename: str
    file_ext: str
    mime_type: str
    file_type: str
    file_size_bytes: int
    sha256_hash: str
    phash: str | None = None
    dhash: str | None = None
    image_width: int | None = None
    image_height: int | None = None
    page_or_record_count: int = 0
    chunk_count: int = 0
    parse_status: str
    parse_error: str | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)
    is_exact_duplicate: bool = False
    duplicate_of_id: str | None = None
    uploaded_at: str


class ChunkResponse(BaseModel):
    id: str
    case_id: str
    evidence_id: str
    chunk_index: int
    source_filename: str
    reference_type: str
    reference_label: str
    page_number: int | None = None
    record_index: int | None = None
    content: str
    timestamp_hint: str | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)


class IntegrityCheckResponse(BaseModel):
    evidence_id: str
    filename: str
    expected_sha256: str
    actual_sha256: str
    verified: bool
    checked_at: str
    message: str


class DuplicatePairResponse(BaseModel):
    id: str
    case_id: str
    duplicate_type: str
    similarity_score: float
    hamming_distance: int | None = None
    details: str
    detected_at: str
    source_file: EvidenceResponse
    matched_file: EvidenceResponse


class UploadSummaryResponse(BaseModel):
    uploaded: list[EvidenceResponse]
    duplicates_detected: int
    errors: list[dict[str, str]] = Field(default_factory=list)


class SearchRequest(BaseModel):
    query: str = Field(..., min_length=1, max_length=1000)
    top_k: int = Field(default=8, ge=1, le=30)
    file_types: list[str] | None = None
    include_duplicates: bool = True


class SearchHit(BaseModel):
    chunk_id: str
    evidence_id: str
    source_filename: str
    file_type: str
    reference_type: str
    reference_label: str
    page_number: int | None = None
    record_index: int | None = None
    content: str
    timestamp_hint: str | None = None
    score: float
    bm25_score: float
    semantic_score: float
    is_exact_duplicate: bool = False


class SearchResponse(BaseModel):
    query: str
    retrieval_mode: str
    total_hits: int
    hits: list[SearchHit]


class AskRequest(BaseModel):
    question: str = Field(..., min_length=3, max_length=1500)
    top_k: int = Field(default=6, ge=1, le=15)
    include_duplicates: bool = False


class Citation(BaseModel):
    citation_id: str
    chunk_id: str
    evidence_id: str
    source_filename: str
    file_type: str
    reference_type: str
    reference_label: str
    page_number: int | None = None
    record_index: int | None = None
    excerpt: str
    relevance_score: float
    sha256_prefix: str
    verified: bool = True


class AskResponse(BaseModel):
    query_id: str
    case_id: str
    question: str
    answer: str
    sufficient_evidence: bool
    confidence_score: float
    retrieval_mode: str
    citations: list[Citation]
    contradiction_notes: list[str] = Field(default_factory=list)
    created_at: str


class QueryHistoryItem(BaseModel):
    id: str
    case_id: str
    question: str
    answer: str
    sufficient_evidence: bool
    confidence_score: float
    retrieval_mode: str
    citations: list[Citation]
    created_at: str


class GraphNode(BaseModel):
    id: str
    label: str
    type: str
    weight: int
    degree: int
    mentions: int
    evidence_files: list[str]
    evidence_id: str | None = None


class EdgeSourceRef(BaseModel):
    evidence_id: str
    source_filename: str
    reference_label: str


class GraphEdge(BaseModel):
    source: str
    target: str
    weight: int
    evidence_files: list[str]
    evidence_sources: list[EdgeSourceRef] = Field(default_factory=list)
    relation: str = "co_occurs_with"


class ContradictionItem(BaseModel):
    id: str
    severity: str
    category: str
    entity: str
    summary: str
    explanation: str = ""
    detection_origin: str = "AI_RULE_ANALYSIS"
    review_status: Literal["POSSIBLE_DISCREPANCY", "CONFIRMED_CONTRADICTION", "DISMISSED"] = "POSSIBLE_DISCREPANCY"
    reviewer_note: str = ""
    reviewed_by: str | None = None
    reviewed_at: str | None = None
    evidence_a: dict[str, Any]
    evidence_b: dict[str, Any]


class ContradictionReviewRequest(BaseModel):
    review_status: Literal["POSSIBLE_DISCREPANCY", "CONFIRMED_CONTRADICTION", "DISMISSED"]
    reviewer_note: str = Field(default="", max_length=1500)
    reviewed_by: str = Field(default="Lead Investigator", max_length=120)


class CorrelationResponse(BaseModel):
    case_id: str
    nodes: list[GraphNode]
    edges: list[GraphEdge]
    entity_summary: dict[str, int]
    contradictions: list[ContradictionItem]
    stats: dict[str, Any]


class TimelineEvent(BaseModel):
    id: str
    case_id: str = ""
    case_number: str = ""
    timestamp: str
    normalized_utc: str = ""
    original_timestamp: str = ""
    original_timezone: str = "UTC (assumed)"
    timezone_assumed: bool = True
    date_label: str
    display_time: str
    precision: str
    evidence_id: str
    source_filename: str
    file_type: str
    reference_label: str
    page_number: int | None = None
    record_index: int | None = None
    summary: str
    entities: list[str]
    category: str


class TimelineResponse(BaseModel):
    case_id: str
    total_events: int
    available_sources: list[str] = Field(default_factory=list)
    events: list[TimelineEvent]


class IntegrityStatusItem(BaseModel):
    evidence_id: str
    original_filename: str
    file_type: str
    file_size_bytes: int
    expected_sha256: str
    last_actual_sha256: str | None = None
    status: Literal["VERIFIED", "TAMPERED", "MISSING", "UNCHECKED"]
    exists_on_disk: bool
    is_read_only: bool
    check_count: int = 0
    last_checked_at: str | None = None
    uploaded_at: str


class IntegrityMonitorResponse(BaseModel):
    case_id: str
    total_files: int
    verified_count: int
    tampered_count: int
    missing_count: int
    unchecked_count: int
    total_checks: int
    items: list[IntegrityStatusItem]


class IntegrityHistoryItem(BaseModel):
    id: str
    case_id: str
    evidence_id: str
    filename: str
    expected_sha256: str
    actual_sha256: str
    verified: bool
    checked_at: str


class InvestigatorNoteCreate(BaseModel):
    title: str = Field(..., min_length=2, max_length=200)
    content: str = Field(..., min_length=2, max_length=4000)
    category: Literal["FINDING", "OBSERVATION", "ACTION_ITEM", "CHAIN_NOTE"] = "FINDING"
    author: str = Field(default="Lead Investigator", max_length=120)


class InvestigatorNoteItem(BaseModel):
    id: str
    case_id: str
    title: str
    content: str
    category: str
    author: str
    created_at: str


class CustodyLogItem(BaseModel):
    id: str
    case_id: str
    evidence_id: str | None = None
    action: str
    actor: str
    details: str
    created_at: str


class CaseDashboardResponse(BaseModel):
    case: CaseResponse
    total_files: int
    total_bytes: int
    total_chunks: int
    file_type_breakdown: dict[str, int]
    exact_duplicate_pairs: int
    near_duplicate_pairs: int
    total_queries: int
    verified_files: int
    tampered_files: int = 0
    entity_count: int
    contradiction_count: int
    confirmed_contradiction_count: int = 0
    timeline_event_count: int
    recent_custody_logs: list[CustodyLogItem]
