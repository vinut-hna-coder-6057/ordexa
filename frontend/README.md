# Ordexa frontend

## Local development

From the repository root, start Commerce and Agent in separate PowerShell terminals:

```powershell
backend\.venv-agent\Scripts\python.exe -m uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8002
backend\.venv-agent\Scripts\python.exe -m uvicorn agent_api.main:app --app-dir backend --host 127.0.0.1 --port 8003
```

The backend reads the ignored repository-root `.env` for local settings, or uses values already present in the process environment. Set a valid private JWT secret and Gemini key locally when needed. Do not place credentials in frontend settings.

From `frontend/`, run:

```powershell
npm install
npm run dev
```

Vite serves `http://localhost:5173`. API URL overrides are `VITE_COMMERCE_API_URL` (default `http://127.0.0.1:8002`) and `VITE_AGENT_API_URL` (default `http://127.0.0.1:8003`). Use URLs only. Register a local test account in the UI.

## Checks

```powershell
npm test
npm run test:e2e
npm run build
```

Browser E2E uses controlled local mocks and does not place real orders. For system setup, environment variables, database/migration cautions, and MCP details, see the repository [README](../README.md) and [architecture notes](../ARCHITECTURE.md).
