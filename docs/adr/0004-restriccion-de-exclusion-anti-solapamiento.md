# ADR 0004 — Restricción de exclusión de PostgreSQL contra citas solapadas

- **Estado:** Aceptada
- **Fecha:** 2026-12-02
- **Fase:** 3 (persistencia y API)

## Contexto

Un profesional no puede tener dos citas activas (`scheduled` o `confirmed`) que se solapen. El caso de uso `ScheduleAppointment` lo comprueba con `find_overlapping_active` antes de guardar, pero esa comprobación no basta con peticiones concurrentes. Si dos peticiones piden el mismo hueco a la vez, las dos pueden pasar la verificación antes de que ninguna haya guardado, y se crearían dos citas en el mismo horario.

El roadmap exige que dos peticiones concurrentes para el mismo hueco produzcan exactamente una cita y un `409`.

## Decisión

La garantía final es una **restricción de exclusión** de PostgreSQL, creada en la migración `0001_initial_schema`:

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

- `tstzrange(..., '[)')` usa intervalos semiabiertos, igual que `TimeSlot.overlaps` en el dominio: las citas contiguas (`10:00–10:30` y `10:30–11:00`) no chocan.
- El `WHERE` limita la restricción a las citas activas: una cita cancelada, completada o marcada como `no_show` libera el hueco.
- `btree_gist` hace falta para comparar `provider_id` (UUID) por igualdad dentro de un índice GiST. Supabase lo permite en el plan Free.

El repositorio de citas (`scheduling/infrastructure/repositories.py`) completa la decisión:

- **Traducción del error:** si la escritura viola `appointments_no_overlap`, lee el `constraint_name` de la excepción original de asyncpg (ver ADR 0002) y lanza `SlotOverlapError`, que el handler global convierte en `409 slot_overlap`. Cualquier otra violación de integridad se propaga sin cambios.
- **Candado por profesional:** antes de escribir una cita activa toma `pg_advisory_xact_lock` con una clave derivada del `provider_id`. Sin él, dos inserciones que chocan en una restricción de exclusión pueden acabar en *deadlock*: PostgreSQL abortaría una con `deadlock_detected` y el cliente recibiría un `500` en vez de un `409`. Con el candado, la segunda escritura espera a que termine la primera y falla de inmediato con la restricción. El candado dura lo que la transacción, así que también funciona detrás del Transaction pooler de Supabase.
- **SAVEPOINT:** `add` y `update` hacen `flush` dentro de `session.begin_nested()`, para que una violación solo revierta el savepoint y la sesión siga utilizable.

La comprobación previa del caso de uso se mantiene: resuelve el caso normal con un mensaje claro y sin llegar a la base de datos.

## Alternativas consideradas

- **Solo la comprobación en el caso de uso:** falla con peticiones concurrentes, que es justo el caso que hay que cubrir.
- **Aislamiento `SERIALIZABLE`:** detecta el conflicto, pero lo devuelve como fallo de serialización genérico que habría que reintentar o distinguir de otros. Además, afecta a todas las transacciones, no solo a las de citas.
- **Bloquear filas con `SELECT ... FOR UPDATE`:** no hay ninguna fila que bloquear cuando el hueco está libre. Habría que bloquear la fila del profesional, lo que mete a `scheduling` en la tabla de otro contexto.
- **Restricción `UNIQUE (provider_id, starts_at)`:** solo impide citas que empiezan a la misma hora, no las que se solapan con duraciones distintas.

## Consecuencias

- La regla se cumple incluso para escrituras que no pasan por la API (scripts, consultas manuales), no solo para las del repositorio.
- La regla vive en dos sitios: en el dominio, para las pruebas unitarias y el mensaje de error, y en la base de datos, como garantía. Si la semántica de solapamiento cambia, hay que cambiar ambos y escribir una migración.
- Depende de una característica propia de PostgreSQL. Cambiar de motor de base de datos obligaría a reemplazarla.
- Las pruebas de integración cubren la carrera (`tests/integration/scheduling/test_concurrency.py`): dos `POST` simultáneos, una variante que detiene ambas peticiones después de la comprobación previa para que sea la base de datos la que detecte el conflicto, y carreras repetidas sin *deadlocks*.
