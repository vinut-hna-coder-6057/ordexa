# Ordexa frontend

## Run locally

1. Install Node.js 18 or newer.
2. From `frontend/`, run `npm install` and then `npm run dev`.
3. Start the Agent API from the repository root with `backend/.venv-agent/Scripts/python.exe -m uvicorn agent_api.main:app --app-dir backend --host 127.0.0.1 --port 8003`.
4. Start the Commerce API on port 8002 when using commerce tools: `backend/.venv-agent/Scripts/python.exe -m uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8002`.

Vite runs at `http://localhost:5173`. The frontend defaults to the Agent API at `http://127.0.0.1:8003`, matching the latest local verification noted for this repository. Set `VITE_AGENT_API_URL` in `frontend/.env.local` if the Agent API uses another URL, then restart Vite. This variable is a URL only; do not put credentials in it.

The Agent API uses the repository environment for Gemini configuration and connects to the MCP server using the existing backend setup. In the Agent API PowerShell terminal, set `$env:ORDEXA_API_BASE_URL = 'http://127.0.0.1:8002'` before starting it if the existing process environment does not already specify the Commerce API URL. Keep port 8000 for the separate simulator. Do not expose the Agent API port to the public internet.

The browser stores conversation IDs, titles, and displayed messages in localStorage. The Agent API remains the source for LangGraph context and SQLite checkpoints.

Production build: `npm run build`. Preview it with `npm run preview`.
