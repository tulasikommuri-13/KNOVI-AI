# KNOVI-AI — AI-Powered Personal Knowledge Graph Builder

> **Your Knowledge. Connected. Intelligent.**

KNOVI-AI transforms scattered PDFs, DOCX documents, PowerPoint presentations, plain text files, and Markdown notes into an interconnected, source-traceable knowledge graph with semantic search, a citation-grounded RAG assistant, cross-document insights, and voice interaction (English & Telugu).

**Zero Docker required.** Runs natively on Windows with Python virtual environments, pip, Node.js, and npm.

---

## Architecture Overview

```text
KNOVI-AI/
├── frontend/                   # React 18 + Vite + Tailwind CSS + React Flow + Recharts
│   ├── src/
│   │   ├── components/         # DocumentSourceModal, AudioControls
│   │   ├── context/            # AuthContext (JWT session management)
│   │   ├── layouts/            # AppLayout (Obsidian/Slate luxury top navigation)
│   │   ├── pages/              # Login, Overview, Documents, Graph, Search, Assistant, Insights, Settings
│   │   ├── services/           # Axios API client & error extractor
│   │   ├── styles/             # Dark obsidian/gold/teal Tailwind theme
│   │   ├── utils/              # Formatters & domain constants
│   │   └── test/               # Vitest + React Testing Library tests
│   └── vercel.json             # Vercel SPA rewrite configuration
├── backend/                    # FastAPI + Pydantic + Uvicorn + Motor/MongoDB Atlas + FAISS
│   ├── app/
│   │   ├── api/routes/         # Auth, Documents, Graph, Search, Chat, Insights, Audio, Dashboard, System
│   │   ├── core/               # Settings, Logging, Security (bcrypt+JWT), Prometheus/Langfuse, Rate Limiter
│   │   ├── database/           # MongoDB Atlas primary + persistent SQLite document store fallback
│   │   ├── schemas/            # Pydantic request/response models
│   │   ├── services/
│   │   │   ├── document_processing/  # PyMuPDF (+pypdf/OCR), python-docx, python-pptx, TXT, MD, chunker
│   │   │   ├── embeddings/           # all-MiniLM-L6-v2 + FAISS per-user store (+ local vector fallback)
│   │   │   ├── knowledge_graph/      # Groq JSON extraction (+ local NLP fallback), BFS path, CRUD, merge
│   │   │   ├── search/               # Semantic vector search + history
│   │   │   ├── rag/                  # Grounded RAG pipeline + citations + conversation persistence
│   │   │   ├── insights/             # Cached doc/topic/cross-doc summaries, similarity, gaps
│   │   │   └── audio/                # edge-tts MP3 synthesis cache + Groq Whisper STT
│   │   ├── tasks/              # Idempotent pipeline + Celery/Redis dispatcher (+ asyncio fallback)
│   │   └── main.py             # FastAPI application entrypoint
│   ├── tests/                  # Pytest + FastAPI TestClient integration suite
│   ├── requirements.txt
│   └── .env.example
├── monitoring/                 # Prometheus scrape config & Grafana dashboard JSON
├── load_tests/                 # Locust 70+ concurrent user load-testing script
├── render.yaml                 # Render web + Celery worker blueprint
└── README.md
```

---

## Local Setup on Windows (PowerShell — No Docker)

### 1. Backend Setup

```powershell
cd e:\KNOVI-AI\backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
Copy-Item .env.example .env
```

Start the FastAPI backend:

```powershell
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

Optional — start the Celery worker (only if you configured `REDIS_URL` in `backend/.env`):

```powershell
celery -A app.tasks.celery_app worker --loglevel=info --pool=solo
```

### 2. Frontend Setup

Open a second PowerShell window:

```powershell
cd e:\KNOVI-AI\frontend
npm install
Copy-Item .env.example .env
npm run dev
```

### 3. URLs

| Service | URL |
|---|---|
| Frontend | http://localhost:5173 |
| Backend API | http://localhost:8000 |
| Swagger Docs | http://localhost:8000/docs |
| Health Check | http://localhost:8000/health |
| Prometheus Metrics | http://localhost:8000/metrics |

---

## External Credentials & Honest Fallback Modes

Every external integration is optional during local development. Edit `backend/.env` to connect live cloud services:

| Variable | Where to Get It | Behavior When Unset |
|---|---|---|
| `MONGODB_URI` | [MongoDB Atlas](https://www.mongodb.com/atlas) (Free M0 cluster) | Persistent local SQLite document store (`backend/data/knovi_local.db`) |
| `REDIS_URL` | [Upstash Redis](https://upstash.com/) or Redis Cloud | Bounded in-process `asyncio` background task queue |
| `GROQ_API_KEY` | [Groq Console](https://console.groq.com/keys) | Local NLP entity/relation extraction & extractive RAG/summaries (clearly labeled) |
| `LANGFUSE_PUBLIC_KEY` / `LANGFUSE_SECRET_KEY` | [Langfuse Cloud](https://cloud.langfuse.com) | Tracing disabled safely |
| `TESSERACT_CMD` | [Tesseract OCR for Windows](https://github.com/UB-Mannheim/tesseract/wiki) | Scanned-PDF OCR skipped; digital text extraction still works |
| `EMBEDDING_AUTO_DOWNLOAD` | Built-in (`sentence-transformers/all-MiniLM-L6-v2`) | Automatically falls back to deterministic 384-d local feature-hashing vectors if offline |

Check `/health` or **Settings** in the UI at any time to see the exact active mode of every subsystem.

---

## MongoDB Atlas Setup Guide

1. Create a free M0 cluster at https://www.mongodb.com/atlas.
2. Add a database user under **Database Access**.
3. Under **Network Access**, allow your IP (or `0.0.0.0/0` for Render deployment).
4. Copy the Python driver connection string (`mongodb+srv://...`) into `MONGODB_URI` in `backend/.env`.
5. On startup, KNOVI-AI automatically pings Atlas and creates all collection indexes for `users`, `documents`, `document_chunks`, `entities`, `relationships`, `knowledge_graphs`, `topics`, `summaries`, `conversations`, `chat_messages`, `search_history`, `audio_cache`, and `activity_logs`.

---

## Testing & Load Testing

### Backend Pytest Suite
```powershell
cd e:\KNOVI-AI\backend
.\.venv\Scripts\Activate.ps1
pytest -v
```

### Frontend Vitest Suite & Production Build
```powershell
cd e:\KNOVI-AI\frontend
npm test
npm run build
```

### 70+ Concurrent User Load Test (Locust)
```powershell
cd e:\KNOVI-AI
.\backend\.venv\Scripts\locust.exe -f load_tests\locustfile.py --headless -u 70 -r 10 -t 2m --host http://localhost:8000 --csv load_tests\results
```

> **Note:** Free-tier hosting plans (e.g. Render Free / Atlas M0) throttle CPU, RAM, and LLM rate limits. Run the Locust test against your actual deployment tier and consult `monitoring/grafana/dashboard.json` for real p95/p99 latency and error metrics.

---

## Deployment

### Frontend → Vercel
1. Push the repository to GitHub.
2. Import the `frontend/` directory in Vercel (`vercel.json` is preconfigured for SPA routing).
3. Set environment variable `VITE_API_BASE_URL` to your deployed backend URL (e.g., `https://knovi-ai-backend.onrender.com`).

### Backend + Worker → Render
1. Use `render.yaml` as a Blueprint in Render.
2. Configure secrets: `MONGODB_URI`, `REDIS_URL`, `GROQ_API_KEY`, `CORS_ORIGINS` (your Vercel URL), and optional Langfuse keys.
3. Verify `https://<backend>/health` returns `"status": "ok"`.
