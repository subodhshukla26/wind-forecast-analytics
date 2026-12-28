# Backend

Minimal FastAPI backend for the UK Wind Forecast Analytics application.

## Local setup

From the repository root:

```powershell
cd Backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
```

## Run the API

```powershell
uvicorn main:app --reload
```

The API will be available at `http://localhost:8000`.

Health check: `GET http://localhost:8000/api/health`

Both `http://localhost:5173` and `http://127.0.0.1:5173` are always allowed
for local development. To enable the configured production origin locally:

```powershell
Copy-Item .env.example .env
python -m uvicorn main:app --reload --env-file .env
```

Uvicorn does not load `.env` automatically. Render supplies environment variables
directly, so its production command does not need `--env-file`. Restart the API
after changing `CORS_ORIGINS`.

## Run the dashboard

Keep the API running, then open another terminal from the repository root:

```powershell
cd Frontend
npm install
npm run dev
```

Open the URL printed by Vite. Frontend requests use `/api` on the same origin;
Vite forwards them to `http://127.0.0.1:8000`. Vite preview uses the same proxy.
For Docker, run `docker compose up --build` from the repository root and open
`http://localhost:5173`; Nginx forwards `/api` to the backend container.

Leave `VITE_API_BASE_URL` unset or empty for these setups. If an existing
`Frontend/.env` sets it to `http://localhost:8000`, remove that value and restart
Vite (or rebuild the Docker image). A separately hosted API needs a reachable
HTTPS URL and must allow the frontend origin via CORS; Vite environment values
are embedded at build time.

If the dashboard reports a connection error, check `/api/health` through the
frontend URL first. If that fails, check `http://localhost:8000/api/health`
directly and confirm the API process is running.

See [deployment instructions](../DEPLOYMENT.md) for the exact Render and Vercel
settings, environment variables, tests and troubleshooting steps.
