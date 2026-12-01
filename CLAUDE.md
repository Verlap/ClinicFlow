# ClinicFlow — Guía operativa para Claude Code

## Qué es ClinicFlow
Aplicación de agenda de citas médicas y disponibilidad de profesionales, construida como monorepo de portafolio para GitHub. Su objetivo es demostrar dominio de:

- **Backend:** Python 3.12, FastAPI, Pydantic v2, SQLAlchemy 2.0 (async) y Alembic, con Domain-Driven Design (DDD) organizado por *bounded contexts* y abierto a crecer.
- **Base de datos:** PostgreSQL gestionado en Supabase (en local y CI se usa un PostgreSQL en Docker).
- **Frontend:** React + TypeScript + Vite, con accesibilidad de primer nivel: un sistema centralizado de regiones en vivo (`aria-live`) que anuncia cambios de página, cargas y notificaciones importantes.
- **Calidad:** pruebas en backend (pytest) y frontend (Vitest + React Testing Library + axe), tipado estricto, linters y CI en GitHub Actions.
- **Despliegue 100 % gratuito:** Supabase Free + Railway Free (backend) + Vercel Hobby o Cloudflare Pages (frontend).

## Documentación de referencia
Lee el documento de la fase en la que trabajas **antes** de escribir código. Si una instrucción de una tarea contradice estos documentos, señálalo antes de continuar.

| Archivo | Contenido |
|---|---|
| `docs/00-roadmap.md` | Fases de construcción, criterios de aceptación y prompts sugeridos. |
| `docs/01-architecture-and-deployment.md` | Estructura del monorepo, herramientas, variables de entorno, Supabase, despliegue gratuito y CI. |
| `docs/02-backend-ddd.md` | Arquitectura DDD, contextos `scheduling` y `providers`, persistencia, errores, pruebas backend y código de referencia del dominio. |
| `docs/03-frontend-live-region-and-tests.md` | Arquitectura frontend, sistema `LiveRegion`, vistas, formularios accesibles y pruebas frontend. |
| `docs/04-api-contract.md` | Contrato REST compartido: endpoints, payloads, códigos HTTP y formato de error. |

## Reglas estrictas

### 1. Capas del backend (DDD)
- `domain/` es Python puro: **prohibido** importar `fastapi`, `pydantic`, `sqlalchemy` o cualquier librería de infraestructura. Solo `dataclasses`, `enum`, `datetime`, `uuid`, `typing` y código del propio dominio o de `app/shared/domain`.
- `application/` orquesta casos de uso. Depende de interfaces (`Protocol`) de repositorios, puertos y Unit of Work; nunca de clases concretas de infraestructura.
- `infrastructure/` implementa persistencia (modelos ORM, mappers `domain <-> ORM`, repositorios concretos) y el cableado de dependencias.
- `presentation/` contiene routers FastAPI y schemas Pydantic. Los routers son delgados: convierten request → command, llaman al caso de uso y convierten entidad → response. Sin lógica de negocio ni consultas SQL.
- Las excepciones de dominio se traducen a HTTP **solo** en los exception handlers globales de `app/main.py`.

### 2. Comunicación entre contextos
- Cada contexto vive en `backend/app/contexts/<contexto>/` con sus cuatro capas.
- Un contexto **nunca** importa modelos ORM ni entidades de otro contexto. Se comunica por IDs y por puertos definidos en su capa `application/` (ver `docs/02-backend-ddd.md`, sección "Comunicación entre contextos").
- Nuevos contextos futuros (`patients`, `notifications`, `billing`) siguen la misma plantilla sin modificar los existentes.

### 3. Base de datos
- Todo cambio de esquema se hace con una migración de **Alembic**. Nunca usar `Base.metadata.create_all()` fuera de pruebas.
- Nunca hardcodear credenciales. Todo sale de variables de entorno (ver `.env.example`).
- Las fechas se guardan como `TIMESTAMPTZ` en UTC. La API solo acepta fechas con zona horaria.

### 4. Accesibilidad en el frontend
- Todo anuncio para lectores de pantalla pasa por el sistema `LiveRegion` (`useAnnouncer`). Prohibido crear regiones `aria-live` sueltas en componentes.
- Los tres escenarios obligatorios (cambio de página/redirección, cargas, notificaciones importantes) deben estar cubiertos y probados.
- HTML semántico, `<label>` asociado a cada control, foco visible, `aria-busy`, `aria-invalid` y `aria-describedby` donde corresponda.

### 5. Calidad
- Ninguna funcionalidad está terminada sin sus pruebas.
- Python: type hints completos, `mypy --strict` y `ruff` sin errores.
- TypeScript: `strict: true`, sin `any` implícito; `tsc --noEmit` y ESLint sin errores.
- Commits con Conventional Commits (`feat:`, `fix:`, `test:`, `docs:`, `chore:`, `refactor:`).

## Comandos

### Backend (desde `backend/`)
```bash
uv sync                                   # instalar dependencias
uv run uvicorn app.main:app --reload      # servidor local en :8000 (docs en /docs)
uv run alembic upgrade head               # aplicar migraciones
uv run alembic revision --autogenerate -m "mensaje"   # nueva migración (revisarla siempre a mano)
uv run python -m app.scripts.seed         # datos de demostración (idempotente)
uv run pytest                             # todas las pruebas
uv run pytest tests/unit                  # solo unitarias (sin base de datos)
uv run ruff check . && uv run ruff format --check .
uv run mypy app
```

### Frontend (desde `frontend/`)
Bun es el gestor de paquetes y ejecutor de scripts (lockfile `bun.lock`); Node LTS sigue siendo el runtime de Vite, Vitest y tsc.
- Usar siempre `bun run test` / `bun run test:run`. **Nunca** `bun test`: ejecuta el test runner propio de Bun, no Vitest.
- No usar `bun --bun` ni `bunx --bun` con Vitest (jsdom no está soportado sobre el runtime de Bun).
- Dependencias nuevas con `bun add` / `bun add -d`; nunca `npm install` (generaría un `package-lock.json`).

```bash
bun install
bun run dev            # Vite en :5173
bun run test           # Vitest en modo watch
bun run test:run       # Vitest una sola vez (CI)
bun run typecheck      # tsc -b (todos los tsconfig tienen noEmit)
bun run lint
bun run build
bun run gen:api        # regenera src/shared/api/schema.d.ts (requiere el backend corriendo en :8000)
```

### Entorno local completo (desde la raíz)
```bash
docker compose up -d db      # PostgreSQL local en :5432
```

## Flujo de trabajo
1. Leer `CLAUDE.md` y el documento de la fase actual.
2. Inspeccionar los archivos existentes antes de crear o editar.
3. Implementar en este orden: dominio → aplicación → infraestructura → presentación (backend) o tipos/API → hooks → componentes → vistas (frontend).
4. Escribir o actualizar pruebas de lo implementado.
5. Ejecutar lint, typecheck y pruebas de la parte tocada.
6. Reportar qué se hizo, qué se probó, qué falló y qué queda pendiente. No afirmar que algo funciona sin haberlo ejecutado.

## Lo que NO se debe hacer
- Lógica de negocio en routers, componentes de UI o modelos ORM.
- Dependencias nuevas sin justificarlas en el reporte.
- Desactivar reglas de lint, tipado o pruebas para "hacer pasar" algo.
- Usar la API de Supabase (PostgREST, supabase-js) desde el frontend: el frontend solo habla con FastAPI.
- Emojis en código, UI o documentación.
