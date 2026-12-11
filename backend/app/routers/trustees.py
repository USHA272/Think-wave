"""Trustee 3-of-5 governance approval and Shamir K_paper reconstruction endpoints."""

import base64
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import get_db
from app.models import (
    BlockchainAnchor,
    Centre,
    CentreBundle,
    Exam,
    ExamPaper,
    OfflineToken,
    TrusteeApproval,
    TrusteeShare,
    User,
)
from app.schemas import TrusteeApproveRequest, TrusteeApproveResponse, TrusteePendingPaper
from app.security import (
    aes_gcm_decrypt,
    aes_gcm_encrypt,
    compute_merkle_root,
    get_master_kek,
    pack_offline_token,
    reconstruct_secret_shamir,
    require_roles,
    sha256_hex,
)
from app.services.blockchain import anchor_digest_onchain, verify_trustee_signature
from app.services.whatsapp import send_offline_unlock_token

router = APIRouter(prefix="/trustees", tags=["trustees"])
settings = get_settings()


@router.get("/pending", response_model=list[TrusteePendingPaper])
def get_pending_approvals(
    user: User = Depends(require_roles("TRUSTEE")),
    db: Session = Depends(get_db),
) -> list[TrusteePendingPaper]:
    """List sealed papers and return this Trustee's own encrypted Shamir share."""
    shares = db.query(TrusteeShare).filter(TrusteeShare.trustee_id == user.id).all()
    results: list[TrusteePendingPaper] = []
    for share in shares:
        paper = db.query(ExamPaper).filter(ExamPaper.id == share.paper_id).first()
        if not paper or paper.lock_status == "REVOKED":
            continue
        exam = db.query(Exam).filter(Exam.id == paper.exam_id).first()
        approvals = db.query(TrusteeApproval).filter(TrusteeApproval.paper_id == paper.id).all()
        approved_ids = {a.trustee_id for a in approvals}
        approved_indices = sorted(
            ts.share_index
            for ts in db.query(TrusteeShare)
            .filter(TrusteeShare.paper_id == paper.id, TrusteeShare.trustee_id.in_(approved_ids))
            .all()
        ) if approved_ids else []
        results.append(
            TrusteePendingPaper(
                paper_id=paper.id,
                exam_id=paper.exam_id,
                exam_title=exam.title if exam else "Unknown Exam",
                version_number=paper.version_number,
                approval_count=len(approvals),
                required_approvals=paper.required_approvals,
                lock_status=paper.lock_status,
                encrypted_share_b64=base64.b64encode(share.encrypted_share).decode("ascii"),
                share_index=share.share_index,
                share_commitment=share.share_commitment,
                already_approved_by_me=user.id in approved_ids,
                approved_share_indices=approved_indices,
            )
        )
    return results


@router.post("/approve", response_model=TrusteeApproveResponse)
async def submit_trustee_approval(
    payload: TrusteeApproveRequest,
    user: User = Depends(require_roles("TRUSTEE")),
    db: Session = Depends(get_db),
) -> TrusteeApproveResponse:
    """Verify Trustee signature & Shamir share; unlock paper and mint <= 200-byte tokens at 3/5."""
    paper = db.query(ExamPaper).filter(ExamPaper.id == payload.paper_id).first()
    if not paper:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Paper not found")
    if paper.lock_status == "REVOKED":
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Paper has been revoked")

    share_rec = (
        db.query(TrusteeShare)
        .filter(TrusteeShare.paper_id == paper.id, TrusteeShare.trustee_id == user.id)
        .first()
    )
    if not share_rec:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Trustee holds no share for this paper")

    existing = (
        db.query(TrusteeApproval)
        .filter(TrusteeApproval.paper_id == paper.id, TrusteeApproval.trustee_id == user.id)
        .first()
    )
    if existing:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Trustee already approved this paper")

    try:
        raw_share = base64.b64decode(payload.decrypted_share_b64, validate=True)
    except Exception as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid base64 share") from exc
    if sha256_hex(raw_share) != share_rec.share_commitment:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Share does not match commitment")

    if user.wallet_address:
        msg = f"GHOST_PAPER_UNLOCK:{paper.id}:{paper.paper_manifest_hash}"
        if not verify_trustee_signature(user.wallet_address, msg, payload.eip712_signature):
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid EVM signature")

    kek = get_master_kek()
    enc_nonce, enc_share = aes_gcm_encrypt(kek, raw_share)
    db.add(
        TrusteeApproval(
            paper_id=paper.id,
            trustee_id=user.id,
            decrypted_share_ephemeral=enc_nonce + enc_share,
            tx_hash=payload.tx_hash,
            eip712_signature=payload.eip712_signature,
        )
    )
    db.flush()

    approvals = db.query(TrusteeApproval).filter(TrusteeApproval.paper_id == paper.id).all()
    offline_minted = 0

    if len(approvals) >= paper.required_approvals and paper.lock_status == "SEALED":
        # Reconstruct K_paper in RAM from the submitted Shamir shares
        share_pairs: list[tuple[int, bytes]] = []
        for appr in approvals[: paper.required_approvals]:
            t_share = (
                db.query(TrusteeShare)
                .filter(TrusteeShare.paper_id == paper.id, TrusteeShare.trustee_id == appr.trustee_id)
                .first()
            )
            if t_share and appr.decrypted_share_ephemeral:
                blob = appr.decrypted_share_ephemeral
                plain_share = aes_gcm_decrypt(kek, blob[:12], blob[12:])
                share_pairs.append((t_share.share_index, plain_share))

        paper_key = reconstruct_secret_shamir(share_pairs)
        if sha256_hex(paper_key) != paper.paper_key_hash:
            raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Reconstructed key mismatch")

        exam = db.query(Exam).filter(Exam.id == paper.exam_id).first()
        if not exam:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Exam not found")

        now = datetime.now(timezone.utc)
        paper.lock_status = "UNLOCKED"
        paper.unlocked_at = now
        exam.status = "UNLOCKED"

        # Mint <= 200-byte offline authorization payloads for all OFFLINE centres
        sched_start = (
            exam.scheduled_start
            if exam.scheduled_start.tzinfo is not None
            else exam.scheduled_start.replace(tzinfo=timezone.utc)
        )
        sched_end = (
            exam.scheduled_end
            if exam.scheduled_end.tzinfo is not None
            else exam.scheduled_end.replace(tzinfo=timezone.utc)
        )
        not_before = int(sched_start.timestamp())
        expires_at = int(sched_end.timestamp())
        offline_bundles = (
            db.query(CentreBundle, Centre)
            .join(Centre, Centre.id == CentreBundle.centre_id)
            .filter(CentreBundle.paper_id == paper.id, Centre.connectivity_mode == "OFFLINE")
            .all()
        )
        token_hashes: list[str] = []
        for bundle, centre in offline_bundles:
            c_key = aes_gcm_decrypt(kek, centre.wrapped_centre_key[:12], centre.wrapped_centre_key[12:])
            token_b64 = pack_offline_token(
                exam_id=exam.numeric_exam_id,
                centre_id=centre.id,
                not_before=not_before,
                expires_at=expires_at,
                paper_key=paper_key,
                centre_key=c_key,
            )
            wamid = await send_offline_unlock_token(centre.whatsapp_number, centre.centre_code, token_b64)
            db.add(
                OfflineToken(
                    bundle_id=bundle.id,
                    token_payload_b64=token_b64,
                    byte_length=len(token_b64.encode("ascii")),
                    whatsapp_msg_id=wamid,
                    delivery_status="SENT",
                    expires_at=exam.scheduled_end,
                )
            )
            token_hashes.append(sha256_hex(token_b64.encode("ascii")))
            offline_minted += 1

        del paper_key
        receipt = anchor_digest_onchain("UNLOCK_EVENT", compute_merkle_root(token_hashes))
        db.add(
            BlockchainAnchor(
                exam_id=exam.id,
                anchor_type="UNLOCK_EVENT",
                root_or_digest=compute_merkle_root(token_hashes),
                tx_hash=receipt.tx_hash,
                block_number=receipt.block_number,
            )
        )

    db.commit()
    return TrusteeApproveResponse(
        paper_id=paper.id,
        approval_count=len(approvals),
        required_approvals=paper.required_approvals,
        quorum_reached=len(approvals) >= paper.required_approvals,
        lock_status=paper.lock_status,
        offline_tokens_minted=offline_minted,
    )
