# Frontend (React + TypeScript + Vite): `LiveRegion` accesible y pruebas

## Arquitectura

```text
src/
├── main.tsx                     # monta <App/>
├── index.css                    # Tailwind + capa base (foco visible, reduced motion)
├── app/
│   ├── App.tsx                  # AppProviders + RouterProvider
│   ├── providers.tsx            # QueryClientProvider + LiveRegionProvider
│   ├── router.tsx               # tabla de rutas; cada ruta declara handle.title
│   └── layout/
│       ├── RootLayout.tsx       # skip link, header, nav, <main>, SlowServerNotice, RouteAnnouncer
│       ├── NotFoundPage.tsx
│       └── messages.ts
├── shared/
│   ├── a11y/
│   │   ├── LiveRegionProvider.tsx
│   │   ├── useAnnouncer.ts      # contrato: tipos, contexto y hook
│   │   ├── RouteAnnouncer.tsx
│   │   ├── routeHandle.ts       # tipo de handle de las rutas
│   │   ├── useLoadingAnnouncement.ts
│   │   ├── VisuallyHidden.tsx
│   │   └── messages.ts          # textos y tiempos del sistema de anuncios
│   ├── api/
│   │   ├── client.ts            # apiFetch: fetch tipado, timeout, parseo del formato de error
│   │   ├── errors.ts            # ApiError (status, code, message, details); status 0 = red o timeout
│   │   ├── requestMonitor.ts    # avisa de peticiones lentas (> 3 s) y de su fin
│   │   ├── queryClient.ts       # createQueryClient: staleTime 30 s, retry solo en error de red
│   │   ├── schema.d.ts          # generado con openapi-typescript (no editar a mano)
│   │   ├── useSlowServerNotice.ts
│   │   ├── SlowServerNotice.tsx
│   │   └── messages.ts
│   ├── ui/                      # Button, TextField (también date/time), SelectField, TextAreaField, StatusBadge, Alert, Spinner, Pagination, ColumnHeader, PageTitle
│   └── lib/                     # dates.ts (Intl, zona del profesional), pagination.ts, sorting.ts, forms.ts (errores de RHF y 422)
├── modules/
│   ├── appointments/
│   │   ├── api.ts               # funciones y hooks de TanStack Query
│   │   ├── pages/               # AppointmentsListPage, NewAppointmentPage, AppointmentDetailPage
│   │   ├── components/          # AppointmentFilters, AppointmentTable, SlotPicker, StatusActions, RescheduleForm, NewAppointmentForm
│   │   ├── messages.ts          # títulos, estados y SlotPicker; agendaMessages.ts y newAppointmentMessages.ts por flujo
│   │   ├── schemas.ts           # Zod
│   │   └── __tests__/
│   └── providers/
│       ├── api.ts
│       ├── pages/               # ProvidersListPage, NewProviderPage
│       ├── components/          # ProviderTable, WeeklyScheduleEditor
│       ├── messages.ts
│       ├── schemas.ts
│       └── __tests__/
└── test/
    ├── setup.ts                 # jest-dom, vitest-axe, MSW server lifecycle
    ├── msw/handlers.ts
    ├── msw/server.ts
    └── render.tsx               # renderWithProviders(ui, { route, path }), renderApp(route), liveRegions()
```

Regla: los módulos no se importan entre sí salvo por su `api.ts` público. Todo lo compartido va a `shared/`.

## Rutas

| Ruta | Página | `handle.title` |
|---|---|---|
| `/` | redirige a `/appointments` | — |
| `/appointments` | Listado con filtros y paginación | Agenda de citas |
| `/appointments/new` | Crear cita | Nueva cita |
| `/appointments/:id` | Detalle, reprogramar, cambiar estado | Detalle de la cita |
| `/providers` | Listado de profesionales | Profesionales |
| `/providers/new` | Alta de profesional con horario semanal | Nuevo profesional |
| `*` | 404 | Página no encontrada |

El código de cada página se descarga al visitarla, con la propiedad `lazy` de la ruta (no con `React.lazy`): el router espera la descarga antes de cambiar de página, así que `RouteAnnouncer` siempre encuentra el `<h1>` nuevo. Mientras tanto, `<main>` lleva `aria-busy` y, si tarda más de 400 ms, se anuncia "Cargando página...". Si la descarga falla, `PageErrorBoundary` ofrece recargar sin perder la navegación.

Los filtros y la página del listado se guardan en la query string (`?status=confirmed&page=2`), para que se puedan compartir y recargar.

---

## Sistema centralizado `LiveRegion` (requisito clave)

### Componentes y API

**`LiveRegionProvider`** se monta una sola vez, al nivel más alto de la app, y renderiza **desde el primer render** dos nodos visualmente ocultos (los lectores de pantalla ignoran regiones que aparecen después del contenido que anuncian):

```tsx
<div data-testid="live-region-polite" aria-live="polite" aria-atomic="true" className="sr-only" />
<div data-testid="live-region-assertive" aria-live="assertive" aria-atomic="true" className="sr-only" />
```

Expone por contexto:

```ts
type Politeness = 'polite' | 'assertive';

interface AnnounceOptions {
  politeness?: Politeness;   // por defecto 'polite'
  clearAfterMs?: number;     // por defecto 7000; 0 = no limpiar
  mode?: 'replace' | 'append'; // por defecto 'replace'
}

interface Announcer {
  announce: (message: string, options?: AnnounceOptions) => void;
  clear: (politeness?: Politeness) => void;
}

function useAnnouncer(): Announcer;
```

Comportamiento obligatorio:
1. **Mensajes repetidos:** antes de escribir, vaciar el nodo y escribir el mensaje en el siguiente ciclo (`setTimeout` de ~50 ms). Así NVDA, JAWS y VoiceOver anuncian dos veces seguidas el mismo texto (ej. dos errores iguales).
2. **Último mensaje gana:** si llegan varios anuncios en la misma región antes de escribirse, se conserva el último (evita ráfagas ilegibles). Excepción: con `mode: 'append'` el mensaje pendiente se conserva y el nuevo se añade después. `RouteAnnouncer` lo usa para que el anuncio de una acción hecho justo antes de redirigir ("Cita creada...") no se pierda frente a "Navegaste a ...". Si la nueva página tarda más que el retardo de escritura (50 ms), el primer mensaje ya está escrito y el de navegación se escribe después: no quedan unidos en la región, pero se leen en el mismo orden. Las pruebas verifican el orden registrando cada texto escrito en la región, no una sola instantánea.
3. **Limpieza automática** tras `clearAfterMs` para no dejar texto residual que se lea al navegar con el cursor virtual.
4. **`assertive` con moderación:** solo errores que bloquean la tarea (fallo al guardar, conflicto de agenda, servidor caído). Todo lo demás es `polite`.
5. Los timers se limpian al desmontar el provider.
6. Fuera de un `LiveRegionProvider`, `useAnnouncer` lanza un error descriptivo.
7. **Recargas en segundo plano sin anuncio:** solo se anuncian las cargas que inicia el usuario (filtros, paginación, nueva fecha o profesional, "Reintentar"). Las recargas que dispara una invalidación tras una acción (agendar, reprogramar, `409`) no anuncian nada, para no reemplazar el anuncio de esa acción.

### Escenario 1 — Cambio de página o redirección

**`RouteAnnouncer`** (dentro de `RootLayout`):
- Escucha `useLocation()` y lee el `handle.title` de la ruta activa con `useMatches()`.
- En cada cambio de `pathname` (no en el primer render):
  - Actualiza `document.title` a `"<título> | ClinicFlow"`.
  - Anuncia `polite`: `"Navegaste a <título>"`.
  - Mueve el foco al `<h1>` de la página (que tiene `tabIndex={-1}` y un `id` común como `page-title`), o al `<main>` si no hay `<h1>`.
- Cambios solo de query string (filtros, paginación) **no** se anuncian como navegación; los anuncia el escenario 2 con el resultado.

Redirecciones tras una acción (ej. crear cita → detalle): la página de origen hace `announce('Cita creada para el martes 2 de diciembre a las 10:00', { politeness: 'polite' })` y navega; el `RouteAnnouncer` anuncia después la nueva vista. El orden de los dos mensajes debe estar cubierto por una prueba.

### Escenario 2 — Estados de carga

**`useLoadingAnnouncement(isLoading, options)`**:

```ts
interface LoadingAnnouncementOptions {
  loadingMessage: string;        // "Cargando citas..."
  doneMessage?: string | ((...) => string); // "12 citas encontradas"
  delayMs?: number;              // por defecto 400
}
```

- Solo anuncia `loadingMessage` si la carga dura más de `delayMs` (evita ruido en respuestas instantáneas).
- Al terminar, anuncia `doneMessage` si se definió (siempre, aunque no se haya anunciado la carga, cuando el contenido visible cambió por una acción del usuario: filtros, paginación, búsqueda de huecos).
- El contenedor afectado lleva `aria-busy={isLoading}`.
- Los botones que disparan mutaciones muestran texto de estado ("Guardando...") y quedan `disabled` mientras dura la petición, sin perder el foco.

**Cold start del backend gratuito — `useSlowServerNotice`:** el cliente HTTP mide las peticiones; si una tarda más de 3 s, se anuncia una vez por sesión, `polite`: `"Conectando con el servidor. La primera carga puede tardar hasta un minuto."`, y se muestra el mismo aviso visual en un `Alert`. Cuando la petición termina se anuncia `"Conexión establecida"`.

### Escenario 3 — Notificaciones importantes

Siempre con un equivalente visual (`Alert` con `role` neutro, el anuncio lo hace el `LiveRegion`, para no duplicar lecturas).

| Evento | Mensaje de ejemplo | Región |
|---|---|---|
| Cita creada | "Cita creada para Ana Pérez el martes 2 de diciembre a las 10:00" | polite |
| Cita reprogramada | "Cita reprogramada para el jueves 4 de diciembre a las 15:30" | polite |
| Estado cambiado | "La cita quedó confirmada" | polite |
| Profesional creado | "Profesional Laura Gómez registrado" | polite |
| `409 slot_overlap` | "Ese horario ya no está disponible. Elige otro hueco." | assertive |
| `422 validation_error` | "El formulario tiene 2 errores. Revisa los campos marcados." | assertive |
| `422` de reglas de negocio | el `message` del backend | assertive |
| `404` | "La cita no existe o fue eliminada." | assertive |
| Error de red / `500` | "No se pudo conectar con el servidor. Intenta de nuevo." | assertive |

En errores `409` del flujo de creación, además de anunciar, se refrescan los huecos disponibles (`invalidateQueries`).

---

## Formularios accesibles

- Cada control con `<label htmlFor>` visible; nada de placeholders como única etiqueta.
- Errores de campo: texto bajo el control con `id`, el control con `aria-invalid="true"` y `aria-describedby` apuntando al texto de error (y a la ayuda si la hay).
- Al enviar con errores: foco al primer campo inválido y anuncio `assertive` con el número de errores.
- Errores `validation_error` del backend se mapean por `details[].field` a los campos de React Hook Form (`setError`).
- `SlotPicker`: los huecos disponibles son un grupo de radio buttons (`fieldset` + `legend` "Horarios disponibles para el martes 2 de diciembre"), navegables con flechas.
- `WeeklyScheduleEditor`: una fila por día con `fieldset`/`legend`; botones "Agregar bloque" y "Quitar bloque" con nombres accesibles que incluyan el día ("Quitar bloque 2 del lunes").
- Fechas y horas mostradas con `Intl.DateTimeFormat('es-CO', { timeZone })` en la zona del profesional; se envían siempre en ISO 8601 con offset.

## Requisitos generales de UI
- Landmarks: `header`, `nav` (con `aria-label="Principal"`), `main` (`id="main-content"`), `footer`.
- Skip link "Saltar al contenido" como primer elemento enfocable.
- Enlace de navegación activo con `aria-current="page"`.
- Foco visible siempre (`:focus-visible` con contraste suficiente); nunca `outline: none` sin reemplazo.
- Contraste mínimo WCAG 2.2 AA. El estado de una cita no se comunica solo por color (`StatusBadge` incluye texto).
- Respetar `prefers-reduced-motion`.
- Tablas con `<caption>` y `<th scope>`; acciones por fila con nombres accesibles únicos ("Ver cita de Ana Pérez, 2 de diciembre 10:00").
- Columnas ordenables con `SortableColumnHeader` (`shared/ui/ColumnHeader.tsx`): un `<button>` dentro del `<th>` y `aria-sort` solo en la columna activa. Ordena la API, no el navegador, porque los listados están paginados. El orden vive en la query string (`?sort=patient_name&dir=desc`), vuelve a la página 1 y se anuncia con los nuevos resultados ("Ordenado por Paciente, ascendente").
- Estilos: Tailwind CSS v4 con `@tailwindcss/vite` (ver [`docs/adr/0001-estilos-con-tailwind.md`](adr/0001-estilos-con-tailwind.md)). Sin librerías de componentes que oculten la semántica; las clases repetidas se encapsulan en componentes de `shared/ui/`, no con `@apply`.

## Cliente HTTP y estado de servidor
- `client.ts`: `apiFetch<T>(path, init)` sobre `fetch` con `VITE_API_URL`, `Content-Type: application/json`, timeout con `AbortController` (60 s, por el cold start), y conversión de respuestas no OK a `ApiError` usando el formato de `docs/04-api-contract.md`.
- Tipos de request y response importados de `schema.d.ts` (generado con `openapi-typescript` desde `http://localhost:8000/openapi.json`; script `bun run gen:api`).
- TanStack Query: `staleTime` de 30 s para listados, `retry: 1` solo en errores de red, nunca en 4xx. Claves de query centralizadas por módulo (`appointmentKeys`, `providerKeys`).

---

## Pruebas frontend

### Herramientas
Vitest (entorno `jsdom`), React Testing Library, `@testing-library/user-event`, `@testing-library/jest-dom`, MSW para la API y `vitest-axe` para accesibilidad. `test/render.tsx` expone `renderWithProviders(ui, { route })` con `QueryClient` nuevo por prueba (sin reintentos), `LiveRegionProvider` y router en memoria.

### Qué probar como mínimo

**Sistema `LiveRegion` (`shared/a11y/__tests__/`)**
- Las dos regiones existen al montar, con los atributos `aria-live` y `aria-atomic` correctos.
- `announce` escribe en la región indicada; `polite` por defecto.
- Un mismo mensaje dos veces seguidas se vuelve a escribir (el nodo se vacía antes).
- `clearAfterMs` vacía la región (usar `vi.useFakeTimers()`).
- `useAnnouncer` fuera del provider lanza error.
- `RouteAnnouncer`: al navegar anuncia "Navegaste a ...", actualiza `document.title` y mueve el foco al `<h1>`; no anuncia en el primer render ni en cambios de query string.
- `useLoadingAnnouncement`: no anuncia cargas más cortas que `delayMs`; sí anuncia las largas y el mensaje final.
- Cold start: una respuesta MSW con `delay(3500)` produce el aviso una sola vez.

**Flujos de `appointments`**
- Listado: muestra citas, anuncia el número de resultados al filtrar, `aria-busy` durante la carga, paginación.
- Crear cita: seleccionar profesional, fecha y hueco; enviar; anuncio de éxito y redirección al detalle con su anuncio de navegación.
- `409` al crear: anuncio `assertive`, huecos refrescados, foco permanece en el formulario.
- `422` con `details`: errores asociados a cada campo (`aria-invalid`, `aria-describedby`), foco al primero.
- Detalle: reprogramar y cambiar estado; solo se ofrecen las transiciones válidas para el estado actual.
- Error de red: anuncio `assertive` y opción de reintentar.

**Flujos de `providers`**
- Alta con horario semanal; validación de bloques solapados en cliente y en respuesta del backend.

**Accesibilidad automática**
- `expect(await axe(container)).toHaveNoViolations()` en el layout y en cada página principal, en estado cargado y en estado de error de formulario.

### Convenciones
- Consultas por rol y nombre accesible (`getByRole('button', { name: 'Agendar cita' })`); `data-testid` solo para las regiones en vivo.
- Interacciones con `userEvent.setup()`.
- Sin snapshots de árbol completo.
- Fake timers con `user-event`: `vi.useFakeTimers()` a secas hace que `user.click` se cuelgue. Usar `vi.useFakeTimers({ shouldAdvanceTime: true })` con `userEvent.setup({ advanceTimers: vi.advanceTimersByTime })` y avanzar con `await act(() => vi.advanceTimersByTimeAsync(ms))`.
- El aviso de cold start se muestra una vez por sesión (bandera de módulo); `test/setup.ts` lo reinicia tras cada prueba.
- Los mensajes esperados de anuncios se importan de un archivo de constantes (`modules/*/messages.ts`) para no duplicar textos.

### Verificación antes de dar una tarea por terminada
```bash
bun run lint && bun run typecheck && bun run test:run && bun run build
```

## E2E opcional (Playwright)
Un único flujo crítico contra el entorno local: crear cita → comprobar el texto de la región `polite` → cancelarla → comprobar que el hueco vuelve a estar disponible. Incluir `@axe-core/playwright` en la página de listado.
