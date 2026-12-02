# ADR 0002 — Driver de PostgreSQL: asyncpg en lugar de psycopg 3

- **Estado:** Aceptada
- **Fecha:** 2026-12-01
- **Fase:** transversal (backend, persistencia)

## Contexto

El backend usaba SQLAlchemy async con `psycopg[binary]` 3. En Windows nativo, el backend no arranca y Alembic no migra:

```
psycopg.InterfaceError: Psycopg cannot use the 'ProactorEventLoop' to run in async mode.
```

En Windows, Python usa `ProactorEventLoop` por defecto, y psycopg 3 en modo async solo funciona con `SelectorEventLoop`. En Linux, WSL y macOS no hay problema. Para usar psycopg en Windows habría que forzar `SelectorEventLoop` en cada punto de entrada que crea un event loop: uvicorn, Alembic, pytest, el seed y cualquier script futuro.

El proyecto tiene que funcionar igual en Windows, WSL, Linux y macOS, sin pasos distintos según la plataforma.

## Decisión

Usar **asyncpg** como driver (`postgresql+asyncpg://...`) en la app, en Alembic y en las pruebas.

- `asyncpg` funciona con cualquier event loop de asyncio, incluido `ProactorEventLoop`, y publica wheels para Windows, macOS y Linux.
- `sqlalchemy[asyncio]` sube a `>=2.1`. Desde esa versión SQLAlchemy envuelve los errores de asyncpg y expone la excepción original en `DBAPIError.driver_exception`. El repositorio de citas lee de ahí el `constraint_name` para traducir `appointments_no_overlap` a `SlotOverlapError` (409).
- Con `DB_DISABLE_PREPARED_STATEMENTS=true` (Transaction pooler de Supabase, puerto `6543`), el engine pasa a asyncpg `statement_cache_size=0`, `prepared_statement_cache_size=0` y un `prepared_statement_name_func` que genera un nombre único (`__asyncpg_<uuid>__`) por sentencia. Así dos conexiones del servidor detrás del pooler no chocan con el mismo nombre de sentencia.

## Alternativas consideradas

- **Seguir con psycopg y forzar `SelectorEventLoop` en Windows:** obliga a repetir el ajuste en cada punto de entrada, y si se olvida uno, el error vuelve. Además, `uvicorn --reload` no se puede usar con un script de arranque propio.
- **Desarrollar solo en WSL o Docker:** evita el problema, pero deja el proyecto roto para quien lo clona en Windows.

## Consecuencias

- Las URLs de conexión usan `postgresql+asyncpg://` (`.env`, `.env.example`, CI, Railway). Una URL con `postgresql+psycopg://` deja de funcionar porque ese paquete ya no está instalado.
- asyncpg tipa los parámetros con más rigor que psycopg (por ejemplo, no convierte un `str` en un `int`). Las pruebas de integración ejercitan todas las consultas actuales contra PostgreSQL real.
- Si se usa el Transaction pooler, las sentencias preparadas con nombre único pueden acumularse en las conexiones del servidor hasta que estas se reciclen. La configuración recomendada sigue siendo el Session pooler (puerto `5432`), que no necesita este modo.
