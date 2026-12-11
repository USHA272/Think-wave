"""Verifiable assignments (Merkle proofs), retrospective manipulation detection, and anomaly intelligence."""

import hashlib
from collections import Counter
from datetime import datetime, timezone

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.config import get_settings
from app.models import (
    BlockchainAnchor,
    Centre,
    CentreBundle,
    ExamPaper,
    OfflineToken,
    PaperQuestion,
    Question,
    User,
)
from app.security import aes_gcm_decrypt, compute_merkle_root, get_master_kek, sha256_hex

settings = get_settings()


def build_merkle_inclusion_proof(hex_digests: list[str], target_index: int) -> tuple[str, list[dict]]:
    """Build a verifiable Merkle sibling proof path for a leaf at target_index."""
    if not (0 <= target_index < len(hex_digests)):
        raise IndexError("Target index out of Merkle range")

    layer = [bytes.fromhex(h) for h in hex_digests]
    idx = target_index
    siblings: list[dict] = []

    while len(layer) > 1:
        next_layer: list[bytes] = []
        for i in range(0, len(layer), 2):
            left = layer[i]
            right = layer[i + 1] if i + 1 < len(layer) else left
            if i == idx:
                siblings.append({"position": "right", "hash": right.hex()})
                idx = len(next_layer)
            elif i + 1 == idx:
                siblings.append({"position": "left", "hash": left.hex()})
                idx = len(next_layer)
            next_layer.append(hashlib.sha256(left + right).digest())
        layer = next_layer

    return layer[0].hex(), siblings


def verify_merkle_inclusion_proof(leaf_hex: str, siblings: list[dict], expected_root: str) -> bool:
    """Verify a leaf's Merkle inclusion proof against an expected root."""
    curr = bytes.fromhex(leaf_hex)
    for step in siblings:
        sib = bytes.fromhex(step["hash"])
        if step["position"] == "right":
            curr = hashlib.sha256(curr + sib).digest()
        else:
            curr = hashlib.sha256(sib + curr).digest()
    return curr.hex() == expected_root


def verify_paper_integrity(db: Session, paper_id: str) -> dict:
    """Detect retrospective manipulation across encrypted questions, paper manifest, and 500 centre bundles."""
    paper = db.query(ExamPaper).filter(ExamPaper.id == paper_id).first()
    if not paper:
        raise ValueError("Paper not found")

    kek = get_master_kek()
    anomalies: list[str] = []

    # 1. Verify all 90 questions' ciphertext against stored content_hash and paper_manifest_hash
    pqs = (
        db.query(PaperQuestion, Question)
        .join(Question, Question.id == PaperQuestion.question_id)
        .filter(PaperQuestion.paper_id == paper_id)
        .order_by(PaperQuestion.base_position.asc())
        .all()
    )
    verified_hashes: list[str] = []
    for pq, q in pqs:
        try:
            plain = aes_gcm_decrypt(kek, q.nonce, q.ciphertext_blob)
            recomputed = sha256_hex(plain)
            if recomputed != q.content_hash:
                anomalies.append(f"Question {q.id} content_hash mismatch (retrospective edit detected)")
        except Exception:
            anomalies.append(f"Question {q.id} ciphertext decryption failed (corrupted or tampered)")
        verified_hashes.append(q.content_hash)

    recomputed_manifest = compute_merkle_root(verified_hashes)
    if recomputed_manifest != paper.paper_manifest_hash:
        anomalies.append("Paper manifest Merkle root mismatch against sealed commitment")

    paper_anchor = (
        db.query(BlockchainAnchor)
        .filter(
            BlockchainAnchor.exam_id == paper.exam_id,
            BlockchainAnchor.anchor_type == "PAPER_COMMITMENT",
            BlockchainAnchor.root_or_digest == paper.paper_manifest_hash,
        )
        .first()
    )
    manifest_matches_anchor = bool(paper_anchor) and recomputed_manifest == paper.paper_manifest_hash

    # 2. Verify all centre bundles' encrypted bytes match their sealed bundle_hash
    dialect_name = db.bind.dialect.name if db.bind is not None else ""
    if dialect_name == "postgresql":
        bundle_rows = (
            db.query(
                CentreBundle.centre_id,
                CentreBundle.bundle_hash,
                func.encode(func.sha256(CentreBundle.encrypted_bundle), "hex"),
            )
            .filter(CentreBundle.paper_id == paper_id)
            .order_by(CentreBundle.centre_id.asc())
            .all()
        )
        bundle_hashes: list[str] = []
        for cid, stored_hash, actual_hash in bundle_rows:
            if actual_hash != stored_hash:
                anomalies.append(f"Centre #{cid} encrypted_bundle tampered after sealing")
            bundle_hashes.append(stored_hash)
    else:
        bundle_rows_local = (
            db.query(CentreBundle.centre_id, CentreBundle.bundle_hash, CentreBundle.encrypted_bundle)
            .filter(CentreBundle.paper_id == paper_id)
            .order_by(CentreBundle.centre_id.asc())
            .all()
        )
        bundle_hashes = []
        for cid, stored_hash, enc_blob in bundle_rows_local:
            if sha256_hex(enc_blob) != stored_hash:
                anomalies.append(f"Centre #{cid} encrypted_bundle tampered after sealing")
            bundle_hashes.append(stored_hash)

    verified_bundle_count = len(bundle_hashes)
    centres_root = compute_merkle_root(bundle_hashes) if bundle_hashes else ""
    centres_anchor = (
        db.query(BlockchainAnchor)
        .filter(
            BlockchainAnchor.exam_id == paper.exam_id,
            BlockchainAnchor.anchor_type == "CENTRE_MANIFESTS_MERKLE",
            BlockchainAnchor.root_or_digest == centres_root,
        )
        .first()
    )
    centres_root_matches_anchor = bool(centres_anchor)

    return {
        "paper_id": paper.id,
        "tampered": len(anomalies) > 0,
        "verified_questions": len(pqs),
        "verified_bundles": verified_bundle_count,
        "manifest_hash_matches_anchor": manifest_matches_anchor,
        "centres_root_matches_anchor": centres_root_matches_anchor,
        "anomalies": anomalies,
        "checked_at": datetime.now(timezone.utc),
    }


def analyze_operational_anomalies(db: Session) -> dict:
    """Scan setter quotas, offline centre readiness, and WhatsApp delivery health for risk signals."""
    alerts: list[str] = []

    offline_total = db.query(Centre).filter(Centre.connectivity_mode == "OFFLINE").count()
    offline_synced = db.query(Centre).filter(Centre.connectivity_mode == "OFFLINE", Centre.pre_synced.is_(True)).count()
    readiness_pct = round((offline_synced / offline_total) * 100.0, 2) if offline_total else 100.0
    if offline_total > 0 and readiness_pct < 100.0:
        alerts.append(f"{offline_total - offline_synced} of {offline_total} offline centres have not pre-synced yet.")

    wa_failures = db.query(OfflineToken).filter(OfflineToken.delivery_status == "FAILED").count()
    if wa_failures > 0:
        alerts.append(f"{wa_failures} offline centre WhatsApp dispatches failed and need fallback retry.")

    # Setter imbalance / quality anomaly scan
    q_rows = db.query(Question.setter_id, Question.ai_quality_score).all()
    counts = Counter(r[0] for r in q_rows)
    low_quality = Counter(r[0] for r in q_rows if (r[1] or 100.0) < 60.0)
    flagged_setters: list[dict] = []
    for setter in db.query(User).filter(User.role == "SETTER").all():
        cnt = counts.get(setter.id, 0)
        lq = low_quality.get(setter.id, 0)
        if cnt > settings.QUESTIONS_PER_SETTER or lq >= 5:
            flagged_setters.append({"setter_email": setter.email, "question_count": cnt, "low_quality_count": lq})

    if flagged_setters:
        alerts.append(f"{len(flagged_setters)} setter(s) flagged for quota or quality anomalies.")

    risk_level = "HIGH" if wa_failures > 0 or flagged_setters else ("MEDIUM" if alerts else "LOW")
    return {
        "generated_at": datetime.now(timezone.utc),
        "overall_risk_level": risk_level,
        "offline_readiness_pct": readiness_pct,
        "whatsapp_failures": wa_failures,
        "flagged_setters": flagged_setters,
        "alerts": alerts,
    }
