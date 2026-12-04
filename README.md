# Karobaari

A voice-first AI co-founder that helps first-time and small-town Indian founders go from an idea to a registered, funded, selling business, in Hindi, Tamil and English.

Built for the *Founder's Edge: GenAI for Equitable Entrepreneurship* problem statement.

## Repository layout

```
backend/                 FastAPI service (Python 3.11+)
  app/
    api/                 HTTP routes and request dependencies
    auth/                Supabase access-token verification
    core/                Settings, logging, errors, middleware, rate limiting
    llm/                 Provider interface and the Sarvam-105B adapter
    safety/              Input normalisation and output filtering
    schemas/             Request and response models
    services/            Assistant orchestration and prompts
  tests/                 pytest suite
supabase/
  migrations/            SQL schema with row level security
  tests/                 RLS tests run against a throwaway PostgreSQL
.github/                 CI workflow and Dependabot
DEVELOPMENT_JOURNEY.md   Chronological build log
```

## Running the backend locally

Requires Python 3.11 or newer.

```bash
cd backend
python -m venv .venv
# Windows PowerShell: .venv\Scripts\Activate.ps1
# macOS / Linux:      source .venv/bin/activate
pip install -r requirements-dev.txt
cp .env.example .env        # Windows: copy .env.example .env
# edit .env: SUPABASE_URL and SARVAM_API_KEY are required
uvicorn app.main:create_app --factory --reload --port 8000
```

Open `http://localhost:8000/docs` for the interactive API docs (disabled when `ENVIRONMENT=production`).

## Checks

```bash
cd backend
ruff check . && ruff format --check .
mypy app tests
pytest
pip-audit -r requirements.txt
bandit -r app -q
```

RLS policy tests need PostgreSQL 15+ server binaries and bash (Linux, macOS, WSL or CI):

```bash
bash supabase/tests/run_rls_tests.sh
```

## Database

Apply the migrations to your Supabase project with the Supabase CLI (`supabase link`, then `supabase db push`) or by running the SQL file in the Supabase SQL editor. Use asymmetric JWT signing keys (the default for new projects); the backend refuses shared-secret (HS256) tokens.

## Security baseline

- Secrets come only from environment variables; `.env` is git-ignored and secret scanning runs in CI.
- Every API request that touches user data requires a verified Supabase access token, checked on the server.
- Row level security is enabled and forced on every table; clients can read only their own rows and cannot write chat messages.
- Rate limiting, a strict CORS allow-list, trusted hosts, security headers and generic error messages.
- Model replies are stripped of URLs; official links will come only from the curated scheme database.

See `DEVELOPMENT_JOURNEY.md` for decisions, problems and test results.
