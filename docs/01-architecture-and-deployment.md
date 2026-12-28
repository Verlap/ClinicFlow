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
| SQLAlchemy 2.1 (async) + `asyncpg` | ORM y driver (sirve para async y para Alembic; funciona con cualquier event loop, también en Windows, ver ADR 0002) |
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
DATABASE_URL=postgresql+asyncpg://clinicflow:clinicflow@localhost:5432/clinicflow
TEST_DATABASE_URL=postgresql+asyncpg://clinicflow:clinicflow@localhost:5432/clinicflow_test
DB_DISABLE_PREPARED_STATEMENTS=false
CORS_ORIGINS=["http://localhost:5173"]
DEFAULT_TIMEZONE=America/Bogota
RATE_LIMIT_READS_PER_MINUTE=60
RATE_LIMIT_WRITES_PER_MINUTE=10
```

### `frontend/.env.example`
```dotenv
VITE_API_URL=http://localhost:8000/api/v1
```

`app/shared/config.py` lee estas variables con `pydantic-settings` y expone un `Settings` cacheado (`@lru_cache`). `CORS_ORIGINS` se parsea como lista JSON.

`RATE_LIMIT_READS_PER_MINUTE` y `RATE_LIMIT_WRITES_PER_MINUTE` limitan las peticiones por IP (`shared/presentation/rate_limit.py`); `0` desactiva ese límite. Los contadores viven en la memoria del proceso: se reinician cuando el servicio duerme o se redespliega, y con varias instancias cada una contaría por su lado. Con `APP_ENV=production` la IP se lee de `X-Real-IP`, la cabecera que añade Railway; al cambiar de proveedor hay que revisarlo.

## Base de datos

### Local y CI
`docker-compose.yml` levanta `postgres:16` con usuario, contraseña y base `clinicflow`, más un script de init que crea `clinicflow_test`. Las pruebas de integración **nunca** apuntan a Supabase.

### Supabase (producción de la demo)
- Crear un proyecto en el plan Free. Copiar la cadena de conexión desde *Connect*.
- **Usar el Session pooler** (Supavisor, puerto `5432` en el host `*.pooler.supabase.com`). La conexión directa de Supabase es solo IPv6 y la documentación de Railway no garantiza salida por IPv6; el pooler funciona por IPv4.
- Si se usa el Transaction pooler (puerto `6543`), poner `DB_DISABLE_PREPARED_STATEMENTS=true`: el engine pasa a asyncpg `statement_cache_size=0`, `prepared_statement_cache_size=0` y un nombre único por sentencia (`prepared_statement_name_func`), porque ese modo no conserva prepared statements entre transacciones.
- Cambiar el esquema del driver: `postgresql://...` → `postgresql+asyncpg://...`.
- Configuración del engine: `pool_pre_ping=True`, `pool_size=5`, `max_overflow=5` (instancias pequeñas).
- El backend se conecta como rol de base de datos; no se usa PostgREST. Dejar RLS activado en las tablas sin políticas públicas para que la API automática de Supabase no las exponga, y documentarlo en el README.
- La extensión `btree_gist` se habilita en la primera migración (`CREATE EXTENSION IF NOT EXISTS btree_gist`).
- Proyectos Free se pausan tras un periodo de inactividad; se reactivan desde el panel. Por eso las migraciones y el seed deben ser reproducibles.

## Despliegue gratuito

### Backend → Railway (plan Free)
- Servicio creado desde el repositorio de GitHub, con Root Directory `/backend`. Sin `Dockerfile` ni `requirements.txt`: construye el builder automático de Railway (Railpack), que detecta `pyproject.toml` y `uv.lock`, instala las dependencias con `uv` y toma la versión de Python de `backend/.python-version` (3.12). `uv.lock` es la única fuente de verdad de las dependencias.
- Railpack no deduce el comando de arranque, porque el entry point es `app/main.py` y no un `main.py` o `app.py` en la raíz. Se configura en Settings → Deploy → Custom Start Command:
  ```bash
  alembic upgrade head && uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000}
  ```
  Railway inyecta `PORT`.
- Healthcheck path: `/api/v1/health` (Settings → Deploy). Railway solo lo usa al desplegar: no pone en servicio la versión nueva hasta que responde 2xx. No lo vigila después.
- Dominio público: generar uno `*.up.railway.app` en Settings → Networking. El plan Free no admite dominio propio.
- Variables: `APP_ENV=production`, `DATABASE_URL`, `CORS_ORIGINS=["https://<frontend>.vercel.app","http://localhost:5173"]`, `DEFAULT_TIMEZONE`.
- Watch Paths: `/backend/**` (Settings → Source), para que un push que solo toca `frontend/` no redespliegue el backend.
- La configuración se hace en el panel y no se versiona `railway.json` / `railway.toml`: Railway marcó config-as-code como heredado (soportado hasta 2027-01-01).
- Límites del plan Free:
  - 1 USD de uso al mes, sin tarjeta; no se acumula. Si se agota, el servicio se detiene hasta el siguiente ciclo.
  - 0,5 GB de RAM y 1 vCPU por servicio.
  - La RAM cuesta 10 USD por GB-mes, así que un proceso de unos 100 MB encendido todo el mes ya gasta ese dólar. La demo depende de que el servicio duerma.
- Suspensión (Serverless):
  - El servicio duerme de 5 a 10 minutos después de su último tráfico **de salida** y despierta con la siguiente petición.
  - Esa primera petición tarda (cold start) y puede devolver `502`. El frontend avisa de la espera (ver `docs/03`) y el README lo explica.
  - Como cuenta el tráfico de salida, conexiones abiertas a la base o tareas periódicas pueden mantenerlo despierto.
  - En la Fase 6 hay que comprobar en las métricas que de verdad duerme. Si el pool de SQLAlchemy lo impide, hay que ajustarlo, por ejemplo con `NullPool` en producción.
- Si el crédito no alcanza, la alternativa es el plan Hobby (5 USD al mes con 5 USD de uso incluidos). Ese plan ya no es gratuito.

### Frontend → Vercel (Hobby) o Cloudflare Pages (Free)
- Root Directory `frontend`, install `bun install`, build `bun run build`, output `dist` (Vercel y Cloudflare Pages detectan Bun por `bun.lock`).
- Variable `VITE_API_URL=https://<backend>.up.railway.app/api/v1`.
- `frontend/vercel.json`:
  ```json
  {
    "ignoreCommand": "git diff --quiet HEAD^ HEAD -- .",
    "rewrites": [{ "source": "/(.*)", "destination": "/index.html" }]
  }
  ```
  - `rewrites`: las rutas SPA no dan 404 al recargar.
  - `ignoreCommand`: Vercel omite el deploy si el último commit no tocó `frontend/` (el comando corre desde el Root Directory y sale con código 0 cuando no hay cambios). Compara solo el último commit con el anterior: si en un push con varios commits solo uno intermedio tocó `frontend/`, ese cambio se despliega con el siguiente deploy.
- En Cloudflare Pages, el equivalente es `frontend/public/_redirects` con la línea `/* /index.html 200`.

## Endpoint de salud
`GET /api/v1/health` responde rápido sin tocar la base de datos. `GET /api/v1/health?db=true` además ejecuta `SELECT 1`. Formato en `docs/04-api-contract.md`.

## CI — `.github/workflows/ci.yml`
Se ejecuta en cada push a `main` y en cada pull request. Un job `changes` (`dorny/paths-filter`) detecta qué carpetas cambiaron, y los jobs `backend` y `frontend` corren en paralelo solo si cambió su carpeta. Si cambia el propio `ci.yml`, corren los dos. Un job que no corre queda como *skipped*, que GitHub cuenta como aprobado en los checks obligatorios; por eso se usa este filtro y no `paths:` en el disparador, que dejaría el check esperando para siempre.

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
Debe incluir: descripción, enlaces de demo (frontend y `/docs`), capturas, diagrama de arquitectura (Mermaid), stack, decisiones técnicas con enlace a los ADR, sección de accesibilidad (cómo funciona el `LiveRegion`), cómo correrlo localmente, cómo correr las pruebas, y el aviso de cold start (Railway), del crédito mensual de Railway y de la pausa de Supabase en el plan gratuito.
