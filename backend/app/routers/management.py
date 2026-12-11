"""User directory, audit logs, analytics summary, trustee overview, and account settings."""

from collections import Counter

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, EmailStr
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import get_db
from app.models import (
    BlockchainAnchor,
    Centre,
    Exam,
    ExamPaper,
    ForensicTrace,
    Question,
    Topic,
    TrusteeApproval,
    TrusteeShare,
    User,
)
from app.security import hash_password, require_roles

router = APIRouter(tags=["management-and-analytics"])
settings = get_settings()


class ProfileUpdateRequest(BaseModel):
    full_name: str
    phone_whatsapp: str | None = None


class RegisterRequest(BaseModel):
    email: EmailStr
    password: str
    full_name: str
    role: str = "SETTER"


@router.post("/auth/register", status_code=status.HTTP_201_CREATED)
def register_account(payload: RegisterRequest, db: Session = Depends(get_db)) -> dict:
    """Register a new examination portal account (restricted to SETTER or SUPERINTENDENT self-signup)."""
    role = payload.role.upper()
    if role not in {"SETTER", "SUPERINTENDENT"}:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Self-registration is restricted to SETTER or SUPERINTENDENT roles. Admin/Trustee accounts are provisioned by governance.",
        )
    if db.query(User.id).filter(User.email == payload.email).first():
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="An account with this email already exists.")
    if len(payload.password) < 8:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Password must be at least 8 characters.")

    u = User(
        email=payload.email,
        password_hash=hash_password(payload.password),
        full_name=payload.full_name.strip(),
        role=role,
        is_active=True,
    )
    db.add(u)
    db.commit()
    db.refresh(u)
    return {"id": u.id, "email": u.email, "full_name": u.full_name, "role": u.role}


@router.patch("/auth/me")
def update_my_profile(
    payload: ProfileUpdateRequest,
    user: User = Depends(require_roles("ADMIN", "SETTER", "TRUSTEE", "SUPERINTENDENT", "AUDITOR")),
    db: Session = Depends(get_db),
) -> dict:
    """Update authenticated user profile display name and WhatsApp contact."""
    user.full_name = payload.full_name.strip() or user.full_name
    if payload.phone_whatsapp is not None:
        user.phone_whatsapp = payload.phone_whatsapp.strip() or None
    db.commit()
    return {
        "id": user.id,
        "email": user.email,
        "full_name": user.full_name,
        "role": user.role,
        "phone_whatsapp": user.phone_whatsapp,
    }


@router.get("/users")
def list_users(
    role: str | None = Query(None),
    q: str | None = Query(None),
    limit: int = Query(50, ge=1, le=600),
    offset: int = Query(0, ge=0),
    _: User = Depends(require_roles("ADMIN", "AUDITOR")),
    db: Session = Depends(get_db),
) -> dict:
    """List paginated ecosystem users and role totals."""
    query = db.query(User)
    if role and role.upper() != "ALL":
        query = query.filter(User.role == role.upper())
    if q and q.strip():
        pat = f"%{q.strip()}%"
        query = query.filter((User.email.ilike(pat)) | (User.full_name.ilike(pat)))

    total = query.count()
    rows = query.order_by(User.role.asc(), User.email.asc()).offset(offset).limit(limit).all()
    role_counts = {
        r: cnt for r, cnt in db.query(User.role, func.count(User.id)).group_by(User.role).all()
    }
    return {
        "total": total,
        "role_counts": role_counts,
        "items": [
            {
                "id": u.id,
                "email": u.email,
                "full_name": u.full_name,
                "role": u.role,
                "is_active": u.is_active,
                "created_at": u.created_at,
            }
            for u in rows
        ],
    }


@router.get("/trustees/overview")
def get_trustees_overview(
    _: User = Depends(require_roles("ADMIN", "TRUSTEE", "AUDITOR")),
    db: Session = Depends(get_db),
) -> dict:
    """Return all 5 trustees, release papers, approval histories, and quorum status."""
    trustees = (
        db.query(User)
        .filter(User.role == "TRUSTEE", User.is_active.is_(True))
        .order_by(User.email.asc())
        .all()
    )
    exams_by_id = {e.id: e for e in db.query(Exam).all()}
    papers = db.query(ExamPaper).order_by(ExamPaper.generated_at.desc()).all()
    approvals = db.query(TrusteeApproval).order_by(TrusteeApproval.approved_at.desc()).all()
    shares = db.query(TrusteeShare).all()

    trustee_by_id = {t.id: t for t in trustees}
    share_index_map = {(s.paper_id, s.trustee_id): s.share_index for s in shares}

    paper_summaries: list[dict] = []
    for p in papers:
        ex = exams_by_id.get(p.exam_id)
        p_approvals = [a for a in approvals if a.paper_id == p.id]
        approved_list = []
        for a in p_approvals:
            tu = trustee_by_id.get(a.trustee_id)
            approved_list.append(
                {
                    "trustee_id": a.trustee_id,
                    "trustee_email": tu.email if tu else a.trustee_id,
                    "trustee_name": tu.full_name if tu else "Trustee",
                    "share_index": share_index_map.get((p.id, a.trustee_id)),
                    "tx_hash": a.tx_hash,
                    "approved_at": a.approved_at,
                }
            )
        paper_summaries.append(
            {
                "paper_id": p.id,
                "exam_id": p.exam_id,
                "exam_code": ex.exam_code if ex else "N/A",
                "exam_title": ex.title if ex else "Exam",
                "scheduled_start": ex.scheduled_start if ex else None,
                "scheduled_end": ex.scheduled_end if ex else None,
                "version_number": p.version_number,
                "lock_status": p.lock_status,
                "approval_count": len(p_approvals),
                "required_approvals": p.required_approvals,
                "release_eligible": len(p_approvals) >= p.required_approvals and p.lock_status != "REVOKED",
                "generated_at": p.generated_at,
                "unlocked_at": p.unlocked_at,
                "approvals": approved_list,
            }
        )

    return {
        "trustees": [
            {"id": t.id, "email": t.email, "full_name": t.full_name, "wallet_address": t.wallet_address}
            for t in trustees
        ],
        "papers": paper_summaries,
    }


@router.get("/audit-logs")
def list_audit_logs(
    event_type: str | None = Query(None),
    q: str | None = Query(None),
    limit: int = Query(100, ge=1, le=300),
    _: User = Depends(require_roles("ADMIN", "AUDITOR", "TRUSTEE")),
    db: Session = Depends(get_db),
) -> list[dict]:
    """Unified verifiable audit trail across anchors, trustee approvals, paper events, and forensics."""
    users_by_id = {u.id: u for u in db.query(User.id, User.email, User.role).all()}
    events: list[dict] = []

    for anc in db.query(BlockchainAnchor).order_by(BlockchainAnchor.anchored_at.desc()).limit(limit).all():
        events.append(
            {
                "id": anc.id,
                "user_id": "SYSTEM_ANCHOR",
                "actor": "Blockchain Anchor Service",
                "event_type": anc.anchor_type,
                "action": f"Anchored {anc.anchor_type} Merkle digest (Block #{anc.block_number})",
                "resource_id": anc.exam_id or anc.root_or_digest[:16],
                "digest": anc.root_or_digest,
                "tx_hash": anc.tx_hash,
                "timestamp": anc.anchored_at,
                "verification_status": "VERIFIED",
            }
        )

    for ap in db.query(TrusteeApproval).order_by(TrusteeApproval.approved_at.desc()).limit(limit).all():
        u = users_by_id.get(ap.trustee_id)
        events.append(
            {
                "id": ap.id,
                "user_id": ap.trustee_id,
                "actor": u[1] if u else ap.trustee_id,
                "event_type": "TRUSTEE_APPROVAL",
                "action": "Submitted verified Shamir share & release approval",
                "resource_id": ap.paper_id,
                "digest": ap.tx_hash,
                "tx_hash": ap.tx_hash,
                "timestamp": ap.approved_at,
                "verification_status": "VERIFIED",
            }
        )

    for tr in db.query(ForensicTrace).order_by(ForensicTrace.created_at.desc()).limit(limit).all():
        u = users_by_id.get(tr.investigated_by)
        events.append(
            {
                "id": tr.id,
                "user_id": tr.investigated_by,
                "actor": u[1] if u else tr.investigated_by,
                "event_type": "FORENSIC_TRACE",
                "action": f"Leak investigation ({tr.confidence_score}% match · Centre #{tr.suspected_centre_id or 'Partial'})",
                "resource_id": tr.paper_id,
                "digest": tr.id,
                "tx_hash": None,
                "timestamp": tr.created_at,
                "verification_status": "RECORDED",
            }
        )

    for ep in db.query(ExamPaper).order_by(ExamPaper.generated_at.desc()).limit(limit).all():
        events.append(
            {
                "id": ep.id,
                "user_id": "ADMIN_CONTROLLER",
                "actor": "Exam Controller",
                "event_type": "PAPER_GENERATED",
                "action": f"Generated 90-question paper v{ep.version_number} ({ep.lock_status})",
                "resource_id": ep.id,
                "digest": ep.paper_manifest_hash,
                "tx_hash": None,
                "timestamp": ep.generated_at,
                "verification_status": "VERIFIED",
            }
        )

    if event_type and event_type != "ALL":
        events = [e for e in events if e["event_type"] == event_type]
    if q and q.strip():
        needle = q.strip().lower()
        events = [
            e
            for e in events
            if needle in e["action"].lower()
            or needle in str(e["actor"]).lower()
            or needle in str(e["resource_id"]).lower()
            or needle in str(e["event_type"]).lower()
        ]

    events.sort(key=lambda x: str(x["timestamp"]), reverse=True)
    return events[:limit]


@router.get("/analytics/summary")
def get_analytics_summary(
    _: User = Depends(require_roles("ADMIN", "AUDITOR", "TRUSTEE")),
    db: Session = Depends(get_db),
) -> dict:
    """Fast aggregated telemetry across question bank, topics, setters, centres, papers, and forensics."""
    topics = db.query(Topic).order_by(Topic.id.asc()).all()
    q_topic_counts = {
        tid: cnt
        for tid, cnt in db.query(Question.topic_id, func.count(Question.id))
        .filter(Question.status != "ARCHIVED")
        .group_by(Question.topic_id)
        .all()
    }
    diff_counts = {
        d: cnt
        for d, cnt in db.query(Question.difficulty, func.count(Question.id))
        .filter(Question.status != "ARCHIVED")
        .group_by(Question.difficulty)
        .all()
    }
    setter_rows = (
        db.query(User.email, User.full_name, func.count(Question.id))
        .join(Question, Question.setter_id == User.id)
        .filter(Question.status != "ARCHIVED")
        .group_by(User.id, User.email, User.full_name)
        .order_by(func.count(Question.id).desc())
        .limit(12)
        .all()
    )

    total_centres = db.query(func.count(Centre.id)).scalar() or 0
    offline_centres = db.query(func.count(Centre.id)).filter(Centre.connectivity_mode == "OFFLINE").scalar() or 0
    pre_synced_centres = db.query(func.count(Centre.id)).filter(Centre.pre_synced.is_(True)).scalar() or 0

    paper_statuses = Counter(r[0] for r in db.query(ExamPaper.lock_status).all())
    total_exams = db.query(func.count(Exam.id)).scalar() or 0
    traces = db.query(ForensicTrace.confidence_score, ForensicTrace.suspected_centre_id).all()

    return {
        "topic_distribution": [
            {
                "topic_id": t.id,
                "code": t.code,
                "name": t.name,
                "count": q_topic_counts.get(t.id, 0),
                "target": t.target_question_count,
            }
            for t in topics
        ],
        "difficulty_distribution": {
            "EASY": diff_counts.get("EASY", 0),
            "MEDIUM": diff_counts.get("MEDIUM", 0),
            "HARD": diff_counts.get("HARD", 0),
        },
        "setter_contributions": [
            {"email": em, "full_name": fn, "question_count": cnt, "quota": settings.QUESTIONS_PER_SETTER}
            for em, fn, cnt in setter_rows
        ],
        "centre_connectivity": {
            "total": total_centres,
            "online": total_centres - offline_centres,
            "offline": offline_centres,
            "pre_synced": pre_synced_centres,
        },
        "paper_stats": {
            "total_exams": total_exams,
            "total_papers": sum(paper_statuses.values()),
            "sealed": paper_statuses.get("SEALED", 0),
            "unlocked": paper_statuses.get("UNLOCKED", 0),
            "revoked": paper_statuses.get("REVOKED", 0),
        },
        "investigation_stats": {
            "total_traces": len(traces),
            "attributed_count": sum(1 for _, cid in traces if cid is not None),
            "avg_confidence": round(sum(c for c, _ in traces) / len(traces), 1) if traces else 0.0,
        },
    }
