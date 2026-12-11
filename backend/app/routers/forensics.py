"""Forensic leak tracing, leak intelligence, and operational anomaly scoring endpoints."""

import csv
import io
from pathlib import Path

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session, load_only

from app.database import get_db
from app.models import (
    BlockchainAnchor,
    Centre,
    CentreBundle,
    ExamPaper,
    ForensicTrace,
    PaperQuestion,
    Question,
    User,
)
from app.schemas import AnomalyReportResponse, ForensicTraceResponse
from app.security import extract_invisible_watermark, require_roles, sha256_hex
from app.services.ai_pipeline import (
    extract_text_from_image_bytes,
    generate_leak_intelligence_summary,
)
from app.services.blockchain import anchor_digest_onchain
from app.services.forensics import trace_leaked_sample
from app.services.integrity import analyze_operational_anomalies

router = APIRouter(prefix="/forensics", tags=["forensics"])


@router.post("/trace", response_model=ForensicTraceResponse)
async def trace_leak(
    paper_id: str = Form(...),
    leaked_text: str | None = Form(None),
    file: UploadFile | None = File(None),
    user: User = Depends(require_roles("AUDITOR", "ADMIN")),
    db: Session = Depends(get_db),
) -> ForensicTraceResponse:
    """Trace a leaked paper text or photo/PDF back to the exact centre watermark + leak intelligence."""
    paper = db.query(ExamPaper).filter(ExamPaper.id == paper_id).first()
    if not paper:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Paper not found")

    sample_text = leaked_text or ""
    if file is not None:
        raw = await file.read()
        if raw:
            suffix = Path(file.filename or "leak.png").suffix or ".png"
            try:
                ocr_text = extract_text_from_image_bytes(raw, suffix=suffix)
            except ImportError as exc:
                raise HTTPException(
                    status_code=status.HTTP_501_NOT_IMPLEMENTED,
                    detail="OCR requires PaddleOCR (Python 3.10-3.12) or GEMINI_API_KEY in .env for Gemini Vision.",
                ) from exc
            sample_text = f"{sample_text}\n{ocr_text}".strip()

    if not sample_text:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Provide leaked_text or a file")

    if extract_invisible_watermark(sample_text) is not None:
        centre_id, confidence, evidence = trace_leaked_sample(sample_text, bundles=[])
    else:
        bundles = (
            db.query(CentreBundle)
            .options(load_only(CentreBundle.centre_id, CentreBundle.option_permutation_map))
            .filter(CentreBundle.paper_id == paper_id)
            .all()
        )
        all_papers = db.query(ExamPaper).filter(ExamPaper.exam_id == paper.exam_id).all()
        version_map: dict[int, list[Question]] = {}
        for ep in all_papers:
            version_map[ep.version_number] = (
                db.query(Question)
                .join(PaperQuestion, PaperQuestion.question_id == Question.id)
                .filter(PaperQuestion.paper_id == ep.id)
                .order_by(PaperQuestion.base_position.asc())
                .all()
            )
        pqs = version_map.get(paper.version_number, [])
        centre_id, confidence, evidence = trace_leaked_sample(
            sample_text,
            bundles,
            paper_questions=pqs,
            exam_version_questions=version_map,
        )

    centre = db.query(Centre).filter(Centre.id == centre_id).first() if centre_id else None
    intelligence = generate_leak_intelligence_summary(
        suspected_centre_id=centre_id,
        confidence=confidence,
        connectivity_mode=centre.connectivity_mode if centre else None,
        evidence=evidence,
    )
    enriched_evidence = {**evidence, "leak_intelligence": intelligence}

    evidence_hash = sha256_hex(f"{paper_id}:{centre_id}:{confidence}".encode("utf-8"))
    receipt = anchor_digest_onchain("FORENSIC_PROOF", evidence_hash)
    db.add(
        BlockchainAnchor(
            exam_id=paper.exam_id,
            anchor_type="FORENSIC_PROOF",
            root_or_digest=evidence_hash,
            tx_hash=receipt.tx_hash,
            block_number=receipt.block_number,
        )
    )

    trace = ForensicTrace(
        paper_id=paper.id,
        suspected_centre_id=centre_id,
        confidence_score=confidence,
        matched_evidence=enriched_evidence,
        investigated_by=user.id,
    )
    db.add(trace)
    db.commit()
    db.refresh(trace)

    return ForensicTraceResponse(
        trace_id=trace.id,
        paper_id=trace.paper_id,
        suspected_centre_id=trace.suspected_centre_id,
        confidence_score=trace.confidence_score,
        matched_evidence=trace.matched_evidence,
        blockchain_tx_hash=receipt.tx_hash,
    )


@router.get("/traces")
def list_forensic_traces(
    _: User = Depends(require_roles("AUDITOR", "ADMIN")),
    db: Session = Depends(get_db),
) -> list[dict]:
    """List recorded forensic leak investigations."""
    rows = db.query(ForensicTrace).order_by(ForensicTrace.created_at.desc()).limit(100).all()
    return [
        {
            "trace_id": t.id,
            "paper_id": t.paper_id,
            "suspected_centre_id": t.suspected_centre_id,
            "confidence_score": t.confidence_score,
            "matched_evidence": t.matched_evidence,
            "created_at": t.created_at,
        }
        for t in rows
    ]


@router.get("/traces/export")
def export_forensic_traces_csv(
    _: User = Depends(require_roles("AUDITOR", "ADMIN")),
    db: Session = Depends(get_db),
) -> StreamingResponse:
    """Export leak investigation records as a downloadable CSV report."""
    rows = db.query(ForensicTrace).order_by(ForensicTrace.created_at.desc()).all()
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["trace_id", "paper_id", "suspected_centre_id", "confidence_score", "method", "created_at"])
    for t in rows:
        method = (t.matched_evidence or {}).get("method", "unknown")
        writer.writerow([t.id, t.paper_id, t.suspected_centre_id, t.confidence_score, method, t.created_at.isoformat()])
    buf.seek(0)
    return StreamingResponse(
        iter([buf.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": 'attachment; filename="GHOST_PAPER_Investigation_Report.csv"'},
    )


@router.get("/anomaly-report", response_model=AnomalyReportResponse)
def get_anomaly_report(
    _: User = Depends(require_roles("AUDITOR", "ADMIN")),
    db: Session = Depends(get_db),
) -> AnomalyReportResponse:
    """Return AI/statistical operational risk and offline readiness intelligence."""
    return AnomalyReportResponse(**analyze_operational_anomalies(db))
