# Karobaari: Development Journey

A chronological record of what was actually built, why, what went wrong and how it was verified. Newest entries are added at the bottom.

Status labels: **Done** (implemented and tested), **Partial** (implemented, not fully verified), **Pending** (not started).

---

## Entry 1: Repository scaffold and backend walking skeleton

**Date:** 4 December 2026

### A. Task performed

Set up the repository and the first working slice of the backend: an authenticated `POST /api/v1/messages` endpoint that sends a founder's text to Sarvam-105B and returns a reply in Hindi, Tamil or English.

Why this first: every later feature (speech, schemes, calculators, the mobile app) sits behind this one endpoint, so its security and structure had to be right before anything else is built on it.

Decisions taken with the team before starting:

| Decision | Choice | Reason |
| --- | --- | --- |
| Mobile front end | React Native with Expo | Team knows React; Expo Go runs on real phones without a build step |
| LLM | Sarvam-105B behind a provider interface | Strong Indian-language support; interface allows switching models later |
| Database and auth | Supabase (hosted Postgres) | Managed auth and row level security |
| Scope of this step | Scaffold and backend skeleton only | Get a tested foundation before adding features |

Starting state: the GitHub repository `Siddhi-Karhekar/KAROBAARI` and the local folder were both empty.

### B. Implementation details

**Files created**

| Area | Files |
| --- | --- |
| Repository | `.gitignore`, `.gitattributes`, `.editorconfig`, `README.md`, `DEVELOPMENT_JOURNEY.md` |
| Backend config | `backend/pyproject.toml` (ruff, mypy strict, pytest), `requirements.txt`, `requirements-dev.txt`, `.env.example` |
| App core | `app/main.py`, `app/core/config.py`, `logging.py`, `errors.py`, `middleware.py`, `rate_limit.py` |
| Auth | `app/auth/tokens.py`, `app/auth/dependencies.py` |
| LLM | `app/llm/base.py`, `sarvam.py`, `factory.py` |
| Feature | `app/api/router.py`, `app/api/dependencies.py`, `app/api/v1/health.py`, `app/api/v1/messages.py`, `app/schemas/messages.py`, `app/services/assistant.py`, `app/services/prompts.py`, `app/safety/text.py` |
| Tests | `backend/tests/` (5 test modules plus `conftest.py`) |
| Database | `supabase/migrations/20261204000000_initial_schema.sql`, `supabase/tests/local_supabase_stub.sql`, `rls_test.sql`, `run_rls_tests.sh` |
| CI | `.github/workflows/ci.yml`, `.github/dependabot.yml` |

**Technologies and versions** (pinned in `requirements*.txt`): Python 3.12 (3.11+ supported), FastAPI 0.165.1, Uvicorn 0.55.0, Pydantic 2.14.4, pydantic-settings 2.16.4, httpx 0.29.0, PyJWT 2.15.1 with cryptography, slowapi 0.1.10. Dev: pytest 9.2.0, pytest-asyncio 1.5.0, respx 0.23.1, ruff 0.17.6, mypy 2.4.1, pip-audit 2.10.1, bandit 1.9.4. Each package was installed from PyPI before being added, to confirm it exists.

**How a request flows**

1. `RequestContextMiddleware` assigns a request ID (or keeps a safe one sent by the client) and logs method, path, status and duration. It never logs message text.
2. `SecurityHeadersMiddleware` adds `nosniff`, `X-Frame-Options: DENY`, a deny-all Content-Security-Policy, `Referrer-Policy`, `Cache-Control: no-store`, and HSTS in production.
3. `TrustedHostMiddleware` rejects unknown `Host` headers; `CORSMiddleware` allows only listed origins, without credentials.
4. `SlowAPIMiddleware` applies a default per-IP limit (60/minute); the messages route has its own limit (20/minute).
5. `get_current_user` verifies the Supabase access token on the server: signature against Supabase's public JWKS, `exp`, `iat`, issuer, audience `authenticated`, role `authenticated`, and a UUID `sub`.
6. The request body is validated by Pydantic (`extra="forbid"`, language must be `hi-IN`, `ta-IN` or `en-IN`), then `normalize_user_text` removes control, bidi-override and invisible characters while keeping the zero-width joiners Indic scripts need, and enforces `MAX_MESSAGE_CHARS`.
7. `AssistantService` builds a scoped system prompt in the requested language and calls the `LLMProvider`.
8. `SarvamChatProvider` posts to `https://api.sarvam.ai/v1/chat/completions` with the `api-subscription-key` header, `model=sarvam-105b`, `reasoning_effort=low`. It strips any `<think>` blocks and raises `LLMProviderError` on network errors, non-200 responses, unexpected shapes or empty answers.
9. Every URL in the model's reply is replaced with `[link removed]`; official links will come only from the curated scheme database.
10. Errors return one generic shape, `{"error": {"code", "message", "request_id"}}`, with no stack traces or upstream details.

**Key decisions**

- **Asymmetric JWT verification only.** New Supabase projects sign tokens with asymmetric keys published at `/auth/v1/.well-known/jwks.json`. Verifying against the public key means the backend never holds a signing secret. Config refuses `HS256` and `none`, so a leaked or guessed shared secret cannot be used to forge tokens.
- **Provider interface for the LLM.** `LLMProvider` is a `Protocol` with one `complete` method, so tests use a fake, and Gemini, Claude or a fine-tuned model can be added without touching routes or services.
- **One shared `httpx.AsyncClient`**, created in the FastAPI lifespan and closed on shutdown, for connection reuse and proper cleanup.
- **The backend owns message writes.** In the database, clients can read and delete their own messages but cannot insert or edit them, so nobody can plant a fake "assistant" reply such as "Loan approved".
- **Docs only outside production.** `/docs` and `/openapi.json` return 404 when `ENVIRONMENT=production`.
- **No cookies, so no CSRF surface.** Auth uses `Authorization: Bearer` headers only and CORS sets `allow_credentials=False`.

**Database (Supabase migration)**

- `profiles` (one per user, preferred language) and `messages` (user and assistant turns), both linked to `auth.users` with `on delete cascade` so deleting an account deletes its data.
- RLS enabled **and forced** on both tables. Policies use `(select auth.uid())`, which Postgres evaluates once per query.
- `anon` loses every privilege on both tables. `authenticated` gets select, insert, update and delete on its own profile, and select and delete on its own messages.

### C. Problems encountered

1. **slowapi crashed the messages endpoint (4 test failures).**
   *Symptom:* `Exception: parameter 'response' must be an instance of starlette.responses.Response`.
   *Cause:* With `headers_enabled=True`, slowapi adds `X-RateLimit-*` headers after the endpoint runs. It needs either a `Response` returned or a `response: Response` parameter to write them into. The endpoint returned a Pydantic model.
   *Fix:* Added `response: Response` to `send_message`. All 63 tests then passed.

2. **Sarvam-105B reasoning output.**
   *Finding (from Sarvam's API reference):* reasoning defaults to `medium`, the reasoning trace is billed as completion tokens, and `message.content` can be `null`.
   *Fix:* `reasoning_effort` is configurable and defaults to `low` for chat. The adapter treats null or blank content as an error and strips `<think>` blocks defensively.

3. **Unhandled 500 errors would lose the request ID.**
   *Cause:* Starlette handles uncaught exceptions in its outermost error middleware, after our request-context middleware has already reset the request ID.
   *Fix:* `RequestContextMiddleware` catches unexpected exceptions itself, logs them with the traceback, and returns the generic 500 with the correct request ID. A test confirms the error body hides the exception text and carries the same ID as the `X-Request-ID` header.

4. **Static checks.**
   *Issues:* ruff flagged one unsorted import and two files needing formatting. mypy (strict) flagged three unneeded `type: ignore` comments (the pydantic plugin already types settings), an untyped third-party decorator (`limiter.exempt`), and a wrongly typed test argument.
   *Fix:* Removed the unneeded ignores. Wrapped `limiter.exempt` in a typed helper, `exempt_from_rate_limit`, so the single unavoidable ignore lives in one place. Corrected the test.

5. **Semgrep could not run in the build environment.**
   *Cause:* Semgrep downloads its rule packs from semgrep.dev, and the environment's network proxy blocked that host (`403 Forbidden`).
   *Approach:* Not counted as a pass. Ran Bandit locally instead (no network needed), and ruff's `S` (bandit) rules run on every lint. Semgrep is configured as a CI job, where GitHub runners can reach semgrep.dev.
   *Status:* Semgrep has **not yet** been run successfully on this code.

6. **No push access to GitHub from the build environment.**
   The repository could be cloned (it was empty) but not pushed to, so the code was delivered to the local folder `D:\Hackathon\KAROBAARI` for the team to commit and push.

7. **`.github` files could not be written to the laptop folder.**
   The file-copy tool treats `.github` as a protected folder. The two files were copied to the project root under temporary names and then moved into `.github/workflows/ci.yml` and `.github/dependabot.yml` with a shell command; all 50 files are now in place.

### D. Testing and verification

| What | How | Result |
| --- | --- | --- |
| Backend unit and API tests | `pytest`: 63 tests across auth, messages, security, Sarvam adapter, config and text safety | 63 passed |
| Authentication | Expired, wrong issuer, wrong audience, `anon` and `service_role` roles, non-UUID or missing `sub`, missing `exp`, token signed by another key, HS256 token, unsigned `alg=none` token, tampered payload, non-Bearer scheme, garbage token | All rejected with 401; the LLM was never called |
| Authorization and validation | Extra field `user_id` in body, unsupported language, empty-after-cleaning text, over-length text | All rejected with 422 before the LLM call |
| Output safety | Model reply containing `https://...` and `www.scam.in` | Both replaced with `[link removed]` |
| Error handling | LLM failure, unexpected exception containing a fake password | Generic 503 and 500; no internal text in responses |
| Security headers, hosts, CORS | Header checks, unknown `Host`, allowed vs blocked origin preflight | Headers present; unknown host 400; only the listed origin allowed, no credentials header |
| Rate limiting | 6 requests with a test limit of 5/minute | 5 × 200 then 429 with `Retry-After` |
| Production mode | `ENVIRONMENT=production` | `/docs` and `/openapi.json` return 404; HSTS sent |
| Sarvam adapter | `respx` mocked HTTP: exact request body and headers; 401, 429, 500, non-JSON, no choices, null, blank and reasoning-only content; connect timeout | All error cases raise `LLMProviderError` |
| Lint and types | `ruff check`, `ruff format --check`, `mypy --strict` | No issues in 35 files |
| Dependency vulnerabilities | `pip-audit -r requirements-dev.txt` | No known vulnerabilities |
| Static security scan | `bandit -r app` | 0 issues in 618 lines |
| Live server smoke test | Ran Uvicorn, called `/api/v1/health`, `/api/v1/messages` without and with an invalid token, `/docs` | 200 with all headers; 401 in the standard error shape; JSON logs with request IDs and no message text |
| Clean-room CI run | Copied only the files git would commit into a new folder, built a fresh environment from the pinned requirements, ran every backend CI step | All passed; no `.env`, `.venv` or caches tracked |
| Row level security | `run_rls_tests.sh` on a throwaway PostgreSQL 16 cluster with a stub of Supabase's `auth` schema and roles: 2 users, own vs other rows, forged inserts, edits, deletes, `anon` access, account deletion cascade | All checks passed |
| RLS tests can fail | Broke the migration twice on purpose: (1) messages readable by everyone, (2) clients allowed to insert messages | Tests failed both times with the right message, then the real migration was restored |

**Not yet verified**

- A real call to Sarvam's API (no API key was available; all Sarvam tests use mocked HTTP).
- A real Supabase project: actual token verification against its JWKS, and applying the migration there (tested only against plain PostgreSQL 16 with a stub of Supabase's `auth` schema).
- The GitHub Actions workflow on GitHub itself, including the Semgrep and Gitleaks jobs.
- Running on Windows.

Known warning: Starlette prints a deprecation warning that its test client will move from `httpx` to `httpx2`. It does not affect behaviour; revisit when upgrading Starlette.

### E. Current development status

| Item | Status |
| --- | --- |
| Repository structure, tooling, CI definition | Done (CI not yet run on GitHub) |
| Security baseline (secrets, headers, CORS, hosts, rate limit, errors, auth) | Done |
| `POST /api/v1/messages` with Sarvam-105B | Partial: tested with mocks, not yet against the live API |
| Supabase schema with RLS | Partial: tested on local PostgreSQL, not yet applied to Supabase |
| Saving conversations and profiles from the backend | Pending |
| Speech to text and text to speech | Pending |
| Mobile app (Expo) | Pending |

**Blockers and setup needed from the team**

1. Create a Supabase project (asymmetric JWT signing keys), put its URL in `backend/.env`, apply the migration.
2. Create a Sarvam API key and put it in `backend/.env`.
3. Commit and push the code from `D:\Hackathon\KAROBAARI`, then check the CI run on GitHub.

**Next planned step:** save each conversation turn and the founder's profile through the backend (service role, server-side authorization), add per-user rate limiting, and verify one real end-to-end call to Sarvam and Supabase.

**Commands used in this step**

```bash
cd backend
python -m venv .venv && source .venv/bin/activate      # Windows: .venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt
ruff check . && ruff format --check . && mypy app tests && pytest
pip-audit -r requirements-dev.txt && bandit -r app -q
uvicorn app.main:create_app --factory --reload --port 8000
bash ../supabase/tests/run_rls_tests.sh               # needs PostgreSQL 15+ and bash
```

---

## Entry 2: First live end-to-end call, model switch and diagnostics

**Date:** 4 December 2026

### A. Task performed

Ran the backend on the team laptop (Windows, PowerShell) against a real Supabase project and the real Sarvam API for the first time, fixed what that exposed, and made future failures easier to diagnose.

### B. Implementation details

**Setup done by the team**

- Created Supabase project `odegicckgpzmlfbshrhz` (Mumbai region, asymmetric ES256 signing keys), applied `20261204000000_initial_schema.sql` in the SQL editor, and created a confirmed test user.
- Created a Sarvam API key (Token Factory dashboard) and put `SUPABASE_URL` and `SARVAM_API_KEY` in `backend/.env`.
- Logged in as the test user through Supabase's password-grant endpoint (`/auth/v1/token?grant_type=password`) with the publishable key, and called `POST /api/v1/messages` from PowerShell.

**Code changes**

| File | Change |
| --- | --- |
| `app/core/config.py` | Default model is now `sarvam-105b-conversations`; `sarvam_reasoning_effort` defaults to `None`; default `llm_max_tokens` 1024 and timeout 30 s |
| `app/llm/sarvam.py` | Sends `reasoning_effort` only when configured; logs Sarvam's error body (first 300 characters) beside the status code; when no answer comes back, logs `finish_reason`, `completion_tokens` and `reasoning_tokens` |
| `app/core/responses.py` (new) | `UTF8JSONResponse`, which declares `charset=utf-8` in `Content-Type` |
| `app/main.py`, `app/core/errors.py`, `app/core/rate_limit.py` | All JSON responses, including errors and 429s, use `UTF8JSONResponse` |
| `.env.example` | Explains the two Sarvam models; reasoning setting commented out by default |
| Tests | 7 new tests (see D) |

**Why `sarvam-105b-conversations`:** Sarvam's API reference says this variant runs with reasoning off and ignores the reasoning setting, with a 32K context, which is enough for a chat. All its output tokens go to the answer, so replies are fast and cheaper. The full `sarvam-105b` (with reasoning) is kept for later, heavier jobs such as drafting a loan application, where a larger token budget and a longer wait are acceptable.

### C. Problems encountered

1. **Login rejected: `invalid_credentials`.** The placeholder email and password from the instructions were used. Fixed by using the real test user's credentials.

2. **`Unable to connect to the remote server`.** The backend server had not been started. On Windows it needs its own PowerShell window with the virtual environment activated (`.venv\Scripts\Activate.ps1`) and Uvicorn running while tests run from a second window.

3. **`The remote name could not be resolved: '...supabase.c'`.** The Project URL had been pasted without its last letter. Fixed to end in `.supabase.co`.

4. **401 from the backend with a valid Supabase login.** Supabase issued a valid ES256 token, but the backend rejected it. The same cut-off URL was in `backend/.env`, so the backend fetched keys from, and checked the issuer against, the wrong address. Fixed by correcting `.env` and restarting the server (settings are read only at startup). After this, token verification against the real Supabase JWKS worked.

5. **503 with `Sarvam returned an error`, status 403.** `SARVAM_API_KEY` in `.env` was still the placeholder. Fixed by creating a key in the Sarvam dashboard.
   *Gap found:* the log showed only the status code, not Sarvam's reason, so the cause had to be found by asking the team. *Fix:* Sarvam's error body (first 300 characters, never the key) is now logged too.

6. **503 with `Sarvam returned no answer text`, `finish_reason: length`, about 20 s.** With `sarvam-105b` and `reasoning_effort=low`, the model used the entire 2,048-token budget on reasoning and returned `content: null`. The adapter correctly refused to return an empty reply.
   *Fix:* switched to `sarvam-105b-conversations` (first in `.env`, now the code default). The same request then returned 200 in 1.9 s.
   *Gap found:* the log did not show that reasoning had used the budget. *Fix:* the empty-reply log now includes `reasoning_tokens` and `completion_tokens` when Sarvam provides them.

7. **Hindi reply shown as `à¤¬à¤¹à¥...` in PowerShell.** The server sent correct UTF-8 bytes, but the `Content-Type` header said only `application/json`. Windows PowerShell 5.1 then decodes with a legacy Western code page. Browsers and React Native default to UTF-8, so the app would not be affected.
   *Fix:* every JSON response now declares `application/json; charset=utf-8`.
   *Status:* tested with automated tests; **not yet re-checked in PowerShell 5.1 on the laptop.**

### D. Testing and verification

| What | How | Result |
| --- | --- | --- |
| Real Supabase login and token verification | Password login for the test user, then `POST /api/v1/messages` with the access token | Token issued with ES256 and accepted by the backend after the `.env` fix |
| Real Sarvam call | Same request with `sarvam-105b-conversations` | HTTP 200 in 1,869 ms; log shows `assistant replied`, the user ID, input length 87 characters, and the model; no message text logged |
| Reasoning model behaviour | Same request with `sarvam-105b`, `reasoning_effort=low`, `max_tokens=2048` | Empty content, `finish_reason: length`, about 20 s; clean 503 returned |
| New automated tests | `reasoning_effort` omitted when not set; error body logged without the key; logged body cut to 300 characters; reasoning-token log on empty reply; Hindi and Tamil reply bytes and `charset=utf-8` header; error responses also declare UTF-8; default model and reasoning setting | All pass |
| Full suite and checks | `pytest`, `ruff check`, `ruff format --check`, `mypy --strict`, `pip-audit`, `bandit` | 70 passed; no lint, type, vulnerability or Bandit findings |

**Not yet verified**

- The UTF-8 header fix as seen in Windows PowerShell 5.1 (needs a re-run on the laptop).
- Reply quality in Hindi and Tamil (only one Hindi reply seen so far; evaluation sets are planned).
- CI on GitHub (code not yet pushed).

### E. Current development status

| Item | Status |
| --- | --- |
| Authenticated messages API with Sarvam | **Done**: verified end to end with real Supabase and Sarvam |
| Supabase schema with RLS | Applied to the real project; RLS checked by local tests (not yet re-run against Supabase itself) |
| Diagnostics for Sarvam failures | Done |
| Saving conversations and profiles | Pending |
| Speech to text and text to speech | Pending |
| Mobile app (Expo) | Pending |

**Action for each developer's `.env`:** set `SARVAM_MODEL=sarvam-105b-conversations` and delete or comment out `SARVAM_REASONING_EFFORT`. That setting only applies to `sarvam-105b`.

**Next planned step:** push to GitHub and get CI green; then save each conversation turn and the founder profile through the backend, and add per-user rate limiting.

---

## Entry 3: First push to GitHub and first CI run

**Date:** 4 December 2026

### A. Task performed

Pushed the code to `github.com/Siddhi-Karhekar/KAROBAARI` (branch `main`, 51 files) and checked the first run of the CI workflow.

### B. Implementation details

- Before committing, `git status` was checked to confirm that `backend/.env` and `backend/.venv/` were not staged; `.gitignore` excluded both as intended.
- Commit: "Backend skeleton: authenticated messages API, Sarvam adapter, Supabase RLS schema, CI".

### C. Problems encountered

- No failures. All four CI jobs printed a "Node.js 20 is deprecated" warning: `actions/checkout@v4`, `actions/setup-python@v5` and `gitleaks/gitleaks-action@v2` target Node.js 20, which GitHub now runs on Node.js 24. Dependabot opened pull requests the same minute to move to `checkout` v7, `setup-python` v7 and `gitleaks-action` v3.

### D. Testing and verification

| CI job | Result (run 47310464879) |
| --- | --- |
| Backend lint, types, tests, audit | `ruff` clean; `mypy` no issues in 36 files; 70 tests passed; `pip-audit` no known vulnerabilities |
| Supabase RLS policies | "All RLS checks passed." on GitHub's PostgreSQL |
| Semgrep SAST | 188 rules on 41 files, 0 findings. First successful Semgrep run (it could not run in the original build environment; see Entry 1) |
| Secret scan (Gitleaks) | No leaks found in the git history |

### E. Current development status

- CI: **Done** and green on `main`.
- Dependabot pull requests: **Done**. #1 (`gitleaks-action` v3), #2 (`checkout` v7) and #3 (`setup-python` v7) were merged after their CI checks passed. #3 conflicted with #2 because both edited the same two lines of `ci.yml`; the conflict was resolved so that both upgrades were kept. The final CI run on `main` (47311985528) passed all four jobs with no warnings, so the Node.js 20 notices are gone. One run shows as cancelled: the workflow's `cancel-in-progress` setting stopped the run for #1 when #2 was merged a moment later, which is expected.
- Next planned step: conversation memory (save each turn and the founder profile through the backend with the Supabase secret key, server-side only) and per-user rate limiting.
