# FindBack — AI-Powered Lost & Found Platform

FindBack matches lost-item reports with found-item submissions, verifies ownership using non-public item details, protects user privacy, and coordinates desk handover via one-time QR codes and 6-digit OTPs.

## Tech Stack
- **Frontend**: React 18 SPA (`frontend/`)
- **Backend**: Python FastAPI (`backend/`)
- **Database**: PostgreSQL + `pgvector` (`backend/db/schema.sql`) with local SQLite fallback for zero-setup dev/testing
- **AI & Orchestration**: LangGraph 5-agent `StateGraph` (`Intake -> Matching -> Verification -> Notification -> Recovery`), CLIP image embeddings (512-d), Sentence embeddings (384-d), LLM attribute extraction & Q&A, Pillow GaussianBlur PII redaction.

## Quickstart
```powershell
.\.venv\Scripts\python.exe -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
```
Open `http://127.0.0.1:8000` in your browser.

## Run Tests
```powershell
.\.venv\Scripts\python.exe -m pytest -v
```
