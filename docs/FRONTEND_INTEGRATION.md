# GHOST PAPER — Frontend Teammate Integration Guide

## 1. Base URLs
- **Local Development:** `http://127.0.0.1:8000`
- **Public Shareable Tunnel URL:** Run `backend/share_backend.bat` (uses Cloudflare Quick Tunnel `https://*.trycloudflare.com` with zero splash screens).
- **API Prefix:** `/api/v1`
- **Interactive Control Panel:** `<BASE_URL>/`
- **Swagger / OpenAPI Schema:** `<BASE_URL>/docs` and `<BASE_URL>/openapi.json`

## 2. Authentication (JWT Bearer)
1. Call `POST /api/v1/auth/login` with JSON `{ "email": "...", "password": "..." }`.
2. Send `Authorization: Bearer <access_token>` on protected requests.

### Seeded Test Accounts (Password for all: `GhostPaper@2026`)
| Role | Email |
| :--- | :--- |
| `ADMIN` (Exam Controller) | `admin@ghostpaper.org` |
| `AUDITOR` (Forensics) | `auditor@ghostpaper.org` |
| `SETTER` (40 Setters) | `setter01@ghostpaper.org` .. `setter40@ghostpaper.org` |
| `TRUSTEE` (5 Trustees) | `trustee1@ghostpaper.org` .. `trustee5@ghostpaper.org` |
| `SUPERINTENDENT` (Centres 1..100 Offline, 101..500 Online) | `centre001@ghostpaper.org` .. `centre500@ghostpaper.org` |

## 3. Core Endpoints by Portal
- **Health & Setup:**
  - `GET /health` — Public liveness check
  - `GET /api/v1/health/constraints` — `ADMIN`/`AUDITOR` live counts (`500` centres, `100` offline, `40` setters, `10` topics, `5` trustees)
  - `GET /api/v1/health/supabase` — `ADMIN`/`AUDITOR` Supabase Postgres & Storage readiness
  - `GET /api/v1/topics` — List all 10 topics (`id`, `code`, `name`)
  - `GET /api/v1/centres?connectivity_mode=OFFLINE&limit=50&offset=0` — Paginated 500 centres
- **Question Setters (`SETTER` / `ADMIN`):**
  - `POST /api/v1/questions/ocr` — Upload image/PDF scan (`multipart/form-data`)
  - `POST /api/v1/questions/analyze` — Duplicate similarity + quality + difficulty + topic fit
  - `POST /api/v1/questions` — Save encrypted question (`<= 75` per setter)
  - `GET /api/v1/questions/mine` — List setter's own decrypted questions
  - `POST /api/v1/questions/bank/anchor` — Anchor Merkle root on-chain (`ADMIN`)
- **Exam & Paper Generation (`ADMIN`):**
  - `POST /api/v1/exams` & `GET /api/v1/exams`
  - `POST /api/v1/papers/generate` — ILP 90-Q paper (`9/topic`, `<= 6/setter`, non-overlap v2, comparable difficulty) + 500 centre bundles
  - `GET /api/v1/papers?exam_id=...` & `GET /api/v1/papers/{paper_id}/proof`
  - `POST /api/v1/papers/{paper_id}/package-centres`
  - `GET /api/v1/papers/{paper_id}/verify-integrity` — Retrospective manipulation check
  - `GET /api/v1/papers/{paper_id}/merkle-proof/{centre_id}` — Verifiable Merkle inclusion proof
- **Trustees (`TRUSTEE`, 3-of-5 Quorum):**
  - `GET /api/v1/trustees/pending`
  - `POST /api/v1/trustees/approve`
- **Centres & Offline PWA (`SUPERINTENDENT` / `ADMIN`):**
  - `GET /api/v1/centres/{centre_id}/pre-sync?paper_id=...` — Download encrypted bundle + `K_centre` + Ed25519 pubkey into IndexedDB
  - `GET /api/v1/centres/{centre_id}/online-unlock?paper_id=...` — Online centres only (`101..500`)
  - `POST /api/v1/centres/{centre_id}/dispatch-whatsapp?paper_id=...` — `<= 200`-byte (`164`-byte) offline token
  - `POST /api/v1/centres/{centre_id}/submissions` — Upload encrypted candidate answers
- **Forensics (`AUDITOR` / `ADMIN`):**
  - `POST /api/v1/forensics/trace` — Trace leaked text or image back to centre + leak intelligence
  - `GET /api/v1/forensics/traces` & `GET /api/v1/forensics/anomaly-report`

## 4. Next.js / React Integration Note
Point your frontend `.env.local` to:
```env
NEXT_PUBLIC_API_URL=<YOUR_TUNNEL_URL>/api/v1
```
CORS is enabled for `http://localhost:*` and `https://*` origins.
