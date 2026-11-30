import { render, screen } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import { VisuallyHidden } from '../VisuallyHidden.tsx';

describe('VisuallyHidden', () => {
  it('keeps its text in the accessible name while hiding it visually', () => {
    render(
      <button type="button">
        Ver <VisuallyHidden>cita de Ana Pérez</VisuallyHidden>
      </button>,
    );

    expect(screen.getByRole('button', { name: 'Ver cita de Ana Pérez' })).toBeInTheDocument();
    expect(screen.getByText('cita de Ana Pérez')).toHaveClass('sr-only');
  });
});
