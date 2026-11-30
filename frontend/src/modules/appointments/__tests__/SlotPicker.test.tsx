import { screen, waitFor } from '@testing-library/react';
import { http } from 'msw';
import { useState } from 'react';
import { describe, expect, it } from 'vitest';
import { axe } from 'vitest-axe';
import { FIXTURE_TIMEZONE, ids } from '../../../test/msw/db.ts';
import { apiUrl, errorResponse } from '../../../test/msw/handlers.ts';
import { server } from '../../../test/msw/server.ts';
import { liveRegions, renderWithProviders } from '../../../test/render.tsx';
import { SlotPicker } from '../components/SlotPicker.tsx';
import { slotPickerMessages } from '../messages.ts';

function Harness({ date }: { date: string }) {
  const [value, setValue] = useState<string | null>(null);
  return (
    <SlotPicker
      providerId={ids.laura}
      date={date}
      timeZone={FIXTURE_TIMEZONE}
      value={value}
      onChange={(slot) => {
        setValue(slot.starts_at);
      }}
    />
  );
}

describe('SlotPicker', () => {
  it('lists free slots as a radio group in the provider zone and announces the count', async () => {
    // Miércoles 2 de diciembre: 08:00-12:00 every 30 min (8 slots) minus Ana's 10:00.
    const { user } = renderWithProviders(<Harness date="2026-12-02" />);

    const group = await screen.findByRole('group', {
      name: 'Horarios disponibles para el miércoles 2 de diciembre',
    });
    const radios = screen.getAllByRole('radio');
    expect(radios).toHaveLength(7);
    expect(screen.queryByRole('radio', { name: '10:00' })).not.toBeInTheDocument();

    await user.click(screen.getByRole('radio', { name: '08:30' }));
    expect(screen.getByRole('radio', { name: '08:30' })).toBeChecked();

    await waitFor(() => {
      expect(liveRegions().polite).toHaveTextContent(slotPickerMessages.found(7));
    });
    expect(await axe(group)).toHaveNoViolations();
  });

  it('says so when the day has no slots', async () => {
    renderWithProviders(<Harness date="2026-12-06" />);

    expect(await screen.findByText(slotPickerMessages.empty)).toBeInTheDocument();
    expect(screen.queryByRole('radio')).not.toBeInTheDocument();
  });

  it('shows an error with a retry button when availability fails', async () => {
    server.use(
      http.get(apiUrl('/providers/:id/availability'), () => errorResponse(500, 'internal_error')),
    );
    const { user } = renderWithProviders(<Harness date="2026-12-02" />);

    const retry = await screen.findByRole('button', { name: slotPickerMessages.retry });
    server.resetHandlers();
    await user.click(retry);

    expect(await screen.findAllByRole('radio')).toHaveLength(7);
  });
});
