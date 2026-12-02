# ADR 0003 — Backend organizado con DDD por bounded contexts

- **Estado:** Aceptada
- **Fecha:** 2026-12-02
- **Fase:** 1 a 3 (dominio `scheduling`, contexto `providers`, persistencia y API)

## Contexto

ClinicFlow tiene dos áreas de negocio con reglas propias:

- **Profesionales (`providers`):** especialidad, zona horaria, horario semanal y cálculo de huecos disponibles, incluidos los cambios de horario de verano.
- **Agenda (`scheduling`):** citas, transiciones de estado, horario laboral, fechas en el pasado y solapamientos.

Las dos áreas dependen una de la otra. Para agendar hay que saber si el profesional existe, está activo y trabaja a esa hora. Para calcular la disponibilidad hay que saber qué franjas ya están ocupadas. Además, el roadmap prevé contextos nuevos (`patients`, `notifications`, `billing`).

Con una estructura por capas técnicas (`models/`, `routers/`, `services/`), las reglas de las dos áreas acabarían mezcladas en los mismos módulos y cada contexto nuevo tocaría código existente.

## Decisión

Organizar el backend con **Domain-Driven Design por bounded contexts**. Cada contexto vive en `backend/app/contexts/<contexto>/` con cuatro capas:

| Capa | Contenido | Puede depender de |
|---|---|---|
| `domain/` | Entidades, value objects, excepciones y `Protocol` de repositorio. Python puro. | Biblioteca estándar y `app/shared/domain` |
| `application/` | Casos de uso, commands, queries y puertos hacia otros contextos. | `domain/` y `Protocol` (repositorios, puertos, Unit of Work) |
| `infrastructure/` | Modelos ORM, mappers, repositorios concretos, adaptadores y cableado de dependencias. | Todo lo anterior, SQLAlchemy |
| `presentation/` | Routers FastAPI delgados y schemas Pydantic. | `application/` y `infrastructure/dependencies.py` |

Reglas de comunicación entre contextos:

- Un contexto nunca importa entidades ni modelos ORM de otro. Se comunican por IDs y por **puertos** definidos en la capa `application/` del contexto que los necesita: `ProviderGateway` en `scheduling` devuelve un `ProviderSnapshot` propio, y `BusySlotsReader` en `providers` devuelve franjas ocupadas.
- Las implementaciones de esos puertos están en `infrastructure/adapters.py` y son los únicos módulos que importan el otro contexto, y solo su capa `application/` y su repositorio concreto.
- En la base de datos, la única referencia cruzada es la clave foránea `appointments.provider_id`.
- Las excepciones de dominio llevan un `code` y se traducen a HTTP solo en los exception handlers globales de `app/main.py`.

Lo común a todos los contextos (`DomainError`, `Clock`, `UnitOfWork`, engine y sesión, formato de error) está en el kernel compartido `app/shared/`.

## Alternativas consideradas

- **Capas técnicas sin contextos** (`models/`, `schemas/`, `routers/`, `services/`): es menos código al principio, pero mezcla las reglas de las dos áreas y no deja claro dónde va un contexto nuevo.
- **Modelos ORM como modelos de dominio:** ahorra los mappers, pero ata las reglas de negocio a SQLAlchemy y obliga a tener base de datos para probar cualquier regla.
- **Servicios separados por contexto:** el aislamiento es real, pero para una demo en planes gratuitos supone dos despliegues, dos bases y llamadas HTTP entre ellos. Los puertos dejan esa puerta abierta sin pagar ese coste ahora.

## Consecuencias

- Todas las reglas de negocio se prueban sin base de datos ni red (`tests/unit/`), con repositorios en memoria, puertos falsos y un reloj fijo.
- Hay más archivos por funcionalidad: cada entidad necesita modelo ORM, mapper y schema además de la clase de dominio.
- Un contexto nuevo sigue la misma plantilla y no modifica los existentes. Si necesita datos de otro contexto, define su propio puerto.
- Los límites se respetan por convención y revisión, no por una herramienta. Se pueden comprobar con `grep`: `domain/` no importa `fastapi`, `pydantic` ni `sqlalchemy`, y solo los `adapters.py` importan el otro contexto.
- Una petición que toca los dos contextos comparte la misma sesión y transacción, porque FastAPI resuelve `get_session` una vez por petición.
