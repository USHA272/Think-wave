# GHOST PAPER — Complete System Architecture & Design Blueprint

> **Status:** Design Phase (Pending User Approval — No application code has been written yet)  
> **Scope:** Secure, resilient, and traceable examination ecosystem for 500 centres (400 online, 100 offline), 3,000 questions, 40 setters, 10 topics, 5 trustees (3-of-5 quorum), and a <= 200-byte offline authorization token.

---

## Executive Summary & Core Design Philosophy

Think of **GHOST PAPER** like an armored bank vault combined with a tamper-evident courier system:

1. **No single person ever sees the whole exam before test day.** Forty subject experts ("setters") write 75 questions each. A mathematical optimizer picks 90 questions (9 per topic, at most 6 from any one setter), so even if a setter is compromised, they know less than 7% of the paper.
2. **The paper stays locked until 3 out of 5 Trustees turn their keys.** Just like nuclear launch codes or a bank vault requiring multiple managers, the exam decryption key is split into 5 mathematical pieces (using **Shamir's Secret Sharing**). At least 3 Trustees must approve both cryptographically and on the blockchain to reconstruct the key.
3. **Offline centres still work when the internet goes dark.** Twenty percent of centres (100 out of 500) operate offline on exam day. They download the *locked* (encrypted) exam ahead of time into their browser's local database (**IndexedDB**). On exam morning, a tiny **<= 200-byte unlock code** arrives over **WhatsApp**, which their offline browser app verifies and uses to unlock the paper locally.
4. **If a paper leaks, we can trace where it came from.** Every centre receives a subtly unique version (shuffled question/option order and invisible text watermarks). Combined with an immutable **Blockchain audit log**, investigators can pinpoint both the originating setter and the exact centre responsible for a leak.

### Scale & Constraint Verification

| Constraint | Value | How the System Enforces It |
| :--- | :--- | :--- |
| Total Examination Centres | **500** | `centres` table partitioned into Online (`400`, 80%) and Offline (`100`, 20%) modes |
| Question Bank Size | **3,000** | 40 setters x 75 questions/setter = 3,000 approved questions |
| Topics | **10** | Fixed taxonomy; every generated paper selects **9 questions per topic** (`10 x 9 = 90`) |
| Setter Cap per Paper | **<= 6** | Integer Linear Programming (ILP) enforces `sum(questions by setter s) <= 6` (requires >= 15 setters per paper) |
| Governance Quorum | **3 of 5** | 5 registered Trustees; both Shamir Secret Sharing and Solidity smart contract enforce `approvals >= 3` |
| Offline Auth Payload | **<= 200 bytes** | Compact 119-byte binary token encoded as **164-byte ASCII Base64** (fits easily in WhatsApp/SMS/QR) |

---

## 1. Complete System Architecture

### High-Level Architecture Diagram

```mermaid
flowchart TB
    subgraph Users["1. User Portals (Next.js PWA + Tailwind + shadcn/ui)"]
        AdminUI["Exam Controller Portal"]
        SetterUI["Setter Portal (40 Setters)"]
        TrusteeUI["Trustee Approval Portal (5 Trustees)"]
        CentreOnlineUI["Online Centre App (400 Centres)"]
        CentreOfflineUI["Offline PWA + IndexedDB (100 Centres)"]
    end

    subgraph Backend["2. Core Backend (Python FastAPI)"]
        AuthAPI["Auth & RBAC Gateway"]
        IngestSvc["AI Ingestion Pipeline (PaddleOCR + Gemini + Sentence Transformers)"]
        PaperGen["Constraint Paper Generator (ILP Solver)"]
        CryptoSvc["Crypto & Watermark Engine (AES-256-GCM + Shamir + Ed25519)"]
        WhatsAppSvc["WhatsApp Cloud API Dispatcher"]
        ChainClient["Blockchain Relayer (Web3.py)"]
        ForensicSvc["Forensic Leak Tracer"]
    end

    subgraph Storage["3. Data & Blockchain Layer"]
        PG[("PostgreSQL + pgvector")]
        Contract["Solidity Contracts (Hardhat / EVM)"]
    end

    SetterUI -->|"Upload scans or type questions"| AuthAPI
    AdminUI -->|"Trigger generation & monitor"| AuthAPI
    TrusteeUI -->|"Submit Shamir share + wallet sig"| AuthAPI
    CentreOnlineUI -->|"Fetch bundle & live key"| AuthAPI

    AuthAPI --> IngestSvc
    IngestSvc -->|"384-d embeddings & encrypted text"| PG
    AuthAPI --> PaperGen
    PaperGen -->|"Reads constraints & embeddings"| PG
    PaperGen --> CryptoSvc
    CryptoSvc -->|"Encrypted per-centre bundles"| PG

    CryptoSvc -->|"164-byte unlock token"| WhatsAppSvc
    WhatsAppSvc -->|"WhatsApp message (out-of-band)"| CentreOfflineUI

    ChainClient -->|"Anchor Merkle roots & 3-of-5 votes"| Contract
    AuthAPI --> ForensicSvc
```

### Key End-to-End Workflows (Beginner-Friendly Walkthrough)

1. **Question Ingestion & Deduplication (AI Pipeline):**
   - A setter either types a question in the web editor or uploads a scanned PDF/image.
   - **PaddleOCR** reads text out of the uploaded image/PDF.
   - **Gemini API** formats the messy OCR text into clean JSON (question stem, 4 options, correct answer, explanation) and flags unclear phrasing or weak wrong-answers ("distractors").
   - **Sentence Transformers** (`all-MiniLM-L6-v2`) turns the question into a 384-number fingerprint ("embedding"). We compare this fingerprint against all existing questions in PostgreSQL (`pgvector`) to catch near-duplicates—even if two setters reworded the same question differently!
   - The approved question is encrypted using **AES-256-GCM** before being saved, and its SHA-256 hash is queued for the **Blockchain Merkle tree**.

2. **Constraint-Driven Paper Assembly (No Manual Picking):**
   - Instead of a human manually picking 90 questions (which introduces bias or leak risk), our **Paper Generator** uses an **Integer Linear Programming (ILP)** solver (`scipy.optimize.milp` or `pulp`).
   - We feed the solver exact mathematical rules: total = 90, topic count = 9 each, setter count <= 6 each, and no two semantically similar questions on the same paper.
   - By adding random priority weights, the solver picks a mathematically fair, constraint-compliant paper in under a second.

3. **3-of-5 Sealing & Pre-Exam Distribution:**
   - The backend generates a fresh 256-bit **Paper Key (`K_paper`)**, encrypts the 500 centre-specific watermarked paper bundles, and immediately splits `K_paper` into **5 Shamir shares** (threshold = 3).
   - Each share is encrypted for one of the 5 Trustees. The backend then **discards `K_paper` from memory**. Even a hacker with full database access cannot read the exam!
   - Days before the exam, all 500 centres sync their **PWA**. The 100 offline centres save their encrypted bundle + a centre-specific key (`K_centre`) + the Authority's public verification key inside **IndexedDB**.

4. **Exam Day Unlock (Online vs. Offline):**
   - **3 of the 5 Trustees** approve the release in the Trustee Portal (signing both an on-chain transaction on `ExamGovernance.sol` and submitting their decrypted Shamir share).
   - Once the 3rd valid approval arrives, the backend reconstructs `K_paper` in RAM, verifies its hash matches the blockchain commitment, and issues unlock credentials:
     - **Online Centres (400):** Fetch the unwrapped key over HTTPS/mTLS when the exam clock starts.
     - **Offline Centres (100):** Receive a **164-byte Base64 WhatsApp message** via **WhatsApp Cloud API**. The Centre Superintendent pastes or scans this message into the offline PWA. The browser verifies the Ed25519 digital signature and time window, unwraps `K_paper` using `K_centre`, and decrypts the exam locally—with **zero internet needed**.

---

## 2. Database ER Diagram

```mermaid
erDiagram
    USERS ||--o{ QUESTIONS : "authors (if setter)"
    USERS ||--o{ TRUSTEE_SHARES : "holds (if trustee)"
    USERS ||--o{ TRUSTEE_APPROVALS : "submits (if trustee)"
    USERS ||--o| CENTRES : "superintends"

    TOPICS ||--o{ QUESTIONS : "categorizes"
    QUESTIONS ||--o{ PAPER_QUESTIONS : "included in"
    EXAMS ||--o{ EXAM_PAPERS : "has versions"
    EXAM_PAPERS ||--o{ PAPER_QUESTIONS : "contains 90"
    EXAM_PAPERS ||--o{ TRUSTEE_SHARES : "protected by 5"
    EXAM_PAPERS ||--o{ TRUSTEE_APPROVALS : "unlocked by >=3"
    EXAM_PAPERS ||--o{ CENTRE_BUNDLES : "packaged for 500"

    CENTRES ||--o{ CENTRE_BUNDLES : "receives"
    CENTRE_BUNDLES ||--o{ OFFLINE_TOKENS : "unlocked via"
    CENTRE_BUNDLES ||--o{ EXAM_SUBMISSIONS : "collects"
    EXAMS ||--o{ BLOCKCHAIN_ANCHORS : "recorded on-chain"
    EXAM_PAPERS ||--o{ FORENSIC_TRACES : "investigated by"

    USERS {
        uuid id PK
        string email UK
        string full_name
        string role
        string phone_whatsapp
        string wallet_address
        text public_key_pem
        boolean is_active
        timestamp created_at
    }

    TOPICS {
        int id PK
        string code UK
        string name
        text description
        int target_question_count
    }

    QUESTIONS {
        uuid id PK
        uuid setter_id FK
        int topic_id FK
        bytea ciphertext_blob
        bytea nonce
        string content_hash UK
        vector embedding_384
        string difficulty
        string status
        float ai_quality_score
        string ocr_source_hash
        timestamp created_at
    }

    CENTRES {
        int id PK
        string centre_code UK
        string name
        string region
        string connectivity_mode
        uuid superintendent_id FK
        bytea wrapped_centre_key
        string whatsapp_number
        boolean pre_synced
        timestamp last_synced_at
    }

    EXAMS {
        uuid id PK
        string exam_code UK
        string title
        timestamp scheduled_start
        timestamp scheduled_end
        string status
        string merkle_root
    }

    EXAM_PAPERS {
        uuid id PK
        uuid exam_id FK
        int version_number
        string paper_key_hash
        string paper_manifest_hash
        int required_approvals
        string lock_status
        timestamp generated_at
        timestamp unlocked_at
    }

    PAPER_QUESTIONS {
        uuid id PK
        uuid paper_id FK
        uuid question_id FK
        int topic_id FK
        uuid setter_id FK
        int base_position
    }

    TRUSTEE_SHARES {
        uuid id PK
        uuid paper_id FK
        uuid trustee_id FK
        int share_index
        bytea encrypted_share
        string share_commitment
    }

    TRUSTEE_APPROVALS {
        uuid id PK
        uuid paper_id FK
        uuid trustee_id FK
        string tx_hash
        text eip712_signature
        timestamp approved_at
    }

    CENTRE_BUNDLES {
        uuid id PK
        uuid paper_id FK
        int centre_id FK
        string watermark_seed_hash
        string bundle_hash
        bytea encrypted_bundle
        string delivery_status
        timestamp downloaded_at
    }

    OFFLINE_TOKENS {
        uuid id PK
        uuid bundle_id FK
        string token_payload_b64
        int byte_length
        string whatsapp_msg_id
        string delivery_status
        timestamp expires_at
    }

    EXAM_SUBMISSIONS {
        uuid id PK
        uuid bundle_id FK
        string candidate_hash
        bytea encrypted_responses
        string submission_hash
        boolean synced_from_offline
        timestamp submitted_at
    }

    BLOCKCHAIN_ANCHORS {
        uuid id PK
        uuid exam_id FK
        string anchor_type
        string root_or_digest
        string tx_hash UK
        bigint block_number
        timestamp anchored_at
    }

    FORENSIC_TRACES {
        uuid id PK
        uuid paper_id FK
        int suspected_centre_id FK
        float confidence_score
        jsonb matched_evidence
        uuid investigated_by FK
        timestamp created_at
    }
```

---

## 3. Database Schema (PostgreSQL + `pgvector`)

Why **PostgreSQL**? Because an exam system needs strict data integrity (ACID transactions—you can never have a paper with 89 questions or 7 from one setter), and with the `pgvector` extension, PostgreSQL can also run fast AI similarity searches directly inside the same database without needing a separate vector database server.

### Table Definitions & Design Rationale

1. **`users`** — *Who can log in and what are they allowed to do?*
   - `id` (`UUID PRIMARY KEY`), `email` (`VARCHAR(255) UNIQUE NOT NULL`), `password_hash` (`TEXT NOT NULL`), `full_name` (`VARCHAR(150)`), `role` (`ENUM('ADMIN','SETTER','TRUSTEE','SUPERINTENDENT','AUDITOR') NOT NULL`), `phone_whatsapp` (`VARCHAR(20)`), `wallet_address` (`VARCHAR(42) UNIQUE`, used by Trustees on Ethereum/Hardhat), `public_key_pem` (`TEXT`, X25519/RSA public key for Trustees to receive encrypted Shamir shares), `is_active` (`BOOLEAN DEFAULT TRUE`), `created_at` (`TIMESTAMPTZ`).
   - *Constraint check:* Exactly 40 active `SETTER` rows and 5 active `TRUSTEE` rows enforced at application/governance level.

2. **`topics`** — *The 10 exam subject areas.*
   - `id` (`SERIAL PRIMARY KEY`), `code` (`VARCHAR(20) UNIQUE NOT NULL`), `name` (`VARCHAR(120) NOT NULL`), `description` (`TEXT`), `target_question_count` (`INTEGER NOT NULL DEFAULT 300`).

3. **`questions`** — *The 3,000-question vault.*
   - `id` (`UUID PRIMARY KEY`), `setter_id` (`UUID REFERENCES users(id) NOT NULL`), `topic_id` (`INTEGER REFERENCES topics(id) NOT NULL`), `ciphertext_blob` (`BYTEA NOT NULL`, AES-256-GCM encrypted JSON of question stem, options, and answer), `nonce` (`BYTEA NOT NULL`, 12-byte GCM IV), `content_hash` (`CHAR(64) UNIQUE NOT NULL`, SHA-256 of canonical question plaintext for deduplication & Merkle leaf), `embedding_384` (`VECTOR(384)`, generated by Sentence Transformers for semantic duplicate detection), `difficulty` (`ENUM('EASY','MEDIUM','HARD')`), `status` (`ENUM('DRAFT','OCR_PENDING','AI_REVIEWED','APPROVED','REJECTED','RETIRED')`), `ai_quality_score` (`NUMERIC(4,2)`), `ocr_source_hash` (`CHAR(64)`), `created_at` (`TIMESTAMPTZ`).
   - *Indexes:* `IVFFlat` or `HNSW` index on `embedding_384` (`vector_cosine_ops`) + composite index on `(topic_id, setter_id, status)`.
   - *Beginner note:* Storing `ciphertext_blob` instead of plain English text ensures that even if someone steals a database backup, they cannot read the 3,000 exam questions!

4. **`centres`** — *The 500 examination locations.*
   - `id` (`INTEGER PRIMARY KEY`, `1..500` so `centre_id` fits in 2 bytes inside the offline token!), `centre_code` (`VARCHAR(20) UNIQUE NOT NULL`), `name` (`VARCHAR(150) NOT NULL`), `region` (`VARCHAR(100)`), `connectivity_mode` (`ENUM('ONLINE','OFFLINE') NOT NULL` — 400 `ONLINE`, 100 `OFFLINE`), `superintendent_id` (`UUID REFERENCES users(id)`), `wrapped_centre_key` (`BYTEA NOT NULL`, `K_centre` encrypted under the backend HSM/Master KEK), `authority_pubkey_version` (`INTEGER DEFAULT 1`), `whatsapp_number` (`VARCHAR(20) NOT NULL`), `pre_synced` (`BOOLEAN DEFAULT FALSE`), `last_synced_at` (`TIMESTAMPTZ`).

5. **`exams`** — *Scheduled exam events.*
   - `id` (`UUID PRIMARY KEY`), `exam_code` (`VARCHAR(32) UNIQUE NOT NULL`), `numeric_exam_id` (`INTEGER UNIQUE NOT NULL`, 4-byte ID used in the <= 200-byte binary payload), `title` (`VARCHAR(200) NOT NULL`), `scheduled_start` (`TIMESTAMPTZ NOT NULL`), `scheduled_end` (`TIMESTAMPTZ NOT NULL`), `status` (`ENUM('DRAFT','SEALED','PRE_SYNC','UNLOCKED','COMPLETED','ARCHIVED')`), `merkle_root` (`CHAR(64)`).

6. **`exam_papers`** — *Generated 90-question paper sets (main + backup contingency sets).*
   - `id` (`UUID PRIMARY KEY`), `exam_id` (`UUID REFERENCES exams(id) ON DELETE CASCADE`), `version_number` (`SMALLINT NOT NULL`, `1` = Primary, `2` = Contingency), `paper_key_hash` (`CHAR(64) NOT NULL`, SHA-256 of `K_paper`—never stores `K_paper` itself!), `paper_manifest_hash` (`CHAR(64) NOT NULL`), `required_approvals` (`SMALLINT NOT NULL DEFAULT 3`), `lock_status` (`ENUM('SEALED','QUORUM_MET','UNLOCKED','REVOKED') NOT NULL DEFAULT 'SEALED'`), `generated_at` (`TIMESTAMPTZ`), `unlocked_at` (`TIMESTAMPTZ`).

7. **`paper_questions`** — *Links exactly 90 questions to an `exam_paper`.*
   - `id` (`UUID PRIMARY KEY`), `paper_id` (`UUID REFERENCES exam_papers(id) ON DELETE CASCADE`), `question_id` (`UUID REFERENCES questions(id)`), `topic_id` (`INTEGER REFERENCES topics(id)`), `setter_id` (`UUID REFERENCES users(id)`), `base_position` (`SMALLINT CHECK (base_position BETWEEN 1 AND 90)`), `UNIQUE(paper_id, question_id)`.
   - *Beginner note:* Storing `topic_id` and `setter_id` directly here lets PostgreSQL enforce an extra safety trigger ensuring no paper ever exceeds 9 per topic or 6 per setter.

8. **`trustee_shares`** — *The 5 Shamir pieces of `K_paper`.*
   - `id` (`UUID PRIMARY KEY`), `paper_id` (`UUID REFERENCES exam_papers(id)`), `trustee_id` (`UUID REFERENCES users(id)`), `share_index` (`SMALLINT CHECK (share_index BETWEEN 1 AND 5)`), `encrypted_share` (`BYTEA NOT NULL`, encrypted with that Trustee's public key), `share_commitment` (`CHAR(64) NOT NULL`, hash to prove a submitted share hasn't been tampered with), `UNIQUE(paper_id, trustee_id)`.

9. **`trustee_approvals`** — *Records the >= 3 Trustee approvals.*
   - `id` (`UUID PRIMARY KEY`), `paper_id` (`UUID REFERENCES exam_papers(id)`), `trustee_id` (`UUID REFERENCES users(id)`), `decrypted_share_ephemeral` (`BYTEA`, cleared immediately after `K_paper` reconstruction and token issuance!), `tx_hash` (`VARCHAR(66)`), `eip712_signature` (`TEXT NOT NULL`), `approved_at` (`TIMESTAMPTZ`), `UNIQUE(paper_id, trustee_id)`.

10. **`centre_bundles`** — *The 500 individually watermarked & encrypted exam packages.*
    - `id` (`UUID PRIMARY KEY`), `paper_id` (`UUID REFERENCES exam_papers(id)`), `centre_id` (`INTEGER REFERENCES centres(id)`), `watermark_seed_hash` (`CHAR(64) NOT NULL`), `option_permutation_map` (`BYTEA NOT NULL`, encrypted mapping of each centre's shuffled options back to canonical grading answers), `bundle_hash` (`CHAR(64) NOT NULL`), `encrypted_bundle` (`BYTEA NOT NULL`), `delivery_status` (`ENUM('PENDING','PRE_SYNCED','UNLOCKED','COMPLETED')`), `downloaded_at` (`TIMESTAMPTZ`), `UNIQUE(paper_id, centre_id)`.

11. **`offline_tokens`** — *Tracks the <= 200-byte WhatsApp unlock codes for the 100 offline centres.*
    - `id` (`UUID PRIMARY KEY`), `bundle_id` (`UUID REFERENCES centre_bundles(id)`), `token_payload_b64` (`VARCHAR(200) NOT NULL`, max 200 bytes enforced at DB level!), `byte_length` (`SMALLINT CHECK (byte_length <= 200)`), `whatsapp_msg_id` (`VARCHAR(128)`), `delivery_status` (`ENUM('QUEUED','SENT','DELIVERED','READ','FAILED')`), `expires_at` (`TIMESTAMPTZ NOT NULL`).

12. **`exam_submissions`** — *Student answer sheets (synced immediately online or batched from IndexedDB later).*
    - `id` (`UUID PRIMARY KEY`), `bundle_id` (`UUID REFERENCES centre_bundles(id)`), `candidate_hash` (`CHAR(64) NOT NULL`), `encrypted_responses` (`BYTEA NOT NULL`), `submission_hash` (`CHAR(64) NOT NULL`), `synced_from_offline` (`BOOLEAN DEFAULT FALSE`), `submitted_at` (`TIMESTAMPTZ`).

13. **`blockchain_anchors`** — *Local mirror of every on-chain transaction for fast UI lookup.*
    - `id` (`UUID PRIMARY KEY`), `exam_id` (`UUID REFERENCES exams(id)`), `anchor_type` (`ENUM('QUESTION_BANK_MERKLE','PAPER_COMMITMENT','TRUSTEE_QUORUM','UNLOCK_EVENT','FORENSIC_PROOF')`), `root_or_digest` (`CHAR(64) NOT NULL`), `tx_hash` (`VARCHAR(66) UNIQUE NOT NULL`), `block_number` (`BIGINT NOT NULL`), `anchored_at` (`TIMESTAMPTZ`).

14. **`forensic_traces`** — *Leak investigation reports.*
    - `id` (`UUID PRIMARY KEY`), `paper_id` (`UUID REFERENCES exam_papers(id)`), `suspected_centre_id` (`INTEGER REFERENCES centres(id)`), `confidence_score` (`NUMERIC(5,2)`), `matched_evidence` (`JSONB`), `investigated_by` (`UUID REFERENCES users(id)`), `created_at` (`TIMESTAMPTZ`).

---

## 4. Frontend Page Structure (Next.js App Router + PWA)

The frontend is built as a **role-based Next.js (TypeScript) Progressive Web App** styled with **Tailwind CSS** and **shadcn/ui**. Every portal shares a common design system, while the **Centre Exam Portal** includes full offline Service Worker + **IndexedDB** support.

### Route Map (`src/app/`)

```text
src/app/
├── (public)/
│   ├── page.tsx                        # Landing / system health & public blockchain verifier
│   ├── login/page.tsx                  # Role-based authentication (JWT + WebAuthn/Wallet connect)
│   └── offline-fallback/page.tsx       # Served by Service Worker when offline without cached shell
│
├── (controller)/admin/                 # Exam Controller (Admin) Portal
│   ├── layout.tsx                      # Sidebar nav + live quorum/centre telemetry bar
│   ├── dashboard/page.tsx              # Overview: 3,000 question quota, 500 centres sync map
│   ├── setters/page.tsx                # 40 setters progress tracker (X / 75 questions each)
│   ├── topics/page.tsx                 # 10 topics distribution & balance charts
│   ├── papers/
│   │   ├── page.tsx                    # Paper generation wizard (runs ILP solver, shows constraint proof)
│   │   └── [paperId]/page.tsx          # Sealed paper manifest, Shamir split status, 500 bundle builder
│   ├── centres/page.tsx                # 400 Online vs 100 Offline pre-sync & WhatsApp dispatch monitor
│   └── audit/page.tsx                  # Blockchain anchor explorer & forensic leak tracer upload
│
├── (setter)/setter/                    # Question Setter Portal (40 Setters)
│   ├── dashboard/page.tsx              # Setter quota progress (e.g., 42 / 75 questions submitted)
│   ├── questions/
│   │   ├── page.tsx                    # List of setter's own encrypted/reviewed questions
│   │   ├── new/page.tsx                # Rich editor + AI quality check + semantic duplicate warning
│   │   └── ocr-upload/page.tsx         # Upload scanned sheet/PDF -> PaddleOCR + Gemini preview
│
├── (trustee)/trustee/                  # Trustee Governance Portal (5 Trustees)
│   ├── dashboard/page.tsx              # Pending exam unlock requests + 3-of-5 progress meter
│   └── approve/[paperId]/page.tsx      # Review exam window, unlock local private key, sign EVM tx + submit Shamir share
│
└── (centre)/centre/                    # Exam Centre & Offline PWA Portal (500 Centres)
    ├── layout.tsx                      # Offline status indicator, IndexedDB storage badge, sync worker
    ├── pre-sync/page.tsx               # Download encrypted bundle + K_centre into IndexedDB before exam day
    ├── unlock/page.tsx                 # Online auto-unlock OR Offline 200-byte WhatsApp token paste / QR scan
    ├── exam-room/page.tsx              # Distraction-free exam runner (reads decrypted bundle from RAM/WebCrypto)
    └── sync-submissions/page.tsx       # Upload queued IndexedDB candidate responses once back online
```

### Offline PWA & IndexedDB Architecture (Beginner-Friendly)

- **Why a PWA + IndexedDB?** Normal web pages vanish if you lose Wi-Fi. A **PWA (Progressive Web App)** uses a **Service Worker** to save the webpage's HTML/JS/CSS inside the browser. **IndexedDB** is a mini database built right into Chrome/Edge that can store megabytes of data (our encrypted exam bundle + candidate answer sheets) safely even if the laptop reboots without internet.
- **IndexedDB Object Stores (`ghost_paper_offline_db`):**
  1. `centre_config`: Stores `centre_id`, pinned `authority_ed25519_pubkey`, and the centre's wrapped `K_centre` (protected via WebCrypto non-extractable key wrapping where supported).
  2. `encrypted_bundles`: Stores the downloaded `encrypted_bundle` bytes, `bundle_hash`, and `exam_metadata` (start/end timestamps).
  3. `unlock_receipts`: Stores the verified <= 200-byte offline token so a browser refresh during the exam doesn't lose unlock state (still re-verifying expiry timestamps).
  4. `submission_queue`: Stores AES-encrypted candidate answers locally while offline, with a background sync flag (`synced: false`) that flushes automatically when internet returns.

---

## 5. Backend API Specification (Python FastAPI)

All endpoints live under `/api/v1`, use **Pydantic v2** schemas for strict validation, and require **JWT Bearer Auth** + Role-Based Access Control (RBAC), except the WhatsApp webhook (verified via Meta HMAC-SHA256 signature).

### 5.1 Authentication & System (`/auth`, `/health`)
| Method | Endpoint | Role | Purpose & Key Payload |
| :--- | :--- | :--- | :--- |
| `POST` | `/auth/login` | Public | Email + password (or TOTP MFA) -> returns short-lived JWT access token + refresh cookie |
| `POST` | `/auth/trustee/challenge` | `TRUSTEE` | Returns nonce for wallet (EIP-712) + X25519 key verification |
| `GET` | `/health/constraints` | `ADMIN` | Live dashboard stats: total questions (`?/3000`), setters (`?/40`), centres (`?/500`), offline ratio (`20%`) |

### 5.2 Question Ingestion & AI Pipeline (`/questions`)
| Method | Endpoint | Role | Purpose & Key Payload |
| :--- | :--- | :--- | :--- |
| `POST` | `/questions/ocr` | `SETTER` | Multipart image/PDF -> runs **PaddleOCR** -> sends raw text to **Gemini API** -> returns structured draft `{stem, options, answer, topic_suggestion}` |
| `POST` | `/questions/analyze` | `SETTER` | Runs **Sentence Transformers** cosine check (`threshold >= 0.85` = blocked as duplicate) + **Gemini** clarity/distractor critique |
| `POST` | `/questions` | `SETTER` | Encrypts approved question (`AES-256-GCM`), stores ciphertext + `embedding_384` + `content_hash`; enforces setter quota `<= 75` |
| `GET` | `/questions/mine` | `SETTER` | Lists setter's own questions (decrypted on-the-fly *only* for the owning setter) |
| `POST` | `/questions/bank/anchor` | `ADMIN` | Builds Merkle tree of all 3,000 `content_hash` values and anchors root on-chain |

### 5.3 Paper Generation & Sealing (`/papers`)
| Method | Endpoint | Role | Purpose & Key Payload |
| :--- | :--- | :--- | :--- |
| `POST` | `/papers/generate` | `ADMIN` | Runs ILP solver for `{exam_id, version_number}`; validates `90` questions, `9` per topic, `<= 6` per setter; generates `K_paper`, splits via **3-of-5 Shamir**, encrypts 5 shares for the 5 Trustees, discards `K_paper` |
| `GET` | `/papers/{paper_id}/proof` | `ADMIN`, `AUDITOR` | Returns constraint satisfaction report (counts per topic = 9, max per setter <= 6) without revealing question plaintext |
| `POST` | `/papers/{paper_id}/package-centres` | `ADMIN` | Generates 500 uniquely watermarked & encrypted `centre_bundles` and anchors `paper_manifest_hash` on-chain |

### 5.4 Trustee Governance & Unlock (`/trustees`)
| Method | Endpoint | Role | Purpose & Key Payload |
| :--- | :--- | :--- | :--- |
| `GET` | `/trustees/pending` | `TRUSTEE` | Lists sealed papers awaiting quorum, current approval count (`X / 3`), and trustee's own `encrypted_share` |
| `POST` | `/trustees/approve` | `TRUSTEE` | Accepts `{paper_id, decrypted_share_bytes, eip712_signature, tx_hash}`; verifies `tx_hash` on Hardhat/EVM and `share_commitment`; when `count == 3`, reconstructs `K_paper`, verifies `paper_key_hash`, mints offline tokens, triggers WhatsApp dispatch, and wipes `K_paper` |

### 5.5 Centre Pre-Sync, Offline Unlock & WhatsApp (`/centres`, `/webhooks`)
| Method | Endpoint | Role | Purpose & Key Payload |
| :--- | :--- | :--- | :--- |
| `GET` | `/centres/{centre_id}/pre-sync` | `SUPERINTENDENT` | Downloads `encrypted_bundle`, `bundle_hash`, `K_centre` (wrapped), and pinned `authority_ed25519_pubkey` for IndexedDB storage |
| `GET` | `/centres/{centre_id}/online-unlock` | `SUPERINTENDENT` | Available only to `ONLINE` centres after `quorum >= 3` and `now >= scheduled_start`; returns unwrapped `K_paper` over TLS |
| `POST` | `/centres/{centre_id}/dispatch-whatsapp` | `ADMIN` | Sends the **<= 200-byte Base64 offline payload** to `OFFLINE` centres via **WhatsApp Cloud API** |
| `POST` | `/centres/{centre_id}/submissions` | `SUPERINTENDENT` | Receives encrypted student answers (single or batch synced from offline IndexedDB) |
| `POST` | `/webhooks/whatsapp` | Meta Cloud | Receives delivery/read receipts (`SENT` -> `DELIVERED` -> `READ`) and updates `offline_tokens` status in real time |

### 5.6 Forensic Leak Tracing (`/forensics`)
| Method | Endpoint | Role | Purpose & Key Payload |
| :--- | :--- | :--- | :--- |
| `POST` | `/forensics/trace` | `AUDITOR`, `ADMIN` | Upload leaked PDF/photo -> **PaddleOCR** extracts question/option text -> matches against watermark/permutation tables across all 500 centres -> returns ranked suspect centres + confidence score + blockchain proof |

---

## 6. Security Architecture

### 6.1 Layered Threat Defense (Zero-Trust Design)

| Threat Scenario | How GHOST PAPER Stops It |
| :--- | :--- |
| **Database Admin / DBA steals the DB** | Questions (`ciphertext_blob`) and bundles (`encrypted_bundle`) are encrypted with AES-256-GCM. `K_paper` is **never stored** in the database—only 5 Trustee-encrypted Shamir shares exist. |
| **Rogue Setter leaks questions** | A setter can only view their own 75 drafts, never other setters' work. At most **6** of their questions can appear on any 90-question paper (< 6.7%). |
| **Bribed Trustee tries to unlock early** | 1 or 2 Trustees are mathematically useless: Shamir Secret Sharing gives **zero information** about `K_paper` with fewer than 3 shares, and the Solidity contract rejects premature unlock. |
| **Offline Centre leaks paper days before exam** | Pre-synced bundles in IndexedDB are encrypted with `K_paper`. Without the exam-morning <= 200-byte WhatsApp token, the IndexedDB blob is unreadable ciphertext. |
| **WhatsApp message intercepted in transit** | Even if someone intercepts the 164-byte WhatsApp token, `K_paper` inside it is **XOR-wrapped with `HKDF(K_centre)`**—only the intended centre's pre-synced IndexedDB holds `K_centre`! Also, the token enforces `not_before` and `expires_at` timestamps. |
| **Printed or photographed leak on exam day** | Every centre gets a unique question/option permutation + invisible Unicode steganography watermark. Forensic OCR identifies the exact leaking centre. |

### 6.2 Exact Specification of the <= 200-Byte Offline Authorization Payload

We pack a tight, fixed-width **119-byte binary struct** (big-endian), sign it with **Ed25519**, and encode it in **ASCII Base64** (with a 4-byte version header `GP1:`):

| Offset | Field | Size (Bytes) | Description (Beginner-Friendly) |
| :--- | :--- | :--- | :--- |
| `0` | `version` | `1` | Protocol version (`0x01`) |
| `1..4` | `exam_id` | `4` | Unsigned 32-bit numeric exam ID (matches pre-synced bundle) |
| `5..6` | `centre_id` | `2` | Target centre (`1..500`, or `0` for emergency broadcast) |
| `7..10` | `not_before` | `4` | Unix timestamp (seconds) — browser refuses to unlock before exam start |
| `11..14` | `expires_at` | `4` | Unix timestamp (seconds) — token expires after exam window |
| `15..22` | `nonce` | `8` | Random 64-bit salt so every token's key-mask is unique |
| `23..54` | `wrapped_key` | `32` | `K_paper XOR HKDF-SHA256(ikm=K_centre, salt=nonce, info=exam_id \|\| centre_id)` |
| `55..118` | `ed25519_sig` | `64` | Ed25519 signature by the Exam Authority over bytes `0..54` |
| **Total Raw** | **Binary Struct** | **119 bytes** | |
| **Encoded** | **`GP1:` + Base64** | **164 bytes** | `4 + ceil(119 / 3) * 4 = 4 + 160 = 164 ASCII characters` (**36 bytes under the 200-byte limit!**) |

#### How the Offline PWA Unlocks the Paper (Zero-Internet Verification Flow):

```mermaid
sequenceDiagram
    participant WhatsApp as WhatsApp Cloud API
    participant Sup as Offline Centre Superintendent
    participant PWA as Offline PWA (Browser + IndexedDB)

    Note over PWA: Pre-synced days earlier: encrypted_bundle, K_centre, Authority Ed25519 PubKey
    WhatsApp->>Sup: Delivers 164-byte token ("GP1:AQAA...")
    Sup->>PWA: Pastes token or scans QR code
    PWA->>PWA: 1. Strip "GP1:" & Base64 decode -> check len == 119 bytes
    PWA->>PWA: 2. Verify Ed25519 signature using pinned Authority PubKey
    PWA->>PWA: 3. Check centre_id matches local config & not_before <= now <= expires_at
    PWA->>PWA: 4. Derive mask = HKDF-SHA256(K_centre, nonce, exam_id || centre_id)
    PWA->>PWA: 5. Recover K_paper = wrapped_key XOR mask
    PWA->>PWA: 6. Decrypt IndexedDB bundle with AES-256-GCM(K_paper)
    Note over PWA: AES-GCM auth tag succeeds -> Exam opens in RAM!
```

*Note on Clock Integrity:* During pre-sync, the PWA records the server-signed timestamp and uses monotonic performance/IndexedDB last-seen timestamps to detect backward clock tampering, and the token's `expires_at` is set tightly around the exam window.

---

## 7. Blockchain Architecture (Solidity & Hardhat)

### What Goes On-Chain vs. Off-Chain?

A golden rule of blockchain architecture: **never put sensitive data or large files on a blockchain**, because blockchains are public and expensive to store data on. Instead:
- **Off-Chain (PostgreSQL + Encrypted Blobs):** All 3,000 encrypted questions, AI embeddings, PDFs, and 500 centre bundles.
- **On-Chain (Solidity Smart Contracts):** Only **32-byte cryptographic fingerprints (hashes)**, **3-of-5 Trustee votes**, and **timestamps**. Anyone can verify that a paper wasn't altered after sealing without ever seeing a single question!

### Smart Contract Architecture

We deploy two clean, modular Solidity (`^0.8.24`) contracts via **Hardhat**:

1. **`ExamGovernance.sol`** (The 3-of-5 Trustee Multi-Approval Engine)
   - **State:**
     - `address[5] public trustees` — The 5 fixed Trustee wallet addresses.
     - `uint8 public constant QUORUM = 3` — Enforced minimum approvals.
     - `mapping(bytes32 => PaperApprovalState)` — Keyed by `paperIdHash`, storing `approvalCount`, `isUnlocked`, `unlockTimestamp`, and `mapping(address => bool) hasApproved`.
   - **Key Functions:**
     - `registerPaperCommitment(bytes32 examId, bytes32 paperIdHash, bytes32 manifestHash, uint256 unlockWindowStart)` — Called by `ADMIN` when sealing a paper.
     - `approvePaperUnlock(bytes32 paperIdHash)` — Callable *only* by one of the 5 `trustees`, *only* inside or near the authorized exam window, and prevents double-voting. When `approvalCount == 3`, sets `isUnlocked = true`, records `block.timestamp`, and emits `QuorumReached(paperIdHash, block.timestamp)`.
     - `emergencyRevoke(bytes32 paperIdHash, string reason)` — Requires 3-of-5 Trustee consensus to invalidate a compromised paper and switch to Contingency Version 2.

2. **`GhostPaperAuditLedger.sol`** (Tamper-Proof Traceability Ledger)
   - **State & Events (Append-Only):**
     - `anchorQuestionBank(bytes32 merkleRoot, uint256 questionCount, uint256 setterCount)` — Proves all 3,000 questions existed and were locked *before* exam day.
     - `anchorCentreManifests(bytes32 paperIdHash, bytes32 centresMerkleRoot, uint16 totalCentres)` — Commits all 500 centre watermark hashes in a single 32-byte Merkle root.
     - `recordUnlockDispatch(bytes32 paperIdHash, bytes32 offlineTokensMerkleRoot)` — Proves when unlock tokens were issued.
     - `recordForensicVerdict(bytes32 paperIdHash, uint16 centreId, bytes32 evidenceHash)` — Permanently logs leak investigation outcomes.

### Governance State Machine

```mermaid
stateDiagram-v2
    [*] --> Draft: Admin creates exam
    Draft --> Sealed: ILP generates 90 Qs + Shamir 3-of-5 split + On-chain commitment
    Sealed --> PreSynced: 500 bundles watermarked & synced (100 offline to IndexedDB)
    PreSynced --> QuorumApproving: Trustees 1 & 2 approve on-chain + submit shares
    QuorumApproving --> Unlocked: Trustee 3 approves (Quorum = 3/5 reached!)
    Unlocked --> Completed: Exam finishes & offline IndexedDB responses synced
    Sealed --> Revoked: 3-of-5 emergency revoke -> switch to Contingency Paper v2
```

---

## 8. Development Milestones

1. **Milestone 1: Foundation, Database & Crypto Core** — Docker Compose (`PostgreSQL + pgvector`), SQLAlchemy + Alembic migrations, seed script (10 topics, 40 setters, 5 trustees, 500 centres), AES-256-GCM + 3-of-5 Shamir + 119-byte/164-byte offline token encoder/decoder + unit tests.
2. **Milestone 2: AI Ingestion & Constraint Paper Generator** — PaddleOCR upload pipeline, Gemini API parser/reviewer, Sentence Transformers duplicate check (`pgvector`), and ILP 90-question solver (9/topic, <= 6/setter).
3. **Milestone 3: Blockchain Contracts (Hardhat + Solidity + Web3.py)** — `ExamGovernance.sol`, `GhostPaperAuditLedger.sol`, Hardhat tests, and FastAPI `web3.py` integration.
4. **Milestone 4: Frontend Portals (Next.js + Tailwind + shadcn/ui)** — Auth & RBAC, Setter Portal, Admin Dashboard, and Trustee Approval Portal.
5. **Milestone 5: Offline PWA, IndexedDB & WhatsApp Cloud API** — Service Worker, IndexedDB stores, WebCrypto offline unlock verification, and WhatsApp Cloud API dispatch + webhook tracking.
6. **Milestone 6: Watermarking, Forensics & End-to-End Chaos Testing** — Per-centre watermarking, Forensic Leak Tracer, and 500-centre (400 online / 100 offline) E2E simulation.
