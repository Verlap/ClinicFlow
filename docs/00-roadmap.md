# Roadmap de construcción por fases

Cada fase es una sesión (o pocas sesiones) acotada de Claude Code. No avanzar a la siguiente sin cumplir los criterios de aceptación de la actual. Al terminar cada fase: commit con Conventional Commits y CI en verde.

---

## Fase 0 — Esqueleto del monorepo y tooling

**Objetivo:** repositorio que arranca, con lint, typecheck, pruebas vacías y CI funcionando.

Tareas:
- Estructura de carpetas de `docs/01-architecture-and-deployment.md`.
- `backend/`: `pyproject.toml` gestionado con `uv`, dependencias base, configuración de `ruff`, `mypy` y `pytest`, `app/main.py` con `GET /api/v1/health` (sin base de datos aún), `app/shared/config.py` con `pydantic-settings`.
- `frontend/`: proyecto Vite `react-ts`, TypeScript estricto, ESLint (con `jsx-a11y`), Prettier, Vitest + RTL configurado con `src/test/setup.ts`.
- `docker-compose.yml` con PostgreSQL 16 para desarrollo.
- `.env.example` en `backend/` y `frontend/`, `.gitignore`, `.editorconfig`.
- `.github/workflows/ci.yml` (ver `docs/01`).
- `README.md` inicial.

Criterios de aceptación:
- `uv run pytest`, `uv run ruff check .`, `uv run mypy app` pasan.
- `bun run typecheck`, `bun run lint`, `bun run test:run`, `bun run build` pasan.
- `GET http://localhost:8000/api/v1/health` responde `200`.
- CI en verde en GitHub.

Prompt sugerido:
> Lee `CLAUDE.md`, `docs/00-roadmap.md` y `docs/01-architecture-and-deployment.md`. Ejecuta la Fase 0 completa. Al terminar, corre todos los comandos de verificación y repórtame los resultados.

---

## Fase 1 — Dominio `scheduling` (sin base de datos)

**Objetivo:** reglas de negocio de citas implementadas y probadas en Python puro.

Tareas:
- `app/shared/domain/`: `DomainError` base y utilidades de reloj (`Clock`).
- `app/contexts/scheduling/domain/`: `exceptions.py`, `value_objects.py` (`TimeSlot`, `AppointmentStatus`, `PatientContact`), `entities.py` (`Appointment`), `repositories.py` (`AppointmentRepository`).
- `app/contexts/scheduling/application/`: `commands.py`, `queries.py`, `ports.py` (`ProviderGateway`), `use_cases.py`.
- `tests/unit/scheduling/` con repositorio en memoria y `ProviderGateway` falso.

Criterios de aceptación:
- Cobertura de todas las reglas listadas en `docs/02-backend-ddd.md` (solapamiento, transiciones, pasado, zona horaria, horario laboral, proveedor inactivo).
- `domain/` no importa nada de FastAPI, Pydantic ni SQLAlchemy (verificable con `grep`).
- `mypy --strict` sin errores.

Prompt sugerido:
> Lee `CLAUDE.md` y `docs/02-backend-ddd.md`. Ejecuta la Fase 1 del roadmap usando el código de referencia del apéndice como punto de partida (corrigiendo lo que haga falta). Escribe primero las pruebas unitarias de las reglas de negocio.

---

## Fase 2 — Contexto `providers` (dominio + aplicación)

**Objetivo:** profesionales, horarios semanales y cálculo de disponibilidad.

Tareas:
- Entidad `Provider`, value object `WorkingBlock`, `Specialty`.
- Casos de uso: registrar profesional, listar, obtener por id, calcular disponibilidad de un día.
- El cálculo de disponibilidad recibe las citas ocupadas mediante un puerto (`BusySlotsReader`), sin importar nada de `scheduling`.
- Pruebas unitarias del cálculo de slots (bordes de bloque, zona horaria, slots en el pasado, slots ocupados).

Criterios de aceptación: igual que la Fase 1, para `providers`.

---

## Fase 3 — Persistencia y API

**Objetivo:** API REST completa sobre PostgreSQL.

Tareas:
- `app/shared/infrastructure/db.py` (engine async, sessionmaker, `SqlAlchemyUnitOfWork`).
- Modelos ORM, mappers y repositorios concretos de ambos contextos.
- Migraciones Alembic: tablas, índices, `CHECK` y la restricción de exclusión anti-solapamiento (ver `docs/02`).
- Adaptadores entre contextos (`ProviderGateway`, `BusySlotsReader`).
- Schemas Pydantic, routers y exception handlers según `docs/04-api-contract.md`.
- Script de seed idempotente.
- Pruebas de integración contra PostgreSQL (Docker local / servicio en CI).

Criterios de aceptación:
- Todos los endpoints de `docs/04-api-contract.md` responden con los códigos y formatos documentados.
- Dos peticiones concurrentes para el mismo hueco producen exactamente una cita y un `409`.
- `/docs` (Swagger) muestra ejemplos y descripciones.

---

## Fase 4 — Frontend base y sistema `LiveRegion`

**Objetivo:** shell de la app, enrutamiento y anuncios accesibles funcionando.

Tareas:
- `LiveRegionProvider`, `useAnnouncer`, `RouteAnnouncer`, `useLoadingAnnouncement` (ver `docs/03`).
- Layout con landmarks, skip link, navegación, página 404.
- Cliente HTTP tipado, generación de tipos desde OpenAPI, TanStack Query configurado.
- Pruebas del sistema `LiveRegion` (los tres escenarios) y de axe sobre el layout.

---

## Fase 5 — Módulos `appointments` y `providers` en el frontend

**Objetivo:** flujos completos de usuario.

Tareas:
- Listado de citas con filtros y paginación.
- Crear cita: elegir profesional → fecha → hueco disponible → datos del paciente.
- Detalle de cita: reprogramar y cambiar estado.
- Listado y alta de profesionales con horario semanal.
- Manejo de errores `409`, `422`, `404`, red y cold start, todos anunciados.
- Pruebas de cada flujo con MSW + verificación de anuncios + axe.

---

## Fase 6 — Despliegue y pulido para portafolio

Tareas:
- Proyecto en Supabase, migraciones y seed aplicados.
- Backend en Railway (plan Free), frontend en Vercel o Cloudflare Pages, CORS configurado.
- Comprobar que el servicio de Railway duerme sin tráfico (el crédito Free es de 1 USD al mes) y que el frontend se recupera del `502` del primer arranque.
- `README.md` final: demo en vivo, enlace a `/docs`, capturas, diagrama de arquitectura, decisiones técnicas, aviso de cold start, cómo correrlo localmente.
- ADRs en `docs/adr/` (DDD por contextos, restricción de exclusión en PostgreSQL, sistema `LiveRegion`, despliegue gratuito).
- Opcional: Playwright E2E del flujo "crear cita → ver anuncio → cancelar".

---

## Ideas futuras (no implementar sin pedirlo)
- Contexto `patients` (historial y datos de contacto propios).
- Contexto `notifications` (recordatorios por correo) alimentado por eventos de dominio (`AppointmentScheduled`, `AppointmentCancelled`).
- Autenticación con Supabase Auth validando el JWT en FastAPI y roles (recepción, profesional).
