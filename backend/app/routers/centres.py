"""Centre pre-sync, online/offline unlock, WhatsApp dispatch & webhook, and submissions."""

import base64
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from fastapi.responses import PlainTextResponse
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import get_db
from app.models import (
    Centre,
    CentreBundle,
    Exam,
    ExamPaper,
    ExamSubmission,
    OfflineToken,
    TrusteeApproval,
    TrusteeShare,
    User,
)
from app.schemas import (
    OfflineTokenDispatchResponse,
    OnlineUnlockResponse,
    PreSyncResponse,
    SubmissionBatchRequest,
    SubmissionBatchResponse,
)
from app.security import (
    aes_gcm_decrypt,
    get_authority_ed25519_public_bytes,
    get_master_kek,
    reconstruct_secret_shamir,
    require_roles,
)
from app.services.supabase_service import download_bundle_from_supabase
from app.services.whatsapp import send_offline_unlock_token, verify_whatsapp_webhook_signature

router = APIRouter(tags=["centres-and-whatsapp"])
settings = get_settings()


@router.get("/centres")
def list_centres(
    connectivity_mode: str | None = Query(None),
    limit: int = Query(50, ge=1, le=500),
    offset: int = Query(0, ge=0),
    _: User = Depends(require_roles("ADMIN", "AUDITOR")),
    db: Session = Depends(get_db),
) -> dict:
    """List paginated examination centres (filterable by ONLINE / OFFLINE)."""
    q = db.query(Centre)
    if connectivity_mode:
        q = q.filter(Centre.connectivity_mode == connectivity_mode.upper())
    total = q.count()
    rows = q.order_by(Centre.id.asc()).offset(offset).limit(limit).all()
    return {
        "total": total,
        "items": [
            {
                "id": c.id,
                "centre_code": c.centre_code,
                "name": c.name,
                "region": c.region,
                "connectivity_mode": c.connectivity_mode,
                "pre_synced": c.pre_synced,
                "last_synced_at": c.last_synced_at,
            }
            for c in rows
        ],
    }


def _authorize_centre_access(user: User, centre: Centre) -> None:
    """Ensure a SUPERINTENDENT can only access their own assigned centre."""
    if user.role == "SUPERINTENDENT" and centre.superintendent_id != user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Superintendent is not assigned to this centre",
        )


@router.get("/centres/{centre_id}/pre-sync", response_model=PreSyncResponse)
def pre_sync_centre_bundle(
    centre_id: int,
    paper_id: str = Query(...),
    user: User = Depends(require_roles("SUPERINTENDENT", "ADMIN")),
    db: Session = Depends(get_db),
) -> PreSyncResponse:
    """Download encrypted bundle and wrapped K_centre into IndexedDB before exam day."""
    centre = db.query(Centre).filter(Centre.id == centre_id).first()
    if not centre:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Centre not found")
    _authorize_centre_access(user, centre)

    bundle = (
        db.query(CentreBundle)
        .filter(CentreBundle.paper_id == paper_id, CentreBundle.centre_id == centre_id)
        .first()
    )
    if not bundle:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Centre bundle not packaged yet")

    paper = db.query(ExamPaper).filter(ExamPaper.id == paper_id).first()
    exam = db.query(Exam).filter(Exam.id == paper.exam_id).first() if paper else None
    if not paper or not exam:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Exam not found")

    kek = get_master_kek()
    centre_key = aes_gcm_decrypt(kek, centre.wrapped_centre_key[:12], centre.wrapped_centre_key[12:])
    remote_blob = download_bundle_from_supabase(paper.id, centre.id)
    bundle_bytes = remote_blob if remote_blob is not None else bundle.encrypted_bundle

    now = datetime.now(timezone.utc)
    centre.pre_synced = True
    centre.last_synced_at = now
    bundle.delivery_status = "PRE_SYNCED"
    bundle.downloaded_at = now
    db.commit()

    return PreSyncResponse(
        bundle_id=bundle.id,
        centre_id=centre.id,
        centre_code=centre.centre_code,
        connectivity_mode=centre.connectivity_mode,
        paper_id=paper.id,
        numeric_exam_id=exam.numeric_exam_id,
        bundle_hash=bundle.bundle_hash,
        encrypted_bundle_b64=base64.b64encode(bundle_bytes).decode("ascii"),
        centre_key_b64=base64.b64encode(centre_key).decode("ascii"),
        authority_ed25519_pubkey_b64=base64.b64encode(get_authority_ed25519_public_bytes()).decode("ascii"),
        scheduled_start=exam.scheduled_start,
        scheduled_end=exam.scheduled_end,
    )


@router.get("/centres/{centre_id}/online-unlock", response_model=OnlineUnlockResponse)
def online_unlock_paper(
    centre_id: int,
    paper_id: str = Query(...),
    user: User = Depends(require_roles("SUPERINTENDENT", "ADMIN")),
    db: Session = Depends(get_db),
) -> OnlineUnlockResponse:
    """Release K_paper over TLS to ONLINE centres once 3-of-5 quorum is reached."""
    centre = db.query(Centre).filter(Centre.id == centre_id).first()
    paper = db.query(ExamPaper).filter(ExamPaper.id == paper_id).first()
    if not centre or not paper:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Centre or paper not found")
    _authorize_centre_access(user, centre)
    if centre.connectivity_mode != "ONLINE":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Offline centres must unlock using their <= 200-byte WhatsApp payload",
        )
    if paper.lock_status != "UNLOCKED":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Paper has not reached 3-of-5 quorum")
    exam = db.query(Exam).filter(Exam.id == paper.exam_id).first()
    if exam:
        now = datetime.now(timezone.utc)
        start = exam.scheduled_start if exam.scheduled_start.tzinfo else exam.scheduled_start.replace(tzinfo=timezone.utc)
        end = exam.scheduled_end if exam.scheduled_end.tzinfo else exam.scheduled_end.replace(tzinfo=timezone.utc)
        if not (start <= now <= end):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Online unlock is only allowed during the scheduled exam window",
            )

    kek = get_master_kek()
    approvals = (
        db.query(TrusteeApproval)
        .filter(TrusteeApproval.paper_id == paper.id)
        .limit(paper.required_approvals)
        .all()
    )
    share_pairs: list[tuple[int, bytes]] = []
    for appr in approvals:
        t_share = (
            db.query(TrusteeShare)
            .filter(TrusteeShare.paper_id == paper.id, TrusteeShare.trustee_id == appr.trustee_id)
            .first()
        )
        if t_share and appr.decrypted_share_ephemeral:
            blob = appr.decrypted_share_ephemeral
            share_pairs.append((t_share.share_index, aes_gcm_decrypt(kek, blob[:12], blob[12:])))

    paper_key = reconstruct_secret_shamir(share_pairs)
    return OnlineUnlockResponse(
        centre_id=centre.id,
        paper_id=paper.id,
        paper_key_b64=base64.b64encode(paper_key).decode("ascii"),
        unlocked_at=paper.unlocked_at or datetime.now(timezone.utc),
    )


@router.post("/centres/{centre_id}/dispatch-whatsapp", response_model=OfflineTokenDispatchResponse)
async def redispatch_whatsapp_token(
    centre_id: int,
    paper_id: str = Query(...),
    _: User = Depends(require_roles("ADMIN")),
    db: Session = Depends(get_db),
) -> OfflineTokenDispatchResponse:
    """Re-send an offline centre's <= 200-byte authorization payload via WhatsApp Cloud API."""
    centre = db.query(Centre).filter(Centre.id == centre_id).first()
    bundle = (
        db.query(CentreBundle)
        .filter(CentreBundle.paper_id == paper_id, CentreBundle.centre_id == centre_id)
        .first()
    )
    if not centre or not bundle:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Centre or bundle not found")
    token_row = db.query(OfflineToken).filter(OfflineToken.bundle_id == bundle.id).first()
    if not token_row:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Offline token not minted yet. Approve this paper with 3 of 5 Trustees in Secure Release first.",
        )

    wamid = await send_offline_unlock_token(centre.whatsapp_number, centre.centre_code, token_row.token_payload_b64)
    token_row.whatsapp_msg_id = wamid
    token_row.delivery_status = "SENT"
    db.commit()

    return OfflineTokenDispatchResponse(
        centre_id=centre.id,
        token_payload_b64=token_row.token_payload_b64,
        byte_length=token_row.byte_length,
        whatsapp_msg_id=wamid,
        delivery_status=token_row.delivery_status,
    )


@router.post("/centres/{centre_id}/submissions", response_model=SubmissionBatchResponse)
def upload_submissions(
    centre_id: int,
    payload: SubmissionBatchRequest,
    user: User = Depends(require_roles("SUPERINTENDENT", "ADMIN")),
    db: Session = Depends(get_db),
) -> SubmissionBatchResponse:
    """Store encrypted candidate submissions (online or synced later from offline IndexedDB)."""
    centre = db.query(Centre).filter(Centre.id == centre_id).first()
    if not centre:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Centre not found")
    _authorize_centre_access(user, centre)

    bundle = (
        db.query(CentreBundle)
        .filter(CentreBundle.id == payload.bundle_id, CentreBundle.centre_id == centre_id)
        .first()
    )
    if not bundle:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Centre bundle not found")

    accepted = 0
    for item in payload.submissions:
        try:
            decoded_resp = base64.b64decode(item.encrypted_responses_b64, validate=True)
        except Exception as exc:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid base64 submission") from exc

        exists = (
            db.query(ExamSubmission.id)
            .filter(ExamSubmission.bundle_id == bundle.id, ExamSubmission.candidate_hash == item.candidate_hash)
            .first()
        )
        if exists:
            continue
        db.add(
            ExamSubmission(
                bundle_id=bundle.id,
                candidate_hash=item.candidate_hash,
                encrypted_responses=decoded_resp,
                submission_hash=item.submission_hash,
                synced_from_offline=item.synced_from_offline,
            )
        )
        accepted += 1
    bundle.delivery_status = "COMPLETED"
    db.commit()
    return SubmissionBatchResponse(accepted_count=accepted)


@router.get("/webhooks/whatsapp", response_class=PlainTextResponse)
def verify_whatsapp_webhook(
    hub_mode: str = Query(alias="hub.mode"),
    hub_verify_token: str = Query(alias="hub.verify_token"),
    hub_challenge: str = Query(alias="hub.challenge"),
) -> str:
    """Meta WhatsApp Cloud API webhook verification handshake."""
    if hub_mode == "subscribe" and hub_verify_token == settings.WHATSAPP_WEBHOOK_VERIFY_TOKEN:
        return hub_challenge
    raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Invalid verify token")


@router.post("/webhooks/whatsapp")
async def receive_whatsapp_webhook(request: Request, db: Session = Depends(get_db)) -> dict:
    """Update OfflineToken delivery status from Meta WhatsApp Cloud API webhooks."""
    raw = await request.body()
    sig = request.headers.get("X-Hub-Signature-256")
    if not verify_whatsapp_webhook_signature(raw, sig):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Invalid webhook signature")

    body = await request.json()
    updated = 0
    for entry in body.get("entry", []):
        for change in entry.get("changes", []):
            for st in change.get("value", {}).get("statuses", []):
                wamid = st.get("id")
                status_str = str(st.get("status", "")).upper()
                if wamid and status_str in {"SENT", "DELIVERED", "READ", "FAILED"}:
                    row = db.query(OfflineToken).filter(OfflineToken.whatsapp_msg_id == wamid).first()
                    if row:
                        row.delivery_status = status_str
                        updated += 1
    db.commit()
    return {"status": "ok", "updated": updated}
