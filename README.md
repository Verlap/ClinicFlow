# ClinicFlow

**English** | [Español](README.es.md)

Medical appointment scheduling and provider availability. A portfolio monorepo with a FastAPI backend organized with Domain-Driven Design (bounded contexts) and a React frontend built with accessibility as a first-class concern. The user interface is in Spanish.

## Live demo

| | Link |
|---|---|
| App | <https://clinic-flow-seven-jade.vercel.app> |
| API (Swagger) | <https://clinicflow-production-3dcf3543.up.railway.app/docs> |
| Service status | <https://clinicflow-production-3dcf3543.up.railway.app/api/v1/health?db=true> |

> **Do not enter real data.** This is a public demo without authentication: anyone can read, create and change appointments. Use made-up names and emails. Requests are limited per IP address (60 reads and 10 writes per minute). Authentication is on the [roadmap](docs/00-roadmap.md).

> **Slow first load.** The backend runs on Railway's free plan and sleeps when nobody uses it. The first request after a quiet period may take a while or fail while the service wakes up. The app tells the user about the wait ("Conectando con el servidor...") and, if the request fails, offers "Reintentar" (retry). See [Free plan notes](#free-plan-notes).

## Screenshots

**Appointment schedule** (`/appointments`), with filters and the paginated table.

![Appointment schedule with filters by status, provider and dates](docs/images/agenda.png)

**New appointment** (`/appointments/new`), with the free slots for the selected provider and date.

![New appointment form with the free slots as radio buttons](docs/images/nueva-cita.png)

**Appointment detail** (`/appointments/{id}`), with status changes and rescheduling.

![Appointment detail with the status and rescheduling actions](docs/images/detalle-cita.png)

**New provider** (`/providers/new`), with the weekly schedule editor.

![New provider form with the weekly schedule editor](docs/images/alta-profesional.png)

**API documentation** (`/docs`).

![API Swagger with the providers and appointments endpoints](docs/images/swagger.png)

## Architecture

```mermaid
flowchart LR
  user([Browser])

  subgraph vercel [Vercel Hobby]
    spa[React + Vite SPA]
  end

  subgraph railway [Railway Free]
    subgraph api [FastAPI]
      direction TB
      providers[providers context]
      scheduling[scheduling context]
      scheduling -- ProviderGateway --> providers
      providers -- BusySlotsReader --> scheduling
    end
  end

  subgraph supabase [Supabase Free]
    db[(PostgreSQL 16)]
  end

  user --> spa
  spa -- "HTTPS /api/v1 (REST + JSON)" --> api
  api -- "asyncpg (Session pooler)" --> db
```

- The frontend is static and talks only to FastAPI. It does not use the Supabase API.
- Each backend context has four layers (`domain`, `application`, `infrastructure`, `presentation`). Contexts communicate only through IDs and ports, never by importing the other context's entities or ORM models.
- PostgreSQL prevents overlapping appointments with an exclusion constraint, including under concurrent requests.

## Technical decisions

The ADRs are written in Spanish.

| ADR | Decision |
|---|---|
| [0001](docs/adr/0001-estilos-con-tailwind.md) | Frontend styling with Tailwind CSS 4, no component libraries |
| [0002](docs/adr/0002-driver-asyncpg.md) | asyncpg PostgreSQL driver instead of psycopg 3, so it works the same on Windows |
| [0003](docs/adr/0003-ddd-por-contextos.md) | Backend with DDD by bounded contexts, communicating through ports |
| [0004](docs/adr/0004-restriccion-de-exclusion-anti-solapamiento.md) | PostgreSQL exclusion constraint against overlapping appointments |
| [0005](docs/adr/0005-sistema-liveregion.md) | Centralized `LiveRegion` system for accessible announcements |
| [0006](docs/adr/0006-despliegue-gratuito.md) | Free deployment with Supabase, Railway and Vercel |

## What it does

### Frontend

| Route | Screen |
|---|---|
| `/appointments` | Schedule: filters by status, provider and date range (kept in the URL), paginated table with times in the provider's time zone |
| `/appointments/new` | New appointment: provider → date → free slot → patient details |
| `/appointments/{id}` | Detail: change the status (only the transitions the backend allows) and reschedule by picking another slot |
| `/providers` | Providers: list with each weekly schedule, with an option to include inactive ones |
| `/providers/new` | New provider with a weekly schedule editor (blocks per day, no overlaps) |

API errors are handled in a single place: `409` (slot taken) refreshes the slots and keeps focus in the form, `422` marks each field with `aria-invalid` and moves focus to the first one, and `404` and network errors are announced and shown with a retry option.

### Backend

- **`providers`**: register providers with a specialty, time zone and weekly schedule (blocks per day with a slot length), activate and deactivate them, and compute a day's free slots in the provider's time zone, including daylight saving time changes.
- **`scheduling`**: book, reschedule and change the status of appointments (`scheduled` → `confirmed` → `completed`, with `cancelled` and `no_show` from the active states), validating working hours, active provider, past dates and a required time zone.
- **No overlaps**: besides the check in the use case, a PostgreSQL exclusion constraint ensures that two concurrent requests for the same slot produce one appointment and one `409 slot_overlap` ([ADR 0004](docs/adr/0004-restriccion-de-exclusion-anti-solapamiento.md)).

| Method and route (`/api/v1`) | Description |
|---|---|
| `GET /health` | Service status; with `?db=true` it also checks the database |
| `GET /providers`, `POST /providers` | List and register providers |
| `GET /providers/{id}` | Provider detail |
| `PUT /providers/{id}/schedule` | Replace the weekly schedule |
| `PATCH /providers/{id}/status` | Activate or deactivate |
| `GET /providers/{id}/availability?date=YYYY-MM-DD` | Free slots for a day |
| `GET /appointments`, `POST /appointments` | List (filters and pagination) and book appointments |
| `GET /appointments/{id}` | Appointment detail |
| `PATCH /appointments/{id}/reschedule` | Reschedule |
| `PATCH /appointments/{id}/status` | Change the status |

Every error response follows the `{"error": {"code", "message", "details"}}` format from [`docs/04-api-contract.md`](docs/04-api-contract.md).

## Accessibility

Every screen reader announcement goes through a single `LiveRegion` system (`useAnnouncer`), with two regions (`polite` and `assertive`) mounted from the first render ([ADR 0005](docs/adr/0005-sistema-liveregion.md)). It covers three scenarios:

- **Page changes:** updates `document.title`, announces "Navegaste a ..." ("You navigated to ...") and moves focus to the new page's `<h1>`. It does not announce the initial load or query string changes.
- **Loading:** `useLoadingAnnouncement` only announces loads that take longer than 400 ms. If the backend takes more than 3 s to respond (cold start), this is announced and a notice is shown once per session.
- **Important notifications:** successes go to `polite` (for example, "Cita creada para Ana Pérez el miércoles 2 de diciembre a las 10:00") and errors that block the task go to `assertive` (for example, "Ese horario ya no está disponible. Elige otro hueco."). If an action announces something right before redirecting, that message is read before the navigation announcement. Background refetches announce nothing, so they don't drown out the announcement of the action that triggered them.

The layout includes a skip link, landmarks and `aria-current` in the navigation. Forms have a visible `<label>` on every control, errors linked with `aria-describedby` and focus on the first invalid field. Free slots are a radio button group navigable with the arrow keys. The tests run axe on every page, both loaded and with form errors.

## Stack

### Backend (`backend/`)
- Python 3.12, managed with [`uv`](https://docs.astral.sh/uv/) (`pyproject.toml` + `uv.lock`).
- FastAPI, Pydantic v2 and `pydantic-settings` (configuration from environment variables).
- SQLAlchemy 2 (async) with `asyncpg` (works the same on Windows, Linux and macOS, see [ADR 0002](docs/adr/0002-driver-asyncpg.md)), a Unit of Work per request and migrations with Alembic.
- Tests: pytest, `pytest-asyncio` (`asyncio_mode = "auto"`), `pytest-cov`, `httpx` with `ASGITransport`.
- Quality: ruff (lint and format) and mypy in `strict` mode with the Pydantic plugin.

### Frontend (`frontend/`)
- React 19, TypeScript 6 (`strict`, `noUncheckedIndexedAccess`, `exactOptionalPropertyTypes`) and Vite 8.
- React Router 8, TanStack Query 5 and API types generated from the OpenAPI schema with `openapi-typescript` (`bun run gen:api`).
- React Hook Form and Zod for forms and client-side validation.
- Tailwind CSS 4 ([ADR 0001](docs/adr/0001-estilos-con-tailwind.md)).
- [Bun](https://bun.sh/) as package manager and script runner (`bun.lock`); Node.js LTS as the runtime for Vite, Vitest and tsc.
- Tests: Vitest 5 (`jsdom` environment), React Testing Library, `@testing-library/user-event`, `@testing-library/jest-dom`, `vitest-axe` and MSW to mock the API.
- Quality: ESLint 9 (flat config) with type-aware `typescript-eslint`, `eslint-plugin-jsx-a11y` (`strict` config), `react-hooks`, `react-refresh`, and Prettier.
- TypeScript stays on 6.0 because `typescript-eslint` doesn't support 6.1+ yet; ESLint stays on 9 because `eslint-plugin-jsx-a11y` declares support up to that version.

### Infrastructure
- PostgreSQL 16 in Docker for development (`docker-compose.yml`), with a script in `docker/postgres-init/` that creates the `clinicflow_test` database.
- GitHub Actions (`.github/workflows/ci.yml`) with two parallel jobs, backend (with a PostgreSQL 16 service) and frontend.
- Production: Supabase Free (PostgreSQL), Railway Free (backend) and Vercel Hobby (frontend), see [ADR 0006](docs/adr/0006-despliegue-gratuito.md).

## Structure

```text
backend/
  app/
    main.py                 # create_app(), CORS and routers
    shared/                 # shared kernel: config.py, domain/, application/, infrastructure/, presentation/
    contexts/
      scheduling/           # domain/, application/, infrastructure/, presentation/
      providers/            # domain/, application/, infrastructure/, presentation/
    scripts/seed.py         # demo data (idempotent)
  alembic/versions/         # schema migrations
  tests/
    unit/                   # no database
    integration/            # real PostgreSQL (TEST_DATABASE_URL)
frontend/
  src/
    app/                    # App, providers, router and layout (skip link, nav, 404)
    shared/
      a11y/                 # LiveRegion system: provider, useAnnouncer, RouteAnnouncer, loading
      api/                  # apiFetch, ApiError, generated types, cold start notice, QueryClient
      ui/                   # reusable UI components (accessible fields, buttons, pagination)
      lib/                  # time zone aware dates, pagination, form helpers
    modules/
      appointments/         # api.ts (hooks), pages/, components/ (SlotPicker, filters, table...), schemas.ts
      providers/            # api.ts (hooks), pages/, components/ (WeeklyScheduleEditor, table), schemas.ts
    test/                   # setup (jest-dom, axe, MSW), MSW handlers and render helpers
docs/                       # roadmap, architecture, DDD, frontend and API contract
  adr/                      # architecture decision records
  images/                   # README screenshots
docker/postgres-init/       # local PostgreSQL init
```

## Running it locally

Requirements: `uv`, Bun, Node.js LTS and Docker. On WSL 2, Docker Desktop needs the integration with the distro turned on (Settings → Resources → WSL Integration).

```bash
# Database (from the repo root)
docker compose up -d db                 # PostgreSQL 16 on :5432 with the clinicflow and clinicflow_test databases

# Backend (from backend/)
cp .env.example .env
uv sync
uv run alembic upgrade head             # creates the schema
uv run python -m app.scripts.seed       # 5 providers and appointments for the next few days
uv run uvicorn app.main:app --reload    # http://localhost:8000/docs

# Frontend (from frontend/)
cp .env.example .env
bun install                             # the first time and after changes to package.json
bun run dev                             # http://localhost:5173
```

With the seed loaded, the frontend shows the schedule for the next few days. From there you can book, confirm, reschedule or cancel appointments and register providers.

Quick check:

```bash
curl "http://localhost:8000/api/v1/health?db=true"
# {"status":"ok","version":"0.1.0","environment":"local","database":"ok"}

curl http://localhost:8000/api/v1/providers            # providers from the seed
curl "http://localhost:8000/api/v1/appointments?limit=5"
```

At `http://localhost:8000/docs` (Swagger) you can try every endpoint with examples.

### Environment variables

| File | Variables |
|---|---|
| `backend/.env.example` | `APP_ENV`, `API_V1_PREFIX`, `DATABASE_URL`, `TEST_DATABASE_URL`, `DB_DISABLE_PREPARED_STATEMENTS`, `CORS_ORIGINS` (JSON list), `DEFAULT_TIMEZONE`, `RATE_LIMIT_READS_PER_MINUTE`, `RATE_LIMIT_WRITES_PER_MINUTE` |
| `frontend/.env.example` | `VITE_API_URL` |

With `APP_ENV=production` the backend refuses to start if `DATABASE_URL` is missing.

## Tests and checks

```bash
# Backend (from backend/)
uv run pytest                                   # all of them (integration needs `docker compose up -d db`)
uv run pytest tests/unit                        # unit tests only, no database
uv run pytest --cov=app --cov-report=term-missing
uv run ruff check . && uv run ruff format --check .
uv run mypy app

# Frontend (from frontend/)
bun run lint
bun run typecheck        # tsc -b: checks the app, the tests and vite.config.ts
bun run test:run         # Vitest; don't use `bun test` (that's a different test runner)
bun run build
bun run format:check
```

Without `TEST_DATABASE_URL` the integration tests are skipped with an explicit reason.

CI runs ruff, mypy, `alembic upgrade head` and pytest with coverage (unit and integration against PostgreSQL) on the backend, and lint, typecheck, tests and build on the frontend.

## Deployment

| Piece | Service | Configuration |
|---|---|---|
| Database | Supabase Free | Session pooler (IPv4, port `5432`), URL `postgresql+asyncpg://...` |
| Backend | Railway Free | Root Directory `/backend`, build with Railpack and `uv`, start command `alembic upgrade head && uvicorn ...`, healthcheck `/api/v1/health` |
| Frontend | Vercel Hobby | Root Directory `frontend`, `bun run build`, output `dist`, `VITE_API_URL` pointing to Railway |

Every backend deploy applies pending migrations before accepting traffic. The full steps and each service's variables are in [`docs/01-architecture-and-deployment.md`](docs/01-architecture-and-deployment.md#despliegue-gratuito) (in Spanish).

### Free plan notes

- **Cold start (Railway):** the service sleeps after a few minutes without traffic and wakes up with the next request, which takes longer (about 8 to 9 s in testing) and may return `502`. The frontend shows "Conectando con el servidor. La primera carga puede tardar hasta un minuto." ("Connecting to the server. The first load may take up to a minute.") if a request takes longer than 3 s, and lets the user retry if it fails.
- **Monthly credit (Railway):** the Free plan includes USD 1 of usage per month, which doesn't roll over. The demo fits within that credit because the service sleeps. If it ran out, the backend would stay stopped until the next cycle.
- **Inactivity pause (Supabase):** Free projects are paused after a period without activity and are reactivated from the dashboard. Migrations and the seed are reproducible and idempotent.
- **Data security (Supabase):** the tables have RLS enabled with no policies, so Supabase's automatic API can't read or write them. Only the backend accesses the database, as the owner of the tables.

## How it was built

The project was built in phases (see [`docs/00-roadmap.md`](docs/00-roadmap.md)), each with its own branch, PR and green CI.

| Phase | Content | Status |
|---|---|---|
| 0 | Monorepo skeleton, tooling and CI | Done |
| 1 | `scheduling` domain | Done |
| 2 | `providers` context | Done |
| 3 | Persistence (PostgreSQL + Alembic) and REST API | Done |
| 4 | Frontend foundation and `LiveRegion` system | Done |
| 5 | Appointment and provider flows in the frontend | Done |
| 6 | Deployment and polish | Done |

## Documentation

The documents in `docs/` are written in Spanish.

| Document | Content |
|---|---|
| [`docs/00-roadmap.md`](docs/00-roadmap.md) | Phases and acceptance criteria |
| [`docs/01-architecture-and-deployment.md`](docs/01-architecture-and-deployment.md) | Monorepo, tooling, deployment and CI |
| [`docs/02-backend-ddd.md`](docs/02-backend-ddd.md) | Backend DDD architecture |
| [`docs/03-frontend-live-region-and-tests.md`](docs/03-frontend-live-region-and-tests.md) | Frontend, `LiveRegion` system and tests |
| [`docs/04-api-contract.md`](docs/04-api-contract.md) | REST contract |
| [`docs/adr/`](docs/adr/) | Architecture decision records (ADR 0001 to 0006) |
