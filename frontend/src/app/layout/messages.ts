/** User-facing strings of the app shell, shared by the components and their tests. */
export const layoutMessages = {
  appName: 'ClinicFlow',
  skipLink: 'Saltar al contenido',
  primaryNav: 'Principal',
  demoNotice:
    'Demo pública: no introduzcas datos reales. Cualquiera puede ver y modificar lo que se guarda aquí.',
  footer: 'ClinicFlow: agenda de citas médicas y disponibilidad de profesionales.',
} as const;

export const notFoundMessages = {
  title: 'Página no encontrada',
  body: 'La dirección que buscas no existe o cambió de lugar.',
  backToAgenda: 'Volver a la agenda de citas',
} as const;
