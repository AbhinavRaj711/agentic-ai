# DataPulse 2.0

**Don't refresh everything. Verify what could change the decision.**

DataPulse 2.0 is a **Decision-Aware Evidence & Freshness Middleware** for LLM applications. Rather than treating all retrieved text chunks as equally current—or blindly re-verifying every fact—DataPulse tracks individual factual claims in a Temporal Evidence Ledger, scores each claim's decision impact and freshness risk, selectively verifies only what matters, preserves historical versions, and abstains when trustworthy evidence is unavailable.

## Architecture

1. **Document Ingestion** (`backend/app/services/ingestion.py`): Extracts text from PDF (PyMuPDF), DOCX (python-docx), TXT, and manual text while strictly separating `published_at` from `uploaded_at`.
2. **Claim Extraction** (`backend/app/services/claim_extractor.py`): Extracts structured claims with ISO-normalized dates, page numbers, uncertainty detection, and calibrated confidence (deterministic local mode + optional Gemini / OpenAI structured JSON).
3. **Temporal Evidence Ledger** (`backend/app/services/evidence_ledger.py`): Persists claims with `CURRENT`, `SUPERSEDED`, `HISTORICAL`, `CONFLICTED`, `UNVERIFIED`, and `EXPIRED` statuses plus a complete `ClaimHistory` audit trail.
4. **Document Version Comparison** (`backend/app/services/version_comparison.py`): Computes exact diffs, normalized similarity, changed/added/removed claims, and authority/chronology conflicts.
5. **Query Intent Analysis** (`backend/app/services/intent_analyzer.py`): Classifies `CURRENT`, `HISTORICAL`, `COMPARATIVE`, `PREDICTIVE`, and `GENERAL` queries.
6. **Decision-Aware Impact Engine** (`backend/app/services/impact_engine.py`): Computes `R = wV·V + wI·I + wA·A + wU·U` and returns `REUSE`, `VERIFY`, `ESCALATE`, or `ABSTAIN` independently of the LLM.
7. **Selective Verification Engine** (`backend/app/services/verification_engine.py`): Verifies selected claims against the local ledger and optional official URLs, respecting freshness-TTL caching and processing budgets.
8. **Grounded Answer Generation** (`backend/app/services/answer_generator.py`): Synthesizes answers strictly from policy-approved evidence and abstains when reliable evidence is missing.
9. **Three-Way Comparison Lab** (`backend/app/services/comparison_lab.py`): Benchmarks **Ordinary RAG** vs **Full Verification** vs **DataPulse 2.0** on accuracy, stale answer rate, claims verified, tokens, and latency.

## Quick Start (Local Development)

### 1. Environment
```bash
cp .env.example .env
```
No API keys are required—DataPulse 2.0 runs in full deterministic demonstration mode by default.

### 2. Backend (FastAPI + SQLite)
```bash
cd backend
python -m venv .venv
# Windows:
.venv\Scripts\activate
# macOS/Linux:
# source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```

### 3. Frontend (React + Vite + Tailwind)
```bash
cd frontend
npm install
npm run dev
```
Open `http://localhost:5173`.

## Running Automated Tests

**Backend (pytest):**
```bash
backend\.venv\Scripts\python.exe -m pytest backend\tests\test_datapulse.py -v
```

**Frontend (Vitest + Production Build):**
```bash
cd frontend
npm test
npm run build
```

## Docker Compose
```bash
docker compose up --build
```
