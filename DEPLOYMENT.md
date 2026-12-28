# Deploy the frontend to Vercel and the backend to Render

The production browser calls the Render API directly over HTTPS. Local Vite and
Docker/Nginx keep their existing same-origin `/api` proxies. No new Render URL is
stored in source code. Replace all `<...>` placeholders with real deployment values.

## Render backend

Create a public **Web Service**, select the repository and use:

| Setting | Value |
| --- | --- |
| Runtime | Python 3 (native runtime, not Docker) |
| Root Directory | `Backend` (case-sensitive) |
| Build Command | `python -m pip install -r requirements.txt` |
| Start Command | `python -m uvicorn main:app --host 0.0.0.0 --port $PORT` |
| Health Check Path | `/api/health` |
| Python version | `Backend/.python-version` selects the latest Python 3.12 patch |

The start command above uses Render's Linux shell. Do not add `--reload` in
production. The existing Procfile has the equivalent Uvicorn command; enter the
Start Command explicitly in Render's dashboard.

Set these Render environment variables:

```dotenv
CORS_ORIGINS=https://wind-forecast-analytics-zeta.vercel.app
PYTHONUNBUFFERED=1
```

Render supplies `PORT`; do not hardcode the listening port. Remove any stale
`PYTHON_VERSION` override, or intentionally set it to a tested fully qualified
Python 3.12 version. An environment override takes precedence over the version file.
The runtime currently verified locally is Python 3.12.2; the maintained patch
selected on Render must pass the deployment checks below.

`CORS_ORIGINS` accepts comma-separated HTTP(S) origins. Local origins
`http://localhost:5173` and `http://127.0.0.1:5173` are always retained, even if the
variable is empty. Add any custom domains or approved preview origins explicitly:

```dotenv
CORS_ORIGINS=https://wind-forecast-analytics-zeta.vercel.app,https://<custom-domain>
```

Paths, wildcard origins, URL credentials, query strings and fragments are rejected.
Whitespace, trailing slashes and default ports are normalized. Restart/redeploy
the backend after changing this variable. No cross-origin cookies are used:
credentials are disabled, methods are `GET` and `OPTIONS`, and request headers
are `Accept` and `Content-Type`. CORS also covers application-generated 500 errors.

No database credentials or Elexon API key are required by this application.
Do not put `VITE_API_BASE_URL` on Render; it belongs to the frontend build.

## Vercel frontend

Keep the existing Vercel project and use:

| Setting | Value |
| --- | --- |
| Framework Preset | Vite |
| Root Directory | `Frontend` (case-sensitive) |
| Node.js Version | `22.x` |
| Install Command | `npm ci` |
| Build Command | `npm run build` |
| Output Directory | `dist` |
| Start Command | None; Vercel serves the generated static files |

The project uses npm and `package-lock.json`. Disable any old Corepack/pnpm
override in the existing Vercel settings. Vercel's standard `VERCEL=1` build
environment enables the missing-URL guard; retain automatic system environment
variables. Any configured production URL is checked for HTTPS and loopback
addresses even outside Vercel.

After the new Render service exists, set this variable for **Production**:

```dotenv
VITE_API_BASE_URL=https://<new-render-service>.onrender.com
```

Use the public HTTPS URL, without a port or API endpoint. A trailing slash or a
single `/api` suffix is accepted and normalized to the origin. Requests append
exactly one `/api`. Other paths, duplicate `/api/api`, URL credentials, query
strings, fragments, HTTP production URLs and loopback addresses fail validation.
An empty value fails the Vercel build instead of accidentally requesting `/api`
from the frontend host. The local/Docker same-origin fallback remains available.

Set the variable for **Preview** too if previews should call this backend, and add
each actual preview origin to Render's `CORS_ORIGINS`. A preview deployment's
generated hostname is a different origin from the production alias.

Vite embeds `VITE_*` values in browser JavaScript at build time. Update the
variable and trigger a new Vercel deployment whenever the backend URL changes.
Never put secrets in `VITE_*` variables. No Vercel API rewrite is needed for this
direct-to-Render setup; inspect and remove any conflicting old dashboard routing.

## Local development and tests

From `Backend`, with the virtual environment activated:

```powershell
python -m pip install -r requirements.txt
Copy-Item .env.example .env
python -m uvicorn main:app --reload --host 127.0.0.1 --port 8000 --env-file .env
```

Copy `.env.example` only if `.env` does not already exist. Existing shell/hosting
variables take precedence. Uvicorn does not automatically load `.env`; use the
flag above when needed. Restart an existing backend process to load code changes.
Do not start a second server on an already occupied port.

From `Frontend`, in another terminal:

```powershell
npm ci
npm run dev
```

Keep `VITE_API_BASE_URL` unset/empty locally to use the Vite proxy to port 8000.
Both localhost and 127.0.0.1 frontend URLs work. `npm run preview` also has the
local proxy. Docker retains Nginx's `/api` proxy and now builds with Node 22.

Run the checks from the respective directories:

```powershell
# Backend
python -m unittest discover -s tests -v
python -m pip check

# Frontend
npm test
npm run typecheck
npm run build
```

Backend tests exercise the actual ASGI application with the exact production
origin, both local origins, untrusted origins, preflight methods/headers, expected
upstream failures, unhandled errors and existing analytics endpoints. Frontend
tests verify normalization, production loopback rejection and Vercel build guards.

## Deployment order and verification

1. Review the changes and run the local checks. Nothing is pushed automatically.
2. When ready, push the reviewed commit and create the Render service with the
   settings above. Deploy the backend before the updated frontend.
3. Confirm successful dependency installation and startup on `0.0.0.0:$PORT`.
4. Request `https://<new-render-service>.onrender.com/api/health` and expect 200 JSON.
5. Verify the production preflight, substituting the backend URL:

   ```powershell
   curl.exe -i -X OPTIONS "https://<new-render-service>.onrender.com/api/errors" -H "Origin: https://wind-forecast-analytics-zeta.vercel.app" -H "Access-Control-Request-Method: GET" -H "Access-Control-Request-Headers: content-type"
   ```

   Expect 200 and this header:

   ```text
   Access-Control-Allow-Origin: https://wind-forecast-analytics-zeta.vercel.app
   ```

6. Also check a GET with the same Origin header. Health checks alone do not
   establish Elexon availability. Request `/api/errors` and
   `/api/accuracy/summary` with
   `?start_date=2026-01-15&end_date=2026-01-15` and expect 200 JSON with metrics.
7. Set Vercel's production `VITE_API_BASE_URL` and deploy the updated frontend.
8. Open the existing production URL. In browser DevTools, verify the data request
   goes to the new HTTPS Render URL, contains one `/api` and returns readable JSON.
9. Test Refresh, retries, an idle/cold backend and each custom/preview origin.
   An untrusted origin's preflight must return 400 without an allowed-origin header.

## Behaviour and remaining operational risks

The dashboard now reads period records and already-calculated metrics from one
`/api/errors` response, avoiding a duplicate Elexon retrieval. The separate summary
endpoint remains available; forecast selection and metric formulas are unchanged.
Deploy the new backend first because the frontend consumes this added metadata.

The frontend stops a data request after 120 seconds and displays a timeout message.
Existing period values remain visible if a refresh fails. Upstream Elexon calls
retain their existing 30-second per-call timeout. They are sequential; this is
not an overall backend execution deadline. Render cold starts, upstream outages,
rate limits, resource limits and platform-generated error pages remain possible.
Free Render services may sleep and need time to resume. No automatic retry loop
or cache has been introduced, so explicit Refresh keeps its existing freshness.

An `ERR_CONNECTION_REFUSED` points to the request address/listener, whereas CORS
controls whether browser JavaScript can read a response. A platform-generated
502/503 can lack CORS headers even when application CORS is configured correctly.
Check Render logs and the underlying status. HTML instead of JSON usually means
wrong routing, a platform error or a sleeping service. A healthy API with failing
analytics can indicate outbound Elexon problems.

The four direct Python dependencies are pinned to the locally tested versions;
transitive packages are not fully locked. A fresh Linux installation, actual
Render outbound access, Vercel project overrides, TLS and a real production-browser
request still require verification after deploying. No external API can be
guaranteed continuously available by application configuration alone.

Platform references: [Render FastAPI](https://render.com/docs/deploy-fastapi),
[Render Python versions](https://render.com/docs/python-version),
[Vercel Vite](https://vercel.com/docs/frameworks/frontend/vite), and
[Vite environment variables](https://vite.dev/guide/env-and-mode).
