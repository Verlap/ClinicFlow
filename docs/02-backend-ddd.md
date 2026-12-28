# Backend DDD: contextos `scheduling` y `providers`

## Plantilla de un bounded context

```text
app/contexts/<contexto>/
├── domain/
│   ├── entities.py
│   ├── value_objects.py
│   ├── exceptions.py
│   ├── repositories.py        # Protocols de repositorio
│   └── events.py              # opcional, eventos de dominio
├── application/
│   ├── commands.py            # dataclasses inmutables de entrada (escrituras)
│   ├── queries.py             # dataclasses de entrada (lecturas)
│   ├── ports.py               # Protocols hacia otros contextos o servicios externos
│   └── use_cases.py
├── infrastructure/
│   ├── models.py              # modelos ORM SQLAlchemy 2.0 (Mapped / mapped_column)
│   ├── mappers.py             # to_domain / to_orm
│   ├── repositories.py        # implementaciones concretas
│   ├── adapters.py            # implementaciones de ports.py
│   └── dependencies.py        # factorías para FastAPI Depends
└── presentation/
    ├── schemas.py             # Pydantic v2 request/response
    └── router.py
```

## Kernel compartido (`app/shared/`)

- `shared/domain/exceptions.py`: `DomainError(Exception)` con atributo de clase `code: str` (ej. `"slot_overlap"`) usado en la respuesta HTTP. Subclases base reutilizables: `EntityNotFoundError` (`code="not_found"`), `BusinessRuleViolation` (`code="business_rule_violation"`), `ConflictError` (`code="conflict"`).
- `shared/domain/clock.py`: `Clock` (Protocol con `now() -> datetime` en UTC) y `SystemClock`. Las entidades y casos de uso reciben `now` o un `Clock` para que las pruebas sean deterministas.
- `shared/application/unit_of_work.py`: `UnitOfWork` (Protocol) con `commit()` y `rollback()` async.
- `shared/infrastructure/db.py`: `create_async_engine`, `async_sessionmaker(expire_on_commit=False)`, `Base(DeclarativeBase)`, `SqlAlchemyUnitOfWork(session)`, dependencia `get_session()` que abre una sesión por request y hace rollback si hay excepción.
- `shared/presentation/errors.py`: schema `ErrorResponse` y registro de exception handlers (ver "Mapeo de errores").

## Comunicación entre contextos

- `scheduling` necesita saber si un profesional existe, está activo, su zona horaria y sus bloques de trabajo. Lo pide mediante el puerto `ProviderGateway` definido en `scheduling/application/ports.py`, que devuelve un `ProviderSnapshot` (dataclass propia de `scheduling`).
- Para ordenar las citas por nombre del profesional, `scheduling` pide a ese mismo puerto los IDs ya ordenados por nombre (`list_ids_by_name`) y ordena por la posición del `provider_id` en esa lista. Así no hace `JOIN` con la tabla `providers`.
- `providers` necesita las franjas ocupadas para calcular disponibilidad. Lo pide mediante el puerto `BusySlotsReader` definido en `providers/application/ports.py`.
- Las implementaciones viven en `infrastructure/adapters.py` de cada contexto y llaman a los **casos de uso/consultas de aplicación** del otro contexto, nunca a sus modelos ORM ni a sus tablas directamente.
- Las únicas referencias cruzadas en la base de datos son claves foráneas por ID.

---

## Contexto `providers`

### Dominio
- **`Specialty`** (value object): texto normalizado (trim, 2–80 caracteres).
- **`WorkingBlock`** (value object): `weekday` (0 = lunes … 6 = domingo), `start_time` y `end_time` (`time`, hora local del profesional), `slot_minutes` (15, 20, 30, 45 o 60). Regla: `start_time < end_time`.
- **`WorkingBlock`**, detalles: las horas son `time` sin zona horaria y en minutos exactos (`HH:MM`); como `end_time` debe ser posterior a `start_time` dentro del mismo día, el fin máximo es `23:59`.
- **`Provider`** (aggregate root): `id`, `full_name`, `specialty`, `timezone` (nombre IANA, validado con `zoneinfo.ZoneInfo`), `is_active`, `working_blocks: tuple[WorkingBlock, ...]`, `created_at`.
  - Regla: los bloques del mismo `weekday` no pueden solaparse (`OverlappingWorkingBlocksError`). Los bloques contiguos sí se permiten (intervalos semiabiertos).
  - `working_blocks` es una tupla inmutable ordenada por (`weekday`, `start_time`, `end_time`): la única forma de cambiarla es `replace_schedule`, que valida antes de reemplazar, así que el invariante no se puede saltar mutando la colección y un horario inválido deja el anterior intacto.
  - Se permite un horario vacío: el profesional existe, no ofrece disponibilidad y `scheduling` rechaza sus citas como `outside_working_hours`.
  - Métodos: `register(...)`, `replace_schedule(blocks)`, `deactivate()`, `activate()`. Activar y desactivar son idempotentes y no tocan las citas existentes.

### Cálculo de disponibilidad (`GetProviderAvailability`)
Entrada: `provider_id`, `date` (fecha local del profesional).
1. Obtener el profesional (404 si no existe). Si está inactivo, devolver lista vacía.
2. Tomar los bloques cuyo `weekday` coincide con `date.weekday()`.
3. Por cada bloque, generar slots consecutivos de `slot_minutes` desde `start_time`; descartar el último si no cabe completo.
4. Convertir cada slot a datetime con la zona horaria del profesional y luego a UTC.
5. Pedir a `BusySlotsReader` las citas activas del profesional en ese día (rango UTC del día local).
6. Excluir slots que se solapan con citas activas y slots cuyo inicio ya pasó (`clock.now()`). Un slot que empieza exactamente en `now` sigue disponible, igual que en `scheduling`, que solo rechaza inicios anteriores a `now`.
7. Devolver la lista ordenada de `{starts_at, ends_at}` en UTC.

Si el profesional está inactivo o no tiene slots candidatos ese día, no se consulta `BusySlotsReader`.

La generación de slots es una función pura en `providers/domain/availability.py`; el caso de uso solo obtiene el profesional y las franjas ocupadas.

**Cambios de horario de verano** (zonas como `America/New_York`; `America/Bogota` no los tiene):
- Las horas locales se asocian a la zona con `fold=0` (PEP 495): una hora ambigua (la hora repetida al atrasar el reloj) se resuelve como su primera ocurrencia, y una hora inexistente (el salto al adelantar el reloj) usa el desfase vigente antes de la transición.
- Cada bloque se convierte primero a sus límites UTC y los slots avanzan en tiempo real transcurrido, así que todos duran exactamente `slot_minutes` y nunca se solapan. En días normales el resultado es idéntico a avanzar en hora local.
- Un slot solo se conserva si su inicio y su fin locales caen dentro del bloque en la fecha pedida. Es la misma comprobación que hace `scheduling` antes de aceptar una cita, de modo que la disponibilidad nunca ofrece un hueco que el agendamiento rechace, y ningún slot empieza en una hora local inexistente.
- El rango UTC del día local dura 23 o 25 horas en los días de transición.

### Tablas
- `providers`: `id UUID PK`, `full_name VARCHAR(120) NOT NULL`, `specialty VARCHAR(80) NOT NULL` (índice), `timezone VARCHAR(64) NOT NULL DEFAULT 'America/Bogota'`, `is_active BOOLEAN NOT NULL DEFAULT true`, `created_at TIMESTAMPTZ NOT NULL`.
- `provider_working_blocks`: `id UUID PK`, `provider_id UUID FK providers(id) ON DELETE CASCADE` (índice), `weekday SMALLINT NOT NULL CHECK (weekday BETWEEN 0 AND 6)`, `start_time TIME NOT NULL`, `end_time TIME NOT NULL`, `slot_minutes SMALLINT NOT NULL`, `CHECK (start_time < end_time)`.

---

## Contexto `scheduling`

### Dominio
- **`TimeSlot`** (value object): `starts_at`, `ends_at`. Exige zona horaria (`tzinfo` no nulo), normaliza a UTC, exige `ends_at > starts_at`, duración máxima 4 horas. Método `overlaps(other)` sobre intervalos semiabiertos `[inicio, fin)`.
- **`PatientContact`** (value object): `name` (trim, 2–120 caracteres) y `email` (trim, minúsculas, formato básico). La validación estricta de email la hace Pydantic en la entrada; el dominio solo garantiza invariantes mínimas.
- **`AppointmentStatus`** (enum): `scheduled`, `confirmed`, `completed`, `cancelled`, `no_show`.
  - Terminales: `completed`, `cancelled`, `no_show`.
  - Bloquean agenda: `scheduled`, `confirmed`.
  - Transiciones válidas:
    - `scheduled` → `confirmed`, `cancelled`, `no_show`
    - `confirmed` → `completed`, `cancelled`, `no_show`
- **`Appointment`** (aggregate root): `id`, `provider_id`, `patient: PatientContact`, `time_slot`, `status`, `reason` (máx. 500), `created_at`, `updated_at`.
  - `schedule(...)` (fábrica): no permite inicio en el pasado.
  - `reschedule(new_slot, now)`: no permitido en estado terminal; no permite inicio en el pasado.
  - `change_status(next_status, now)`: valida la transición.
  - Opcional: registrar eventos de dominio (`AppointmentScheduled`, `AppointmentRescheduled`, `AppointmentStatusChanged`) en una lista interna para un futuro contexto `notifications`.

### Reglas de negocio (todas con prueba unitaria)
1. `TimeSlot` sin zona horaria → `InvalidTimeSlotError`.
2. `ends_at <= starts_at` o duración > 4 h → `InvalidTimeSlotError`.
3. Inicio en el pasado al agendar o reprogramar → `InvalidTimeSlotError`.
4. Profesional inexistente → `ProviderNotFoundError` (404).
5. Profesional inactivo → `ProviderUnavailableError` (422).
6. El slot debe caer completo dentro de un `WorkingBlock` del profesional, evaluado en su zona horaria → `OutsideWorkingHoursError` (422).
7. Solapamiento con otra cita activa del mismo profesional → `SlotOverlapError` (409). En reprogramación se excluye la propia cita.
8. Transición de estado inválida → `InvalidStatusTransitionError` (422).
9. Reprogramar una cita terminal → `InvalidStatusTransitionError` (422).

### Casos de uso
| Caso de uso | Flujo |
|---|---|
| `ScheduleAppointment` | Construir `TimeSlot` → `ProviderGateway.get_snapshot` (reglas 4–6) → `repo.find_overlapping_active` (regla 7) → `Appointment.schedule` → `repo.add` → `uow.commit()`. |
| `RescheduleAppointment` | Obtener cita (404) → nuevo `TimeSlot` → `appointment.ensure_can_reschedule` (reglas 3 y 9, sin modificar) → reglas 4–6 con el snapshot → solapamiento excluyendo su id (regla 7) → `appointment.reschedule` → `repo.update` → `uow.commit()`. Todas las reglas se comprueban **antes** de modificar la cita: si alguna falla, la cita queda igual y no se hace commit. |
| `ChangeAppointmentStatus` | Obtener cita (404) → `appointment.change_status` → `repo.update` → `uow.commit()`. |
| `GetAppointment` | Obtener por id (404). |
| `ListAppointments` | Filtros `provider_id`, `status`, `date_from`, `date_to`, `limit` (1–100), `offset`; orden `sort_by`/`sort_dir`, por defecto `starts_at` ascendente (desempate por `starts_at` e `id`). Parámetros inválidos → `InvalidQueryError` (`validation_error`, 422), error de aplicación que respalda la validación de Pydantic. |
| `ListBusySlots` | Consulta usada por el adaptador `BusySlotsReader` de `providers`. Devuelve `BusySlot` (DTO de aplicación con `starts_at`/`ends_at` en UTC), no el value object `TimeSlot`. |

Los repositorios de ambos contextos exponen la búsqueda paginada como `search(...)`, no `list(...)`: dentro de un `Protocol`, un método llamado `list` oculta el tipo `list[...]` en las anotaciones. Devuelve `(items, total)`, donde el total ignora `limit` y `offset`.

`Appointment` registra eventos de dominio (`AppointmentScheduled`, `AppointmentRescheduled`, `AppointmentStatusChanged`) que se obtienen con `pull_events()`. Todavía ningún contexto los consume.

### Tabla `appointments`
- `id UUID PK`
- `provider_id UUID NOT NULL FK providers(id) ON DELETE RESTRICT` (índice)
- `patient_name VARCHAR(120) NOT NULL`
- `patient_email VARCHAR(180) NOT NULL`
- `starts_at TIMESTAMPTZ NOT NULL`, `ends_at TIMESTAMPTZ NOT NULL`
- `status VARCHAR(16) NOT NULL` (índice) con `CHECK (status IN ('scheduled','confirmed','completed','cancelled','no_show'))`
- `reason TEXT NULL`
- `created_at TIMESTAMPTZ NOT NULL`, `updated_at TIMESTAMPTZ NOT NULL`
- `CHECK (ends_at > starts_at)`
- Índice compuesto `(provider_id, starts_at, ends_at)`

### Defensa contra condiciones de carrera
La verificación de solapamiento en el caso de uso no basta si dos peticiones llegan a la vez. La garantía final la da PostgreSQL con una restricción de exclusión, creada en una migración Alembic con `op.execute`:

```sql
CREATE EXTENSION IF NOT EXISTS btree_gist;

ALTER TABLE appointments
  ADD CONSTRAINT appointments_no_overlap
  EXCLUDE USING gist (
    provider_id WITH =,
    tstzrange(starts_at, ends_at, '[)') WITH &&
  )
  WHERE (status IN ('scheduled', 'confirmed'));
```

El repositorio captura `sqlalchemy.exc.IntegrityError` cuyo nombre de restricción sea `appointments_no_overlap` y lanza `SlotOverlapError`. Esto se documenta en un ADR y se prueba en integración con dos inserciones concurrentes.

Detalles de la implementación (`scheduling/infrastructure/repositories.py`):
- **Candado por profesional.** Dos inserciones simultáneas que chocan en una restricción de exclusión pueden producir un *deadlock* en PostgreSQL: cada una inserta su entrada en el índice y espera a la transacción de la otra para comprobar la restricción. La víctima recibe `deadlock_detected` (un `OperationalError`, que llegaría como 500). Por eso, antes de escribir una cita en estado `scheduled` o `confirmed`, el repositorio toma `pg_advisory_xact_lock` con una clave derivada del `provider_id`. El segundo escritor llega a la restricción solo cuando el primero ya terminó su transacción, y falla de inmediato con `409 slot_overlap`. El candado es por transacción, así que también funciona detrás del Transaction pooler de Supabase. La restricción sigue siendo la garantía final: también protege escrituras que no pasen por el repositorio.
- **Bloqueo de la cita al modificarla.** `RescheduleAppointment` y `ChangeAppointmentStatus` cargan la cita con `get_for_update` (`SELECT ... FOR UPDATE`), no con `get`. Sin ese bloqueo, dos peticiones simultáneas validan el mismo estado antiguo y gana la última: "cancelar" y "reprogramar" a la vez dejaban la cita otra vez en `scheduled`. Con él, la segunda espera, lee el estado que dejó la primera y, si ya no es válido, responde `422 invalid_status_transition`. La fila se bloquea siempre antes que la agenda del profesional. Las consultas siguen usando `get` y no bloquean.
- **SAVEPOINT.** `add` y `update` hacen `flush` dentro de `session.begin_nested()`. Si la restricción salta, solo se revierte el savepoint y la sesión queda utilizable; la dependencia `get_session` igualmente revierte toda la transacción, porque el error sale del endpoint.
- Las pruebas de integración cubren la carrera de dos formas: dos `POST` simultáneos con `asyncio.gather`, y una variante que detiene ambas peticiones justo después de la verificación previa del caso de uso, para que siempre sea la base de datos la que detecta el segundo.

---

## Persistencia (SQLAlchemy 2.0)
- Modelos con `Mapped[...]` y `mapped_column`, tipos `Uuid`, `DateTime(timezone=True)`, `Time`, `SmallInteger`.
- Los modelos ORM nunca salen de `infrastructure/`. Los repositorios devuelven entidades de dominio vía `mappers.py`.
- Repositorios reciben la `AsyncSession` por constructor; no hacen `commit` (lo hace la Unit of Work).
- `alembic/env.py` importa los `models.py` de todos los contextos para que `--autogenerate` los vea, y lee la URL desde `Settings`. Alembic corre en modo async con el mismo driver asyncpg.
- Convención de nombres de restricciones en `Base.metadata` (`ix_`, `uq_`, `ck_`, `fk_`, `pk_`) para migraciones estables. En los modelos los `CHECK` llevan nombres cortos (`name="weekday_range"` produce `ck_provider_working_blocks_weekday_range`); en las migraciones el nombre completo va dentro de `op.f()`, porque Alembic aplica la convención también a sus operaciones.
- La migración inicial `0001_initial_schema` se escribió a mano con el esquema completo de los dos contextos. `alembic check` verifica en local que los modelos coinciden con ella.
- Los listados ordenan el texto con la intercalación ICU `natural_es` (`es-u-kn-true`, migración `0002_natural_sort_collation`), que compara los números por su valor: 1, 2, 10 y no 1, 10, 2. Se aplica en el `ORDER BY` con `natural_text` (`shared/infrastructure/sorting.py`); las columnas conservan la suya.
- Las tres tablas tienen RLS activado sin políticas: el backend se conecta como dueño de las tablas (RLS no lo afecta) y la API automática de Supabase no puede leerlas ni escribirlas.

## Presentación (FastAPI + Pydantic v2)
- Schemas de entrada con `AwareDatetime` (rechaza fechas sin zona horaria), `EmailStr`, `Field(min_length, max_length)` y `model_validator` para `ends_at > starts_at`.
- Schemas de salida con `ConfigDict(from_attributes=True)` cuando aplique; la conversión entidad → response se hace en una función `to_response` (en el router de `providers` y en `schemas.py` de `scheduling`).
- Las horas de jornada se aceptan y se devuelven como `HH:MM`. Las validaciones que comparan dos campos (`end_time > start_time`, `ends_at > starts_at`, `date_to >= date_from`) son `field_validator` sobre el segundo campo, para que `details[].field` nombre ese campo (con un `model_validator`, `field` quedaría vacío).
- Routers registrados en `app/main.py` con prefijo `settings.API_V1_PREFIX`.
- Dependencias en `infrastructure/dependencies.py` de cada contexto: repositorios, adaptadores (`get_provider_gateway(session)`, `get_busy_slots_reader(session)`) y una factoría por caso de uso. El router recibe los casos de uso ya construidos (`Depends(get_schedule_appointment_use_case)`).
- Las dependencias comunes están una sola vez en `app/shared/presentation/dependencies.py`: `SessionDep` (sobre `get_session` de `shared/infrastructure/db.py`), `get_clock()` y `get_uow(session)`. Así las pruebas reemplazan la sesión y el reloj de toda la app con un único override. FastAPI resuelve `get_session` una vez por petición, de modo que los dos contextos comparten la misma sesión y transacción.
- Los adaptadores entre contextos (`scheduling/infrastructure/adapters.py`, `providers/infrastructure/adapters.py`) son los únicos módulos que importan el otro contexto, y solo su capa `application` y su repositorio concreto. El "no existe" de `GetProvider` se reconoce por la `EntityNotFoundError` del kernel compartido, sin importar el dominio de `providers`.
- Cada endpoint con `summary`, `description`, `responses` documentando sus errores y ejemplos en los schemas (`json_schema_extra`), para que `/docs` luzca en el portafolio.

## Mapeo de errores (handlers globales en `main.py`)
Formato único de error en `docs/04-api-contract.md`.

| Excepción | HTTP | `code` |
|---|---|---|
| `EntityNotFoundError` y subclases (`AppointmentNotFoundError`, `ProviderNotFoundError`) | 404 | `not_found` |
| `SlotOverlapError` | 409 | `slot_overlap` |
| `InvalidTimeSlotError` | 422 | `invalid_time_slot` |
| `InvalidStatusTransitionError` | 422 | `invalid_status_transition` |
| `OutsideWorkingHoursError` | 422 | `outside_working_hours` |
| `ProviderUnavailableError` | 422 | `provider_unavailable` |
| `OverlappingWorkingBlocksError` | 422 | `overlapping_working_blocks` |
| Otras `DomainError` | 422 | su `code` |
| `RequestValidationError` (Pydantic) | 422 | `validation_error` con `details` por campo |
| Excepción no controlada | 500 | `internal_error` (sin filtrar trazas; se registra en logs) |

## Pruebas backend
- **Unitarias (`tests/unit/`)**: sin base de datos ni red. Los dobles comunes (`FixedClock`, `FakeUnitOfWork`) están en `tests/unit/fakes.py`; los de cada contexto (`InMemoryAppointmentRepository`, `FakeProviderGateway`, `InMemoryProviderRepository`, `FakeBusySlotsReader`) en `tests/unit/<contexto>/fakes.py`. Cubrir cada regla de negocio, cada transición válida e inválida, bordes de solapamiento (citas contiguas `10:00–10:30` y `10:30–11:00` no se solapan), zona horaria y cálculo de disponibilidad.
- **Integración (`tests/integration/`)**: PostgreSQL real (`TEST_DATABASE_URL`). Fixture de sesión que aplica migraciones Alembic una vez y limpia tablas entre pruebas (`TRUNCATE ... CASCADE`). Cliente `httpx.AsyncClient` con `ASGITransport`. Cubrir todos los endpoints, códigos y formato de error, y la prueba de concurrencia (dos `POST` simultáneos con `asyncio.gather` → un `201` y un `409`).
- Marcar integración con `@pytest.mark.integration` para poder correr solo unitarias.
- Configurar `asyncio_mode = "auto"` en `pyproject.toml`.

## Seed (`app/scripts/seed.py`)
Idempotente (usa IDs fijos o `ON CONFLICT DO NOTHING`). Crea 4–6 profesionales de distintas especialidades con horario lunes–viernes en `America/Bogota`, y 10–15 citas en los próximos 7 días con estados variados. Las fechas se calculan relativas a "hoy" para que la demo siempre tenga datos futuros.

---

## Apéndice: código de referencia del dominio `scheduling`

Punto de partida revisado del diseño acordado. Se puede ajustar, pero respetando las reglas anteriores.

### `app/shared/domain/exceptions.py`
```python
class DomainError(Exception):
    """Base de los errores de reglas de negocio."""

    code: str = "domain_error"

    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


class EntityNotFoundError(DomainError):
    code = "not_found"


class BusinessRuleViolation(DomainError):
    code = "business_rule_violation"


class ConflictError(DomainError):
    code = "conflict"
```

### `app/shared/domain/clock.py`
```python
from datetime import UTC, datetime
from typing import Protocol


class Clock(Protocol):
    def now(self) -> datetime: ...


class SystemClock:
    def now(self) -> datetime:
        return datetime.now(UTC)
```

### `app/contexts/scheduling/domain/exceptions.py`
```python
from app.shared.domain.exceptions import (
    BusinessRuleViolation,
    ConflictError,
    EntityNotFoundError,
)


class AppointmentNotFoundError(EntityNotFoundError):
    pass


class ProviderNotFoundError(EntityNotFoundError):
    pass


class InvalidTimeSlotError(BusinessRuleViolation):
    code = "invalid_time_slot"


class InvalidStatusTransitionError(BusinessRuleViolation):
    code = "invalid_status_transition"


class InvalidPatientDataError(BusinessRuleViolation):
    code = "invalid_patient_data"


class ProviderUnavailableError(BusinessRuleViolation):
    code = "provider_unavailable"


class OutsideWorkingHoursError(BusinessRuleViolation):
    code = "outside_working_hours"


class SlotOverlapError(ConflictError):
    code = "slot_overlap"
```

### `app/contexts/scheduling/domain/value_objects.py`
```python
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from enum import StrEnum

from .exceptions import (
    InvalidPatientDataError,
    InvalidStatusTransitionError,
    InvalidTimeSlotError,
)

MAX_APPOINTMENT_DURATION = timedelta(hours=4)


class AppointmentStatus(StrEnum):
    SCHEDULED = "scheduled"
    CONFIRMED = "confirmed"
    COMPLETED = "completed"
    CANCELLED = "cancelled"
    NO_SHOW = "no_show"

    @property
    def is_terminal(self) -> bool:
        return self in _TERMINAL

    @property
    def blocks_schedule(self) -> bool:
        return self in _BLOCKING

    def transition_to(self, next_status: "AppointmentStatus") -> "AppointmentStatus":
        if next_status not in _ALLOWED[self]:
            raise InvalidStatusTransitionError(
                f"No se puede cambiar el estado de '{self.value}' a '{next_status.value}'."
            )
        return next_status


_TERMINAL = frozenset(
    {AppointmentStatus.COMPLETED, AppointmentStatus.CANCELLED, AppointmentStatus.NO_SHOW}
)
_BLOCKING = frozenset({AppointmentStatus.SCHEDULED, AppointmentStatus.CONFIRMED})
_ALLOWED: dict[AppointmentStatus, frozenset[AppointmentStatus]] = {
    AppointmentStatus.SCHEDULED: frozenset(
        {AppointmentStatus.CONFIRMED, AppointmentStatus.CANCELLED, AppointmentStatus.NO_SHOW}
    ),
    AppointmentStatus.CONFIRMED: frozenset(
        {AppointmentStatus.COMPLETED, AppointmentStatus.CANCELLED, AppointmentStatus.NO_SHOW}
    ),
    AppointmentStatus.COMPLETED: frozenset(),
    AppointmentStatus.CANCELLED: frozenset(),
    AppointmentStatus.NO_SHOW: frozenset(),
}


@dataclass(frozen=True, slots=True)
class TimeSlot:
    starts_at: datetime
    ends_at: datetime

    def __post_init__(self) -> None:
        if self.starts_at.tzinfo is None or self.ends_at.tzinfo is None:
            raise InvalidTimeSlotError("Las fechas deben incluir zona horaria.")
        start = self.starts_at.astimezone(UTC)
        end = self.ends_at.astimezone(UTC)
        if end <= start:
            raise InvalidTimeSlotError("La hora de fin debe ser posterior a la de inicio.")
        if end - start > MAX_APPOINTMENT_DURATION:
            raise InvalidTimeSlotError("Una cita no puede durar más de 4 horas.")
        object.__setattr__(self, "starts_at", start)
        object.__setattr__(self, "ends_at", end)

    def overlaps(self, other: "TimeSlot") -> bool:
        # Intervalos semiabiertos [inicio, fin): citas contiguas no se solapan.
        return self.starts_at < other.ends_at and other.starts_at < self.ends_at

    def starts_before(self, moment: datetime) -> bool:
        return self.starts_at < moment.astimezone(UTC)


@dataclass(frozen=True, slots=True)
class PatientContact:
    name: str
    email: str

    def __post_init__(self) -> None:
        name = " ".join(self.name.split())
        email = self.email.strip().lower()
        if not 2 <= len(name) <= 120:
            raise InvalidPatientDataError("El nombre del paciente debe tener entre 2 y 120 caracteres.")
        if "@" not in email or len(email) > 180:
            raise InvalidPatientDataError("El correo del paciente no es válido.")
        object.__setattr__(self, "name", name)
        object.__setattr__(self, "email", email)
```

### `app/contexts/scheduling/domain/entities.py`
```python
from dataclasses import dataclass, field
from datetime import datetime
from uuid import UUID, uuid4

from .exceptions import InvalidStatusTransitionError, InvalidTimeSlotError
from .value_objects import AppointmentStatus, PatientContact, TimeSlot


@dataclass(slots=True)
class Appointment:
    provider_id: UUID
    patient: PatientContact
    time_slot: TimeSlot
    created_at: datetime
    updated_at: datetime
    status: AppointmentStatus = AppointmentStatus.SCHEDULED
    reason: str | None = None
    id: UUID = field(default_factory=uuid4)

    @classmethod
    def schedule(
        cls,
        *,
        provider_id: UUID,
        patient: PatientContact,
        time_slot: TimeSlot,
        now: datetime,
        reason: str | None = None,
    ) -> "Appointment":
        if time_slot.starts_before(now):
            raise InvalidTimeSlotError("No se puede agendar una cita en el pasado.")
        clean_reason = reason.strip() if reason else None
        return cls(
            provider_id=provider_id,
            patient=patient,
            time_slot=time_slot,
            reason=clean_reason or None,
            created_at=now,
            updated_at=now,
        )

    def reschedule(self, new_slot: TimeSlot, *, now: datetime) -> None:
        if self.status.is_terminal:
            raise InvalidStatusTransitionError(
                f"No se puede reprogramar una cita en estado '{self.status.value}'."
            )
        if new_slot.starts_before(now):
            raise InvalidTimeSlotError("La nueva fecha no puede estar en el pasado.")
        self.time_slot = new_slot
        self.updated_at = now

    def change_status(self, next_status: AppointmentStatus, *, now: datetime) -> None:
        self.status = self.status.transition_to(next_status)
        self.updated_at = now
```

### `app/contexts/scheduling/domain/repositories.py`
```python
from datetime import datetime
from typing import Protocol
from uuid import UUID

from .entities import Appointment
from .value_objects import AppointmentStatus


class AppointmentRepository(Protocol):
    async def get(self, appointment_id: UUID) -> Appointment | None: ...

    async def get_for_update(self, appointment_id: UUID) -> Appointment | None: ...

    async def add(self, appointment: Appointment) -> None: ...

    async def update(self, appointment: Appointment) -> None: ...

    async def find_overlapping_active(
        self,
        *,
        provider_id: UUID,
        starts_at: datetime,
        ends_at: datetime,
        exclude_id: UUID | None = None,
    ) -> list[Appointment]: ...

    async def list(
        self,
        *,
        provider_id: UUID | None = None,
        status: AppointmentStatus | None = None,
        date_from: datetime | None = None,
        date_to: datetime | None = None,
        limit: int = 20,
        offset: int = 0,
    ) -> tuple[list[Appointment], int]: ...
```

### `app/contexts/scheduling/application/ports.py`
```python
from dataclasses import dataclass
from datetime import time
from typing import Protocol
from uuid import UUID


@dataclass(frozen=True, slots=True)
class WorkingWindow:
    weekday: int  # 0 = lunes
    start_time: time
    end_time: time


@dataclass(frozen=True, slots=True)
class ProviderSnapshot:
    id: UUID
    is_active: bool
    timezone: str
    working_windows: tuple[WorkingWindow, ...]


class ProviderGateway(Protocol):
    async def get_snapshot(self, provider_id: UUID) -> ProviderSnapshot | None: ...
```

### `app/contexts/scheduling/application/use_cases.py` (extracto)
```python
from uuid import UUID
from zoneinfo import ZoneInfo

from app.shared.application.unit_of_work import UnitOfWork
from app.shared.domain.clock import Clock

from ..domain.entities import Appointment
from ..domain.exceptions import (
    AppointmentNotFoundError,
    OutsideWorkingHoursError,
    ProviderNotFoundError,
    ProviderUnavailableError,
    SlotOverlapError,
)
from ..domain.repositories import AppointmentRepository
from ..domain.value_objects import AppointmentStatus, PatientContact, TimeSlot
from .commands import (
    ChangeAppointmentStatusCommand,
    RescheduleAppointmentCommand,
    ScheduleAppointmentCommand,
)
from .ports import ProviderGateway, ProviderSnapshot


def _ensure_within_working_hours(slot: TimeSlot, provider: ProviderSnapshot) -> None:
    tz = ZoneInfo(provider.timezone)
    local_start = slot.starts_at.astimezone(tz)
    local_end = slot.ends_at.astimezone(tz)
    if local_start.date() != local_end.date():
        raise OutsideWorkingHoursError("La cita debe empezar y terminar el mismo día.")
    fits = any(
        window.weekday == local_start.weekday()
        and window.start_time <= local_start.time()
        and local_end.time() <= window.end_time
        for window in provider.working_windows
    )
    if not fits:
        raise OutsideWorkingHoursError("El horario está fuera de la jornada del profesional.")


class _AppointmentUseCase:
    def __init__(
        self,
        repository: AppointmentRepository,
        providers: ProviderGateway,
        uow: UnitOfWork,
        clock: Clock,
    ) -> None:
        self._repository = repository
        self._providers = providers
        self._uow = uow
        self._clock = clock

    async def _get_appointment(self, appointment_id: UUID) -> Appointment:
        appointment = await self._repository.get_for_update(appointment_id)
        if appointment is None:
            raise AppointmentNotFoundError(f"No existe la cita {appointment_id}.")
        return appointment

    async def _get_available_provider(self, provider_id: UUID) -> ProviderSnapshot:
        provider = await self._providers.get_snapshot(provider_id)
        if provider is None:
            raise ProviderNotFoundError(f"No existe el profesional {provider_id}.")
        if not provider.is_active:
            raise ProviderUnavailableError("El profesional no está recibiendo citas.")
        return provider

    async def _ensure_no_overlap(
        self, provider_id: UUID, slot: TimeSlot, exclude_id: UUID | None = None
    ) -> None:
        overlapping = await self._repository.find_overlapping_active(
            provider_id=provider_id,
            starts_at=slot.starts_at,
            ends_at=slot.ends_at,
            exclude_id=exclude_id,
        )
        if overlapping:
            raise SlotOverlapError("El profesional ya tiene una cita activa en ese horario.")


class ScheduleAppointment(_AppointmentUseCase):
    async def execute(self, cmd: ScheduleAppointmentCommand) -> Appointment:
        slot = TimeSlot(starts_at=cmd.starts_at, ends_at=cmd.ends_at)
        provider = await self._get_available_provider(cmd.provider_id)
        _ensure_within_working_hours(slot, provider)
        await self._ensure_no_overlap(cmd.provider_id, slot)

        appointment = Appointment.schedule(
            provider_id=cmd.provider_id,
            patient=PatientContact(name=cmd.patient_name, email=cmd.patient_email),
            time_slot=slot,
            reason=cmd.reason,
            now=self._clock.now(),
        )
        await self._repository.add(appointment)
        await self._uow.commit()
        return appointment


class RescheduleAppointment(_AppointmentUseCase):
    async def execute(self, cmd: RescheduleAppointmentCommand) -> Appointment:
        appointment = await self._get_appointment(cmd.appointment_id)
        new_slot = TimeSlot(starts_at=cmd.starts_at, ends_at=cmd.ends_at)
        provider = await self._get_available_provider(appointment.provider_id)
        _ensure_within_working_hours(new_slot, provider)

        appointment.reschedule(new_slot, now=self._clock.now())
        await self._ensure_no_overlap(appointment.provider_id, new_slot, exclude_id=appointment.id)

        await self._repository.update(appointment)
        await self._uow.commit()
        return appointment


class ChangeAppointmentStatus(_AppointmentUseCase):
    async def execute(self, cmd: ChangeAppointmentStatusCommand) -> Appointment:
        appointment = await self._get_appointment(cmd.appointment_id)
        appointment.change_status(AppointmentStatus(cmd.next_status), now=self._clock.now())
        await self._repository.update(appointment)
        await self._uow.commit()
        return appointment
```

Notas sobre el extracto:
- `cmd.next_status` llega ya validado como `AppointmentStatus` desde Pydantic; la conversión explícita protege a otros llamadores.
- Si se prefieren clases de caso de uso más pequeñas, `ChangeAppointmentStatus` no necesita `ProviderGateway`; se puede separar la clase base. Lo importante es que las dependencias se inyecten por constructor.
