"""Idempotent database seeder for GHOST PAPER ecosystem constraints.

Run from backend/:
    python -m app.seed
"""

import argparse
import json
import os
from pathlib import Path

from app.config import get_settings
from app.database import SessionLocal, init_db
from app.models import Centre, Topic, Question, User, new_uuid
from app.security import (
    aes_gcm_encrypt,
    generate_x25519_keypair,
    get_master_kek,
    hash_password,
    sha256_hex,
)
from app.services.ai_pipeline import compute_embedding
from app.schemas import QuestionPayload

settings = get_settings()

DEFAULT_TOPICS = [
    ("T01", "Algorithms & Data Structures"),
    ("T02", "Operating Systems"),
    ("T03", "Computer Networks"),
    ("T04", "Database Management Systems"),
    ("T05", "Cryptography & Information Security"),
    ("T06", "Software Engineering"),
    ("T07", "Artificial Intelligence & ML"),
    ("T08", "Distributed Systems"),
    ("T09", "Computer Architecture"),
    ("T10", "Theory of Computation"),
]


def seed_ecosystem(keys_output_path: Path | None = None) -> None:
    """Populate initial Admin, Auditor, 10 Topics, 40 Setters, 5 Trustees, and 500 Centres."""
    init_db()
    db = SessionLocal()
    kek = get_master_kek()
    default_pw_hash = hash_password("GhostPaper@2026")
    trustee_dev_keys: dict[str, str] = {}

    try:
        existing_users = {u.email: u.id for u in db.query(User.email, User.id).all()}
        existing_topic_codes = {t[0] for t in db.query(Topic.code).all()}
        existing_centre_ids = {c[0] for c in db.query(Centre.id).all()}

        # 1. Admin & Auditor
        for email, name, role in [
            ("admin@ghostpaper.org", "Exam Controller", "ADMIN"),
            ("auditor@ghostpaper.org", "Chief Forensic Auditor", "AUDITOR"),
        ]:
            if email not in existing_users:
                uid = new_uuid()
                existing_users[email] = uid
                db.add(User(id=uid, email=email, password_hash=default_pw_hash, full_name=name, role=role))

        # 2. 10 Topics (300 target each = 3,000 total)
        for code, name in DEFAULT_TOPICS:
            if code not in existing_topic_codes:
                db.add(Topic(code=code, name=name, target_question_count=300))

        # 3. 40 Setters (75 questions each = 3,000 total)
        for i in range(1, settings.NUM_SETTERS + 1):
            email = f"setter{i:02d}@ghostpaper.org"
            if email not in existing_users:
                uid = new_uuid()
                existing_users[email] = uid
                db.add(
                    User(
                        id=uid,
                        email=email,
                        password_hash=default_pw_hash,
                        full_name=f"Question Setter {i:02d}",
                        role="SETTER",
                    )
                )

        # 4. 5 Trustees (3-of-5 quorum)
        for i in range(1, settings.NUM_TRUSTEES + 1):
            email = f"trustee{i}@ghostpaper.org"
            if email not in existing_users:
                priv_pem, pub_pem = generate_x25519_keypair()
                trustee_dev_keys[email] = priv_pem
                uid = new_uuid()
                existing_users[email] = uid
                db.add(
                    User(
                        id=uid,
                        email=email,
                        password_hash=default_pw_hash,
                        full_name=f"Board Trustee {i}",
                        role="TRUSTEE",
                        wallet_address=f"0x{i:040x}",
                        public_key_pem=pub_pem,
                    )
                )

        # 5. 500 Centres (400 ONLINE, 100 OFFLINE = 20%)
        offline_count = int(settings.TOTAL_CENTRES * settings.OFFLINE_CENTRE_RATIO)
        new_centres: list[Centre] = []
        for cid in range(1, settings.TOTAL_CENTRES + 1):
            if cid not in existing_centre_ids:
                mode = "OFFLINE" if cid <= offline_count else "ONLINE"
                sup_email = f"centre{cid:03d}@ghostpaper.org"
                sup_id = existing_users.get(sup_email)
                if not sup_id:
                    sup_id = new_uuid()
                    existing_users[sup_email] = sup_id
                    db.add(
                        User(
                            id=sup_id,
                            email=sup_email,
                            password_hash=default_pw_hash,
                            full_name=f"Superintendent {cid:03d}",
                            role="SUPERINTENDENT",
                            phone_whatsapp=f"+91900000{cid:04d}",
                        )
                    )

                c_key = os.urandom(32)
                c_nonce, c_ct = aes_gcm_encrypt(kek, c_key)
                new_centres.append(
                    Centre(
                        id=cid,
                        centre_code=f"CTR-{cid:03d}",
                        name=f"Exam Centre {cid:03d}",
                        region=f"Zone-{(cid - 1) % 10 + 1}",
                        connectivity_mode=mode,
                        superintendent_id=sup_id,
                        wrapped_centre_key=c_nonce + c_ct,
                        whatsapp_number=f"+91900000{cid:04d}",
                    )
                )

        db.flush()
        if new_centres:
            db.add_all(new_centres)

        db.commit()
        if trustee_dev_keys:
            out_path = keys_output_path or Path("dev_trustee_keys.json")
            out_path.write_text(json.dumps(trustee_dev_keys, indent=2), encoding="utf-8")
        print("GHOST PAPER ecosystem seeded successfully.")
    finally:
        db.close()


def seed_sample_questions(per_setter: int = 70) -> None:
    """Optionally populate sample encrypted questions (default 40 x 70 = 2,800) for ready-made testing."""
    db = SessionLocal()
    kek = get_master_kek()
    try:
        existing_q = db.query(Question).count()
        if existing_q > 0:
            print(f"Questions already exist ({existing_q}); skipping sample question seed.")
            return

        topics = db.query(Topic).order_by(Topic.id.asc()).all()
        setters = db.query(User).filter(User.role == "SETTER").order_by(User.email.asc()).all()
        batch: list[Question] = []
        for s_idx, setter in enumerate(setters):
            for q_idx in range(per_setter):
                topic = topics[(s_idx * per_setter + q_idx) % len(topics)]
                mod = (s_idx * per_setter + q_idx) % 10
                diff = "EASY" if mod < 3 else ("MEDIUM" if mod < 8 else "HARD")
                payload = QuestionPayload(
                    stem=f"[{topic.code}] Sample question #{q_idx + 1} authored by {setter.full_name}: which statement is correct?",
                    options=[
                        f"Correct concept for {topic.name} ({s_idx}-{q_idx})",
                        f"Distractor B for {topic.code} ({s_idx}-{q_idx})",
                        f"Distractor C for {topic.code} ({s_idx}-{q_idx})",
                        f"Distractor D for {topic.code} ({s_idx}-{q_idx})",
                    ],
                    correct_option_index=0,
                    explanation=f"Verified sample explanation for {topic.code}.",
                )
                canonical = json.dumps(payload.model_dump(), sort_keys=True).encode("utf-8")
                nonce, ct = aes_gcm_encrypt(kek, canonical)
                batch.append(
                    Question(
                        setter_id=setter.id,
                        topic_id=topic.id,
                        ciphertext_blob=ct,
                        nonce=nonce,
                        content_hash=sha256_hex(canonical),
                        embedding_384=compute_embedding(payload),
                        difficulty=diff,
                        status="APPROVED",
                        ai_quality_score=90.0,
                    )
                )
        for idx in range(0, len(batch), 500):
            db.bulk_save_objects(batch[idx : idx + 500])
        db.commit()
        print(f"Seeded {len(batch)} sample encrypted questions.")
    finally:
        db.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Seed GHOST PAPER database.")
    parser.add_argument(
        "--with-sample-questions",
        action="store_true",
        help="Also seed 2,800 sample encrypted questions (70 per setter) for immediate paper generation.",
    )
    args = parser.parse_args()
    seed_ecosystem()
    if args.with_sample_questions:
        seed_sample_questions()
