# Plumarc

A security-first AI knowledge gateway for companies: role-aware answers with citations, guarded tool access, and evaluation gates before every release.

> **Status:** early development. Sign-in, roles, management screens, file upload with scanning and two-person approval, withdrawal and rollback, hybrid search, cited answers, model routing, an answer cache, company tools over MCP, attack screening and personal-data redaction are built. Everything under [Planned](#planned) is not.

## Services

| Folder | Service | Port |
|---|---|---|
| `frontend/` | Next.js: Auth0 login, session, CSRF protection, token refresh | 3000 (public) |
| `auth/` | FastAPI: verifies tokens, resolves organization, role and allowed actions | 8001 (internal) |
| `backend/` | FastAPI: business API, file processing and search under row-level security | 8000 (internal) |
| `shared/` | Python code used by `auth` and `backend` | |
| `supabase/` | SQL migrations and synthetic seed data | |
| `evaluations/` | Synthetic documents, golden questions and the retrieval and answer evaluations | |
| `infrastructure/` | Docker Compose and Dockerfiles | |

```
browser -> frontend -> backend -> auth -> database
              |           |        |
            Auth0 <- keys |--------+
                       Inngest (runs scanning and indexing)
```

## Setup

You need Node.js 20.9 or later, [uv](https://docs.astral.sh/uv/), an Auth0 account and a Supabase database.

### 1. Auth0

1. **Applications > Create application > Regular Web Application.**
   - Allowed Callback URLs: `http://localhost:3000/auth/callback`
   - Allowed Logout URLs: `http://localhost:3000`
   - Under Advanced > Grant Types, keep **Authorization Code** and **Refresh Token**.
   - Enable **Refresh Token Rotation** with an overlap period of about 30 seconds, and set refresh token expiry.
2. **APIs > Create API.**
   - Identifier: `https://api.plumarc`, signing algorithm **RS256**.
   - Enable **Allow Offline Access** (needed for refresh).
   - Set the access token lifetime short, for example 900 seconds.
   - If sign-in says the application may not access the API, allow it in the API's application access settings.
3. **Authentication:** keep the database connection for email sign-in and enable Google. Use your own Google credentials outside testing.

### 2. Database

Use a non-production database. In the Supabase SQL editor, as the database owner:

1. Run each file in [supabase/migrations](supabase/migrations) once, in name order, then optionally [seed.sql](supabase/seed.sql) for demo data.
2. Give the three service roles their own passwords (letters and digits avoid URL escaping):

   ```sql
   alter role plumarc_api    login password 'CHOOSE-A-PASSWORD';
   alter role plumarc_auth   login password 'CHOOSE-ANOTHER';
   alter role plumarc_worker login password 'CHOOSE-A-THIRD';
   ```

   `backend/.env.local` needs `WORKER_DATABASE_URL` (the `plumarc_worker` login) and `INNGEST_DEV=1` for local work.

3. Do not expose the database port to the internet. An SSH tunnel works: `ssh -L 5432:localhost:5432 you@your-server`. Through Supabase's connection pooler, the user name takes the form `plumarc_api.<tenant-id>`.

### 3. Environment files

Copy each example and fill it in:

```bash
cp frontend/.env.example frontend/.env.local
cp auth/.env.example     auth/.env.local
cp backend/.env.example  backend/.env.local
```

### 4. Run

Install once, then start everything (including the Inngest dev server on port 8288):

```bash
cd frontend && npm install && cd ..
npm run dev
```

Open http://localhost:3000. The first question also needs the injection classifier (about 740 MB) and a reranker; running `security_eval.py` and `retrieval_eval.py` once downloads them ahead of time. Plan for about 1.3 GB of memory for the models. The first upload or search downloads the embedding model (about 70 MB) into `backend/.models`.

Check the database logins and tenant isolation:

```bash
cd auth       && uv run python scripts/check_db.py
cd ../backend && uv run python ../auth/scripts/check_db.py
uv run python ../auth/scripts/check_db.py WORKER_DATABASE_URL
uv run python scripts/check_isolation.py      # needs seed.sql; changes nothing
```

### 5. Make yourself the platform admin

Sign in once. The page shows your Auth0 user ID (if you already belong to an organization, look in `plumarc.users`). Run this in the SQL editor with your ID:

```sql
insert into plumarc.users (auth0_sub, display_name, is_platform_admin)
values ('PASTE-USER-ID', 'Your name', true)
on conflict (auth0_sub) do update set is_platform_admin = true;
```

Reload and open **Manage**. Everything else happens there.

| Who | Can |
|---|---|
| Platform admin | Create and delete organizations; manage people and documents in all of them |
| Organization admin | Manage people and documents in their own organization |
| Everyone else | See the documents shared with their role |

To add someone, they sign in once and send you the user ID shown on their home page. Each person belongs to one organization.

### 6. Turn on answers (optional)

Search works without any key. For written answers on **Ask**, create a free API key at [Groq](https://console.groq.com/keys) and add it to `backend/.env.local`:

```
LLM_API_KEY=your-key
```

**Local model (Ollama).** Install [Ollama](https://ollama.com), pull a model, and name it in `backend/.env.local`:

```
OLLAMA_MODEL=qwen3.5:4b
```

It needs no key and is tried first. With no keys set, questions and passages stay on your machine; any key you set receives them when the local model fails or takes more than 38 seconds. Only local models are accepted, not `cloud` tags. With `qwen3.5:4b` on a 4 GB GTX 1650, answers took 5 to 24 seconds, and the largest English prompt used about 2,600 of the default 4,096 tokens; raise Ollama's context length if your documents need more. When the best matching passage is `restricted`, only the local model is used and may read it; if it fails, no hosted provider is tried. From Docker, set `OLLAMA_URL=http://host.docker.internal:11434/v1`.

**Hosted fallbacks.** They are tried in this order when the one before fails, for example on a rate limit:

| Order | Setting | Key from | Cost and catch |
|---|---|---|---|
| 1 | `LLM_API_KEY` | [Groq](https://console.groq.com/keys) | Free; per-minute and daily limits |
| 2 | `GEMINI_API_KEY` | [Google AI Studio](https://aistudio.google.com/apikey) | Free tier; Google may use prompts to improve its products, and people may read them ([terms](https://ai.google.dev/gemini-api/terms)) |
| 3 | `OPENROUTER_API_KEY` | [OpenRouter](https://openrouter.ai/settings/keys) | Free; about 50 requests a day without bought credits; the model host may keep prompts; free models change often |
| 4 | `NVIDIA_API_KEY` | [NVIDIA API Catalog](https://build.nvidia.com) | Free for testing only, not production; prompts are logged and may be used to improve NVIDIA models; no personal or confidential data ([terms](https://assets.ngc.nvidia.com/products/api-catalog/legal/NVIDIA%20API%20Trial%20Terms%20of%20Service.pdf)) |
| 5 | `HF_API_KEY` | [Hugging Face token](https://huggingface.co/settings/tokens) with "Make calls to Inference Providers" | **Not free on a free account**: needs PRO (includes $2 a month) or bought credits ([pricing](https://huggingface.co/docs/inference-providers/pricing)) |

Restart the app, then test every key with one made-up question (from `backend/`):

```bash
uv run python -m app.check_models
```

Questions and the matching passages are sent to whichever provider replies, so **use made-up data only**. Passages from `restricted` documents are not sent to a hosted provider unless `LLM_ALLOW_RESTRICTED=1`. `LLM_BASE_URL` and `LLM_MODEL` can point the first slot at any OpenAI-compatible provider that supports JSON schema output. `GEMINI_MODEL`, `OPENROUTER_MODEL`, `NVIDIA_MODEL` and `HF_MODEL` change the fallback models; keep an OpenRouter model ending in `:free`. No further provider is tried after 40 seconds.

**Routing.** Most questions use the standard model of each provider. A question that compares documents, or asks several things across them, uses a stronger one first (`openai/gpt-oss-120b` on Groq, `gemini-3.8-flash` on Gemini). A model that is rate limited, or fails three times in a row, is left alone for a while. Daily limits (`LLM_DAILY_LIMIT`, `OPENROUTER_DAILY_LIMIT`) are counted in memory and reset when the backend restarts.

**Answer cache.** A verified answer is reused for 24 hours when someone with exactly the same document access asks the same words; capitals, punctuation, articles and plural endings are ignored. Rephrasings are not matched, because look-alike questions can have opposite answers ([measurement](evaluations/results/cache.md)). Answers that are restricted, hold personal data, or concern "my" records or a point in time are never stored.

### 7. Add a file

1. Open a document under **Manage** and upload a PDF, Word, text or Markdown file (10 MB at most).
2. It is scanned, then waits for review. The reviewer sees a trust score and anything suspicious, and ticks a box to approve a flagged file. **A second admin** must approve it: the uploader cannot. For example, upload as the platform admin and approve as an organization admin with another account.
3. Once indexed, people whose role can open the document can find it under **Search** and **Ask**.
4. **Withdraw** takes a version out of search at once. **Roll back to this version** on a replaced file publishes it again and withdraws newer ones. A withdrawn file returns only through another review.

The scan cannot tell whether a statement is true. Read a file before you approve it.

Usage of the language models is recorded without any text. To see it, in the Supabase SQL editor:

```sql
select provider, model, count(*) as requests, count(*) filter (where not succeeded) as failed,
       sum(prompt_tokens) as prompt_tokens, sum(completion_tokens) as completion_tokens
from plumarc.model_calls
group by 1, 2 order by 3 desc;
```

### 8. Company tools (optional)

The tools read made-up records. In the Supabase SQL editor, after the migrations and after your people exist, run [simulated_records.sql](supabase/simulated_records.sql). Run it again after adding people. Then set each person's manager under **Manage > People**.

On **Ask**, for example:

| Who | Try |
|---|---|
| Staff | What is my leave balance? |
| Staff | Apply for leave from 2027-03-01 to 2027-03-03 |
| Manager | Show my team attendance |
| Customer | Where is my order? |
| Anyone | Create a ticket about my broken badge |

A change happens only after you press **Confirm**. A leave request then waits for a manager, whose decision is not built yet. Records answer without any language model, and each person sees only their own.

The same tools are served over the [Model Context Protocol](https://modelcontextprotocol.io) at `http://localhost:8000/mcp` (streamable HTTP). Each request needs `Authorization: Bearer <that user's Auth0 access token>`. The website does not hand out tokens, so an outside client needs its own Auth0 sign-in. An outside client can only propose changes; confirm them on **Ask**.

## Tests

| Where | Command |
|---|---|
| `frontend/` | `npm test`, `npm run lint`, `npm run typecheck`, `npm run build` |
| `auth/`, `backend/` | `uv run pytest`, `uv run ruff check . ../shared` |

Database tests start a temporary PostgreSQL by themselves. No Docker or Supabase needed.

### Evaluations

From `backend/`:

```bash
uv run python ../evaluations/retrieval_eval.py       # search quality, no key needed
uv run python ../evaluations/security_eval.py        # attack and personal data detection
uv run python ../evaluations/poisoning_eval.py       # file scan on poisoned and clean documents
uv run python ../evaluations/cache_eval.py           # how the answer cache matches questions
uv run python ../evaluations/answer_eval.py          # demo scenarios D1, D2, D6, D8; needs a model key
uv run python ../evaluations/answer_eval.py --all    # every golden question, slowly
```

Measured results: [evaluations/results/retrieval.md](evaluations/results/retrieval.md).

## Containers

```bash
docker compose -f infrastructure/docker-compose.yml up --build
```

Only the frontend is published, on `127.0.0.1:3000`. Set `INNGEST_EVENT_KEY` and `INNGEST_SIGNING_KEY` (hex) in `backend/.env.local`; never publish the Inngest port. Inside containers, `DATABASE_URL` cannot use `localhost`. In production set `APP_BASE_URL` to the public HTTPS address and add it to the Auth0 URLs.

## Security model

- Tokens stay on the server; the browser holds an encrypted, HTTP-only cookie.
- Requests that change state need a CSRF token and a matching origin. Logout is `POST` only.
- Sessions end after 30 minutes idle or 8 hours. Access tokens refresh automatically.
- Roles come from the database, not from the token.
- Row-level security filters data; services refuse database roles that could bypass it.
- Any failure in an access check denies the request.
- Uploaded files are checked by content, size and page limits, scanned for planted instructions, hidden text and personal data, and are searchable only after a second admin approves them. The scan misses some attacks ([results](evaluations/results/poisoning.md)).
- The database removes forbidden passages before search ranks them. Search text stays out of URLs.
- Every question is screened for prompt injection and jailbreaks before retrieval. This is an extra layer with known misses ([results](evaluations/results/security.md)); permissions never depend on it.
- Tools check the role, take identity only from the session and read only the caller's rows. Changes need the person's confirmation and run once.
- A stored answer is served only to someone with identical access, and the database hides it from anyone who cannot read every passage it cites. Withdrawing or replacing a document deletes it.
- Personal data is replaced with placeholders before text goes to the model, and restored for the reader. Application log messages are scrubbed.
- An answer is shown only if every sentence quotes a retrieved passage word for word, its figures appear in that quote, and a relevance check passes. Otherwise it abstains. These checks reduce wrong answers; they cannot prove a sentence follows from its quote.

Use synthetic data only.

## Planned

Rate limiting, manager approvals and an audit log, a usage screen, tracing, and evaluation release gates.

## Credits

UI components adapted from [beUI](https://beui.dev) (stateful button) and [ReUI](https://reui.io) (badge, alert, frame), both MIT. Design pass with unslop by [@heydamir](https://x.com/heydamir).

## Documentation

| Document | Contents |
|---|---|
| [Project info](docs/INFO.md) | Overview, demo scenarios, limits, glossary |
| [PRD](docs/PRD.md) | Problem, users, scope, success metrics |
| [Requirements](docs/REQUIREMENTS.md) | Functional, non-functional, permissions, evaluation set |
| [Specification](docs/SPEC.md) | Architecture, data model, pipelines, APIs |
| [Tech stack](docs/TECH_STACK.md) | Technologies, status, costs, risks |
| [Roadmap](docs/ROADMAP.md) | 20 steps over 12 weeks |
| [Supabase on the VPS](docs/SUPABASE_SETUP.md) | Server layout, security, database setup, backups |
