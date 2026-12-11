"""Exam creation, ILP 90-question paper generation, Shamir sealing, and 500-centre packaging."""

import json
import os
from collections import Counter

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, status
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import get_db
from app.models import (
    BlockchainAnchor,
    Centre,
    CentreBundle,
    Exam,
    ExamPaper,
    PaperQuestion,
    Question,
    Topic,
    TrusteeShare,
    User,
)
from app.schemas import (
    CentreMerkleProofResponse,
    ExamCreateRequest,
    ExamResponse,
    IntegrityVerificationResponse,
    PackageCentresResponse,
    PaperGenerateRequest,
    PaperProofResponse,
)
from app.security import (
    aes_gcm_decrypt,
    aes_gcm_encrypt,
    apply_invisible_watermark,
    compute_centre_permutation,
    compute_merkle_root,
    encrypt_share_for_trustee,
    get_master_kek,
    require_roles,
    sha256_hex,
    split_secret_shamir,
)
from app.services.blockchain import anchor_digest_onchain
from app.services.integrity import (
    build_merkle_inclusion_proof,
    verify_merkle_inclusion_proof,
    verify_paper_integrity,
)
from app.services.paper_generator import (
    PaperGenerationError,
    compute_paper_difficulty_metrics,
    select_questions_ilp,
)
from app.services.supabase_service import sync_bundles_background

router = APIRouter(tags=["exams-and-papers"])
settings = get_settings()


@router.post("/exams", response_model=ExamResponse, status_code=status.HTTP_201_CREATED)
def create_exam(
    payload: ExamCreateRequest,
    _: User = Depends(require_roles("ADMIN")),
    db: Session = Depends(get_db),
) -> ExamResponse:
    """Create a scheduled exam event."""
    if db.query(Exam.id).filter(
        (Exam.exam_code == payload.exam_code) | (Exam.numeric_exam_id == payload.numeric_exam_id)
    ).first():
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Exam with this exam_code or numeric_exam_id already exists",
        )
    exam = Exam(
        exam_code=payload.exam_code,
        numeric_exam_id=payload.numeric_exam_id,
        title=payload.title,
        scheduled_start=payload.scheduled_start,
        scheduled_end=payload.scheduled_end,
        status="DRAFT",
    )
    db.add(exam)
    db.commit()
    db.refresh(exam)
    return ExamResponse(
        id=exam.id,
        exam_code=exam.exam_code,
        numeric_exam_id=exam.numeric_exam_id,
        title=exam.title,
        scheduled_start=exam.scheduled_start,
        scheduled_end=exam.scheduled_end,
        status=exam.status,
    )


@router.get("/exams", response_model=list[ExamResponse])
def list_exams(
    _: User = Depends(require_roles("ADMIN", "TRUSTEE", "AUDITOR", "SUPERINTENDENT")),
    db: Session = Depends(get_db),
) -> list[ExamResponse]:
    """List all scheduled exams."""
    rows = db.query(Exam).order_by(Exam.scheduled_start.desc()).all()
    return [
        ExamResponse(
            id=e.id,
            exam_code=e.exam_code,
            numeric_exam_id=e.numeric_exam_id,
            title=e.title,
            scheduled_start=e.scheduled_start,
            scheduled_end=e.scheduled_end,
            status=e.status,
        )
        for e in rows
    ]


@router.get("/papers")
def list_papers(
    exam_id: str | None = Query(None),
    _: User = Depends(require_roles("ADMIN", "TRUSTEE", "AUDITOR", "SUPERINTENDENT")),
    db: Session = Depends(get_db),
) -> list[dict]:
    """List generated exam papers with exam metadata, counts, and difficulty mix."""
    q = db.query(ExamPaper)
    if exam_id:
        q = q.filter(ExamPaper.exam_id == exam_id)
    rows = q.order_by(ExamPaper.generated_at.desc()).all()
    exams_by_id = {e.id: e for e in db.query(Exam).all()}
    paper_ids = [p.id for p in rows]
    diff_rows = (
        db.query(PaperQuestion.paper_id, Question.difficulty, func.count(PaperQuestion.id))
        .join(Question, Question.id == PaperQuestion.question_id)
        .filter(PaperQuestion.paper_id.in_(paper_ids))
        .group_by(PaperQuestion.paper_id, Question.difficulty)
        .all()
    ) if paper_ids else []
    diff_by_paper: dict[str, dict[str, int]] = {}
    qcount_by_paper: dict[str, int] = {}
    for pid, diff, cnt in diff_rows:
        diff_by_paper.setdefault(pid, {})[diff] = cnt
        qcount_by_paper[pid] = qcount_by_paper.get(pid, 0) + cnt

    out: list[dict] = []
    for p in rows:
        ex = exams_by_id.get(p.exam_id)
        out.append(
            {
                "paper_id": p.id,
                "exam_id": p.exam_id,
                "exam_title": ex.title if ex else "Unknown Exam",
                "exam_code": ex.exam_code if ex else "N/A",
                "version_number": p.version_number,
                "required_approvals": p.required_approvals,
                "lock_status": p.lock_status,
                "question_count": qcount_by_paper.get(p.id, 0),
                "difficulty_breakdown": diff_by_paper.get(p.id, {}),
                "paper_manifest_hash": p.paper_manifest_hash,
                "generated_at": p.generated_at,
                "unlocked_at": p.unlocked_at,
            }
        )
    return out


@router.get("/papers/{paper_id}/blueprint")
def get_paper_blueprint(
    paper_id: str,
    user: User = Depends(require_roles("ADMIN", "AUDITOR", "TRUSTEE", "SUPERINTENDENT")),
    db: Session = Depends(get_db),
) -> dict:
    """Return full topic & difficulty blueprint of a paper (plus decrypted sample preview for Admin)."""
    paper = db.query(ExamPaper).filter(ExamPaper.id == paper_id).first()
    if not paper:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Paper not found")
    exam = db.query(Exam).filter(Exam.id == paper.exam_id).first()
    topics_by_id = {t.id: t for t in db.query(Topic).order_by(Topic.id.asc()).all()}

    rows = (
        db.query(PaperQuestion, Question)
        .join(Question, Question.id == PaperQuestion.question_id)
        .filter(PaperQuestion.paper_id == paper_id)
        .order_by(PaperQuestion.base_position.asc())
        .all()
    )
    topic_counts = Counter(pq.topic_id for pq, _ in rows)
    diff_counts = Counter(q.difficulty for _, q in rows)
    setter_counts = Counter(pq.setter_id for pq, _ in rows)

    kek = get_master_kek() if user.role in {"ADMIN", "AUDITOR"} else None
    questions_preview: list[dict] = []
    for pq, q in rows[:20]:
        item: dict = {
            "position": pq.base_position,
            "topic_id": pq.topic_id,
            "topic_code": topics_by_id[pq.topic_id].code if pq.topic_id in topics_by_id else f"T{pq.topic_id}",
            "topic_name": topics_by_id[pq.topic_id].name if pq.topic_id in topics_by_id else "Topic",
            "difficulty": q.difficulty,
            "ai_quality_score": q.ai_quality_score,
        }
        if kek is not None:
            plain = json.loads(aes_gcm_decrypt(kek, q.nonce, q.ciphertext_blob).decode("utf-8"))
            item["stem"] = plain.get("stem")
            item["options"] = plain.get("options")
        questions_preview.append(item)

    return {
        "paper_id": paper.id,
        "exam_id": paper.exam_id,
        "exam_code": exam.exam_code if exam else "N/A",
        "exam_title": exam.title if exam else "Exam",
        "version_number": paper.version_number,
        "lock_status": paper.lock_status,
        "total_questions": len(rows),
        "difficulty_breakdown": dict(diff_counts),
        "max_questions_per_setter": max(setter_counts.values(), default=0),
        "distinct_setters_used": len(setter_counts),
        "topic_breakdown": [
            {
                "topic_id": tid,
                "topic_code": topics_by_id[tid].code if tid in topics_by_id else f"T{tid}",
                "topic_name": topics_by_id[tid].name if tid in topics_by_id else f"Topic {tid}",
                "count": topic_counts[tid],
            }
            for tid in sorted(topic_counts.keys())
        ],
        "questions_preview": questions_preview,
    }


@router.post("/papers/generate", response_model=PaperProofResponse, status_code=status.HTTP_201_CREATED)
def generate_sealed_paper(
    payload: PaperGenerateRequest,
    background_tasks: BackgroundTasks,
    _: User = Depends(require_roles("ADMIN")),
    db: Session = Depends(get_db),
) -> PaperProofResponse:
    """Assemble a 90-question paper via ILP, seal with K_paper, and split via 3-of-5 Shamir."""
    exam = db.query(Exam).filter(Exam.id == payload.exam_id).first()
    if not exam:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Exam not found")
    if db.query(ExamPaper.id).filter(
        ExamPaper.exam_id == payload.exam_id, ExamPaper.version_number == payload.version_number
    ).first():
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Paper version {payload.version_number} already exists for this exam",
        )

    topics = db.query(Topic).order_by(Topic.id.asc()).all()
    topic_ids = [t.id for t in topics]
    approved_questions = db.query(Question).filter(Question.status == "APPROVED").all()

    trustees = (
        db.query(User)
        .filter(User.role == "TRUSTEE", User.is_active.is_(True))
        .order_by(User.created_at.asc())
        .all()
    )
    if len(trustees) != settings.NUM_TRUSTEES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Expected {settings.NUM_TRUSTEES} active trustees, found {len(trustees)}",
        )
    if any(not t.public_key_pem for t in trustees):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="All 5 trustees must have X25519 public_key_pem configured",
        )

    exclude_ids: set[str] = set()
    if payload.exclude_previous_versions:
        prior_papers = db.query(ExamPaper.id).filter(ExamPaper.exam_id == payload.exam_id).all()
        if prior_papers:
            prior_ids = [p[0] for p in prior_papers]
            exclude_ids = {
                row[0]
                for row in db.query(PaperQuestion.question_id)
                .filter(PaperQuestion.paper_id.in_(prior_ids))
                .all()
            }

    try:
        selected = select_questions_ilp(
            approved_questions,
            topic_ids,
            exclude_question_ids=exclude_ids,
            target_difficulty_profile=payload.target_difficulty_profile,
        )
    except PaperGenerationError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))

    paper_key = os.urandom(32)
    paper_key_hash = sha256_hex(paper_key)
    manifest_hash = compute_merkle_root([q.content_hash for q in selected])

    paper = ExamPaper(
        exam_id=exam.id,
        version_number=payload.version_number,
        paper_key_hash=paper_key_hash,
        paper_manifest_hash=manifest_hash,
        required_approvals=settings.REQUIRED_TRUSTEE_APPROVALS,
        lock_status="SEALED",
    )
    db.add(paper)
    db.flush()

    for idx, q in enumerate(selected, start=1):
        db.add(
            PaperQuestion(
                paper_id=paper.id,
                question_id=q.id,
                topic_id=q.topic_id,
                setter_id=q.setter_id,
                base_position=idx,
            )
        )

    shares = split_secret_shamir(
        paper_key,
        threshold=settings.REQUIRED_TRUSTEE_APPROVALS,
        total_shares=settings.NUM_TRUSTEES,
    )
    for trustee, (share_idx, share_bytes) in zip(trustees, shares):
        encrypted_share = encrypt_share_for_trustee(share_bytes, trustee.public_key_pem or "")
        db.add(
            TrusteeShare(
                paper_id=paper.id,
                trustee_id=trustee.id,
                share_index=share_idx,
                encrypted_share=encrypted_share,
                share_commitment=sha256_hex(share_bytes),
            )
        )

    # Package 500 centre-watermarked bundles before discarding paper_key
    kek = get_master_kek()
    centres = db.query(Centre).order_by(Centre.id.asc()).all()
    if len(centres) != settings.TOTAL_CENTRES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Expected {settings.TOTAL_CENTRES} seeded centres, found {len(centres)}. Run python -m app.seed first.",
        )
    _, storage_items = _build_centre_bundles(db, paper.id, selected, centres, paper_key, kek)
    background_tasks.add_task(sync_bundles_background, paper.id, storage_items)

    # Discard K_paper from memory immediately after sealing
    del paper_key

    receipt = anchor_digest_onchain("PAPER_COMMITMENT", manifest_hash)
    db.add(
        BlockchainAnchor(
            exam_id=exam.id,
            anchor_type="PAPER_COMMITMENT",
            root_or_digest=manifest_hash,
            tx_hash=receipt.tx_hash,
            block_number=receipt.block_number,
        )
    )
    exam.status = "SEALED"
    exam.merkle_root = manifest_hash
    db.commit()

    return _build_proof(paper, selected, payload.target_difficulty_profile)


def _build_centre_bundles(
    db: Session,
    paper_id: str,
    selected: list[Question],
    centres: list[Centre],
    paper_key: bytes,
    kek: bytes,
) -> tuple[list[str], list[tuple[int, bytes]]]:
    decrypted_questions = [
        json.loads(aes_gcm_decrypt(kek, q.nonce, q.ciphertext_blob).decode("utf-8")) for q in selected
    ]
    bundle_hashes: list[str] = []
    storage_items: list[tuple[int, bytes]] = []
    for centre in centres:
        perm = compute_centre_permutation(paper_id, centre.id, len(selected))
        rendered_questions = []
        for pos, q_idx in enumerate(perm["question_order"], start=1):
            base_q = decrypted_questions[q_idx]
            opt_order = perm["option_orders"][pos - 1]
            reordered_options = [base_q["options"][i] for i in opt_order]
            stem_wm = apply_invisible_watermark(base_q["stem"], centre.id) if pos == 1 else base_q["stem"]
            rendered_questions.append(
                {
                    "position": pos,
                    "topic_id": selected[q_idx].topic_id,
                    "stem": stem_wm,
                    "options": reordered_options,
                }
            )

        bundle_plain = json.dumps(
            {"paper_id": paper_id, "centre_id": centre.id, "questions": rendered_questions}
        ).encode("utf-8")
        b_nonce, b_ct = aes_gcm_encrypt(paper_key, bundle_plain)
        encrypted_blob = b_nonce + b_ct
        b_hash = sha256_hex(encrypted_blob)
        bundle_hashes.append(b_hash)
        storage_items.append((centre.id, encrypted_blob))

        perm_nonce, perm_ct = aes_gcm_encrypt(kek, json.dumps(perm).encode("utf-8"))
        db.add(
            CentreBundle(
                paper_id=paper_id,
                centre_id=centre.id,
                watermark_seed_hash=perm["seed_hash"],
                option_permutation_map=perm_nonce + perm_ct,
                bundle_hash=b_hash,
                encrypted_bundle=encrypted_blob,
                delivery_status="PENDING",
            )
        )
    return bundle_hashes, storage_items


@router.get("/papers/{paper_id}/proof", response_model=PaperProofResponse)
def get_paper_proof(
    paper_id: str,
    _: User = Depends(require_roles("ADMIN", "AUDITOR", "TRUSTEE")),
    db: Session = Depends(get_db),
) -> PaperProofResponse:
    """Return mathematical constraint proof for a generated paper without exposing questions."""
    paper = db.query(ExamPaper).filter(ExamPaper.id == paper_id).first()
    if not paper:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Paper not found")
    pqs = db.query(PaperQuestion).filter(PaperQuestion.paper_id == paper_id).all()
    qs = (
        db.query(Question)
        .join(PaperQuestion, PaperQuestion.question_id == Question.id)
        .filter(PaperQuestion.paper_id == paper_id)
        .all()
    )
    diff_breakdown, comp_score = compute_paper_difficulty_metrics(qs)
    topic_counts = dict(Counter(pq.topic_id for pq in pqs))
    setter_counts = Counter(pq.setter_id for pq in pqs)

    return PaperProofResponse(
        paper_id=paper.id,
        exam_id=paper.exam_id,
        version_number=paper.version_number,
        total_questions=len(pqs),
        counts_per_topic=topic_counts,
        difficulty_breakdown=diff_breakdown,
        comparability_score=comp_score,
        max_questions_per_setter=max(setter_counts.values(), default=0),
        distinct_setters_used=len(setter_counts),
        paper_key_hash=paper.paper_key_hash,
        paper_manifest_hash=paper.paper_manifest_hash,
        lock_status=paper.lock_status,
    )


@router.get("/papers/{paper_id}/verify-integrity", response_model=IntegrityVerificationResponse)
def verify_retrospective_integrity(
    paper_id: str,
    _: User = Depends(require_roles("ADMIN", "AUDITOR", "TRUSTEE")),
    db: Session = Depends(get_db),
) -> IntegrityVerificationResponse:
    """Detect any retrospective manipulation of encrypted questions, manifests, or centre bundles."""
    try:
        report = verify_paper_integrity(db, paper_id)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    return IntegrityVerificationResponse(**report)


@router.get("/papers/{paper_id}/merkle-proof/{centre_id}", response_model=CentreMerkleProofResponse)
def get_centre_assignment_merkle_proof(
    paper_id: str,
    centre_id: int,
    _: User = Depends(require_roles("ADMIN", "AUDITOR", "SUPERINTENDENT")),
    db: Session = Depends(get_db),
) -> CentreMerkleProofResponse:
    """Return a verifiable Merkle inclusion proof binding a centre to its sealed bundle."""
    bundles = (
        db.query(CentreBundle.centre_id, CentreBundle.bundle_hash)
        .filter(CentreBundle.paper_id == paper_id)
        .order_by(CentreBundle.centre_id.asc())
        .all()
    )
    if not bundles:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="No centre bundles found for paper")

    target_idx = next((i for i, b in enumerate(bundles) if b[0] == centre_id), None)
    if target_idx is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Centre bundle not found")

    leaves = [b[1] for b in bundles]
    root, siblings = build_merkle_inclusion_proof(leaves, target_idx)
    verified = verify_merkle_inclusion_proof(leaves[target_idx], siblings, root)
    return CentreMerkleProofResponse(
        paper_id=paper_id,
        centre_id=centre_id,
        bundle_hash=leaves[target_idx],
        centres_merkle_root=root,
        proof_siblings=siblings,
        verified=verified,
    )


@router.post("/papers/{paper_id}/package-centres", response_model=PackageCentresResponse)
def anchor_centre_manifests(
    paper_id: str,
    _: User = Depends(require_roles("ADMIN")),
    db: Session = Depends(get_db),
) -> PackageCentresResponse:
    """Anchor the Merkle root of all 500 watermarked centre bundles on-chain."""
    paper = db.query(ExamPaper).filter(ExamPaper.id == paper_id).first()
    if not paper:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Paper not found")
    bundles = db.query(CentreBundle).filter(CentreBundle.paper_id == paper_id).order_by(CentreBundle.centre_id).all()
    if not bundles:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="No centre bundles packaged for this paper")

    root = compute_merkle_root([b.bundle_hash for b in bundles])
    receipt = anchor_digest_onchain("CENTRE_MANIFESTS_MERKLE", root)
    db.add(
        BlockchainAnchor(
            exam_id=paper.exam_id,
            anchor_type="CENTRE_MANIFESTS_MERKLE",
            root_or_digest=root,
            tx_hash=receipt.tx_hash,
            block_number=receipt.block_number,
        )
    )
    db.commit()

    return PackageCentresResponse(
        paper_id=paper.id,
        bundles_created=len(bundles),
        centres_merkle_root=root,
        tx_hash=receipt.tx_hash,
    )


@router.post("/papers/{paper_id}/revoke")
def revoke_paper(
    paper_id: str,
    _: User = Depends(require_roles("ADMIN")),
    db: Session = Depends(get_db),
) -> dict:
    """Revoke/reject a paper version if validation fails or leak risk occurs."""
    paper = db.query(ExamPaper).filter(ExamPaper.id == paper_id).first()
    if not paper:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Paper not found")
    paper.lock_status = "REVOKED"
    db.commit()
    return {"paper_id": paper.id, "lock_status": paper.lock_status}


def _build_proof(
    paper: ExamPaper,
    selected: list[Question],
    target_profile: dict[str, int] | None = None,
) -> PaperProofResponse:
    topic_counts = dict(Counter(q.topic_id for q in selected))
    setter_counts = Counter(q.setter_id for q in selected)
    diff_breakdown, comp_score = compute_paper_difficulty_metrics(selected, target_profile)
    return PaperProofResponse(
        paper_id=paper.id,
        exam_id=paper.exam_id,
        version_number=paper.version_number,
        total_questions=len(selected),
        counts_per_topic=topic_counts,
        difficulty_breakdown=diff_breakdown,
        comparability_score=comp_score,
        max_questions_per_setter=max(setter_counts.values(), default=0),
        distinct_setters_used=len(setter_counts),
        paper_key_hash=paper.paper_key_hash,
        paper_manifest_hash=paper.paper_manifest_hash,
        lock_status=paper.lock_status,
    )
