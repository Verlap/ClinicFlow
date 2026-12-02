# ADR 0005 — Sistema centralizado `LiveRegion` para anuncios accesibles

- **Estado:** Aceptada
- **Fecha:** 2026-12-02
- **Fase:** 4 y 5 (frontend base y flujos de citas y profesionales)

## Contexto

En una SPA, los lectores de pantalla no se enteran de lo que pasa sin recargar la página: un cambio de ruta, una carga que tarda o el resultado de guardar un formulario. La herramienta del navegador para avisarles son las regiones `aria-live`, pero son frágiles:

- Una región que se inserta en el DOM junto con su mensaje no suele anunciarse: tiene que existir antes.
- Si se escribe dos veces el mismo texto, el segundo anuncio no se lee.
- Varias regiones repartidas por los componentes compiten entre sí y producen ráfagas ilegibles o anuncios perdidos.
- El texto que queda en la región se vuelve a leer al recorrer la página con el cursor virtual.

ClinicFlow tiene que anunciar tres tipos de cambios: cambio de página o redirección, cargas y notificaciones importantes (éxitos y errores que bloquean la tarea).

## Decisión

Todos los anuncios pasan por un **único sistema `LiveRegion`** (`frontend/src/shared/a11y/`). Está prohibido crear regiones `aria-live` en los componentes.

- **`LiveRegionProvider`:** se monta una vez en la raíz y renderiza desde el primer render dos regiones ocultas, `polite` y `assertive`, con `aria-atomic="true"`.
- **`useAnnouncer()`:** expone `announce(message, { politeness, clearAfterMs, mode })` y `clear()`.
  - Vacía la región y escribe el mensaje unos 50 ms después, para que un mensaje repetido se vuelva a leer.
  - Si llegan varios mensajes antes de escribirse, gana el último, salvo con `mode: 'append'`.
  - Limpia la región a los 7 s.
  - Fuera del provider lanza un error descriptivo.
- **Escenario 1, `RouteAnnouncer`:** en cada cambio de `pathname`, actualiza `document.title`, anuncia "Navegaste a ..." y mueve el foco al `<h1>`. No anuncia la carga inicial ni los cambios de query string. Usa `append` para que el anuncio de una acción hecho justo antes de redirigir ("Cita creada...") se lea antes que el de navegación.
- **Escenario 2, `useLoadingAnnouncement`:** solo anuncia las cargas de más de 400 ms y, al terminar, el resultado ("12 citas encontradas"). El cliente HTTP avisa una vez por sesión si una petición tarda más de 3 s, que es el cold start del backend gratuito (ver ADR 0006).
- **Escenario 3, notificaciones:** los éxitos van en `polite` y los errores que bloquean la tarea (`409`, `422`, `404`, red) en `assertive`. Siempre hay un equivalente visual (`Alert`) sin rol de región en vivo, para que no se lea dos veces.
- Las recargas en segundo plano (invalidaciones tras una mutación) no anuncian nada, para no tapar el anuncio de la acción que las provocó.

## Alternativas consideradas

- **Regiones `aria-live` locales en cada componente:** son fáciles de añadir, pero tienen todos los problemas descritos y no hay forma de controlar el orden entre ellas.
- **Toasts con `role="status"` o `role="alert"`:** mezclan la notificación visual con el anuncio y aparecen en el DOM a la vez que su mensaje, así que algunos lectores no los leen. Tampoco resuelven el cambio de página ni las cargas.
- **Librerías de anuncios** (por ejemplo `@react-aria/live-announcer`): resuelven la región única, pero no el orden entre una acción y la navegación que la sigue, ni las cargas y el cold start. El sistema propio es pequeño y está probado con las reglas de este proyecto.

## Consecuencias

- Hay un solo sitio que mantener y probar. Las pruebas cubren los tres escenarios, el orden de los mensajes (registrando cada texto escrito en la región) y la ausencia de anuncios en recargas en segundo plano. axe se ejecuta sobre cada página.
- Cada vista nueva tiene que decidir qué anunciar y con qué cortesía. Los textos están centralizados en archivos `messages.ts`.
- Las pruebas en jsdom verifican lo que se escribe en las regiones, no lo que lee cada lector de pantalla. La verificación con NVDA, JAWS o VoiceOver sigue siendo manual.
