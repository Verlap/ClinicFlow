# Arquitectura del monorepo, herramientas y despliegue gratuito

## Estructura de carpetas objetivo

```text
clinicflow/
├── CLAUDE.md
├── README.md
├── docker-compose.yml
├── .editorconfig
├── .gitignore
├── .github/
│   └── workflows/
│       └── ci.yml
├── docs/
│   ├── 00-roadmap.md
│   ├── 01-architecture-and-deployment.md
│   ├── 02-backend-ddd.md
│   ├── 03-frontend-live-region-and-tests.md
│   ├── 04-api-contract.md
│   └── adr/
├── backend/
│   ├── pyproject.toml
│   ├── uv.lock
│   ├── Dockerfile
│   ├── .env.example
│   ├── alembic.ini
│   ├── alembic/
│   │   ├── env.py
│   │   └── versions/
│   ├── app/
│   │   ├── main.py
│   │   ├── shared/
│   │   │   ├── config.py
│   │   │   ├── domain/            # DomainError, Clock
│   │   │   ├── application/       # UnitOfWork (Protocol)
│   │   │   ├── infrastructure/    # db.py (engine, sesiones, UoW concreta, Base ORM)
│   │   │   └── presentation/      # error handlers, schema de error, dependencias comunes
│   │   ├── contexts/
│   │   │   ├── scheduling/
│   │   │   │   ├── domain/
│   │   │   │   ├── application/
│   │   │   │   ├── infrastructure/
│   │   │   │   └── presentation/
│   │   │   └── providers/
│   │   │       ├── domain/
│   │   │       ├── application/
│   │   │       ├── infrastructure/
│   │   │       └── presentation/
│   │   └── scripts/
│   │       └── seed.py
│   └── tests/
│       ├── conftest.py
│       ├── unit/
│       │   ├── scheduling/
│       │   └── providers/
│       └── integration/
└── frontend/
    ├── package.json
    ├── tsconfig.json
    ├── vite.config.ts
    ├── vercel.json
    ├── .env.example
    ├── index.html
    └── src/
        ├── main.tsx
        ├── app/                   # router, providers globales, layout
        ├── shared/
        │   ├── a11y/              # LiveRegion, RouteAnnouncer, hooks de anuncios
        │   ├── api/               # cliente HTTP, errores, tipos generados
        │   ├── ui/                # componentes accesibles reutilizables
        │   └── lib/               # utilidades (fechas, formatos)
        ├── modules/
        │   ├── appointments/
        │   └── providers/
        └── test/                  # setup, MSW handlers, utilidades de render
```

## Herramientas y versiones

### Backend
| Herramienta | Uso |
|---|---|
| Python 3.12 | Runtime |
| `uv` | Gestión de dependencias y entorno virtual |
| FastAPI | API HTTP |
| Pydantic v2 + `pydantic-settings` | Validación y configuración |
| SQLAlchemy 2.0 (async) + `psycopg[binary]` 3 | ORM y driver (sirve para async y para Alembic) |
| Alembic | Migraciones |
| `email-validator` | `EmailStr` |
| pytest, `pytest-asyncio`, `httpx` | Pruebas |
| ruff, mypy | Lint/formato y tipado estricto |

### Frontend
| Herramienta | Uso |
|---|---|
| React + TypeScript + Vite | Base |
| React Router | Enrutamiento SPA |
| TanStack Query | Estado de servidor, caché y estados de carga |
| React Hook Form + Zod | Formularios y validación en cliente |
| `openapi-typescript` | Tipos generados desde el OpenAPI de FastAPI |
| Vitest + React Testing Library + `@testing-library/user-event` | Pruebas |
| MSW | Mocks de la API en pruebas |
| `vitest-axe` | Pruebas automáticas de accesibilidad |
| ESLint + `eslint-plugin-jsx-a11y` + Prettier | Calidad |
| Playwright (opcional) | E2E |

Si alguna de estas librerías complica algo sin aportar, se puede sustituir, pero hay que justificarlo en el reporte y en un ADR.

## Variables de entorno

### `backend/.env.example`
```dotenv
APP_ENV=local
API_V1_PREFIX=/api/v1
DATABASE_URL=postgresql+psycopg://clinicflow:clinicflow@localhost:5432/clinicflow
TEST_DATABASE_URL=postgresql+psycopg://clinicflow:clinicflow@localhost:5432/clinicflow_test
DB_DISABLE_PREPARED_STATEMENTS=false
CORS_ORIGINS=["http://localhost:5173"]
DEFAULT_TIMEZONE=America/Bogota
```

### `frontend/.env.example`
```dotenv
VITE_API_URL=http://localhost:8000/api/v1
```

`app/shared/config.py` lee estas variables con `pydantic-settings` y expone un `Settings` cacheado (`@lru_cache`). `CORS_ORIGINS` se parsea como lista JSON.

## Base de datos

### Local y CI
`docker-compose.yml` levanta `postgres:16` con usuario, contraseña y base `clinicflow`, más un script de init que crea `clinicflow_test`. Las pruebas de integración **nunca** apuntan a Supabase.

### Supabase (producción de la demo)
- Crear un proyecto en el plan Free. Copiar la cadena de conexión desde *Connect*.
- **Usar el Session pooler** (Supavisor, puerto `5432` en el host `*.pooler.supabase.com`). La conexión directa de Supabase es solo IPv6 y Render Free no siempre la alcanza; el pooler funciona por IPv4.
- Si se usa el Transaction pooler (puerto `6543`), poner `DB_DISABLE_PREPARED_STATEMENTS=true`: el engine debe pasar `connect_args={"prepare_threshold": None}` a psycopg, porque ese modo no soporta prepared statements.
- Cambiar el esquema del driver: `postgresql://...` → `postgresql+psycopg://...`.
- Configuración del engine: `pool_pre_ping=True`, `pool_size=5`, `max_overflow=5` (instancias pequeñas).
- El backend se conecta como rol de base de datos; no se usa PostgREST. Dejar RLS activado en las tablas sin políticas públicas para que la API automática de Supabase no las exponga, y documentarlo en el README.
- La extensión `btree_gist` se habilita en la primera migración (`CREATE EXTENSION IF NOT EXISTS btree_gist`).
- Proyectos Free se pausan tras un periodo de inactividad; se reactivan desde el panel. Por eso las migraciones y el seed deben ser reproducibles.

## Despliegue gratuito

### Backend → Render (Free Web Service)
- Tipo: Web Service desde el repositorio, runtime **Docker**, Root Directory `backend`.
- `backend/Dockerfile`: imagen `python:3.12-slim`, instala `uv`, `uv sync --frozen --no-dev`, y arranca con:
  ```bash
  alembic upgrade head && uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000}
  ```
- Health check path: `/api/v1/health`.
- Variables: `APP_ENV=production`, `DATABASE_URL`, `CORS_ORIGINS=["https://<frontend>.vercel.app","http://localhost:5173"]`, `DEFAULT_TIMEZONE`.
- La instancia gratuita se duerme tras ~15 min sin tráfico; la primera petición tarda (cold start). El frontend lo maneja (ver `docs/03`) y el README lo explica.

### Frontend → Vercel (Hobby) o Cloudflare Pages (Free)
- Root Directory `frontend`, install `bun install`, build `bun run build`, output `dist` (Vercel y Cloudflare Pages detectan Bun por `bun.lock`).
- Variable `VITE_API_URL=https://<backend>.onrender.com/api/v1`.
- `frontend/vercel.json` para que las rutas SPA no den 404 al recargar:
  ```json
  {
    "rewrites": [{ "source": "/(.*)", "destination": "/index.html" }]
  }
  ```
- En Cloudflare Pages, el equivalente es `frontend/public/_redirects` con la línea `/* /index.html 200`.

## Endpoint de salud
`GET /api/v1/health` responde rápido sin tocar la base de datos. `GET /api/v1/health?db=true` además ejecuta `SELECT 1`. Formato en `docs/04-api-contract.md`.

## CI — `.github/workflows/ci.yml`
Se ejecuta en cada push y pull request. Dos jobs en paralelo:

**backend**
- Servicio `postgres:16` con base `clinicflow_test`.
- `astral-sh/setup-uv`, `uv sync`.
- `uv run ruff check .`, `uv run ruff format --check .`, `uv run mypy app`.
- `uv run alembic upgrade head` contra la base de test.
- `uv run pytest --cov=app --cov-report=term-missing`.

**frontend**
- `actions/setup-node` (Node LTS, runtime de las herramientas) y `oven-sh/setup-bun` con caché, `bun install --frozen-lockfile`.
- `bun run lint`, `bun run typecheck`, `bun run test:run`, `bun run build`.

## README final (Fase 6)
Debe incluir: descripción, enlaces de demo (frontend y `/docs`), capturas, diagrama de arquitectura (Mermaid), stack, decisiones técnicas con enlace a los ADR, sección de accesibilidad (cómo funciona el `LiveRegion`), cómo correrlo localmente, cómo correr las pruebas, y el aviso de cold start y pausa de Supabase en el plan gratuito.
