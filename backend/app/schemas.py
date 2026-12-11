"""Pydantic v2 request and response schemas for GHOST PAPER."""

from datetime import datetime
from typing import Literal
from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator, model_validator


# --- Auth & Health ---

class LoginRequest(BaseModel):
    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "email": "admin@ghostpaper.org",
                "password": "GhostPaper@2026",
            }
        }
    )

    email: EmailStr
    password: str


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    role: str
    user_id: str
    full_name: str


class UserSummary(BaseModel):
    id: str
    email: str
    full_name: str
    role: str


class EcosystemHealthResponse(BaseModel):
    total_centres: int
    online_centres: int
    offline_centres: int
    offline_percentage: float
    total_questions: int
    target_questions: int
    active_setters: int
    target_setters: int
    active_topics: int
    target_topics: int
    active_trustees: int
    required_approvals: int


class SupabaseHealthResponse(BaseModel):
    mode: str
    db_backend: str
    db_latency_ms: float
    supabase_sdk_configured: bool
    storage_enabled: bool
    storage_bucket: str
    storage_bucket_ready: bool


# --- Questions & AI Ingestion ---

class QuestionPayload(BaseModel):
    stem: str = Field(min_length=5)
    options: list[str] = Field(min_length=4, max_length=4)
    correct_option_index: int = Field(ge=0, le=3)
    explanation: str | None = None

    @field_validator("options")
    @classmethod
    def validate_distinct_nonempty_options(cls, opts: list[str]) -> list[str]:
        cleaned = [o.strip() for o in opts]
        if any(not o for o in cleaned):
            raise ValueError("All 4 options must be non-empty")
        if len(set(cleaned)) != 4:
            raise ValueError("All 4 options must be distinct")
        return cleaned


class QuestionOCRResponse(BaseModel):
    raw_text: str
    ocr_source_hash: str
    structured_draft: QuestionPayload
    suggested_topic_id: int | None = None


class QuestionAnalyzeRequest(BaseModel):
    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "topic_id": 1,
                "question": {
                    "stem": "What is the time complexity of binary search on a sorted array of N elements?",
                    "options": ["O(log N)", "O(N)", "O(N log N)", "O(1)"],
                    "correct_option_index": 0,
                    "explanation": "Binary search halves the search range at each step.",
                },
            }
        }
    )

    topic_id: int
    question: QuestionPayload


class SimilarQuestionMatch(BaseModel):
    question_id: str
    similarity: float


class QuestionAnalyzeResponse(BaseModel):
    is_duplicate: bool
    max_similarity: float
    similar_matches: list[SimilarQuestionMatch]
    ai_quality_score: float
    ai_feedback: str
    estimated_difficulty: str = "MEDIUM"
    topic_alignment_score: float = 90.0


class QuestionCreateRequest(BaseModel):
    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "topic_id": 1,
                "difficulty": "MEDIUM",
                "question": {
                    "stem": "Which data structure operates in strict First-In-First-Out (FIFO) order?",
                    "options": ["Queue", "Stack", "Binary Heap", "Hash Table"],
                    "correct_option_index": 0,
                    "explanation": "A queue removes elements in the order they were inserted.",
                },
            }
        }
    )

    topic_id: int
    difficulty: Literal["EASY", "MEDIUM", "HARD"] = "MEDIUM"
    question: QuestionPayload
    ocr_source_hash: str | None = None


class QuestionResponse(BaseModel):
    id: str
    setter_id: str
    topic_id: int
    content_hash: str
    difficulty: str
    status: str
    ai_quality_score: float | None = None
    created_at: datetime
    decrypted_question: QuestionPayload | None = None


class BankAnchorResponse(BaseModel):
    question_count: int
    merkle_root: str
    tx_hash: str
    block_number: int


# --- Exams & Paper Generation ---

class ExamCreateRequest(BaseModel):
    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "exam_code": "EXAM-2026",
                "numeric_exam_id": 2026,
                "title": "Demo National Exam 2026",
                "scheduled_start": "2026-01-01T00:00:00Z",
                "scheduled_end": "2027-12-31T23:59:59Z",
            }
        }
    )

    exam_code: str
    numeric_exam_id: int = Field(ge=1)
    title: str
    scheduled_start: datetime
    scheduled_end: datetime

    @model_validator(mode="after")
    def validate_window(self) -> "ExamCreateRequest":
        if self.scheduled_end <= self.scheduled_start:
            raise ValueError("scheduled_end must be after scheduled_start")
        return self


class ExamResponse(BaseModel):
    id: str
    exam_code: str
    numeric_exam_id: int
    title: str
    scheduled_start: datetime
    scheduled_end: datetime
    status: str


class PaperGenerateRequest(BaseModel):
    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "exam_id": "PASTE_EXAM_ID_FROM_POST_EXAMS",
                "version_number": 1,
                "exclude_previous_versions": True,
                "target_difficulty_profile": {"EASY": 27, "MEDIUM": 45, "HARD": 18},
            }
        }
    )

    exam_id: str
    version_number: int = Field(default=1, ge=1)
    exclude_previous_versions: bool = True
    target_difficulty_profile: dict[str, int] | None = None


class PaperProofResponse(BaseModel):
    paper_id: str
    exam_id: str
    version_number: int
    total_questions: int
    counts_per_topic: dict[int, int]
    difficulty_breakdown: dict[str, int] = Field(default_factory=dict)
    comparability_score: float = 1.0
    max_questions_per_setter: int
    distinct_setters_used: int
    paper_key_hash: str
    paper_manifest_hash: str
    lock_status: str


class IntegrityVerificationResponse(BaseModel):
    paper_id: str
    tampered: bool
    verified_questions: int
    verified_bundles: int
    manifest_hash_matches_anchor: bool
    centres_root_matches_anchor: bool
    anomalies: list[str]
    checked_at: datetime


class CentreMerkleProofResponse(BaseModel):
    paper_id: str
    centre_id: int
    bundle_hash: str
    centres_merkle_root: str
    proof_siblings: list[dict]
    verified: bool


class AnomalyReportResponse(BaseModel):
    generated_at: datetime
    overall_risk_level: str
    offline_readiness_pct: float
    whatsapp_failures: int
    flagged_setters: list[dict]
    alerts: list[str]


class PackageCentresResponse(BaseModel):
    paper_id: str
    bundles_created: int
    centres_merkle_root: str
    tx_hash: str


# --- Trustees ---

class TrusteePendingPaper(BaseModel):
    paper_id: str
    exam_id: str
    exam_title: str
    version_number: int
    approval_count: int
    required_approvals: int
    lock_status: str
    encrypted_share_b64: str
    share_index: int
    share_commitment: str
    already_approved_by_me: bool = False
    approved_share_indices: list[int] = Field(default_factory=list)


class TrusteeApproveRequest(BaseModel):
    paper_id: str
    decrypted_share_b64: str
    tx_hash: str
    eip712_signature: str


class TrusteeApproveResponse(BaseModel):
    paper_id: str
    approval_count: int
    required_approvals: int
    quorum_reached: bool
    lock_status: str
    offline_tokens_minted: int = 0


# --- Centres & Offline Tokens ---

class PreSyncResponse(BaseModel):
    bundle_id: str
    centre_id: int
    centre_code: str
    connectivity_mode: str
    paper_id: str
    numeric_exam_id: int
    bundle_hash: str
    encrypted_bundle_b64: str
    centre_key_b64: str
    authority_ed25519_pubkey_b64: str
    scheduled_start: datetime
    scheduled_end: datetime


class OnlineUnlockResponse(BaseModel):
    centre_id: int
    paper_id: str
    paper_key_b64: str
    unlocked_at: datetime


class OfflineTokenDispatchResponse(BaseModel):
    centre_id: int
    token_payload_b64: str
    byte_length: int
    whatsapp_msg_id: str
    delivery_status: str


class SubmissionItem(BaseModel):
    candidate_hash: str
    encrypted_responses_b64: str
    submission_hash: str
    synced_from_offline: bool = False


class SubmissionBatchRequest(BaseModel):
    bundle_id: str
    submissions: list[SubmissionItem]


class SubmissionBatchResponse(BaseModel):
    accepted_count: int


# --- Forensics ---

class ForensicTraceResponse(BaseModel):
    trace_id: str
    paper_id: str
    suspected_centre_id: int | None
    confidence_score: float
    matched_evidence: dict
    blockchain_tx_hash: str | None = None
