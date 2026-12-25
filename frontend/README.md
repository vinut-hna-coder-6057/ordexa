# Ordexa frontend

## Run locally

1. Install Node.js 18 or newer.
2. From `frontend/`, run `npm install` and then `npm run dev`.
3. Start the Agent API from the repository root with `backend/.venv-agent/Scripts/python.exe -m uvicorn agent_api.main:app --app-dir backend --host 127.0.0.1 --port 8003`.
4. Start the Commerce API on port 8002: `backend/.venv-agent/Scripts/python.exe -m uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8002`.

Run the database migration before starting the Commerce API:

```powershell
cd backend
.venv-agent\Scripts\python.exe -m alembic upgrade head
```

Set `ORDEXA_JWT_SECRET` in each backend process environment to a private value with at least 32 bytes before starting either API. Do not commit the value. The Commerce API defaults to a persistent SQLite database at `backend/data/ordexa_commerce.sqlite3`; set `ORDEXA_DATABASE_URL` on both APIs if using a different shared database URL.

Vite runs at `http://localhost:5173`. The frontend defaults to the Agent API at `http://127.0.0.1:8003`, matching the latest local verification noted for this repository. Set `VITE_AGENT_API_URL` in `frontend/.env.local` if the Agent API uses another URL, then restart Vite. This variable is a URL only; do not put credentials in it.

The Agent API uses the repository environment for Gemini configuration and connects to the MCP server using the existing backend setup. In the Agent API PowerShell terminal, set `$env:ORDEXA_API_BASE_URL = 'http://127.0.0.1:8002'` before starting it if the existing process environment does not already specify the Commerce API URL. Keep port 8000 for the separate simulator. Do not expose the Agent API port to the public internet.

Register or sign in from the frontend. Profile preferences and Commerce data are stored per account. The browser stores each account's conversation IDs, titles, and displayed messages under a user-specific localStorage key. The Agent API remains the source for LangGraph context and SQLite checkpoints.

Optional frontend API URL overrides are `VITE_COMMERCE_API_URL` (default `http://127.0.0.1:8002`) and `VITE_AGENT_API_URL` (default `http://127.0.0.1:8003`). These are URLs only; never put credentials in them.

Production build: `npm run build`. Preview it with `npm run preview`.
