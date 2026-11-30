import { screen, waitFor, within } from '@testing-library/react';
import { delay, http, HttpResponse } from 'msw';
import { describe, expect, it } from 'vitest';
import { axe } from 'vitest-axe';
import { errorMessages } from '../../../shared/api/errorMessages.ts';
import type { components } from '../../../shared/api/schema';
import { db, ids, makeAppointment } from '../../../test/msw/db.ts';
import { apiUrl, errorResponse } from '../../../test/msw/handlers.ts';
import { server } from '../../../test/msw/server.ts';
import { liveRegions, renderWithProviders } from '../../../test/render.tsx';
import {
  detailMessages,
  PENDING_LABEL,
  rescheduleMessages,
  statusActionLabels,
  statusChangedMessages,
} from '../agendaMessages.ts';
import {
  appointmentErrors,
  appointmentTitles,
  slotPickerMessages,
  statusLabels,
} from '../messages.ts';
import { AppointmentDetailPage } from '../pages/AppointmentDetailPage.tsx';

type RescheduleBody = components['schemas']['AppointmentReschedule'];

function renderDetail(id: string = ids.anaAppointment) {
  return renderWithProviders(<AppointmentDetailPage />, {
    route: `/appointments/${id}`,
    path: '/appointments/:appointmentId',
  });
}

function summary() {
  return screen.getByRole('region', { name: detailMessages.summaryHeading });
}

function statusRegion() {
  return screen.getByRole('region', { name: detailMessages.statusHeading });
}

function slotGroup(formattedDate: string) {
  return screen.findByRole('group', { name: slotPickerMessages.legend(formattedDate) });
}

/**
 * Makes availability refetches slow enough for the slot picker to show its own loading cycle,
 * as on a real network, so its "N horarios disponibles" competes with the success message.
 */
function slowAvailability() {
  server.use(
    http.get(apiUrl('/providers/:id/availability'), async () => {
      await delay(150);
    }),
  );
}

/** Opens the reschedule form and waits for the slots of the appointment's day. */
async function openReschedule(user: ReturnType<typeof renderDetail>['user']) {
  await user.click(await screen.findByRole('button', { name: rescheduleMessages.toggle }));
  return slotGroup('miércoles 2 de diciembre');
}

/** Waits past the live region's write delay so a later announcement would have replaced it. */
async function settle() {
  await new Promise((resolve) => setTimeout(resolve, 150));
}

describe('AppointmentDetailPage', () => {
  it('shows the appointment in the provider zone and only its valid transitions', async () => {
    const { container } = renderDetail();

    expect(
      screen.getByRole('heading', { level: 1, name: appointmentTitles.detail }),
    ).toBeInTheDocument();
    await screen.findByRole('region', { name: detailMessages.summaryHeading });
    const data = within(summary());
    expect(data.getByText('Ana Pérez')).toBeInTheDocument();
    expect(data.getByText('ana.perez@example.com')).toBeInTheDocument();
    expect(await data.findByText('Laura Gómez')).toBeInTheDocument();
    expect(data.getByText('miércoles 2 de diciembre a las 10:00')).toBeInTheDocument();
    expect(data.getByText('Control anual')).toBeInTheDocument();
    expect(within(statusRegion()).getByText(statusLabels.scheduled)).toBeInTheDocument();

    const status = within(statusRegion());
    expect(status.getByRole('button', { name: statusActionLabels.confirmed })).toBeEnabled();
    expect(status.getByRole('button', { name: statusActionLabels.cancelled })).toBeEnabled();
    expect(status.getByRole('button', { name: statusActionLabels.no_show })).toBeEnabled();
    expect(
      status.queryByRole('button', { name: statusActionLabels.completed }),
    ).not.toBeInTheDocument();

    // The reschedule form starts closed: no slot search competes with the page announcement.
    const toggle = await screen.findByRole('button', { name: rescheduleMessages.toggle });
    expect(toggle).toHaveAttribute('aria-expanded', 'false');
    expect(screen.queryByRole('radio')).not.toBeInTheDocument();
    await settle();
    expect(liveRegions().polite).not.toHaveTextContent(slotPickerMessages.found(7));
    expect(await axe(container)).toHaveNoViolations();
  });

  it('offers the transitions of a confirmed appointment', async () => {
    renderDetail(ids.carlosAppointment);

    const confirm = statusActionLabels.confirmed;
    await screen.findByRole('button', { name: statusActionLabels.completed });
    expect(screen.getByRole('button', { name: statusActionLabels.cancelled })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: statusActionLabels.no_show })).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: confirm })).not.toBeInTheDocument();
  });

  it('offers no changes for a cancelled appointment', async () => {
    renderDetail(ids.cancelledAppointment);

    expect(await screen.findByText(detailMessages.finalStatus)).toBeInTheDocument();
    expect(within(statusRegion()).queryByRole('button')).not.toBeInTheDocument();
    expect(
      screen.queryByRole('button', { name: rescheduleMessages.submit }),
    ).not.toBeInTheDocument();
  });

  it('changes the status, announces it, updates the badge and focuses the status heading', async () => {
    server.use(
      http.patch(apiUrl('/appointments/:id/status'), async () => {
        await delay(100);
      }),
    );
    const { user } = renderDetail();
    const confirm = await screen.findByRole('button', { name: statusActionLabels.confirmed });
    await openReschedule(user);
    slowAvailability();

    await user.click(confirm);

    expect(screen.getByRole('button', { name: PENDING_LABEL })).toBeDisabled();
    expect(screen.getByRole('button', { name: statusActionLabels.cancelled })).toBeDisabled();

    await waitFor(() => {
      expect(liveRegions().polite).toHaveTextContent(statusChangedMessages.confirmed);
    });
    const status = within(statusRegion());
    expect(status.getByText(statusLabels.confirmed)).toBeInTheDocument();
    expect(status.getByRole('button', { name: statusActionLabels.completed })).toBeEnabled();
    expect(
      status.queryByRole('button', { name: statusActionLabels.confirmed }),
    ).not.toBeInTheDocument();
    expect(
      screen.getByRole('heading', { level: 2, name: detailMessages.statusHeading }),
    ).toHaveFocus();

    // The availability refetch triggered by the change must not replace the announcement.
    await settle();
    expect(liveRegions().polite).toHaveTextContent(statusChangedMessages.confirmed);
  });

  it('announces a rejected status change and keeps the buttons', async () => {
    const message = 'La cita ya no admite ese cambio de estado.';
    server.use(
      http.patch(apiUrl('/appointments/:id/status'), () =>
        errorResponse(422, 'invalid_status_transition', message),
      ),
    );
    const { user } = renderDetail();
    const cancel = await screen.findByRole('button', { name: statusActionLabels.cancelled });

    await user.click(cancel);

    await waitFor(() => {
      expect(liveRegions().assertive).toHaveTextContent(message);
    });
    expect(within(statusRegion()).getByText(message)).toBeInTheDocument();
    expect(screen.getByRole('button', { name: statusActionLabels.cancelled })).toBeEnabled();
    expect(within(statusRegion()).getByText(statusLabels.scheduled)).toBeInTheDocument();
  });

  it('reschedules to another slot and announces the new date', async () => {
    const { user } = renderDetail();
    await openReschedule(user);

    const date = screen.getByLabelText(rescheduleMessages.dateLabel);
    expect(date).toHaveValue('2026-12-02');
    await user.clear(date);
    await user.type(date, '2026-12-03');
    const group = await slotGroup('jueves 3 de diciembre');
    await user.click(within(group).getByRole('radio', { name: '08:30' }));
    slowAvailability();
    await user.click(screen.getByRole('button', { name: rescheduleMessages.submit }));

    const expected = rescheduleMessages.success('jueves 3 de diciembre a las 08:30');
    await waitFor(() => {
      expect(liveRegions().polite).toHaveTextContent(expected);
    });
    expect(within(summary()).getByText('jueves 3 de diciembre a las 08:30')).toBeInTheDocument();
    // The form closes; focus returns to its disclosure button.
    const toggle = screen.getByRole('button', { name: rescheduleMessages.toggle });
    expect(toggle).toHaveAttribute('aria-expanded', 'false');
    expect(toggle).toHaveFocus();
    expect(
      screen.queryByRole('button', { name: rescheduleMessages.submit }),
    ).not.toBeInTheDocument();
    expect(db.appointments.find((item) => item.id === ids.anaAppointment)?.starts_at).toBe(
      '2026-12-03T13:30:00Z',
    );

    // The availability refetch triggered by the change must not replace the announcement.
    await settle();
    expect(liveRegions().polite).toHaveTextContent(expected);
  });

  it('requires a slot: shows the error, announces it and focuses the first slot', async () => {
    const { user, container } = renderDetail();
    const group = await openReschedule(user);

    await user.click(screen.getByRole('button', { name: rescheduleMessages.submit }));

    expect(group).toHaveAccessibleDescription(rescheduleMessages.slotRequired);
    expect(within(group).getAllByRole('radio')[0]).toHaveFocus();
    await waitFor(() => {
      expect(liveRegions().assertive).toHaveTextContent(errorMessages.formErrors(1));
    });
    expect(await axe(container)).toHaveNoViolations();
  });

  it('announces a 409, refreshes the slots and keeps focus in the form', async () => {
    server.use(
      http.patch(apiUrl('/appointments/:id/reschedule'), async ({ request }) => {
        const body = (await request.json()) as RescheduleBody;
        // Someone else booked the slot first.
        db.appointments.push(
          makeAppointment({
            id: '00000000-0000-4000-9000-000000000999',
            provider_id: ids.laura,
            starts_at: body.starts_at,
            ends_at: body.ends_at,
          }),
        );
        return errorResponse(409, 'slot_overlap', 'El profesional ya tiene una cita.');
      }),
    );
    const { user } = renderDetail();
    const group = await openReschedule(user);
    expect(within(group).getAllByRole('radio')).toHaveLength(7);

    await user.click(within(group).getByRole('radio', { name: '08:30' }));
    const submit = screen.getByRole('button', { name: rescheduleMessages.submit });
    await user.click(submit);

    await waitFor(() => {
      expect(liveRegions().assertive).toHaveTextContent(errorMessages.slotOverlap);
    });
    await waitFor(() => {
      expect(within(group).queryByRole('radio', { name: '08:30' })).not.toBeInTheDocument();
    });
    expect(within(group).getAllByRole('radio')).toHaveLength(6);
    expect(within(group).queryByRole('radio', { checked: true })).not.toBeInTheDocument();
    expect(screen.getByRole('button', { name: rescheduleMessages.submit })).toHaveFocus();
    expect(
      within(screen.getByRole('region', { name: rescheduleMessages.heading })).getByText(
        errorMessages.slotOverlap,
      ),
    ).toBeInTheDocument();
  });

  it('announces business-rule rejections with the backend message', async () => {
    const message = 'El profesional no atiende en ese horario.';
    server.use(
      http.patch(apiUrl('/appointments/:id/reschedule'), () =>
        errorResponse(422, 'outside_working_hours', message),
      ),
    );
    const { user } = renderDetail();
    const group = await openReschedule(user);

    await user.click(within(group).getByRole('radio', { name: '09:00' }));
    await user.click(screen.getByRole('button', { name: rescheduleMessages.submit }));

    await waitFor(() => {
      expect(liveRegions().assertive).toHaveTextContent(message);
    });
  });

  it('announces a missing appointment and links back to the agenda', async () => {
    renderDetail('00000000-0000-4000-8000-00000000dead');

    await waitFor(() => {
      expect(liveRegions().assertive).toHaveTextContent(appointmentErrors.notFound);
    });
    // Visible counterpart of the announcement, outside the live regions.
    const visible = screen
      .getAllByText(appointmentErrors.notFound)
      .filter((element) => !element.hasAttribute('aria-live'));
    expect(visible).toHaveLength(1);
    expect(screen.getByRole('link', { name: detailMessages.backToAgenda })).toHaveAttribute(
      'href',
      '/appointments',
    );
    expect(screen.queryByRole('button', { name: detailMessages.retry })).not.toBeInTheDocument();
  });

  it('announces a network failure and recovers with "Reintentar"', async () => {
    server.use(http.get(apiUrl('/appointments/:id'), () => HttpResponse.error()));
    const { user } = renderDetail();

    const retry = await screen.findByRole('button', { name: detailMessages.retry });
    await waitFor(() => {
      expect(liveRegions().assertive).toHaveTextContent(errorMessages.server);
    });

    server.resetHandlers();
    await user.click(retry);

    expect(
      await screen.findByRole('region', { name: detailMessages.summaryHeading }),
    ).toBeInTheDocument();
  });
});
