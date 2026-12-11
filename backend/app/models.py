"""SQLAlchemy 2.0 ORM models for the GHOST PAPER ecosystem."""

import uuid
from datetime import datetime, timezone
from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    JSON,
    LargeBinary,
    SmallInteger,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base

JSONVariant = JSON().with_variant(JSONB(), "postgresql")


def utcnow() -> datetime:
    """Return timezone-aware UTC timestamp."""
    return datetime.now(timezone.utc)


def new_uuid() -> str:
    """Generate a string UUID4 primary key."""
    return str(uuid.uuid4())


class User(Base):
    """System users across Admin, Setter, Trustee, Superintendent, and Auditor roles."""

    __tablename__ = "users"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    email: Mapped[str] = mapped_column(String(255), unique=True, nullable=False, index=True)
    password_hash: Mapped[str] = mapped_column(Text, nullable=False)
    full_name: Mapped[str] = mapped_column(String(150), nullable=False)
    role: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    phone_whatsapp: Mapped[str | None] = mapped_column(String(20), nullable=True)
    wallet_address: Mapped[str | None] = mapped_column(String(42), unique=True, nullable=True)
    public_key_pem: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    questions: Mapped[list["Question"]] = relationship(back_populates="setter")
    trustee_shares: Mapped[list["TrusteeShare"]] = relationship(back_populates="trustee")
    trustee_approvals: Mapped[list["TrusteeApproval"]] = relationship(back_populates="trustee")


class Topic(Base):
    """Fixed 10 examination topics."""

    __tablename__ = "topics"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    code: Mapped[str] = mapped_column(String(20), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    target_question_count: Mapped[int] = mapped_column(Integer, default=300, nullable=False)

    questions: Mapped[list["Question"]] = relationship(back_populates="topic")


class Question(Base):
    """AES-256-GCM encrypted question bank items with 384-dim semantic embeddings."""

    __tablename__ = "questions"
    __table_args__ = (Index("ix_questions_topic_setter_status", "topic_id", "setter_id", "status"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    setter_id: Mapped[str] = mapped_column(String(36), ForeignKey("users.id"), nullable=False)
    topic_id: Mapped[int] = mapped_column(Integer, ForeignKey("topics.id"), nullable=False)
    ciphertext_blob: Mapped[bytes] = mapped_column(LargeBinary, nullable=False)
    nonce: Mapped[bytes] = mapped_column(LargeBinary(12), nullable=False)
    content_hash: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    embedding_384: Mapped[list[float] | None] = mapped_column(JSONVariant, nullable=True)
    difficulty: Mapped[str] = mapped_column(String(16), default="MEDIUM", nullable=False)
    status: Mapped[str] = mapped_column(String(24), default="APPROVED", nullable=False)
    ai_quality_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    ocr_source_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    setter: Mapped["User"] = relationship(back_populates="questions")
    topic: Mapped["Topic"] = relationship(back_populates="questions")


class Centre(Base):
    """500 examination centres (80% ONLINE, 20% OFFLINE)."""

    __tablename__ = "centres"
    __table_args__ = (CheckConstraint("id BETWEEN 1 AND 500", name="ck_centre_id_range"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    centre_code: Mapped[str] = mapped_column(String(20), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(150), nullable=False)
    region: Mapped[str] = mapped_column(String(100), nullable=False)
    connectivity_mode: Mapped[str] = mapped_column(String(16), nullable=False, index=True)
    superintendent_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("users.id"), nullable=True)
    wrapped_centre_key: Mapped[bytes] = mapped_column(LargeBinary, nullable=False)
    authority_pubkey_version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    whatsapp_number: Mapped[str] = mapped_column(String(20), nullable=False)
    pre_synced: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    last_synced_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class Exam(Base):
    """Scheduled examination event."""

    __tablename__ = "exams"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    exam_code: Mapped[str] = mapped_column(String(32), unique=True, nullable=False)
    numeric_exam_id: Mapped[int] = mapped_column(Integer, unique=True, nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    scheduled_start: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    scheduled_end: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    status: Mapped[str] = mapped_column(String(24), default="DRAFT", nullable=False)
    merkle_root: Mapped[str | None] = mapped_column(String(64), nullable=True)

    papers: Mapped[list["ExamPaper"]] = relationship(back_populates="exam", cascade="all, delete-orphan")


class ExamPaper(Base):
    """Generated 90-question paper version protected by 3-of-5 Shamir governance."""

    __tablename__ = "exam_papers"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    exam_id: Mapped[str] = mapped_column(String(36), ForeignKey("exams.id", ondelete="CASCADE"), nullable=False)
    version_number: Mapped[int] = mapped_column(SmallInteger, default=1, nullable=False)
    paper_key_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    paper_manifest_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    required_approvals: Mapped[int] = mapped_column(SmallInteger, default=3, nullable=False)
    lock_status: Mapped[str] = mapped_column(String(24), default="SEALED", nullable=False)
    generated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    unlocked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    exam: Mapped["Exam"] = relationship(back_populates="papers")
    paper_questions: Mapped[list["PaperQuestion"]] = relationship(
        back_populates="paper", cascade="all, delete-orphan"
    )
    trustee_shares: Mapped[list["TrusteeShare"]] = relationship(
        back_populates="paper", cascade="all, delete-orphan"
    )
    approvals: Mapped[list["TrusteeApproval"]] = relationship(
        back_populates="paper", cascade="all, delete-orphan"
    )
    centre_bundles: Mapped[list["CentreBundle"]] = relationship(
        back_populates="paper", cascade="all, delete-orphan"
    )


class PaperQuestion(Base):
    """Join record linking 90 selected questions to an ExamPaper."""

    __tablename__ = "paper_questions"
    __table_args__ = (
        UniqueConstraint("paper_id", "question_id", name="uq_paper_question"),
        CheckConstraint("base_position BETWEEN 1 AND 90", name="ck_base_position_range"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    paper_id: Mapped[str] = mapped_column(String(36), ForeignKey("exam_papers.id", ondelete="CASCADE"), nullable=False)
    question_id: Mapped[str] = mapped_column(String(36), ForeignKey("questions.id"), nullable=False)
    topic_id: Mapped[int] = mapped_column(Integer, ForeignKey("topics.id"), nullable=False)
    setter_id: Mapped[str] = mapped_column(String(36), ForeignKey("users.id"), nullable=False)
    base_position: Mapped[int] = mapped_column(SmallInteger, nullable=False)

    paper: Mapped["ExamPaper"] = relationship(back_populates="paper_questions")
    question: Mapped["Question"] = relationship()


class TrusteeShare(Base):
    """Shamir secret share encrypted under a Trustee's public key."""

    __tablename__ = "trustee_shares"
    __table_args__ = (
        UniqueConstraint("paper_id", "trustee_id", name="uq_paper_trustee_share"),
        CheckConstraint("share_index BETWEEN 1 AND 5", name="ck_share_index_range"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    paper_id: Mapped[str] = mapped_column(String(36), ForeignKey("exam_papers.id", ondelete="CASCADE"), nullable=False)
    trustee_id: Mapped[str] = mapped_column(String(36), ForeignKey("users.id"), nullable=False)
    share_index: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    encrypted_share: Mapped[bytes] = mapped_column(LargeBinary, nullable=False)
    share_commitment: Mapped[str] = mapped_column(String(64), nullable=False)

    paper: Mapped["ExamPaper"] = relationship(back_populates="trustee_shares")
    trustee: Mapped["User"] = relationship(back_populates="trustee_shares")


class TrusteeApproval(Base):
    """Trustee unlock approvals and ephemeral share submissions."""

    __tablename__ = "trustee_approvals"
    __table_args__ = (UniqueConstraint("paper_id", "trustee_id", name="uq_paper_trustee_approval"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    paper_id: Mapped[str] = mapped_column(String(36), ForeignKey("exam_papers.id", ondelete="CASCADE"), nullable=False)
    trustee_id: Mapped[str] = mapped_column(String(36), ForeignKey("users.id"), nullable=False)
    decrypted_share_ephemeral: Mapped[bytes | None] = mapped_column(LargeBinary, nullable=True)
    tx_hash: Mapped[str] = mapped_column(String(66), nullable=False)
    eip712_signature: Mapped[str] = mapped_column(Text, nullable=False)
    approved_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    paper: Mapped["ExamPaper"] = relationship(back_populates="approvals")
    trustee: Mapped["User"] = relationship(back_populates="trustee_approvals")


class CentreBundle(Base):
    """Per-centre watermarked and AES-GCM encrypted exam bundle."""

    __tablename__ = "centre_bundles"
    __table_args__ = (UniqueConstraint("paper_id", "centre_id", name="uq_paper_centre_bundle"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    paper_id: Mapped[str] = mapped_column(String(36), ForeignKey("exam_papers.id", ondelete="CASCADE"), nullable=False)
    centre_id: Mapped[int] = mapped_column(Integer, ForeignKey("centres.id"), nullable=False)
    watermark_seed_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    option_permutation_map: Mapped[bytes] = mapped_column(LargeBinary, nullable=False)
    bundle_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    encrypted_bundle: Mapped[bytes] = mapped_column(LargeBinary, nullable=False)
    delivery_status: Mapped[str] = mapped_column(String(24), default="PENDING", nullable=False)
    downloaded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    paper: Mapped["ExamPaper"] = relationship(back_populates="centre_bundles")
    centre: Mapped["Centre"] = relationship()


class OfflineToken(Base):
    """<= 200-byte WhatsApp authorization payload issued to offline centres."""

    __tablename__ = "offline_tokens"
    __table_args__ = (CheckConstraint("byte_length <= 200", name="ck_token_max_200_bytes"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    bundle_id: Mapped[str] = mapped_column(String(36), ForeignKey("centre_bundles.id", ondelete="CASCADE"), nullable=False)
    token_payload_b64: Mapped[str] = mapped_column(String(200), nullable=False)
    byte_length: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    whatsapp_msg_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    delivery_status: Mapped[str] = mapped_column(String(24), default="QUEUED", nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class ExamSubmission(Base):
    """Encrypted candidate answers submitted online or synced from offline IndexedDB."""

    __tablename__ = "exam_submissions"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    bundle_id: Mapped[str] = mapped_column(String(36), ForeignKey("centre_bundles.id"), nullable=False)
    candidate_hash: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    encrypted_responses: Mapped[bytes] = mapped_column(LargeBinary, nullable=False)
    submission_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    synced_from_offline: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    submitted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class BlockchainAnchor(Base):
    """Off-chain index of Merkle roots and governance events anchored on EVM."""

    __tablename__ = "blockchain_anchors"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    exam_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("exams.id"), nullable=True)
    anchor_type: Mapped[str] = mapped_column(String(32), nullable=False)
    root_or_digest: Mapped[str] = mapped_column(String(64), nullable=False)
    tx_hash: Mapped[str] = mapped_column(String(66), unique=True, nullable=False)
    block_number: Mapped[int] = mapped_column(Integer, nullable=False)
    anchored_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class ForensicTrace(Base):
    """Leak investigation audit records tying leaked samples to suspected centres."""

    __tablename__ = "forensic_traces"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    paper_id: Mapped[str] = mapped_column(String(36), ForeignKey("exam_papers.id"), nullable=False)
    suspected_centre_id: Mapped[int | None] = mapped_column(Integer, ForeignKey("centres.id"), nullable=True)
    confidence_score: Mapped[float] = mapped_column(Float, nullable=False)
    matched_evidence: Mapped[dict] = mapped_column(JSONVariant, default=dict, nullable=False)
    investigated_by: Mapped[str] = mapped_column(String(36), ForeignKey("users.id"), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
