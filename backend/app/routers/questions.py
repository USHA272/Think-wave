"""Question ingestion, PaddleOCR + Gemini + Sentence Transformers pipeline, and bank anchoring."""

import json
from pathlib import Path

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile, status
from pydantic import BaseModel
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import get_db
from app.models import BlockchainAnchor, Question, Topic, User
from app.schemas import (
    BankAnchorResponse,
    QuestionAnalyzeRequest,
    QuestionAnalyzeResponse,
    QuestionCreateRequest,
    QuestionOCRResponse,
    QuestionPayload,
    QuestionResponse,
)
from app.security import (
    aes_gcm_decrypt,
    aes_gcm_encrypt,
    compute_merkle_root,
    get_master_kek,
    require_roles,
    sha256_hex,
)
from app.services.ai_pipeline import (
    compute_embedding,
    extract_text_from_image_bytes,
    find_similar_questions_cached,
    parse_ocr_to_question,
    rephrase_question_with_gemini,
    review_question_quality,
)
from app.services.blockchain import anchor_digest_onchain

router = APIRouter(tags=["questions"])
settings = get_settings()


@router.get("/topics")
def list_topics(
    _: User = Depends(require_roles("ADMIN", "SETTER", "TRUSTEE", "AUDITOR", "SUPERINTENDENT")),
    db: Session = Depends(get_db),
) -> list[dict]:
    """List all 10 examination topics for frontend dropdowns."""
    rows = db.query(Topic).order_by(Topic.id.asc()).all()
    return [
        {
            "id": t.id,
            "code": t.code,
            "name": t.name,
            "description": t.description,
            "target_question_count": t.target_question_count,
        }
        for t in rows
    ]


@router.post("/questions/ocr", response_model=QuestionOCRResponse)
async def ocr_question_upload(
    file: UploadFile = File(...),
    _: User = Depends(require_roles("SETTER", "ADMIN")),
) -> QuestionOCRResponse:
    """Extract question text via PaddleOCR and structure it via Gemini API."""
    content = await file.read()
    if not content:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Empty file uploaded")

    suffix = Path(file.filename or "upload.png").suffix or ".png"
    try:
        raw_text = extract_text_from_image_bytes(content, suffix=suffix)
    except ImportError as exc:
        raise HTTPException(
            status_code=status.HTTP_501_NOT_IMPLEMENTED,
            detail="OCR requires PaddleOCR (Python 3.10-3.12) or GEMINI_API_KEY in .env for Gemini Vision.",
        ) from exc
    structured = parse_ocr_to_question(raw_text)
    return QuestionOCRResponse(
        raw_text=raw_text,
        ocr_source_hash=sha256_hex(content),
        structured_draft=structured,
    )


@router.post("/questions/analyze", response_model=QuestionAnalyzeResponse)
def analyze_question(
    payload: QuestionAnalyzeRequest,
    _: User = Depends(require_roles("SETTER", "ADMIN")),
    db: Session = Depends(get_db),
) -> QuestionAnalyzeResponse:
    """Check semantic similarity, difficulty, topic fit, and Gemini quality review."""
    topic = db.query(Topic).filter(Topic.id == payload.topic_id).first()
    emb = compute_embedding(payload.question)
    max_sim, matches = find_similar_questions_cached(db, emb)
    score, feedback, est_diff, topic_fit = review_question_quality(
        payload.question, topic_name=topic.name if topic else None
    )

    return QuestionAnalyzeResponse(
        is_duplicate=max_sim >= settings.DUPLICATE_SIMILARITY_THRESHOLD,
        max_similarity=max_sim,
        similar_matches=matches,
        ai_quality_score=score,
        ai_feedback=feedback,
        estimated_difficulty=est_diff,
        topic_alignment_score=topic_fit,
    )


@router.post("/questions/rephrase", response_model=QuestionPayload)
def rephrase_question(
    payload: QuestionAnalyzeRequest,
    _: User = Depends(require_roles("SETTER", "ADMIN")),
    db: Session = Depends(get_db),
) -> QuestionPayload:
    """Use Gemini AI to propose a non-duplicate question variation."""
    topic = db.query(Topic).filter(Topic.id == payload.topic_id).first()
    try:
        return rephrase_question_with_gemini(payload.question, topic_name=topic.name if topic else None)
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"Gemini rephrase failed: {type(exc).__name__}",
        ) from exc


@router.post("/questions", response_model=QuestionResponse, status_code=status.HTTP_201_CREATED)
def create_question(
    payload: QuestionCreateRequest,
    user: User = Depends(require_roles("SETTER", "ADMIN")),
    db: Session = Depends(get_db),
) -> QuestionResponse:
    """Encrypt and store a question while enforcing the 75-question setter quota."""
    topic = db.query(Topic).filter(Topic.id == payload.topic_id).first()
    if not topic:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Topic not found")

    if user.role == "SETTER":
        existing_count = db.query(func.count(Question.id)).filter(Question.setter_id == user.id).scalar() or 0
        if existing_count >= settings.QUESTIONS_PER_SETTER:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Setter quota reached ({settings.QUESTIONS_PER_SETTER} questions max)",
            )

    canonical_json = json.dumps(payload.question.model_dump(), sort_keys=True).encode("utf-8")
    content_hash = sha256_hex(canonical_json)
    if db.query(Question.id).filter(Question.content_hash == content_hash).first():
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Exact duplicate question already exists")

    emb = compute_embedding(payload.question)
    max_sim, _ = find_similar_questions_cached(db, emb, top_k=1)
    if max_sim >= settings.DUPLICATE_SIMILARITY_THRESHOLD:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Semantic duplicate detected (similarity={max_sim:.2f})",
        )

    ai_score, _, _, _ = review_question_quality(payload.question, topic_name=topic.name)
    nonce, ciphertext = aes_gcm_encrypt(get_master_kek(), canonical_json)

    question = Question(
        setter_id=user.id,
        topic_id=payload.topic_id,
        ciphertext_blob=ciphertext,
        nonce=nonce,
        content_hash=content_hash,
        embedding_384=emb,
        difficulty=payload.difficulty,
        status="APPROVED",
        ai_quality_score=ai_score,
        ocr_source_hash=payload.ocr_source_hash,
    )
    db.add(question)
    db.commit()
    db.refresh(question)

    return QuestionResponse(
        id=question.id,
        setter_id=question.setter_id,
        topic_id=question.topic_id,
        content_hash=question.content_hash,
        difficulty=question.difficulty,
        status=question.status,
        ai_quality_score=question.ai_quality_score,
        created_at=question.created_at,
        decrypted_question=payload.question,
    )


class QuestionUpdateRequest(BaseModel):
    topic_id: int | None = None
    difficulty: str | None = None
    status: str | None = None
    question: QuestionPayload | None = None


@router.get("/questions")
def list_questions(
    topic_id: int | None = Query(None),
    difficulty: str | None = Query(None),
    setter_id: str | None = Query(None),
    status_filter: str | None = Query(None),
    q: str | None = Query(None),
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
    user: User = Depends(require_roles("ADMIN", "AUDITOR", "SETTER")),
    db: Session = Depends(get_db),
) -> dict:
    """Paginated, filterable question bank browser with decrypted plaintext for authorized roles."""
    query = db.query(Question)
    if user.role == "SETTER":
        query = query.filter(Question.setter_id == user.id)
    elif setter_id:
        query = query.filter(Question.setter_id == setter_id)
    if topic_id:
        query = query.filter(Question.topic_id == topic_id)
    if difficulty and difficulty.upper() in {"EASY", "MEDIUM", "HARD"}:
        query = query.filter(Question.difficulty == difficulty.upper())
    if status_filter and status_filter.upper() != "ALL":
        query = query.filter(Question.status == status_filter.upper())
    else:
        query = query.filter(Question.status != "ARCHIVED")

    total = query.count()
    rows = query.order_by(Question.created_at.desc()).offset(offset).limit(limit).all()

    topics_by_id = {t.id: t for t in db.query(Topic).all()}
    users_by_id = {u.id: u for u in db.query(User.id, User.email, User.full_name).all()}
    kek = get_master_kek()

    items: list[dict] = []
    needle = q.strip().lower() if q and q.strip() else None
    for item in rows:
        plain = json.loads(aes_gcm_decrypt(kek, item.nonce, item.ciphertext_blob).decode("utf-8"))
        if needle and needle not in plain.get("stem", "").lower() and needle not in item.id.lower():
            continue
        tp = topics_by_id.get(item.topic_id)
        setter_info = users_by_id.get(item.setter_id)
        items.append(
            {
                "id": item.id,
                "setter_id": item.setter_id,
                "setter_email": setter_info[1] if setter_info else "unknown",
                "setter_name": setter_info[2] if setter_info else "Setter",
                "topic_id": item.topic_id,
                "topic_code": tp.code if tp else f"T{item.topic_id}",
                "topic_name": tp.name if tp else "Topic",
                "difficulty": item.difficulty,
                "marks": 1,
                "status": item.status,
                "ai_quality_score": item.ai_quality_score,
                "content_hash": item.content_hash,
                "created_at": item.created_at,
                "decrypted_question": plain,
            }
        )
    return {"total": total, "items": items}


@router.patch("/questions/{question_id}")
def update_question(
    question_id: str,
    payload: QuestionUpdateRequest,
    user: User = Depends(require_roles("ADMIN", "SETTER")),
    db: Session = Depends(get_db),
) -> dict:
    """Update question text, topic, difficulty, or approval status."""
    q_obj = db.query(Question).filter(Question.id == question_id).first()
    if not q_obj:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Question not found")
    if user.role == "SETTER" and q_obj.setter_id != user.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not authorized to edit another setter's item")

    if payload.topic_id is not None:
        q_obj.topic_id = payload.topic_id
    if payload.difficulty and payload.difficulty.upper() in {"EASY", "MEDIUM", "HARD"}:
        q_obj.difficulty = payload.difficulty.upper()
    if payload.status and payload.status.upper() in {"APPROVED", "DRAFT", "ARCHIVED"}:
        q_obj.status = payload.status.upper()
    if payload.question is not None:
        canonical = json.dumps(payload.question.model_dump(), sort_keys=True).encode("utf-8")
        nonce, ct = aes_gcm_encrypt(get_master_kek(), canonical)
        q_obj.nonce = nonce
        q_obj.ciphertext_blob = ct
        q_obj.content_hash = sha256_hex(canonical)
        q_obj.embedding_384 = compute_embedding(payload.question)

    db.commit()
    return {"id": q_obj.id, "status": q_obj.status, "difficulty": q_obj.difficulty, "topic_id": q_obj.topic_id}


@router.delete("/questions/{question_id}")
def archive_question(
    question_id: str,
    user: User = Depends(require_roles("ADMIN", "SETTER")),
    db: Session = Depends(get_db),
) -> dict:
    """Archive a question without breaking historical paper audit foreign keys."""
    q_obj = db.query(Question).filter(Question.id == question_id).first()
    if not q_obj:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Question not found")
    if user.role == "SETTER" and q_obj.setter_id != user.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not authorized to archive another setter's item")
    q_obj.status = "ARCHIVED"
    db.commit()
    return {"id": q_obj.id, "status": "ARCHIVED"}


@router.post("/questions/bulk", status_code=status.HTTP_201_CREATED)
def bulk_import_questions(
    items: list[QuestionCreateRequest],
    user: User = Depends(require_roles("ADMIN", "SETTER")),
    db: Session = Depends(get_db),
) -> dict:
    """Bulk encrypt and store up to 25 questions in one batch."""
    if len(items) > 25:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Maximum 25 items per bulk batch")
    kek = get_master_kek()
    created = 0
    skipped = 0
    for item in items:
        canonical = json.dumps(item.question.model_dump(), sort_keys=True).encode("utf-8")
        ch = sha256_hex(canonical)
        if db.query(Question.id).filter(Question.content_hash == ch).first():
            skipped += 1
            continue
        nonce, ct = aes_gcm_encrypt(kek, canonical)
        db.add(
            Question(
                setter_id=user.id,
                topic_id=item.topic_id,
                ciphertext_blob=ct,
                nonce=nonce,
                content_hash=ch,
                embedding_384=compute_embedding(item.question),
                difficulty=item.difficulty,
                status="APPROVED",
                ai_quality_score=88.0,
            )
        )
        created += 1
    db.commit()
    return {"created": created, "skipped_duplicates": skipped}


@router.get("/questions/mine", response_model=list[QuestionResponse])
def list_my_questions(
    user: User = Depends(require_roles("SETTER")),
    db: Session = Depends(get_db),
) -> list[QuestionResponse]:
    """Return questions authored by the logged-in setter (decrypted only for the owner)."""
    kek = get_master_kek()
    rows = db.query(Question).filter(Question.setter_id == user.id).order_by(Question.created_at.desc()).all()
    results: list[QuestionResponse] = []
    for q in rows:
        plaintext = aes_gcm_decrypt(kek, q.nonce, q.ciphertext_blob).decode("utf-8")
        results.append(
            QuestionResponse(
                id=q.id,
                setter_id=q.setter_id,
                topic_id=q.topic_id,
                content_hash=q.content_hash,
                difficulty=q.difficulty,
                status=q.status,
                ai_quality_score=q.ai_quality_score,
                created_at=q.created_at,
                decrypted_question=QuestionPayload(**json.loads(plaintext)),
            )
        )
    return results


@router.post("/questions/bank/anchor", response_model=BankAnchorResponse)
def anchor_question_bank(
    _: User = Depends(require_roles("ADMIN")),
    db: Session = Depends(get_db),
) -> BankAnchorResponse:
    """Compute Merkle root over all approved questions and anchor it on-chain."""
    hashes = [
        row[0]
        for row in db.query(Question.content_hash)
        .filter(Question.status == "APPROVED")
        .order_by(Question.created_at.asc())
        .all()
    ]
    merkle_root = compute_merkle_root(hashes)
    receipt = anchor_digest_onchain("QUESTION_BANK_MERKLE", merkle_root)
    anchor = BlockchainAnchor(
        exam_id=None,
        anchor_type="QUESTION_BANK_MERKLE",
        root_or_digest=merkle_root,
        tx_hash=receipt.tx_hash,
        block_number=receipt.block_number,
    )
    db.add(anchor)
    db.commit()

    return BankAnchorResponse(
        question_count=len(hashes),
        merkle_root=merkle_root,
        tx_hash=receipt.tx_hash,
        block_number=receipt.block_number,
    )
