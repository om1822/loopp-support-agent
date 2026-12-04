# Deploy — Loopp Support AI Agent

## Backend on Render

- Create a **Web Service** from this GitHub repo.
- **Root directory:** `backend`
- **Build command:** `pip install -r requirements.txt`
- **Start command:** `uvicorn app.main:app --host 0.0.0.0 --port $PORT`
- **Health check path:** `/health`
- **Environment variables:** none strictly required. The app runs in deterministic mock mode without `OPENAI_API_KEY`. Set `OPENAI_API_KEY` to enable the real LLM path (`gpt-4o-mini` + `text-embedding-3-small`); set `DATABASE_URL` as well for the Postgres + pgvector path.
- Free tier is fine.

Note the resulting backend URL, e.g. `https://loopp-support-agent.onrender.com`.

## Frontend on Vercel

- Import the same GitHub repo.
- **Root directory:** `frontend`
- **Environment variable:** `NEXT_PUBLIC_API_URL` = the Render backend URL, with no trailing slash. If unset, the UI talks to `http://localhost:8000`, which is wrong for the deployed demo.
- Deploy.

## Smoke tests

- `GET /health` → `{"ok": true, "service": "loopp-support-agent", "version": "1.0"}`
- `POST /api/chat` with `{"session_id": "smoke-1", "message": "How do I get a refund?"}` → SSE stream ending in a `done` event.
- `GET /api/traces` → recent per-turn traces.

## Local development

Backend: `cd backend && pip install -r requirements.txt && uvicorn app.main:app --port 8000`

Frontend: `cd frontend && npm install && NEXT_PUBLIC_API_URL=http://localhost:8000 npm run dev`
