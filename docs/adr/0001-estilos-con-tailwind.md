# ADR 0001 — Estilos del frontend con Tailwind CSS

- **Estado:** Aceptada
- **Fecha:** 2026-11-30
- **Fase:** 4 (frontend base y sistema `LiveRegion`)

## Contexto

`docs/03-frontend-live-region-and-tests.md` pide elegir entre CSS Modules y Tailwind y documentar la decisión. Los requisitos de UI que condicionan la elección son:

- HTML semántico sin librerías de componentes que oculten la semántica.
- Foco visible siempre, contraste WCAG 2.2 AA, `prefers-reduced-motion` respetado.
- Utilidad `sr-only` para las regiones en vivo y el skip link.
- Despliegue estático gratuito (Vercel o Cloudflare Pages) sin pasos de build extra.

## Decisión

Usar **Tailwind CSS v4** con el plugin oficial de Vite (`@tailwindcss/vite`).

- La hoja global `src/index.css` importa Tailwind y define en `@layer base` lo que debe valer para toda la app: color base, anillo de foco (`:focus-visible`), ocultar el anillo en foco programático de elementos con `tabindex="-1"` (encabezados y `<main>` tras navegar) y la reducción de movimiento.
- Los componentes usan clases utilitarias directamente sobre elementos HTML nativos. No se añade ninguna librería de componentes.
- `sr-only` y `focus:not-sr-only` de Tailwind cubren las regiones en vivo y el skip link, sin CSS propio.
- Los colores salen de la paleta por defecto de Tailwind; las combinaciones de texto y fondo se eligen con contraste AA (por ejemplo `blue-800` sobre blanco y blanco sobre `blue-800`).
- Las pruebas no dependen de estilos (`css: false` en Vitest): afirman semántica, roles y anuncios.

## Alternativas consideradas

- **CSS Modules:** sin dependencias nuevas y con estilos aislados por componente, pero obliga a mantener un archivo `.module.css` por componente y a reimplementar utilidades como `sr-only`, espaciado y estados de foco. Para una app de formularios y tablas, la mayor parte del CSS serían utilidades repetidas.
- **Librerías de componentes (MUI, Chakra, etc.):** descartadas por la regla de no ocultar la semántica y por el peso añadido.

## Consecuencias

- Dependencias nuevas: `tailwindcss` y `@tailwindcss/vite` (sin `postcss.config` ni `tailwind.config`: v4 se configura desde CSS).
- Las clases largas se mantienen legibles extrayendo componentes de UI en `src/shared/ui/` (`Alert`, `PageTitle` y, en la Fase 5, `Button`, `TextField`, etc.), no con `@apply`.
- El contraste y el foco se revisan en cada componente nuevo; axe en las pruebas detecta parte de los problemas, pero no evalúa contraste en jsdom.
