# ClinicFlow

Agenda de citas médicas y disponibilidad de profesionales. Monorepo de portafolio con backend en FastAPI organizado con Domain-Driven Design (bounded contexts) y frontend en React con accesibilidad de primer nivel.

## Demo en vivo

| | Enlace |
|---|---|
| Aplicación | <https://clinic-flow-seven-jade.vercel.app> |
| API (Swagger) | <https://clinicflow-production-3dcf3543.up.railway.app/docs> |
| Estado del servicio | <https://clinicflow-production-3dcf3543.up.railway.app/api/v1/health?db=true> |

> **Primera carga lenta.** El backend corre en el plan gratuito de Railway y se duerme cuando nadie lo usa. La primera petición tras un rato sin tráfico puede tardar o fallar mientras el servicio despierta. La aplicación avisa de la espera ("Conectando con el servidor...") y, si la petición falla, ofrece "Reintentar". Ver [Avisos del plan gratuito](#avisos-del-plan-gratuito).

## Capturas

> **Pendiente: añadir capturas.** Guardar cada imagen en `docs/images/` con el nombre indicado y borrar este aviso y los avisos de cada captura. Las líneas de imagen ya están escritas en comentarios HTML: basta con quitar `<!--` y `-->`.

**Agenda de citas** (`/appointments`), con filtros y la tabla paginada.

> **Pendiente:** captura `docs/images/agenda.png`.

<!-- ![Agenda de citas con filtros por estado, profesional y fechas](docs/images/agenda.png) -->

**Nueva cita** (`/appointments/new`), con los huecos disponibles del profesional y la fecha elegidos.

> **Pendiente:** captura `docs/images/nueva-cita.png`.

<!-- ![Formulario de nueva cita con los huecos disponibles como botones de opción](docs/images/nueva-cita.png) -->

**Detalle de una cita** (`/appointments/{id}`), con el cambio de estado y la reprogramación.

> **Pendiente:** captura `docs/images/detalle-cita.png`.

<!-- ![Detalle de una cita con las acciones de estado y reprogramación](docs/images/detalle-cita.png) -->

**Alta de profesional** (`/providers/new`), con el editor de horario semanal.

> **Pendiente:** captura `docs/images/alta-profesional.png`.

<!-- ![Formulario de alta de profesional con el editor de horario semanal](docs/images/alta-profesional.png) -->

**Documentación de la API** (`/docs`).

> **Pendiente:** captura `docs/images/swagger.png`.

<!-- ![Swagger de la API con los endpoints de providers y appointments](docs/images/swagger.png) -->

## Arquitectura

```mermaid
flowchart LR
  user([Navegador])

  subgraph vercel [Vercel Hobby]
    spa[SPA React + Vite]
  end

  subgraph railway [Railway Free]
    subgraph api [FastAPI]
      direction TB
      providers[Contexto providers]
      scheduling[Contexto scheduling]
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

- El frontend es estático y solo habla con FastAPI. No usa la API de Supabase.
- Cada contexto del backend tiene cuatro capas (`domain`, `application`, `infrastructure`, `presentation`). Los contextos se comunican solo por IDs y por puertos, nunca importando entidades ni modelos ORM del otro.
- PostgreSQL impide las citas solapadas con una restricción de exclusión, también ante peticiones concurrentes.

## Decisiones técnicas

| ADR | Decisión |
|---|---|
| [0001](docs/adr/0001-estilos-con-tailwind.md) | Estilos del frontend con Tailwind CSS 4, sin librerías de componentes |
| [0002](docs/adr/0002-driver-asyncpg.md) | Driver de PostgreSQL asyncpg en lugar de psycopg 3, para funcionar igual en Windows |
| [0003](docs/adr/0003-ddd-por-contextos.md) | Backend con DDD por bounded contexts y comunicación por puertos |
| [0004](docs/adr/0004-restriccion-de-exclusion-anti-solapamiento.md) | Restricción de exclusión de PostgreSQL contra citas solapadas |
| [0005](docs/adr/0005-sistema-liveregion.md) | Sistema centralizado `LiveRegion` para anuncios accesibles |
| [0006](docs/adr/0006-despliegue-gratuito.md) | Despliegue gratuito con Supabase, Railway y Vercel |

## Qué hace

### Frontend

| Ruta | Pantalla |
|---|---|
| `/appointments` | Agenda: filtros por estado, profesional y rango de fechas (guardados en la URL), tabla paginada con horas en la zona del profesional |
| `/appointments/new` | Nueva cita: profesional → fecha → hueco disponible → datos del paciente |
| `/appointments/{id}` | Detalle: cambiar estado (solo las transiciones que permite el backend) y reprogramar eligiendo otro hueco |
| `/providers` | Profesionales: listado con su horario semanal, opción de incluir inactivos |
| `/providers/new` | Alta de profesional con editor de horario semanal (bloques por día, sin solapamientos) |

Los errores de la API se tratan en un único punto: `409` (hueco ocupado) refresca los huecos y mantiene el foco en el formulario, `422` marca cada campo con `aria-invalid` y lleva el foco al primero, `404` y los errores de red se anuncian y muestran con opción de reintentar.

### Backend

- **`providers`**: alta de profesionales con especialidad, zona horaria y horario semanal (bloques por día con duración de hueco), activación y desactivación, y cálculo de huecos disponibles de un día en la zona del profesional, incluidos los cambios de horario de verano.
- **`scheduling`**: agendar, reprogramar y cambiar el estado de citas (`scheduled` → `confirmed` → `completed`, con `cancelled` y `no_show` desde los estados activos), con validación de horario laboral, profesional activo, fechas en el pasado y zona horaria obligatoria.
- **Anti-solapamiento**: además de la validación en el caso de uso, una restricción de exclusión de PostgreSQL garantiza que dos peticiones concurrentes por el mismo hueco produzcan una cita y un `409 slot_overlap` ([ADR 0004](docs/adr/0004-restriccion-de-exclusion-anti-solapamiento.md)).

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

Todas las respuestas de error siguen el formato `{"error": {"code", "message", "details"}}` de [`docs/04-api-contract.md`](docs/04-api-contract.md).

## Accesibilidad

Todo anuncio para lectores de pantalla pasa por un único sistema `LiveRegion` (`useAnnouncer`), con dos regiones (`polite` y `assertive`) montadas desde el primer render ([ADR 0005](docs/adr/0005-sistema-liveregion.md)). Cubre tres escenarios:

- **Cambio de página:** actualiza `document.title`, anuncia "Navegaste a ..." y mueve el foco al `<h1>` de la nueva página; no anuncia la carga inicial ni los cambios de query string.
- **Cargas:** `useLoadingAnnouncement` solo anuncia las que duran más de 400 ms; si el backend tarda más de 3 s en responder (cold start), se anuncia y se muestra un aviso una vez por sesión.
- **Notificaciones importantes:** éxito en `polite` ("Cita creada para Ana Pérez el miércoles 2 de diciembre a las 10:00") y errores que bloquean la tarea en `assertive` ("Ese horario ya no está disponible. Elige otro hueco."). Si una acción anuncia algo justo antes de redirigir, ese mensaje se lee antes del anuncio de navegación. Las recargas en segundo plano no anuncian nada, para no tapar el anuncio de la acción que las provocó.

El layout incluye skip link, landmarks y `aria-current` en la navegación. Los formularios tienen `<label>` visible en cada control, errores asociados con `aria-describedby` y foco al primer campo inválido; los huecos disponibles son un grupo de radio buttons navegable con flechas. Las pruebas pasan axe sobre cada página, cargada y con errores de formulario.

## Stack

### Backend (`backend/`)
- Python 3.12, gestionado con [`uv`](https://docs.astral.sh/uv/) (`pyproject.toml` + `uv.lock`).
- FastAPI, Pydantic v2 y `pydantic-settings` (configuración por variables de entorno).
- SQLAlchemy 2 (async) con `asyncpg` (funciona igual en Windows, Linux y macOS, ver [ADR 0002](docs/adr/0002-driver-asyncpg.md)), Unit of Work por petición y migraciones con Alembic.
- Pruebas: pytest, `pytest-asyncio` (`asyncio_mode = "auto"`), `pytest-cov`, `httpx` con `ASGITransport`.
- Calidad: ruff (lint y formato) y mypy en modo `strict` con el plugin de Pydantic.

### Frontend (`frontend/`)
- React 19, TypeScript 6 (`strict`, `noUncheckedIndexedAccess`, `exactOptionalPropertyTypes`) y Vite 8.
- React Router 8, TanStack Query 5 y tipos de la API generados desde el OpenAPI con `openapi-typescript` (`bun run gen:api`).
- React Hook Form y Zod para formularios y validación en cliente.
- Tailwind CSS 4 ([ADR 0001](docs/adr/0001-estilos-con-tailwind.md)).
- [Bun](https://bun.sh/) como gestor de paquetes y ejecutor de scripts (`bun.lock`); Node.js LTS como runtime de Vite, Vitest y tsc.
- Pruebas: Vitest 5 (entorno `jsdom`), React Testing Library, `@testing-library/user-event`, `@testing-library/jest-dom`, `vitest-axe` y MSW para simular la API.
- Calidad: ESLint 9 (flat config) con `typescript-eslint` type-aware, `eslint-plugin-jsx-a11y` (config `strict`), `react-hooks`, `react-refresh`, y Prettier.
- TypeScript se mantiene en 6.0 porque `typescript-eslint` aún no soporta 6.1+; ESLint en 9 porque `eslint-plugin-jsx-a11y` declara soporte hasta esa versión.

### Infraestructura
- PostgreSQL 16 en Docker para desarrollo (`docker-compose.yml`), con un script en `docker/postgres-init/` que crea la base `clinicflow_test`.
- GitHub Actions (`.github/workflows/ci.yml`) con dos jobs en paralelo, backend (con un servicio PostgreSQL 16) y frontend.
- Producción: Supabase Free (PostgreSQL), Railway Free (backend) y Vercel Hobby (frontend), ver [ADR 0006](docs/adr/0006-despliegue-gratuito.md).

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
    app/                    # App, providers, router y layout (skip link, nav, 404)
    shared/
      a11y/                 # sistema LiveRegion: provider, useAnnouncer, RouteAnnouncer, cargas
      api/                  # apiFetch, ApiError, tipos generados, aviso de cold start, QueryClient
      ui/                   # componentes de UI reutilizables (campos accesibles, botones, paginación)
      lib/                  # fechas con zona horaria, paginación, helpers de formularios
    modules/
      appointments/         # api.ts (hooks), pages/, components/ (SlotPicker, filtros, tabla...), schemas.ts
      providers/            # api.ts (hooks), pages/, components/ (WeeklyScheduleEditor, tabla), schemas.ts
    test/                   # setup (jest-dom, axe, MSW), handlers MSW y helpers de render
docs/                       # roadmap, arquitectura, DDD, frontend y contrato de la API
  adr/                      # decisiones de arquitectura
docker/postgres-init/       # init de PostgreSQL local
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
bun install                             # la primera vez y tras cambios en package.json
bun run dev                             # http://localhost:5173
```

Con el seed cargado, el frontend muestra la agenda de los próximos días; desde ahí se puede agendar, confirmar, reprogramar o cancelar citas y registrar profesionales.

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

## Despliegue

| Pieza | Servicio | Configuración |
|---|---|---|
| Base de datos | Supabase Free | Session pooler (IPv4, puerto `5432`), URL `postgresql+asyncpg://...` |
| Backend | Railway Free | Root Directory `/backend`, build con Railpack y `uv`, arranque `alembic upgrade head && uvicorn ...`, healthcheck `/api/v1/health` |
| Frontend | Vercel Hobby | Root Directory `frontend`, `bun run build`, salida `dist`, `VITE_API_URL` apuntando a Railway |

Cada despliegue del backend aplica las migraciones pendientes antes de aceptar tráfico. Los pasos completos y las variables de cada servicio están en [`docs/01-architecture-and-deployment.md`](docs/01-architecture-and-deployment.md#despliegue-gratuito).

### Avisos del plan gratuito

- **Cold start (Railway):** el servicio duerme tras unos minutos sin tráfico y despierta con la siguiente petición, que tarda más (unos 8 a 9 s en las pruebas) y puede devolver `502`. El frontend muestra "Conectando con el servidor. La primera carga puede tardar hasta un minuto." si una petición tarda más de 3 s, y permite reintentar si falla.
- **Crédito mensual (Railway):** el plan Free incluye 1 USD de uso al mes, sin acumulación. La demo cabe en ese crédito porque el servicio duerme. Si se agotara, el backend quedaría detenido hasta el siguiente ciclo.
- **Pausa por inactividad (Supabase):** los proyectos Free se pausan tras un periodo sin actividad y se reactivan desde el panel. Las migraciones y el seed son reproducibles e idempotentes.
- **Seguridad de los datos (Supabase):** las tablas tienen RLS activado sin políticas, así que la API automática de Supabase no puede leerlas ni escribirlas. Solo el backend accede a la base, como dueño de las tablas.

## Cómo se construyó

El proyecto se construyó por fases (ver [`docs/00-roadmap.md`](docs/00-roadmap.md)), cada una con su rama, su PR y el CI en verde.

| Fase | Contenido | Estado |
|---|---|---|
| 0 | Esqueleto del monorepo, tooling y CI | Completada |
| 1 | Dominio `scheduling` | Completada |
| 2 | Contexto `providers` | Completada |
| 3 | Persistencia (PostgreSQL + Alembic) y API REST | Completada |
| 4 | Frontend base y sistema `LiveRegion` | Completada |
| 5 | Flujos de citas y profesionales en el frontend | Completada |
| 6 | Despliegue y pulido | Completada |

## Documentación

| Documento | Contenido |
|---|---|
| [`docs/00-roadmap.md`](docs/00-roadmap.md) | Fases y criterios de aceptación |
| [`docs/01-architecture-and-deployment.md`](docs/01-architecture-and-deployment.md) | Monorepo, herramientas, despliegue y CI |
| [`docs/02-backend-ddd.md`](docs/02-backend-ddd.md) | Arquitectura DDD del backend |
| [`docs/03-frontend-live-region-and-tests.md`](docs/03-frontend-live-region-and-tests.md) | Frontend, sistema `LiveRegion` y pruebas |
| [`docs/04-api-contract.md`](docs/04-api-contract.md) | Contrato REST |
| [`docs/adr/`](docs/adr/) | Decisiones de arquitectura (ADR 0001 a 0006) |
