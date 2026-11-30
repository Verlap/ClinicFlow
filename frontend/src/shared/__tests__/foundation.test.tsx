import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { useState } from 'react';
import { describe, expect, it } from 'vitest';
import { ApiError, createNetworkError } from '../api/errors.ts';
import { describeApiError, errorMessages } from '../api/errorMessages.ts';
import { countFieldErrors } from '../lib/forms.ts';
import { pageCount, pageToOffset, parsePage } from '../lib/pagination.ts';
import { Button } from '../ui/Button.tsx';
import { Pagination } from '../ui/Pagination.tsx';
import { TextField } from '../ui/TextField.tsx';

describe('describeApiError', () => {
  const apiError = (status: number, code: string, message = 'Mensaje del backend', details = 0) =>
    new ApiError({
      status,
      code,
      message,
      details: Array.from({ length: details }, (_, index) => ({
        field: `field_${String(index)}`,
        message: 'inválido',
      })),
    });

  it('maps each failure to the text of docs/03', () => {
    expect(describeApiError(apiError(409, 'slot_overlap'))).toBe(errorMessages.slotOverlap);
    expect(describeApiError(apiError(422, 'validation_error', 'x', 2))).toBe(
      'El formulario tiene 2 errores. Revisa los campos marcados.',
    );
    expect(describeApiError(apiError(422, 'outside_working_hours', 'Fuera del horario.'))).toBe(
      'Fuera del horario.',
    );
    expect(describeApiError(apiError(404, 'not_found'), { notFound: 'No existe.' })).toBe(
      'No existe.',
    );
    expect(describeApiError(apiError(500, 'internal_error'))).toBe(errorMessages.server);
    expect(describeApiError(createNetworkError(new TypeError('fail')))).toBe(errorMessages.server);
    expect(describeApiError(new Error('boom'))).toBe(errorMessages.server);
  });
});

describe('form helpers', () => {
  it('counts nested and field-array errors', () => {
    expect(
      countFieldErrors({
        full_name: { message: 'Obligatorio', type: 'required' },
        working_blocks: [undefined, { end_time: { message: 'Fin antes del inicio', type: 'x' } }],
      }),
    ).toBe(2);
  });

  it('converts pages and offsets', () => {
    expect(pageCount(0)).toBe(1);
    expect(pageCount(41)).toBe(3);
    expect(pageToOffset(3)).toBe(40);
    expect(parsePage('2')).toBe(2);
    expect(parsePage('-1')).toBe(1);
    expect(parsePage(null)).toBe(1);
  });
});

describe('shared UI', () => {
  it('links a text field to its label, hint and error', () => {
    render(<TextField label="Correo" hint="Lo usamos para avisos" error="Correo inválido" />);

    const input = screen.getByRole('textbox', { name: 'Correo' });
    expect(input).toHaveAttribute('aria-invalid', 'true');
    expect(input).toHaveAccessibleDescription('Correo inválido Lo usamos para avisos');
  });

  it('keeps focus on "Página siguiente" when it reaches the last page', async () => {
    const user = userEvent.setup();
    function Harness() {
      const [page, setPage] = useState(1);
      return (
        <Pagination
          label="Paginación"
          page={page}
          pageSize={20}
          total={40}
          onPageChange={setPage}
        />
      );
    }
    render(<Harness />);

    const next = screen.getByRole('button', { name: 'Página siguiente' });
    await user.click(next);

    expect(screen.getByText('Página 2 de 2')).toBeInTheDocument();
    expect(next).toHaveFocus();
    expect(next).toHaveAttribute('aria-disabled', 'true');
    await user.click(next);
    expect(screen.getByText('Página 2 de 2')).toBeInTheDocument();
  });

  it('shows the pending label and disables the button while pending', () => {
    render(
      <Button isPending pendingLabel="Guardando...">
        Guardar
      </Button>,
    );

    expect(screen.getByRole('button', { name: 'Guardando...' })).toBeDisabled();
  });
});
