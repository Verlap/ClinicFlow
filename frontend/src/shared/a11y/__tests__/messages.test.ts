import { describe, expect, it } from 'vitest';
import { documentTitle, joinAnnouncements, navigatedTo } from '../messages.ts';

describe('a11y messages', () => {
  it('builds the navigation announcement and the document title', () => {
    expect(navigatedTo('Citas')).toBe('Navegaste a Citas');
    expect(documentTitle('Citas')).toBe('Citas | ClinicFlow');
  });

  it('joins announcements as separate sentences', () => {
    expect(joinAnnouncements('Cita creada', 'Navegaste a Citas')).toBe(
      'Cita creada. Navegaste a Citas',
    );
    expect(joinAnnouncements('La cita quedó confirmada. ', 'Navegaste a Citas')).toBe(
      'La cita quedó confirmada. Navegaste a Citas',
    );
    expect(joinAnnouncements('¿Guardado?', 'Navegaste a Citas')).toBe(
      '¿Guardado? Navegaste a Citas',
    );
  });
});
