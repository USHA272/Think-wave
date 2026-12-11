# GHOST PAPER — Backend Quickstart

## 1. Where Everything Lives
- `main.py` — Starts the FastAPI server and registers all `/api/v1` endpoints.
- `app/config.py` — Domain rules (500 centres, 20% offline, 3,000 questions, 10 topics, 40 setters, 90/paper, 9/topic, <=6/setter, 5 trustees, >=3 approvals, <=200-byte offline token).
- `app/database.py` & `app/models.py` — Database connection and 14 SQLAlchemy tables.
- `app/schemas.py` — Request/response validation models (Pydantic).
- `app/security.py` — JWT login, AES-256-GCM encryption, 3-of-5 Shamir Secret Sharing, 164-byte offline token packer/verifier, and invisible watermarking.
- `app/services/` — Business logic (`ai_pipeline.py`, `paper_generator.py`, `whatsapp.py`, `blockchain.py`, `forensics.py`).
- `app/routers/` — HTTP endpoints grouped by role (`auth.py`, `questions.py`, `papers.py`, `trustees.py`, `centres.py`, `forensics.py`).
- `app/seed.py` — Creates the initial Admin, Auditor, 10 Topics, 40 Setters, 5 Trustees, and 500 Centres.

## 2. Run the Backend Server (PowerShell)
```powershell
cd c:\Users\chand\OneDrive\Desktop\ghost_paper\backend
.\.venv\Scripts\python.exe -m uvicorn main:app --reload --port 8000
```

## 3. Open Interactive API Explorer (Swagger UI)
Once the server is running, open your browser to:
- **Interactive Docs:** http://127.0.0.1:8000/docs
- **Health Check:** http://127.0.0.1:8000/health

### Seeded Dev Login Credentials
- **Admin:** `admin@ghostpaper.org` / `GhostPaper@2026`
- **Auditor:** `auditor@ghostpaper.org` / `GhostPaper@2026`
- **Setters:** `setter01@ghostpaper.org` .. `setter40@ghostpaper.org` / `GhostPaper@2026`
- **Trustees:** `trustee1@ghostpaper.org` .. `trustee5@ghostpaper.org` / `GhostPaper@2026`
- **Centres:** `centre001@ghostpaper.org` .. `centre500@ghostpaper.org` / `GhostPaper@2026`
