import { screen, waitFor, within } from '@testing-library/react';
import type { UserEvent } from '@testing-library/user-event';
import { http, HttpResponse } from 'msw';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { axe } from 'vitest-axe';
import { navigatedTo } from '../../../shared/a11y/messages.ts';
import { errorMessages } from '../../../shared/api/errorMessages.ts';
import type { components } from '../../../shared/api/schema';
import { db, FIXTURE_TIMEZONE, ids, makeAppointment } from '../../../test/msw/db.ts';
import { apiUrl, errorResponse } from '../../../test/msw/handlers.ts';
import { server } from '../../../test/msw/server.ts';
import { liveRegions, renderApp } from '../../../test/render.tsx';
import { appointmentTitles, slotPickerMessages } from '../messages.ts';
import { newAppointmentMessages, newAppointmentValidation } from '../newAppointmentMessages.ts';

type AppointmentCreate = components['schemas']['AppointmentCreate'];

const ROUTE = '/appointments/new';
/** Miércoles 2 de diciembre de 2026: Laura is free 08:00-12:00 except 10:00 (Ana Pérez). */
const BOOKING_DATE = '2026-12-02';
const SLOTS_LEGEND = slotPickerMessages.legend('miércoles 2 de diciembre');
/** 08:00 and 08:30 in Bogotá (UTC-5). */
const SLOT_0800 = { starts_at: '2026-12-02T13:00:00Z', ends_at: '2026-12-02T13:30:00Z' };
const SLOT_0830 = { starts_at: '2026-12-02T13:30:00Z', ends_at: '2026-12-02T14:00:00Z' };

beforeEach(() => {
  // Only `Date` is faked: "today" is pinned before the December 2026 fixtures, while real
  // timers keep user-event, MSW and the live region working normally.
  vi.useFakeTimers({ toFake: ['Date'], now: new Date('2026-11-30T15:00:00Z') });
});

afterEach(() => {
  vi.useRealTimers();
});

/** Visible content only: announcements also live (hidden) in the live regions. */
function inMain() {
  return within(screen.getByRole('main'));
}

function providerSelect() {
  return screen.getByRole('combobox', { name: newAppointmentMessages.provider });
}

function dateInput() {
  return screen.getByLabelText(newAppointmentMessages.date);
}

function submitButton() {
  return screen.getByRole('button', { name: newAppointmentMessages.submit });
}

async function chooseProviderAndDate(user: UserEvent, providerName = 'Laura Gómez') {
  await waitFor(() => {
    expect(providerSelect()).toBeEnabled();
  });
  await user.selectOptions(
    providerSelect(),
    screen.getByRole('option', { name: new RegExp(`^${providerName}`) }),
  );
  await user.type(dateInput(), BOOKING_DATE);
  return screen.findByRole('group', { name: SLOTS_LEGEND });
}

async function fillPatient(user: UserEvent) {
  await user.type(
    screen.getByRole('textbox', { name: newAppointmentMessages.patientName }),
    '  Sofía Mejía ',
  );
  await user.type(
    screen.getByRole('textbox', { name: newAppointmentMessages.patientEmail }),
    'sofia.mejia@example.com',
  );
}

/**
 * Every non-empty text written to a live region, in order. A message announced right before a
 * redirect is either joined with "Navegaste a ..." (when the navigation lands while it is
 * still pending) or written first and then replaced by it; both are read in that order, so
 * tests check the sequence instead of a single snapshot of the region.
 */
function recordAnnouncements(region: HTMLElement) {
  const texts: string[] = [];
  const observer = new MutationObserver(() => {
    const text = region.textContent;
    if (text !== '' && texts.at(-1) !== text) texts.push(text);
  });
  observer.observe(region, { childList: true, characterData: true, subtree: true });
  return {
    /** All texts joined, in the order they were written. */
    transcript: () => texts.join(' | '),
    stop: () => {
      observer.disconnect();
    },
  };
}

/** Records the bodies of `POST /appointments` and lets the default handler answer. */
function capturePosts() {
  const bodies: AppointmentCreate[] = [];
  server.use(
    http.post(apiUrl('/appointments'), async ({ request }) => {
      bodies.push((await request.clone().json()) as AppointmentCreate);
      return undefined;
    }),
  );
  return bodies;
}

/** Counts availability requests and lets the default handler answer. */
function countAvailabilityRequests() {
  const counter = { count: 0 };
  server.use(
    http.get(apiUrl('/providers/:id/availability'), () => {
      counter.count += 1;
      return undefined;
    }),
  );
  return counter;
}

async function renderPage() {
  const result = renderApp(ROUTE);
  await screen.findByRole('heading', { level: 1, name: appointmentTitles.create });
  return result;
}

describe('NewAppointmentPage', () => {
  it('offers only active providers and has no axe violations in the initial state', async () => {
    const { container } = await renderPage();

    expect(
      screen.getByRole('heading', { level: 1, name: appointmentTitles.create }),
    ).toBeInTheDocument();
    await waitFor(() => {
      expect(providerSelect()).toBeEnabled();
    });
    const options = within(providerSelect()).getAllByRole('option');
    expect(options.map((option) => option.textContent)).toEqual([
      newAppointmentMessages.providerPlaceholder,
      'Andrés Rojas (Pediatría)',
      'Laura Gómez (Medicina general)',
    ]);
    expect(dateInput()).toHaveAttribute('type', 'date');
    expect(dateInput()).toHaveAttribute('min', '2026-11-30');
    expect(inMain().getByText(newAppointmentMessages.slotsPrompt)).toBeInTheDocument();
    expect(screen.queryByRole('radio')).not.toBeInTheDocument();

    expect(await axe(container)).toHaveNoViolations();
  });

  it('books the appointment, announces it and then the redirect to its detail, in order', async () => {
    const posts = capturePosts();
    const { user, router } = await renderPage();

    await chooseProviderAndDate(user);
    // Ana Pérez already has 10:00, so 7 of the 8 morning slots are free.
    expect(screen.getAllByRole('radio')).toHaveLength(7);
    expect(screen.queryByRole('radio', { name: '10:00' })).not.toBeInTheDocument();
    await user.click(screen.getByRole('radio', { name: '08:30' }));
    await fillPatient(user);
    const polite = recordAnnouncements(liveRegions().polite);
    await user.click(submitButton());

    const created = newAppointmentMessages.created(
      'Sofía Mejía',
      'miércoles 2 de diciembre a las 08:30',
    );
    const navigated = navigatedTo(appointmentTitles.detail);
    await waitFor(() => {
      expect(polite.transcript()).toContain(navigated);
    });
    polite.stop();
    const transcript = polite.transcript();
    expect(transcript).toContain(created);
    expect(transcript.indexOf(created)).toBeLessThan(transcript.indexOf(navigated));
    // Nothing else (e.g. the slot count of the refreshed availability) came in between.
    expect(transcript.slice(transcript.indexOf(created) + created.length)).toMatch(
      new RegExp(`^(\\. | \\| )${navigated}`),
    );

    expect(router.state.location.pathname).toMatch(/^\/appointments\/[0-9a-f-]{36}$/);
    expect(
      await screen.findByRole('heading', { level: 1, name: appointmentTitles.detail }),
    ).toBeInTheDocument();

    expect(posts).toEqual([
      {
        provider_id: ids.laura,
        patient_name: 'Sofía Mejía',
        patient_email: 'sofia.mejia@example.com',
        starts_at: SLOT_0830.starts_at,
        ends_at: SLOT_0830.ends_at,
        reason: null,
      },
    ]);
  });

  it('announces the creation with the provider zone and sends the trimmed reason', async () => {
    // The fixture backend would answer with the chosen 08:00; this one answers with 10:00
    // (15:00 UTC), so the announced time must come from the response in the provider zone.
    const booked = makeAppointment({
      id: '00000000-0000-4000-8000-0000000000aa',
      patient_name: 'Ana Pérez',
      starts_at: '2026-12-02T15:00:00Z',
      ends_at: '2026-12-02T15:30:00Z',
    });
    server.use(
      http.post(apiUrl('/appointments'), () => {
        db.appointments.push(booked);
        return HttpResponse.json(booked, { status: 201 });
      }),
    );
    // Registered last, so it runs first and then falls through to the handler above.
    const posts = capturePosts();
    const { user } = await renderPage();

    await chooseProviderAndDate(user);
    await user.click(screen.getByRole('radio', { name: '08:00' }));
    await fillPatient(user);
    await user.type(
      screen.getByRole('textbox', { name: newAppointmentMessages.reason }),
      '  Control anual  ',
    );
    const polite = recordAnnouncements(liveRegions().polite);
    await user.click(submitButton());

    await waitFor(() => {
      expect(polite.transcript()).toContain(
        'Cita creada para Ana Pérez el miércoles 2 de diciembre a las 10:00',
      );
    });
    polite.stop();
    expect(posts[0]?.reason).toBe('Control anual');
  });

  it('shows client errors, focuses the first invalid field and announces the count', async () => {
    const { user, container } = await renderPage();
    await waitFor(() => {
      expect(providerSelect()).toBeEnabled();
    });

    await user.click(submitButton());

    // Provider, date, name and email; the slot is not required until provider and date are set.
    await waitFor(() => {
      expect(liveRegions().assertive).toHaveTextContent(errorMessages.formErrors(4));
    });
    expect(providerSelect()).toHaveFocus();
    expect(providerSelect()).toHaveAttribute('aria-invalid', 'true');
    expect(providerSelect()).toHaveAccessibleDescription(newAppointmentValidation.providerRequired);
    expect(dateInput()).toHaveAccessibleDescription(newAppointmentValidation.dateRequired);
    expect(
      screen.getByRole('textbox', { name: newAppointmentMessages.patientName }),
    ).toHaveAccessibleDescription(newAppointmentValidation.nameRequired);
    expect(
      screen.getByRole('textbox', { name: newAppointmentMessages.patientEmail }),
    ).toHaveAccessibleDescription(newAppointmentValidation.emailRequired);
    expect(await axe(container)).toHaveNoViolations();
  });

  it('requires a slot and focuses the slot group when it is the only error', async () => {
    const { user, container } = await renderPage();
    await chooseProviderAndDate(user);
    await fillPatient(user);

    await user.click(submitButton());

    await waitFor(() => {
      expect(liveRegions().assertive).toHaveTextContent(errorMessages.formErrors(1));
    });
    const group = screen.getByRole('group', { name: SLOTS_LEGEND });
    expect(group).toHaveAccessibleDescription(newAppointmentValidation.slotRequired);
    expect(screen.getByRole('radio', { name: '08:00' })).toHaveFocus();
    expect(await axe(container)).toHaveNoViolations();
  });

  it('validates the email format and the name length', async () => {
    const { user } = await renderPage();
    await chooseProviderAndDate(user);
    await user.click(screen.getByRole('radio', { name: '09:00' }));
    const name = screen.getByRole('textbox', { name: newAppointmentMessages.patientName });
    const email = screen.getByRole('textbox', { name: newAppointmentMessages.patientEmail });
    await user.type(name, ' A ');
    await user.type(email, 'no-es-correo');

    await user.click(submitButton());

    await waitFor(() => {
      expect(liveRegions().assertive).toHaveTextContent(errorMessages.formErrors(2));
    });
    expect(name).toHaveFocus();
    expect(name).toHaveAccessibleDescription(newAppointmentValidation.nameTooShort);
    expect(email).toHaveAccessibleDescription(newAppointmentValidation.emailInvalid);
  });

  it('rejects a past date without searching for slots', async () => {
    const { user } = await renderPage();
    await waitFor(() => {
      expect(providerSelect()).toBeEnabled();
    });
    await user.selectOptions(providerSelect(), ids.laura);
    await user.type(dateInput(), '2026-11-27');

    await waitFor(() => {
      // The error is read first, then the hint.
      expect(dateInput()).toHaveAccessibleDescription(
        `${newAppointmentValidation.datePast} ${newAppointmentMessages.dateHint(FIXTURE_TIMEZONE)}`,
      );
    });
    expect(dateInput()).toHaveAttribute('aria-invalid', 'true');
    expect(screen.queryByRole('radio')).not.toBeInTheDocument();
  });

  it('clears the chosen slot when the provider or the date changes', async () => {
    const { user } = await renderPage();
    await chooseProviderAndDate(user);
    await user.click(screen.getByRole('radio', { name: '08:30' }));
    expect(screen.getByRole('radio', { name: '08:30' })).toBeChecked();

    await user.selectOptions(providerSelect(), ids.andres);
    await screen.findByRole('group', { name: SLOTS_LEGEND });
    expect(await screen.findByRole('radio', { name: '08:30' })).not.toBeChecked();
    await user.click(screen.getByRole('radio', { name: '09:00' }));

    await user.clear(dateInput());
    await user.type(dateInput(), '2026-12-03');
    const group = await screen.findByRole('group', {
      name: slotPickerMessages.legend('jueves 3 de diciembre'),
    });
    expect(within(group).queryByRole('radio', { checked: true })).not.toBeInTheDocument();
  });

  it('has no axe violations with the slots loaded', async () => {
    const { user, container } = await renderPage();
    await chooseProviderAndDate(user);
    await user.click(screen.getByRole('radio', { name: '08:30' }));

    expect(await axe(container)).toHaveNoViolations();
  });

  it('on 409 announces the conflict, refreshes the slots and keeps focus in the form', async () => {
    const availability = countAvailabilityRequests();
    server.use(
      http.post(apiUrl('/appointments'), () => {
        // Someone else booked 08:00 a moment earlier.
        db.appointments.push(
          makeAppointment({
            id: '00000000-0000-4000-8000-0000000000bb',
            provider_id: ids.laura,
            ...SLOT_0800,
          }),
        );
        return errorResponse(409, 'slot_overlap', 'El profesional ya tiene una cita activa.');
      }),
    );
    const { user, router } = await renderPage();
    await chooseProviderAndDate(user);
    await user.click(screen.getByRole('radio', { name: '08:00' }));
    await fillPatient(user);
    const requestsBefore = availability.count;

    await user.click(submitButton());

    await waitFor(() => {
      expect(liveRegions().assertive).toHaveTextContent(errorMessages.slotOverlap);
    });
    expect(inMain().getByText(errorMessages.slotOverlap)).toBeInTheDocument();
    await waitFor(() => {
      expect(screen.queryByRole('radio', { name: '08:00' })).not.toBeInTheDocument();
    });
    expect(availability.count).toBeGreaterThan(requestsBefore);
    expect(screen.queryByRole('radio', { checked: true })).not.toBeInTheDocument();
    // Focus goes to the first slot of the refreshed list, inside the form.
    await waitFor(() => {
      expect(screen.getByRole('radio', { name: '08:30' })).toHaveFocus();
    });
    expect(screen.getByRole('radio', { name: '08:30' }).closest('form')).not.toBeNull();
    expect(router.state.location.pathname).toBe(ROUTE);
    expect(submitButton()).toBeEnabled();
  });

  it('maps 422 validation details onto the fields and focuses the first one', async () => {
    const serverMessage = 'El correo no es válido para el backend.';
    server.use(
      http.post(apiUrl('/appointments'), () =>
        errorResponse(422, 'validation_error', 'Datos inválidos.', [
          { field: 'patient_email', message: serverMessage },
        ]),
      ),
    );
    const { user, container } = await renderPage();
    await chooseProviderAndDate(user);
    await user.click(screen.getByRole('radio', { name: '08:30' }));
    await fillPatient(user);

    await user.click(submitButton());

    await waitFor(() => {
      expect(liveRegions().assertive).toHaveTextContent(errorMessages.formErrors(1));
    });
    const email = screen.getByRole('textbox', { name: newAppointmentMessages.patientEmail });
    expect(email).toHaveAttribute('aria-invalid', 'true');
    const describedBy = email.getAttribute('aria-describedby') ?? '';
    expect(document.getElementById(describedBy)).toHaveTextContent(serverMessage);
    expect(email).toHaveFocus();
    expect(await axe(container)).toHaveNoViolations();
  });

  it.each([
    ['outside_working_hours', 422, 'El horario está fuera de la jornada del profesional.'],
    ['provider_unavailable', 422, 'El profesional no está disponible.'],
    ['invalid_time_slot', 422, 'El horario no es válido.'],
    ['invalid_patient_data', 422, 'Los datos del paciente no son válidos.'],
  ])('announces the backend message of a 422 %s', async (code, status, message) => {
    server.use(http.post(apiUrl('/appointments'), () => errorResponse(status, code, message)));
    const { user } = await renderPage();
    await chooseProviderAndDate(user);
    await user.click(screen.getByRole('radio', { name: '08:30' }));
    await fillPatient(user);

    await user.click(submitButton());

    await waitFor(() => {
      expect(liveRegions().assertive).toHaveTextContent(message);
    });
    expect(inMain().getByText(message)).toBeInTheDocument();
    expect(inMain().getByText(newAppointmentMessages.errorTitle)).toBeInTheDocument();
  });

  it('announces a 404 as a missing provider', async () => {
    server.use(http.post(apiUrl('/appointments'), () => errorResponse(404, 'not_found')));
    const { user } = await renderPage();
    await chooseProviderAndDate(user);
    await user.click(screen.getByRole('radio', { name: '08:30' }));
    await fillPatient(user);

    await user.click(submitButton());

    await waitFor(() => {
      expect(liveRegions().assertive).toHaveTextContent(newAppointmentMessages.providerNotFound);
    });
    expect(inMain().getByText(newAppointmentMessages.providerNotFound)).toBeInTheDocument();
  });

  it('on a network error keeps the values so the booking can be retried', async () => {
    server.use(http.post(apiUrl('/appointments'), () => HttpResponse.error()));
    const { user, router } = await renderPage();
    await chooseProviderAndDate(user);
    await user.click(screen.getByRole('radio', { name: '08:30' }));
    await fillPatient(user);

    await user.click(submitButton());

    await waitFor(() => {
      expect(liveRegions().assertive).toHaveTextContent(errorMessages.server);
    });
    expect(inMain().getByText(errorMessages.server)).toBeInTheDocument();
    expect(screen.getByRole('textbox', { name: newAppointmentMessages.patientName })).toHaveValue(
      '  Sofía Mejía ',
    );
    expect(screen.getByRole('radio', { name: '08:30' })).toBeChecked();

    server.resetHandlers();
    await user.click(submitButton());

    await waitFor(() => {
      expect(router.state.location.pathname).not.toBe(ROUTE);
    });
  });

  it('shows the submit button pending while the request runs', async () => {
    let release: () => void = () => undefined;
    const gate = new Promise<void>((resolve) => {
      release = resolve;
    });
    server.use(
      http.post(apiUrl('/appointments'), async () => {
        await gate;
        return errorResponse(500, 'internal_error');
      }),
    );
    const { user } = await renderPage();
    await chooseProviderAndDate(user);
    await user.click(screen.getByRole('radio', { name: '08:30' }));
    await fillPatient(user);

    await user.click(submitButton());

    const pending = await screen.findByRole('button', { name: newAppointmentMessages.submitting });
    expect(pending).toBeDisabled();
    release();
    await waitFor(() => {
      expect(liveRegions().assertive).toHaveTextContent(errorMessages.server);
    });
    expect(submitButton()).toBeEnabled();
  });

  it('shows an error with a retry button when the providers cannot be loaded', async () => {
    server.use(http.get(apiUrl('/providers'), () => errorResponse(500, 'internal_error')));
    const { user, container } = await renderPage();

    await waitFor(() => {
      expect(liveRegions().assertive).toHaveTextContent(newAppointmentMessages.providersError);
    });
    expect(inMain().getByText(newAppointmentMessages.providersError)).toBeInTheDocument();
    expect(providerSelect()).toBeDisabled();
    expect(await axe(container)).toHaveNoViolations();

    server.resetHandlers();
    await user.click(screen.getByRole('button', { name: newAppointmentMessages.providersRetry }));

    await waitFor(() => {
      expect(providerSelect()).toBeEnabled();
    });
    expect(inMain().queryByText(newAppointmentMessages.providersError)).not.toBeInTheDocument();
  });
});
