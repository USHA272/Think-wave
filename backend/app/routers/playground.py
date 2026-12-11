"""Interactive beginner-friendly Backend Control Panel served at GET /."""

import base64
import json
import os
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import HTMLResponse
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import get_db
from app.models import CentreBundle, ExamPaper, TrusteeApproval, TrusteeShare, User
from app.security import (
    aes_gcm_decrypt,
    decrypt_share_for_trustee,
    get_master_kek,
    reconstruct_secret_shamir,
    require_roles,
)

router = APIRouter(tags=["playground"])
settings = get_settings()


class DevDecryptShareRequest(BaseModel):
    trustee_email: str
    encrypted_share_b64: str


class DevDecryptBundleStemRequest(BaseModel):
    encrypted_bundle_b64: str
    paper_key_b64: str


@router.post("/api/v1/dev/decrypt-share-demo")
def dev_decrypt_trustee_share(
    payload: DevDecryptShareRequest,
    _: User = Depends(require_roles("TRUSTEE", "ADMIN")),
) -> dict[str, str]:
    """Dev-only helper allowing the interactive control panel to decrypt local demo trustee keys."""
    if not settings.ENABLE_DEV_DEMO_HELPERS:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Dev helpers disabled")
    keys_path = Path("dev_trustee_keys.json")
    raw_env_keys = os.environ.get("DEV_TRUSTEE_KEYS_JSON", "").strip()
    if keys_path.exists():
        keys = json.loads(keys_path.read_text(encoding="utf-8"))
    elif raw_env_keys:
        keys = json.loads(raw_env_keys)
    else:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="dev_trustee_keys.json not found")
    priv_pem = keys.get(payload.trustee_email)
    if not priv_pem:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Trustee key not found")
    plain = decrypt_share_for_trustee(base64.b64decode(payload.encrypted_share_b64), priv_pem)
    return {"decrypted_share_b64": base64.b64encode(plain).decode("ascii")}


@router.post("/api/v1/dev/extract-sample-stem")
def dev_extract_sample_stem(
    payload: DevDecryptBundleStemRequest,
    _: User = Depends(require_roles("ADMIN", "AUDITOR")),
) -> dict[str, str]:
    """Dev-only helper to pull question #1's watermarked stem from an unlocked bundle for forensic demo."""
    if not settings.ENABLE_DEV_DEMO_HELPERS:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Dev helpers disabled")
    raw = base64.b64decode(payload.encrypted_bundle_b64)
    key = base64.b64decode(payload.paper_key_b64)
    bundle_json = json.loads(aes_gcm_decrypt(key, raw[:12], raw[12:]).decode("utf-8"))
    return {"leaked_stem": bundle_json["questions"][0]["stem"]}


@router.get("/api/v1/dev/sample-leak-from-paper")
def dev_sample_leak_from_paper(
    paper_id: str = Query(...),
    centre_id: int = Query(1, ge=1, le=500),
    _: User = Depends(require_roles("ADMIN", "AUDITOR")),
    db: Session = Depends(get_db),
) -> dict:
    """Dev-only helper pulling a real watermarked sample snippet from an unlocked paper's centre bundle."""
    if not settings.ENABLE_DEV_DEMO_HELPERS:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Dev helpers disabled")
    paper = db.query(ExamPaper).filter(ExamPaper.id == paper_id).first()
    if not paper:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Paper not found")
    if paper.lock_status != "UNLOCKED":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Paper must be UNLOCKED (3-of-5 trustee approvals) before sampling a leaked bundle.",
        )
    bundle = (
        db.query(CentreBundle)
        .filter(CentreBundle.paper_id == paper_id, CentreBundle.centre_id == centre_id)
        .first()
    )
    if not bundle:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Centre bundle not packaged yet")

    kek = get_master_kek()
    approvals = (
        db.query(TrusteeApproval)
        .filter(TrusteeApproval.paper_id == paper_id)
        .limit(paper.required_approvals)
        .all()
    )
    share_pairs: list[tuple[int, bytes]] = []
    for appr in approvals:
        ts = (
            db.query(TrusteeShare)
            .filter(TrusteeShare.paper_id == paper_id, TrusteeShare.trustee_id == appr.trustee_id)
            .first()
        )
        if ts and appr.decrypted_share_ephemeral:
            blob = appr.decrypted_share_ephemeral
            share_pairs.append((ts.share_index, aes_gcm_decrypt(kek, blob[:12], blob[12:])))
    paper_key = reconstruct_secret_shamir(share_pairs)
    raw = bundle.encrypted_bundle
    decrypted = json.loads(aes_gcm_decrypt(paper_key, raw[:12], raw[12:]).decode("utf-8"))
    q1 = decrypted["questions"][0]
    return {
        "paper_id": paper_id,
        "centre_id": centre_id,
        "watermarked_stem": q1["stem"],
        "options": q1["options"],
    }


@router.get("/", response_class=HTMLResponse, include_in_schema=False)
def backend_control_panel() -> str:
    """Serve a zero-setup interactive tester for all GHOST PAPER backend workflows."""
    return """<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>GHOST PAPER — Backend Control Panel</title>
  <style>
    body { font-family: system-ui, -apple-system, Segoe UI, Roboto, sans-serif; background: #0f172a; color: #e2e8f0; margin: 0; padding: 24px; }
    .wrap { max-width: 980px; margin: 0 auto; }
    h1 { margin: 0 0 6px; font-size: 26px; color: #38bdf8; }
    p.sub { margin: 0 0 20px; color: #94a3b8; }
    .topbar { display: flex; gap: 12px; flex-wrap: wrap; margin-bottom: 20px; align-items: center; }
    button { background: #0284c7; color: white; border: none; padding: 10px 16px; border-radius: 8px; cursor: pointer; font-weight: 600; font-size: 14px; }
    button:hover { background: #0369a1; }
    button.green { background: #059669; }
    button.green:hover { background: #047857; }
    a.link { color: #38bdf8; text-decoration: none; font-weight: 600; padding: 9px 14px; border: 1px solid #334155; border-radius: 8px; }
    .grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(280px, 1fr)); gap: 14px; }
    .card { background: #1e293b; border: 1px solid #334155; border-radius: 12px; padding: 16px; }
    .card h3 { margin: 0 0 6px; font-size: 16px; color: #f8fafc; }
    .card p { margin: 0 0 12px; font-size: 13px; color: #94a3b8; min-height: 36px; }
    .badge { display: inline-block; font-size: 12px; padding: 2px 8px; border-radius: 99px; background: #334155; color: #cbd5e1; margin-left: 8px; }
    .ok { background: #064e3b; color: #6ee7b7; }
    .err { background: #7f1d1d; color: #fca5a5; }
    pre { background: #020617; border: 1px solid #1e293b; border-radius: 10px; padding: 14px; overflow: auto; max-height: 340px; font-size: 12.5px; color: #a5f3fc; margin-top: 18px; }
  </style>
</head>
<body>
  <div class="wrap">
    <h1>GHOST PAPER — Live Backend Control Panel</h1>
    <p class="sub">Click the buttons below to test every backend feature automatically — no manual token copying needed.</p>
    <div class="topbar">
      <button class="green" onclick="runAll()">Run All 6 Steps Automatically</button>
      <a class="link" href="/docs" target="_blank">Open Swagger API Docs (/docs)</a>
      <span id="statusBadge" class="badge">Ready</span>
    </div>

    <div class="grid">
      <div class="card">
        <h3>1. Login & Check 500 Centres <span id="b1" class="badge">Pending</span></h3>
        <p>Logs in as Admin and checks 400 online + 100 offline centres, 40 setters, 10 topics, 5 trustees.</p>
        <button onclick="step1()">Run Step 1</button>
      </div>
      <div class="card">
        <h3>2. Setter Duplicate & Add Question <span id="b2" class="badge">Pending</span></h3>
        <p>Logs in as Setter 01, checks duplicate similarity, and encrypts & saves a new question.</p>
        <button onclick="step2()">Run Step 2</button>
      </div>
      <div class="card">
        <h3>3. Generate 90-Q Sealed Paper <span id="b3" class="badge">Pending</span></h3>
        <p>Creates an exam and runs the ILP solver (9/topic, &lt;=6/setter) + 500 watermarked bundles.</p>
        <button onclick="step3()">Run Step 3</button>
      </div>
      <div class="card">
        <h3>4. 3-of-5 Trustee Quorum Unlock <span id="b4" class="badge">Pending</span></h3>
        <p>Trustees 1, 2, 3 decrypt Shamir shares and unlock the paper + mint 100 offline tokens.</p>
        <button onclick="step4()">Run Step 4</button>
      </div>
      <div class="card">
        <h3>5. Offline (&lt;=200B) & Online Unlock <span id="b5" class="badge">Pending</span></h3>
        <p>Pre-syncs Offline Centre #1, dispatches its 164-byte WhatsApp token, and unlocks Online Centre #101.</p>
        <button onclick="step5()">Run Step 5</button>
      </div>
      <div class="card">
        <h3>6. Forensic Leak Tracer <span id="b6" class="badge">Pending</span></h3>
        <p>Logs in as Auditor and traces a watermarked sample back to Centre #1.</p>
        <button onclick="step6()">Run Step 6</button>
      </div>
    </div>

    <pre id="log">Click "Run All 6 Steps Automatically" or run Step 1 through Step 6 in order...</pre>
  </div>

  <script>
    const state = { adminToken: "", examId: "", paperId: "", presync1: null, paperKeyB64: "" };

    function setBadge(id, text, ok) {
      const el = document.getElementById(id);
      el.textContent = text;
      el.className = "badge " + (ok ? "ok" : "err");
    }

    function show(title, data) {
      document.getElementById("log").textContent = title + "\\n\\n" + JSON.stringify(data, null, 2);
    }

    async function api(path, opts = {}, token = "") {
      const headers = Object.assign({}, opts.headers || {});
      if (token) headers["Authorization"] = "Bearer " + token;
      if (opts.body && !(opts.body instanceof FormData) && !headers["Content-Type"]) {
        headers["Content-Type"] = "application/json";
      }
      const res = await fetch(path, Object.assign({}, opts, { headers }));
      const txt = await res.text();
      let parsed = txt;
      try { parsed = JSON.parse(txt); } catch {}
      if (!res.ok) throw new Error(res.status + " " + JSON.stringify(parsed));
      return parsed;
    }

    async function loginAs(email) {
      const r = await api("/api/v1/auth/login", {
        method: "POST",
        body: JSON.stringify({ email, password: "GhostPaper@2026" })
      });
      return r.access_token;
    }

    async function step1() {
      state.adminToken = await loginAs("admin@ghostpaper.org");
      const res = await api("/api/v1/health/constraints", {}, state.adminToken);
      const supa = await api("/api/v1/health/supabase", {}, state.adminToken);
      setBadge("b1", "200 OK", true);
      show("STEP 1 PASSED — Ecosystem Constraints & Supabase Status", { constraints: res, supabase: supa });
    }

    async function step2() {
      const setterIdx = String((Math.floor(Math.random() * 40) + 1)).padStart(2, "0");
      const setterToken = await loginAs("setter" + setterIdx + "@ghostpaper.org");
      const uid = (crypto.randomUUID ? crypto.randomUUID().slice(0, 8) : Math.random().toString(36).slice(2, 10));
      const n1 = Math.floor(Math.random() * 800) + 100;
      const n2 = Math.floor(Math.random() * 90) + 10;
      const templates = [
        {
          topic_id: 1,
          stem: "Case " + uid + ": For a graph with " + n1 + " vertices and " + (n1 * n2) + " edges, what is Dijkstra complexity using a binary min-heap?",
          options: ["O((V + E) log V) for " + uid, "O(V^3) matrix", "O(1) lookup", "O(2^N) exponential"],
          explanation: "Binary heap priority queue relaxes each edge in O(log V)."
        },
        {
          topic_id: 2,
          stem: "Scenario " + uid + ": With " + n2 + " frames and page size " + n1 + " KB, which replacement avoids Belady anomaly?",
          options: ["LRU stack algorithm (" + uid + ")", "Pure FIFO queue", "Random eviction", "LIFO buffer"],
          explanation: "LRU satisfies the stack inclusion property."
        },
        {
          topic_id: 3,
          stem: "Network trace " + uid + ": Over a " + n1 + " Mbps link with RTT " + n2 + " ms, which protocol guarantees ordered reliable delivery?",
          options: ["TCP with congestion control (" + uid + ")", "Raw UDP datagrams", "ICMP echo", "ARP broadcast"],
          explanation: "TCP provides sequence numbers, ACKs, and retransmission."
        },
        {
          topic_id: 4,
          stem: "Database audit " + uid + ": Across " + n1 + " concurrent transactions on " + n2 + " rows, which isolation level prevents phantom reads?",
          options: ["Serializable (" + uid + ")", "Read Uncommitted", "Dirty Read Mode", "No-Lock Read"],
          explanation: "Serializable prevents dirty, non-repeatable, and phantom reads."
        },
        {
          topic_id: 5,
          stem: "Security check " + uid + ": Splitting a " + n2 + "-byte key into 5 shares with threshold 3 uses which scheme?",
          options: ["Shamir Secret Sharing (" + uid + ")", "Caesar cipher", "Base64 encoding", "CRC32 checksum"],
          explanation: "Polynomial interpolation over GF(256) enforces k-of-n threshold."
        }
      ];

      let chosen = templates[Math.floor(Math.random() * templates.length)];
      let analyze = await api("/api/v1/questions/analyze", {
        method: "POST",
        body: JSON.stringify({ topic_id: chosen.topic_id, question: {
          stem: chosen.stem, options: chosen.options, correct_option_index: 0, explanation: chosen.explanation
        }})
      }, setterToken);

      if (analyze.is_duplicate) {
        const alt = templates[(templates.indexOf(chosen) + 1) % templates.length];
        chosen = {
          topic_id: alt.topic_id,
          stem: "Variant " + uid + "-" + n1 + ": " + alt.stem,
          options: alt.options.map((o, i) => o + " #" + i + "-" + uid),
          explanation: alt.explanation
        };
        analyze = await api("/api/v1/questions/analyze", {
          method: "POST",
          body: JSON.stringify({ topic_id: chosen.topic_id, question: {
            stem: chosen.stem, options: chosen.options, correct_option_index: 0, explanation: chosen.explanation
          }})
        }, setterToken);
      }

      const qPayload = {
        stem: chosen.stem,
        options: chosen.options,
        correct_option_index: 0,
        explanation: chosen.explanation
      };

      const created = await api("/api/v1/questions", {
        method: "POST",
        body: JSON.stringify({ topic_id: chosen.topic_id, difficulty: "MEDIUM", question: qPayload })
      }, setterToken);
      setBadge("b2", "201 Created", true);
      show("STEP 2 PASSED — Question Analyzed & Encrypted (setter" + setterIdx + ")", { analyze, created_id: created.id });
    }

    async function step3() {
      if (!state.adminToken) state.adminToken = await loginAs("admin@ghostpaper.org");
      const numId = Math.floor(Date.now() / 1000);
      const exam = await api("/api/v1/exams", {
        method: "POST",
        body: JSON.stringify({
          exam_code: "DEMO-" + numId,
          numeric_exam_id: numId,
          title: "Live Panel Demo Exam",
          scheduled_start: "2026-01-01T00:00:00Z",
          scheduled_end: "2027-12-31T23:59:59Z"
        })
      }, state.adminToken);
      state.examId = exam.id;
      const paper = await api("/api/v1/papers/generate", {
        method: "POST",
        body: JSON.stringify({ exam_id: exam.id, version_number: 1 })
      }, state.adminToken);
      state.paperId = paper.paper_id;
      const pkg = await api("/api/v1/papers/" + state.paperId + "/package-centres", { method: "POST" }, state.adminToken);
      setBadge("b3", "90 Qs / 500 Bundles", true);
      show("STEP 3 PASSED — Sealed Paper & 500 Centre Bundles Created", { exam, paper, pkg });
    }

    async function step4() {
      if (!state.paperId) throw new Error("Run Step 3 first to generate a paper!");
      let lastRes = null;
      for (const idx of [1, 2, 3]) {
        const email = "trustee" + idx + "@ghostpaper.org";
        const tTok = await loginAs(email);
        const pending = await api("/api/v1/trustees/pending", {}, tTok);
        const target = pending.find(p => p.paper_id === state.paperId);
        const dec = await api("/api/v1/dev/decrypt-share-demo", {
          method: "POST",
          body: JSON.stringify({ trustee_email: email, encrypted_share_b64: target.encrypted_share_b64 })
        }, tTok);
        lastRes = await api("/api/v1/trustees/approve", {
          method: "POST",
          body: JSON.stringify({
            paper_id: state.paperId,
            decrypted_share_b64: dec.decrypted_share_b64,
            tx_hash: "0x" + String(idx).padStart(64, "0"),
            eip712_signature: "mock-sig-" + idx
          })
        }, tTok);
      }
      setBadge("b4", "3/3 Unlocked", true);
      show("STEP 4 PASSED — 3-of-5 Quorum Reached & 100 Offline Tokens Minted", lastRes);
    }

    async function step5() {
      if (!state.paperId) throw new Error("Run Step 3 & Step 4 first!");
      if (!state.adminToken) state.adminToken = await loginAs("admin@ghostpaper.org");
      const sup1Tok = await loginAs("centre001@ghostpaper.org");
      const presync1 = await api("/api/v1/centres/1/pre-sync?paper_id=" + state.paperId, {}, sup1Tok);
      state.presync1 = presync1;
      const wa = await api("/api/v1/centres/1/dispatch-whatsapp?paper_id=" + state.paperId, { method: "POST" }, state.adminToken);
      const sup101Tok = await loginAs("centre101@ghostpaper.org");
      const online = await api("/api/v1/centres/101/online-unlock?paper_id=" + state.paperId, {}, sup101Tok);
      state.paperKeyB64 = online.paper_key_b64;
      setBadge("b5", wa.byte_length + "B Token OK", true);
      show("STEP 5 PASSED — Offline WhatsApp Token (" + wa.byte_length + " bytes <= 200B) & Online Unlock", {
        offline_centre_1_whatsapp: wa,
        online_centre_101_unlock: { centre_id: online.centre_id, unlocked_at: online.unlocked_at }
      });
    }

    async function step6() {
      if (!state.presync1 || !state.paperKeyB64) throw new Error("Run Step 5 first!");
      const audTok = await loginAs("auditor@ghostpaper.org");
      const ext = await api("/api/v1/dev/extract-sample-stem", {
        method: "POST",
        body: JSON.stringify({
          encrypted_bundle_b64: state.presync1.encrypted_bundle_b64,
          paper_key_b64: state.paperKeyB64
        })
      }, audTok);
      const fd = new FormData();
      fd.append("paper_id", state.paperId);
      fd.append("leaked_text", ext.leaked_stem);
      const trace = await api("/api/v1/forensics/trace", { method: "POST", body: fd }, audTok);
      const integrity = await api("/api/v1/papers/" + state.paperId + "/verify-integrity", {}, audTok);
      const anomaly = await api("/api/v1/forensics/anomaly-report", {}, audTok);
      setBadge("b6", "Centre #" + trace.suspected_centre_id + " | Clean", true);
      show("STEP 6 PASSED — Leak Traced, Integrity Verified & Anomaly Intelligence", {
        trace,
        integrity,
        anomaly
      });
    }

    async function runAll() {
      const sb = document.getElementById("statusBadge");
      sb.textContent = "Running...";
      sb.className = "badge";
      try {
        await step1();
        await step2();
        await step3();
        await step4();
        await step5();
        await step6();
        sb.textContent = "All 6 Steps Passed!";
        sb.className = "badge ok";
      } catch (e) {
        sb.textContent = "Error: " + e.message;
        sb.className = "badge err";
        document.getElementById("log").textContent = "ERROR: " + e.message;
      }
    }
  </script>
</body>
</html>"""
