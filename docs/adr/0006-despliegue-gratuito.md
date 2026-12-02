# ADR 0006 — Despliegue gratuito: Supabase, Railway y Vercel

- **Estado:** Aceptada
- **Fecha:** 2026-12-02
- **Fase:** 6 (despliegue y pulido)

## Contexto

ClinicFlow es un proyecto de portafolio: tiene que estar en línea de forma permanente, con una demo que cualquiera pueda abrir, y sin coste mensual. El tráfico esperado es muy bajo y esporádico (personas que revisan el portafolio).

Piezas a desplegar:

- PostgreSQL 16 con la extensión `btree_gist` (ver ADR 0004).
- El backend FastAPI, que aplica las migraciones de Alembic al arrancar.
- El frontend, una SPA estática generada por Vite.

## Decisión

| Pieza | Servicio | Plan |
|---|---|---|
| Base de datos | Supabase | Free |
| Backend | Railway | Free |
| Frontend | Vercel | Hobby |

**Supabase:**

- El backend se conecta por el **Session pooler** (puerto `5432` en `*.pooler.supabase.com`), que funciona por IPv4. La conexión directa de Supabase es solo IPv6.
- Las URLs usan `postgresql+asyncpg://` (ver ADR 0002). Con el Transaction pooler (puerto `6543`) habría que activar `DB_DISABLE_PREPARED_STATEMENTS=true`.
- El frontend nunca habla con Supabase: no se usa PostgREST ni `supabase-js`. Las tablas tienen RLS activado sin políticas, así que la API automática de Supabase no puede leerlas ni escribirlas. El backend se conecta como dueño de las tablas y RLS no lo afecta.

**Railway:**

- Servicio creado desde el repositorio con Root Directory `/backend`.
- Lo construye Railpack, el builder automático de Railway: instala con `uv` desde `pyproject.toml` y `uv.lock`, y toma Python 3.12 de `backend/.python-version`. No hay `Dockerfile`.
- Comando de arranque configurado en el panel: `alembic upgrade head && uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000}`. Cada despliegue aplica las migraciones pendientes antes de aceptar tráfico.
- Healthcheck en `/api/v1/health`. Railway no pone en servicio una versión nueva hasta que responde 2xx.
- Variables: `APP_ENV=production`, `DATABASE_URL`, `CORS_ORIGINS` (dominio de Vercel y `localhost:5173`) y `DEFAULT_TIMEZONE`. Con `APP_ENV=production` el backend no arranca si falta `DATABASE_URL`.
- Serverless activado: el servicio duerme tras unos minutos sin tráfico de salida y despierta con la siguiente petición.

**Vercel:**

- Root Directory `frontend`, `bun install`, `bun run build` y salida en `dist`.
- `VITE_API_URL` apunta al dominio `*.up.railway.app` del backend.
- `frontend/vercel.json` reescribe todas las rutas a `index.html` para que recargar una ruta de la SPA no devuelva `404`.

La configuración de Railway y Vercel se hace en sus paneles y no se versiona (`railway.json`/`railway.toml`), porque Railway marcó config-as-code como heredado. Los pasos están en `docs/01-architecture-and-deployment.md`.

## Alternativas consideradas

- **Render (Free Web Service) para el backend:** fue el destino inicial. Se reemplazó por Railway antes de desplegar (PR #7) por preferencia de uso de la plataforma.
- **Cloudflare Pages para el frontend:** es equivalente para una SPA estática (con `public/_redirects` en lugar de `vercel.json`). Se eligió Vercel, y el cambio no afectaría al código.
- **Plan Hobby de Railway (5 USD al mes):** no tiene el límite de 1 USD, pero ya no es gratuito. Es la salida si el crédito del plan Free no alcanza.
- **Base de datos en Railway en vez de Supabase:** consumiría el mismo crédito de 1 USD al mes que ya necesita el backend.

## Consecuencias

- **Coste cero, a cambio de cold starts.** La primera petición después de un rato sin tráfico tarda mientras el servicio de Railway despierta, y puede devolver `502`. En la comprobación de la Fase 6 (2026-12-02), con Serverless activado y tras 15 minutos sin tráfico, la primera petición a `/api/v1/health?db=true` tardó 8,5 s y las siguientes menos de 1 s, sin `502`. El frontend avisa si una petición tarda más de 3 s ("Conectando con el servidor...", ver ADR 0005) y ofrece "Reintentar" si la petición falla. El README lo explica.
- **El crédito de 1 USD al mes depende de que el servicio duerma.** Un proceso de unos 100 MB encendido todo el mes ya lo gasta. Si conexiones abiertas a la base de datos impiden que duerma, hay que ajustar el pool de SQLAlchemy, por ejemplo con `NullPool` en producción. Si el crédito se agota, el backend se detiene hasta el siguiente ciclo.
- **Supabase pausa los proyectos Free tras un periodo de inactividad.** Se reactivan desde el panel. Las migraciones y el seed son reproducibles e idempotentes, así que la base se puede reconstruir si hiciera falta.
- **Cada despliegue aplica migraciones.** Una migración que falle deja el despliegue sin pasar el healthcheck y Railway mantiene la versión anterior en servicio.
- El plan Free de Railway no admite dominio propio: el backend usa un dominio `*.up.railway.app`.
