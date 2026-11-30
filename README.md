# ClinicFlow

Agenda de citas médicas y disponibilidad de profesionales. Monorepo de portafolio con backend en FastAPI organizado con Domain-Driven Design (bounded contexts) y frontend en React con accesibilidad de primer nivel.

## Estado

El proyecto se construye por fases (ver [`docs/00-roadmap.md`](docs/00-roadmap.md)).

| Fase | Contenido | Estado |
|---|---|---|
| 0 | Esqueleto del monorepo, tooling y CI | Completada |
| 1 | Dominio `scheduling` | Completada |
| 2 | Contexto `providers` | Completada |
| 3 | Persistencia (PostgreSQL + Alembic) y API REST | Completada |
| 4 | Frontend base y sistema `LiveRegion` | Pendiente |
| 5 | Flujos de citas y profesionales en el frontend | Pendiente |
| 6 | Despliegue y pulido | Pendiente |

Hoy el backend expone la API REST completa de [`docs/04-api-contract.md`](docs/04-api-contract.md) sobre PostgreSQL, y el frontend es todavía un shell mínimo con una prueba de accesibilidad.

### Qué hace el backend

- **`providers`**: alta de profesionales con especialidad, zona horaria y horario semanal (bloques por día con duración de hueco), activación y desactivación, y cálculo de huecos disponibles de un día en la zona del profesional.
- **`scheduling`**: agendar, reprogramar y cambiar el estado de citas (`scheduled` → `confirmed` → `completed`, con `cancelled` y `no_show` desde los estados activos), con validación de horario laboral, profesional activo, fechas en el pasado y zona horaria obligatoria.
- **Anti-solapamiento**: además de la validación en el caso de uso, una restricción de exclusión de PostgreSQL garantiza que dos peticiones concurrentes por el mismo hueco produzcan una cita y un `409 slot_overlap`.
- Los contextos se comunican solo por IDs y puertos (`ProviderGateway`, `BusySlotsReader`); ninguno importa entidades ni modelos ORM del otro.

| Método y ruta (`/api/v1`) | Descripción |
|---|---|
| `GET /health` | Estado del servicio; con `?db=true` comprueba la base de datos |
| `GET /providers`, `POST /providers` | Listar y registrar profesionales |
| `GET /providers/{id}` | Detalle de un profesional |
| `PUT /providers/{id}/schedule` | Reemplazar el horario semanal |
| `PATCH /providers/{id}/status` | Activar o desactivar |
| `GET /providers/{id}/availability?date=YYYY-MM-DD` | Huecos disponibles de un día |
| `GET /appointments`, `POST /appointments` | Listar (filtros y paginación) y agendar citas |
| `GET /appointments/{id}` | Detalle de una cita |
| `PATCH /appointments/{id}/reschedule` | Reprogramar |
| `PATCH /appointments/{id}/status` | Cambiar estado |

Todas las respuestas de error siguen el formato `{"error": {"code", "message", "details"}}` del contrato.

## Stack actual

### Backend (`backend/`)
- Python 3.12, gestionado con [`uv`](https://docs.astral.sh/uv/) (`pyproject.toml` + `uv.lock`).
- FastAPI, Pydantic v2 y `pydantic-settings` (configuración por variables de entorno).
- SQLAlchemy 2 (async) con `psycopg` 3, Unit of Work por petición y migraciones con Alembic.
- Pruebas: pytest, `pytest-asyncio` (`asyncio_mode = "auto"`), `pytest-cov`, `httpx` con `ASGITransport`.
- Calidad: ruff (lint y formato) y mypy en modo `strict` con el plugin de Pydantic.

### Frontend (`frontend/`)
- React 19, TypeScript 6 (`strict`, `noUncheckedIndexedAccess`, `exactOptionalPropertyTypes`) y Vite 8.
- [Bun](https://bun.sh/) como gestor de paquetes y ejecutor de scripts (`bun.lock`); Node.js LTS como runtime de Vite, Vitest y tsc.
- Pruebas: Vitest 5 (entorno `jsdom`), React Testing Library, `@testing-library/user-event`, `@testing-library/jest-dom` y `vitest-axe`.
- Calidad: ESLint 9 (flat config) con `typescript-eslint` type-aware, `eslint-plugin-jsx-a11y` (config `strict`), `react-hooks`, `react-refresh`, y Prettier.
- TypeScript se mantiene en 6.0 porque `typescript-eslint` aún no soporta 6.1+; ESLint en 9 porque `eslint-plugin-jsx-a11y` declara soporte hasta esa versión.

### Infraestructura
- PostgreSQL 16 en Docker para desarrollo (`docker-compose.yml`), con un script en `docker/postgres-init/` que crea la base `clinicflow_test`.
- GitHub Actions (`.github/workflows/ci.yml`) con dos jobs en paralelo, backend (con un servicio PostgreSQL 16) y frontend.
- Despliegue previsto (Fase 6): Supabase Free, Render Free y Vercel Hobby o Cloudflare Pages.

## Estructura

```text
backend/
  app/
    main.py                 # create_app(), CORS y routers
    shared/                 # kernel compartido: config.py, domain/, application/, infrastructure/, presentation/
    contexts/
      scheduling/           # domain/, application/, infrastructure/, presentation/
      providers/            # domain/, application/, infrastructure/, presentation/
    scripts/seed.py         # datos de demostración (idempotente)
  alembic/versions/         # migraciones del esquema
  tests/
    unit/                   # sin base de datos
    integration/            # PostgreSQL real (TEST_DATABASE_URL)
frontend/
  src/
    app/                    # App y, más adelante, router y layout
    test/setup.ts           # matchers de jest-dom y vitest-axe
docker/postgres-init/       # init de PostgreSQL local
docs/                       # roadmap, arquitectura, DDD, frontend y contrato de la API
```

## Cómo correrlo localmente

Requisitos: `uv`, Bun, Node.js LTS y Docker. En WSL 2, Docker Desktop debe tener activada la integración con la distro (Settings → Resources → WSL Integration).

```bash
# Base de datos (desde la raíz)
docker compose up -d db                 # PostgreSQL 16 en :5432 con las bases clinicflow y clinicflow_test

# Backend (desde backend/)
cp .env.example .env
uv sync
uv run alembic upgrade head             # crea el esquema
uv run python -m app.scripts.seed       # 5 profesionales y citas de los próximos días
uv run uvicorn app.main:app --reload    # http://localhost:8000/docs

# Frontend (desde frontend/)
cp .env.example .env
bun install                             # solo la primera vez
bun run dev                             # http://localhost:5173
```

Comprobación rápida:

```bash
curl "http://localhost:8000/api/v1/health?db=true"
# {"status":"ok","version":"0.1.0","environment":"local","database":"ok"}

curl http://localhost:8000/api/v1/providers            # profesionales del seed
curl "http://localhost:8000/api/v1/appointments?limit=5"
```

En `http://localhost:8000/docs` (Swagger) se pueden probar todos los endpoints con ejemplos.

### Variables de entorno

| Archivo | Variables |
|---|---|
| `backend/.env.example` | `APP_ENV`, `API_V1_PREFIX`, `DATABASE_URL`, `TEST_DATABASE_URL`, `DB_DISABLE_PREPARED_STATEMENTS`, `CORS_ORIGINS` (lista JSON), `DEFAULT_TIMEZONE` |
| `frontend/.env.example` | `VITE_API_URL` |

Con `APP_ENV=production` el backend se niega a arrancar si falta `DATABASE_URL`.

## Pruebas y verificación

```bash
# Backend (desde backend/)
uv run pytest                                   # todas (integración requiere `docker compose up -d db`)
uv run pytest tests/unit                        # solo unitarias, sin base de datos
uv run pytest --cov=app --cov-report=term-missing
uv run ruff check . && uv run ruff format --check .
uv run mypy app

# Frontend (desde frontend/)
bun run lint
bun run typecheck        # tsc -b: revisa app, pruebas y vite.config.ts
bun run test:run         # Vitest; no usar `bun test` (es otro test runner)
bun run build
bun run format:check
```

Sin `TEST_DATABASE_URL` las pruebas de integración se omiten con un motivo explícito.

El CI ejecuta ruff, mypy, `alembic upgrade head` y pytest con cobertura (unitarias e integración contra PostgreSQL) en el backend, y lint, typecheck, pruebas y build en el frontend.

## Documentación

| Documento | Contenido |
|---|---|
| [`docs/00-roadmap.md`](docs/00-roadmap.md) | Fases y criterios de aceptación |
| [`docs/01-architecture-and-deployment.md`](docs/01-architecture-and-deployment.md) | Monorepo, herramientas, despliegue y CI |
| [`docs/02-backend-ddd.md`](docs/02-backend-ddd.md) | Arquitectura DDD del backend |
| [`docs/03-frontend-live-region-and-tests.md`](docs/03-frontend-live-region-and-tests.md) | Frontend, sistema `LiveRegion` y pruebas |
| [`docs/04-api-contract.md`](docs/04-api-contract.md) | Contrato REST |
