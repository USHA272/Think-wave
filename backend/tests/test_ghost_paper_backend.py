"""Comprehensive positive, negative, and security test suite for GHOST PAPER backend."""

import base64
import json
import os
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from cryptography.exceptions import InvalidSignature
from fastapi.testclient import TestClient

# Use an isolated temporary SQLite database for tests so dev DB stays untouched
_TEST_DB_FILE = Path(tempfile.gettempdir()) / f"ghost_paper_pytest_{os.getpid()}.db"
_TEST_KEYS_FILE = Path(tempfile.gettempdir()) / f"ghost_paper_pytest_keys_{os.getpid()}.json"
os.environ["SUPABASE_DB_URL"] = ""
os.environ["GEMINI_API_KEY"] = ""
os.environ["DATABASE_URL"] = f"sqlite:///{_TEST_DB_FILE.as_posix()}"

import main  # noqa: E402
from app.database import SessionLocal, engine, init_db  # noqa: E402
from app.models import CentreBundle, PaperQuestion  # noqa: E402
from app.security import (  # noqa: E402
    aes_gcm_decrypt,
    decrypt_share_for_trustee,
    pack_offline_token,
    reconstruct_secret_shamir,
    split_secret_shamir,
    unpack_and_verify_offline_token,
)
from app.seed import seed_ecosystem, seed_sample_questions  # noqa: E402


@pytest.fixture(scope="module")
def client_and_keys():
    """Initialize and seed an isolated test database, yield TestClient + dev trustee keys."""
    if _TEST_DB_FILE.exists():
        _TEST_DB_FILE.unlink()
    init_db()
    seed_ecosystem(keys_output_path=_TEST_KEYS_FILE)
    seed_sample_questions(per_setter=70)
    trustee_keys = json.loads(_TEST_KEYS_FILE.read_text(encoding="utf-8"))
    with TestClient(main.app) as client:
        yield client, trustee_keys
    engine.dispose()
    for tmp in (_TEST_DB_FILE, _TEST_KEYS_FILE):
        if tmp.exists():
            try:
                tmp.unlink()
            except OSError:
                pass


def _login(client: TestClient, email: str, password: str = "GhostPaper@2026") -> dict[str, str]:
    r = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def test_auth_rbac_and_validation(client_and_keys):
    client, _ = client_and_keys
    assert client.get("/health").status_code == 200
    assert client.get("/api/v1/health/constraints").status_code == 401
    assert client.post("/api/v1/auth/login", json={"email": "admin@ghostpaper.org", "password": "wrong"}).status_code == 401
    assert client.post("/api/v1/auth/login", json={"email": "not-an-email", "password": "x"}).status_code == 422

    setter_h = _login(client, "setter01@ghostpaper.org")
    assert client.get("/api/v1/health/constraints", headers=setter_h).status_code == 403

    admin_h = _login(client, "admin@ghostpaper.org")
    r = client.get("/api/v1/health/constraints", headers=admin_h)
    assert r.status_code == 200
    data = r.json()
    assert data["total_centres"] == 500
    assert data["offline_centres"] == 100
    assert data["online_centres"] == 400
    assert data["offline_percentage"] == 20.0
    assert data["active_setters"] == 40
    assert data["active_topics"] == 10
    assert data["active_trustees"] == 5
    assert data["required_approvals"] == 3

    supa_res = client.get("/api/v1/health/supabase", headers=admin_h)
    assert supa_res.status_code == 200
    assert "db_latency_ms" in supa_res.json()

    from app.config import Settings

    s = Settings(SUPABASE_DB_URL="postgres://user:pw@db.xyz.supabase.co:5432/postgres")
    assert s.effective_database_url == "postgresql+psycopg2://user:pw@db.xyz.supabase.co:5432/postgres?sslmode=require"


def test_question_validation_and_deduplication(client_and_keys):
    client, _ = client_and_keys
    setter_h = _login(client, "setter01@ghostpaper.org")

    # Distinct non-empty options required
    bad_q = {
        "topic_id": 1,
        "question": {
            "stem": "Valid question stem here?",
            "options": ["Same", "Same", "C", "D"],
            "correct_option_index": 0,
        },
    }
    assert client.post("/api/v1/questions", headers=setter_h, json=bad_q).status_code == 422

    good_q = {
        "topic_id": 2,
        "difficulty": "HARD",
        "question": {
            "stem": "Which scheduling algorithm prevents starvation using aging in operating systems?",
            "options": ["Priority scheduling with aging", "Pure SJF", "LIFO stack", "Random selection"],
            "correct_option_index": 0,
            "explanation": "Aging gradually increases priority of waiting jobs.",
        },
    }
    r = client.post("/api/v1/questions", headers=setter_h, json=good_q)
    assert r.status_code == 201, r.text
    # Exact duplicate blocked
    assert client.post("/api/v1/questions", headers=setter_h, json=good_q).status_code == 409


def test_offline_token_security_boundaries():
    secret = os.urandom(32)
    centre_key = os.urandom(32)
    now = int(datetime.now(timezone.utc).timestamp())

    # Shamir < 3 shares cannot reconstruct
    shares = split_secret_shamir(secret, threshold=3, total_shares=5)
    assert reconstruct_secret_shamir([shares[0], shares[3]]) != secret
    assert reconstruct_secret_shamir([shares[1], shares[2], shares[4]]) == secret

    # Token size <= 200 bytes
    tok = pack_offline_token(99, 15, now - 60, now + 3600, secret, centre_key)
    assert len(tok.encode("ascii")) <= 200

    # Wrong centre fails
    with pytest.raises(ValueError, match="centre"):
        unpack_and_verify_offline_token(tok, centre_key, expected_centre_id=16, now_ts=now)

    # Expired token fails
    with pytest.raises(ValueError, match="window"):
        unpack_and_verify_offline_token(tok, centre_key, expected_centre_id=15, now_ts=now + 7200)

    # Tampered signature fails (flip chars before the Base64 '=' padding)
    tampered = tok[:-4] + ("AA" if tok[-4:-2] != "AA" else "BB") + tok[-2:]
    with pytest.raises(InvalidSignature):
        unpack_and_verify_offline_token(tampered, centre_key, expected_centre_id=15, now_ts=now)


def test_full_exam_quorum_delivery_and_forensics(client_and_keys):
    client, trustee_keys = client_and_keys
    admin_h = _login(client, "admin@ghostpaper.org")
    auditor_h = _login(client, "auditor@ghostpaper.org")
    sup1_h = _login(client, "centre001@ghostpaper.org")
    sup2_h = _login(client, "centre002@ghostpaper.org")
    sup101_h = _login(client, "centre101@ghostpaper.org")

    now = datetime.now(timezone.utc)

    # Invalid window rejected
    r = client.post(
        "/api/v1/exams",
        headers=admin_h,
        json={
            "exam_code": "BAD-WIN",
            "numeric_exam_id": 999,
            "title": "Bad Window",
            "scheduled_start": now.isoformat(),
            "scheduled_end": (now - timedelta(hours=1)).isoformat(),
        },
    )
    assert r.status_code == 422

    # Valid exam
    r = client.post(
        "/api/v1/exams",
        headers=admin_h,
        json={
            "exam_code": "PYTEST-2026",
            "numeric_exam_id": 5050,
            "title": "Pytest National Exam",
            "scheduled_start": (now - timedelta(minutes=15)).isoformat(),
            "scheduled_end": (now + timedelta(hours=3)).isoformat(),
        },
    )
    assert r.status_code == 201, r.text
    exam_id = r.json()["id"]

    # Generate paper & enforce duplicate version check
    r = client.post("/api/v1/papers/generate", headers=admin_h, json={"exam_id": exam_id, "version_number": 1})
    assert r.status_code == 201, r.text
    proof = r.json()
    paper_id = proof["paper_id"]
    assert proof["total_questions"] == 90
    assert all(cnt == 9 for cnt in proof["counts_per_topic"].values())
    assert proof["max_questions_per_setter"] <= 6
    assert client.post("/api/v1/papers/generate", headers=admin_h, json={"exam_id": exam_id, "version_number": 1}).status_code == 409

    # Superintendent isolation check: Sup 2 cannot pre-sync Centre 1
    assert client.get(f"/api/v1/centres/1/pre-sync?paper_id={paper_id}", headers=sup2_h).status_code == 403
    presync1 = client.get(f"/api/v1/centres/1/pre-sync?paper_id={paper_id}", headers=sup1_h).json()
    presync27 = client.get(f"/api/v1/centres/27/pre-sync?paper_id={paper_id}", headers=admin_h).json()

    # Online unlock blocked before 3 approvals
    assert client.get(f"/api/v1/centres/101/online-unlock?paper_id={paper_id}", headers=sup101_h).status_code == 403

    # Trustees 1, 2, 3 approve (with negative tests on bad share & duplicate vote)
    t1_h = _login(client, "trustee1@ghostpaper.org")
    assert client.post(
        "/api/v1/trustees/approve",
        headers=t1_h,
        json={"paper_id": paper_id, "decrypted_share_b64": "!!!notbase64!!!", "tx_hash": "0x1", "eip712_signature": "mock-sig-1"},
    ).status_code == 400

    for t_idx in (1, 2, 3):
        t_email = f"trustee{t_idx}@ghostpaper.org"
        th = _login(client, t_email)
        pending = client.get("/api/v1/trustees/pending", headers=th).json()
        target = next(p for p in pending if p["paper_id"] == paper_id)
        plain_share = decrypt_share_for_trustee(base64.b64decode(target["encrypted_share_b64"]), trustee_keys[t_email])
        resp = client.post(
            "/api/v1/trustees/approve",
            headers=th,
            json={
                "paper_id": paper_id,
                "decrypted_share_b64": base64.b64encode(plain_share).decode("ascii"),
                "tx_hash": f"0x{t_idx:064x}",
                "eip712_signature": f"mock-sig-{t_idx}",
            },
        )
        assert resp.status_code == 200, resp.text
        if t_idx == 3:
            assert resp.json()["quorum_reached"] is True
            assert resp.json()["offline_tokens_minted"] == 100

    # Double vote blocked
    assert client.post(
        "/api/v1/trustees/approve",
        headers=t1_h,
        json={"paper_id": paper_id, "decrypted_share_b64": "AAAA", "tx_hash": "0x9", "eip712_signature": "mock-sig-1"},
    ).status_code == 409

    # Offline centre cannot call online-unlock
    assert client.get(f"/api/v1/centres/1/online-unlock?paper_id={paper_id}", headers=sup1_h).status_code == 403
    # Online centre 101 unlocks cleanly
    online_res = client.get(f"/api/v1/centres/101/online-unlock?paper_id={paper_id}", headers=sup101_h)
    assert online_res.status_code == 200
    k_paper = base64.b64decode(online_res.json()["paper_key_b64"])

    # Offline centre 1 decrypts via WhatsApp <= 200-byte token
    tok_res = client.post(f"/api/v1/centres/1/dispatch-whatsapp?paper_id={paper_id}", headers=admin_h).json()
    assert tok_res["byte_length"] <= 200
    _, k_from_tok = unpack_and_verify_offline_token(
        tok_res["token_payload_b64"],
        base64.b64decode(presync1["centre_key_b64"]),
        expected_centre_id=1,
        authority_pubkey_bytes=base64.b64decode(presync1["authority_ed25519_pubkey_b64"]),
    )
    assert k_from_tok == k_paper

    # Forensic Layer 1: invisible watermark from Centre 1
    b1_raw = base64.b64decode(presync1["encrypted_bundle_b64"])
    b1_json = json.loads(aes_gcm_decrypt(k_paper, b1_raw[:12], b1_raw[12:]).decode("utf-8"))
    r = client.post("/api/v1/forensics/trace", headers=auditor_h, data={"paper_id": paper_id, "leaked_text": b1_json["questions"][0]["stem"]})
    assert r.status_code == 200 and r.json()["suspected_centre_id"] == 1

    # Forensic Layer 2: strip invisible Unicode from Centre 27 questions #10..#15 (screenshot/OCR simulation)
    b27_raw = base64.b64decode(presync27["encrypted_bundle_b64"])
    b27_json = json.loads(aes_gcm_decrypt(k_paper, b27_raw[:12], b27_raw[12:]).decode("utf-8"))
    stripped_leak = "\n".join(
        f"{q['stem']}\n" + "\n".join(q["options"])
        for q in b27_json["questions"][10:15]
    ).replace("\u200b", "").replace("\u200c", "").replace("\u200d", "")
    r = client.post("/api/v1/forensics/trace", headers=auditor_h, data={"paper_id": paper_id, "leaked_text": stripped_leak})
    assert r.status_code == 200, r.text
    assert r.json()["suspected_centre_id"] == 27
    assert r.json()["confidence_score"] == 100.0

    # Submissions idempotency
    with SessionLocal() as sdb:
        b_id = sdb.query(CentreBundle).filter(CentreBundle.paper_id == paper_id, CentreBundle.centre_id == 1).first().id
    sub_payload = {
        "bundle_id": b_id,
        "submissions": [
            {
                "candidate_hash": "c" * 64,
                "encrypted_responses_b64": base64.b64encode(b"ans").decode("ascii"),
                "submission_hash": "d" * 64,
                "synced_from_offline": True,
            }
        ],
    }
    assert client.post("/api/v1/centres/1/submissions", headers=sup1_h, json=sub_payload).json()["accepted_count"] == 1
    assert client.post("/api/v1/centres/1/submissions", headers=sup1_h, json=sub_payload).json()["accepted_count"] == 0

    # Adaptive Contingency Paper v2: zero overlap with v1 + comparable difficulty
    r_v2 = client.post(
        "/api/v1/papers/generate",
        headers=admin_h,
        json={"exam_id": exam_id, "version_number": 2, "exclude_previous_versions": True},
    )
    assert r_v2.status_code == 201, r_v2.text
    proof_v2 = r_v2.json()
    assert proof_v2["comparability_score"] >= 0.9
    with SessionLocal() as sdb:
        q_v1 = {x[0] for x in sdb.query(PaperQuestion.question_id).filter(PaperQuestion.paper_id == paper_id).all()}
        q_v2 = {x[0] for x in sdb.query(PaperQuestion.question_id).filter(PaperQuestion.paper_id == proof_v2["paper_id"]).all()}
        assert len(q_v1 & q_v2) == 0

    # Verifiable centre assignment Merkle proof & retrospective manipulation detection
    assert client.post(f"/api/v1/papers/{paper_id}/package-centres", headers=admin_h).status_code == 200
    mp = client.get(f"/api/v1/papers/{paper_id}/merkle-proof/42", headers=auditor_h)
    assert mp.status_code == 200 and mp.json()["verified"] is True

    integ_clean = client.get(f"/api/v1/papers/{paper_id}/verify-integrity", headers=auditor_h).json()
    assert integ_clean["tampered"] is False
    assert integ_clean["manifest_hash_matches_anchor"] is True
    assert integ_clean["centres_root_matches_anchor"] is True

    # Simulate retrospective tampering on Centre #12 bundle -> must be detected!
    with SessionLocal() as sdb:
        b12 = sdb.query(CentreBundle).filter(CentreBundle.paper_id == paper_id, CentreBundle.centre_id == 12).first()
        b12.encrypted_bundle = b"TAMPERED" + b12.encrypted_bundle[8:]
        sdb.commit()
    integ_tampered = client.get(f"/api/v1/papers/{paper_id}/verify-integrity", headers=auditor_h).json()
    assert integ_tampered["tampered"] is True
    assert any("Centre #12" in msg for msg in integ_tampered["anomalies"])

    # Operational anomaly intelligence report & frontend list endpoints
    anom = client.get("/api/v1/forensics/anomaly-report", headers=auditor_h)
    assert anom.status_code == 200 and "overall_risk_level" in anom.json()
    assert len(client.get("/api/v1/topics", headers=admin_h).json()) == 10
    assert len(client.get(f"/api/v1/papers?exam_id={exam_id}", headers=admin_h).json()) == 2
    offline_list = client.get("/api/v1/centres?connectivity_mode=OFFLINE&limit=10", headers=admin_h).json()
    assert offline_list["total"] == 100 and len(offline_list["items"]) == 10
    assert len(client.get("/api/v1/forensics/traces", headers=auditor_h).json()) >= 2

    # Forensic Layer 3: paraphrased partial-leak match + CSV export
    partial_line = b1_json["questions"][2]["stem"].replace("correct?", "accurate?")
    r_l3 = client.post("/api/v1/forensics/trace", headers=auditor_h, data={"paper_id": paper_id, "leaked_text": partial_line})
    assert r_l3.status_code == 200, r_l3.text
    ev_l3 = r_l3.json()["matched_evidence"]
    assert ev_l3["method"] == "semantic_partial_leak_match"
    assert 1 in ev_l3["matched_versions"]

    csv_res = client.get("/api/v1/forensics/traces/export", headers=auditor_h)
    assert csv_res.status_code == 200 and "text/csv" in csv_res.headers["content-type"]
    assert "GHOST_PAPER_Investigation_Report.csv" in csv_res.headers["content-disposition"]
    assert len(csv_res.text.strip().splitlines()) >= 4

    cors = client.options(
        "/api/v1/auth/login",
        headers={"Origin": "https://teammate-frontend.vercel.app", "Access-Control-Request-Method": "POST"},
    )
    assert cors.status_code == 200
    assert cors.headers.get("access-control-allow-origin") == "https://teammate-frontend.vercel.app"
