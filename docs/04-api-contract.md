# Contrato de la API REST (`/api/v1`)

Fuente única de verdad compartida por backend y frontend. Si cambia un endpoint, se actualiza este documento en el mismo commit.

## Convenciones
- JSON en `snake_case`.
- IDs: UUID v4 en texto.
- Fechas y horas: ISO 8601 **con zona horaria** (`2026-12-02T15:00:00Z` o `2026-12-02T10:00:00-05:00`). Las respuestas siempre en UTC (`Z`). Peticiones con fechas sin zona horaria → `422 validation_error`.
- Fechas de calendario (`date`): `YYYY-MM-DD`. Horas de jornada (`time`): `HH:MM`.
- Paginación: `limit` (1–100, por defecto 20) y `offset` (≥ 0, por defecto 0).
- Orden de los listados: `sort_by` (columnas de cada endpoint) y `sort_dir` (`asc` por defecto, o `desc`). Se ordena antes de paginar. El texto se compara sin distinguir mayúsculas, con las reglas del español y con los números por su valor (`Paciente 2` antes que `Paciente 10`). Un valor no admitido → `422 validation_error`.

## Formato de error (todas las respuestas 4xx y 5xx)

```json
{
  "error": {
    "code": "slot_overlap",
    "message": "El profesional ya tiene una cita activa en ese horario.",
    "details": []
  }
}
```

Para `validation_error`, `details` lista los campos:

```json
{
  "error": {
    "code": "validation_error",
    "message": "La petición contiene datos inválidos.",
    "details": [
      { "field": "patient_email", "message": "value is not a valid email address" },
      { "field": "ends_at", "message": "ends_at debe ser posterior a starts_at" }
    ]
  }
}
```

`field` es la ruta del campo unida con puntos (`working_blocks.0.end_time`), sin el prefijo `body`.

| HTTP | `code` posibles |
|---|---|
| 404 | `not_found` |
| 409 | `slot_overlap` |
| 422 | `validation_error`, `invalid_time_slot`, `invalid_status_transition`, `outside_working_hours`, `provider_unavailable`, `overlapping_working_blocks`, `invalid_patient_data` |
| 429 | `rate_limited` |
| 500 | `internal_error` |

## Límite de peticiones
La API es pública y todavía no tiene autenticación, así que cualquiera puede leer y modificar los datos: **no se deben usar datos reales**. Mientras tanto, cada IP puede hacer 60 lecturas (`GET`) y 10 escrituras (`POST`, `PUT`, `PATCH`) por minuto, contadas por separado. Al pasarse, cualquier endpoint responde `429 rate_limited` con la cabecera `Retry-After` (segundos). Los *preflight* de CORS no cuentan.

---

## Salud

### `GET /health`
Query opcional: `db=true`.

`200`
```json
{ "status": "ok", "version": "0.1.0", "environment": "production", "database": "ok" }
```
`database` solo aparece con `db=true`; si la base no responde, el endpoint devuelve `503` con `"database": "unavailable"`.

---

## Profesionales

### `GET /providers`
Query: `specialty` (opcional, coincidencia exacta sin distinguir mayúsculas), `active_only` (bool, por defecto `true`), `sort_by`, `sort_dir`, `limit`, `offset`.

`sort_by`: `full_name` (por defecto), `specialty`, `timezone`, `schedule` o `status`. Los empates se resuelven por `full_name` e `id` ascendentes, para que las páginas sean estables.
- `schedule` compara el primer bloque de la semana (día y hora de inicio); los profesionales sin horario van al final en ambos sentidos.
- `status` ascendente pone primero a los activos.

`200`
```json
{
  "items": [
    {
      "id": "8c1e1f5e-3b2a-4f0f-9d43-3a3f6d9b1a10",
      "full_name": "Laura Gómez",
      "specialty": "Medicina general",
      "timezone": "America/Bogota",
      "is_active": true,
      "working_blocks": [
        { "weekday": 0, "start_time": "08:00", "end_time": "12:00", "slot_minutes": 30 }
      ],
      "created_at": "2026-11-28T15:00:00Z"
    }
  ],
  "total": 1,
  "limit": 20,
  "offset": 0
}
```

### `POST /providers`
```json
{
  "full_name": "Laura Gómez",
  "specialty": "Medicina general",
  "timezone": "America/Bogota",
  "working_blocks": [
    { "weekday": 0, "start_time": "08:00", "end_time": "12:00", "slot_minutes": 30 },
    { "weekday": 0, "start_time": "14:00", "end_time": "18:00", "slot_minutes": 30 }
  ]
}
```
Validaciones: `full_name` 2–120, `specialty` 2–80, `timezone` IANA válida, `weekday` 0–6, `start_time < end_time`, `slot_minutes` ∈ {15, 20, 30, 45, 60}, sin bloques solapados el mismo día.

Reglas del horario:
- `start_time` y `end_time` van en `HH:MM` (minutos exactos) y se interpretan en la zona horaria del profesional. Un bloque no puede terminar a medianoche: el fin máximo es `23:59`.
- Bloques contiguos del mismo día (`08:00–12:00` y `12:00–16:00`) no se solapan.
- `working_blocks` puede ser una lista vacía (o omitirse en el `POST`, por defecto `[]`): el profesional existe pero no ofrece huecos hasta que se le asigne un horario.
- `full_name` y `specialty` se normalizan: se recortan los extremos y se colapsan los espacios repetidos.
- En la respuesta los bloques salen ordenados por `weekday` y luego `start_time`.

Respuestas: `201` con el profesional (mismo formato que un item del listado) · `422`.

### `GET /providers/{provider_id}`
`200` profesional · `404`.

### `PUT /providers/{provider_id}/schedule`
Body: `{ "working_blocks": [ ... ] }`. Reemplaza el horario completo (mismas reglas que en el `POST`; una lista vacía deja al profesional sin horario). No afecta citas ya agendadas.
`200` profesional · `404` · `422`.

### `PATCH /providers/{provider_id}/status`
Body: `{ "is_active": false }`. `200` · `404` · `422`.

Idempotente: enviar el estado que el profesional ya tiene responde `200` sin cambios. Desactivar no cancela las citas existentes; solo impide agendar o reprogramar nuevas (`provider_unavailable`).

### `GET /providers/{provider_id}/availability?date=2026-12-02`
`date` es la fecha local del profesional (requerida).

`200`
```json
{
  "provider_id": "8c1e1f5e-3b2a-4f0f-9d43-3a3f6d9b1a10",
  "date": "2026-12-02",
  "timezone": "America/Bogota",
  "slots": [
    { "starts_at": "2026-12-02T13:00:00Z", "ends_at": "2026-12-02T13:30:00Z" },
    { "starts_at": "2026-12-02T13:30:00Z", "ends_at": "2026-12-02T14:00:00Z" }
  ]
}
```
`404` si el profesional no existe. Profesional inactivo o sin bloques ese día → `200` con `slots: []`.

- Un hueco cuyo inicio es exactamente el instante actual todavía se ofrece; los que empezaron antes no.
- Solo se ofrecen huecos que `POST /appointments` aceptaría (mismo criterio de horario laboral en la zona del profesional).
- En días de cambio de horario de verano cada hueco dura exactamente `slot_minutes` en tiempo real y nunca empieza en una hora local inexistente (ver `docs/02`, "Cálculo de disponibilidad").

---

## Citas

### Objeto `Appointment`
```json
{
  "id": "0b6a3c1d-5a7e-4a84-a3a9-1f2c8f1f7e55",
  "provider_id": "8c1e1f5e-3b2a-4f0f-9d43-3a3f6d9b1a10",
  "patient_name": "Ana Pérez",
  "patient_email": "ana.perez@example.com",
  "starts_at": "2026-12-02T15:00:00Z",
  "ends_at": "2026-12-02T15:30:00Z",
  "status": "scheduled",
  "reason": "Control anual",
  "allowed_transitions": ["confirmed", "cancelled", "no_show"],
  "created_at": "2026-11-28T15:00:00Z",
  "updated_at": "2026-11-28T15:00:00Z"
}
```
`allowed_transitions` lo calcula el backend desde la máquina de estados, para que el frontend no duplique reglas.

### `GET /appointments`
Query: `provider_id`, `status`, `date_from`, `date_to` (datetimes con zona horaria; filtra por `starts_at` en `[date_from, date_to)`), `sort_by`, `sort_dir`, `limit`, `offset`.

`sort_by`: `starts_at` (por defecto), `patient_name`, `provider_name` o `status`. Los empates se resuelven por `starts_at` e `id` ascendentes. `status` sigue el ciclo de vida: `scheduled`, `confirmed`, `completed`, `cancelled`, `no_show`.

`200`
```json
{ "items": [ /* Appointment */ ], "total": 42, "limit": 20, "offset": 0 }
```

### `POST /appointments`
```json
{
  "provider_id": "8c1e1f5e-3b2a-4f0f-9d43-3a3f6d9b1a10",
  "patient_name": "Ana Pérez",
  "patient_email": "ana.perez@example.com",
  "starts_at": "2026-12-02T10:00:00-05:00",
  "ends_at": "2026-12-02T10:30:00-05:00",
  "reason": "Control anual"
}
```
`201` Appointment (con cabecera `Location: /api/v1/appointments/{id}`) · `404` profesional · `409 slot_overlap` · `422` (`validation_error`, `invalid_time_slot`, `outside_working_hours`, `provider_unavailable`, `invalid_patient_data`).

### `GET /appointments/{appointment_id}`
`200` Appointment · `404`.

### `PATCH /appointments/{appointment_id}/reschedule`
```json
{ "starts_at": "2026-12-04T15:30:00-05:00", "ends_at": "2026-12-04T16:00:00-05:00" }
```
`200` Appointment · `404` · `409 slot_overlap` · `422` (`invalid_time_slot`, `invalid_status_transition`, `outside_working_hours`, `provider_unavailable`).

### `PATCH /appointments/{appointment_id}/status`
```json
{ "status": "confirmed" }
```
`status` ∈ `confirmed`, `completed`, `cancelled`, `no_show`.
`200` Appointment · `404` · `422 invalid_status_transition`.

---

## CORS
Orígenes permitidos desde `CORS_ORIGINS`. Métodos `GET, POST, PUT, PATCH, OPTIONS`. Cabeceras `Content-Type`. Sin credenciales (no hay autenticación en esta versión).
