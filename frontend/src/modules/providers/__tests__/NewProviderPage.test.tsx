import { screen, waitFor, within } from '@testing-library/react';
import type { UserEvent } from '@testing-library/user-event';
import { http, HttpResponse } from 'msw';
import { describe, expect, it } from 'vitest';
import { axe } from 'vitest-axe';
import { navigatedTo } from '../../../shared/a11y/messages.ts';
import { errorMessages } from '../../../shared/api/errorMessages.ts';
import { db } from '../../../test/msw/db.ts';
import { apiUrl, errorResponse } from '../../../test/msw/handlers.ts';
import { server } from '../../../test/msw/server.ts';
import { liveRegions, renderApp } from '../../../test/render.tsx';
import type { RegisterProviderRequest } from '../api.ts';
import {
  providerFormMessages as formMessages,
  providerTitles,
  providerValidationMessages as validation,
  scheduleMessages as schedule,
} from '../messages.ts';

const LUNES = 0;
const MARTES = 1;

function blockGroup(number: number, weekday: number): HTMLElement {
  return screen.getByRole('group', { name: schedule.blockGroupName(number, weekday) });
}

function blockField(number: number, weekday: number, label: string): HTMLElement {
  return within(blockGroup(number, weekday)).getByLabelText(label);
}

async function addBlock(user: UserEvent, weekday: number) {
  await user.click(screen.getByRole('button', { name: schedule.addBlockToDay(weekday) }));
}

/** Adds a block to `weekday` and fills it in; returns nothing, query it by number. */
async function addFilledBlock(
  user: UserEvent,
  weekday: number,
  number: number,
  { start, end, slot }: { start: string; end: string; slot?: number },
) {
  await addBlock(user, weekday);
  await user.type(blockField(number, weekday, schedule.start), start);
  await user.type(blockField(number, weekday, schedule.end), end);
  if (slot !== undefined) {
    await user.selectOptions(
      blockField(number, weekday, schedule.slotMinutes),
      schedule.slotOption(slot),
    );
  }
}

async function fillIdentity(user: UserEvent, name = 'Laura Gómez', specialty = 'Medicina general') {
  await user.type(screen.getByRole('textbox', { name: formMessages.fullName }), name);
  await user.type(screen.getByRole('textbox', { name: formMessages.specialty }), specialty);
}

function submitButton(): HTMLElement {
  return screen.getByRole('button', { name: formMessages.submit });
}

/** Every non-empty text written to a live region from now on, in order. */
function recordAnnouncements(region: HTMLElement): string[] {
  const texts: string[] = [];
  new MutationObserver(() => {
    const text = region.textContent;
    if (text !== '') texts.push(text);
  }).observe(region, { childList: true, characterData: true, subtree: true });
  return texts;
}

/** The error text linked to a control through `aria-describedby`. */
function describedText(control: HTMLElement): string {
  const ids = control.getAttribute('aria-describedby') ?? '';
  return ids
    .split(' ')
    .map((id) => document.getElementById(id)?.textContent ?? '')
    .join(' ')
    .trim();
}

async function renderPage() {
  const result = renderApp('/providers/new');
  await screen.findByRole('heading', { level: 1, name: providerTitles.create });
  return result;
}

describe('NewProviderPage', () => {
  it('renders an accessible form with one fieldset per weekday', async () => {
    const { container } = await renderPage();

    expect(
      screen.getByRole('heading', { level: 1, name: providerTitles.create }),
    ).toBeInTheDocument();
    expect(screen.getByRole('textbox', { name: formMessages.fullName })).toHaveValue('');
    expect(screen.getByRole('combobox', { name: formMessages.timezone })).toHaveValue(
      'America/Bogota',
    );
    for (const day of ['lunes', 'martes', 'miércoles', 'jueves', 'viernes', 'sábado', 'domingo']) {
      expect(screen.getByRole('group', { name: day })).toBeInTheDocument();
    }
    expect(await axe(container)).toHaveNoViolations();
  });

  it('adds and removes blocks with accessible names and moves focus', async () => {
    const { user } = await renderPage();

    await addBlock(user, LUNES);
    expect(blockField(1, LUNES, schedule.start)).toHaveFocus();
    expect(blockField(1, LUNES, schedule.slotMinutes)).toHaveValue('30');

    await addBlock(user, LUNES);
    expect(blockField(2, LUNES, schedule.start)).toHaveFocus();
    await user.type(blockField(2, LUNES, schedule.start), '14:00');
    expect(
      screen.getByRole('button', { name: schedule.removeBlockOfDay(1, LUNES) }),
    ).toBeInTheDocument();

    await user.click(screen.getByRole('button', { name: schedule.removeBlockOfDay(1, LUNES) }));

    // The remaining block is renumbered and keeps its values; focus goes to the day's add button.
    expect(screen.getByRole('button', { name: schedule.addBlockToDay(LUNES) })).toHaveFocus();
    expect(
      screen.queryByRole('group', { name: schedule.blockGroupName(2, LUNES) }),
    ).not.toBeInTheDocument();
    expect(blockField(1, LUNES, schedule.start)).toHaveValue('14:00');

    await user.click(screen.getByRole('button', { name: schedule.removeBlockOfDay(1, LUNES) }));
    expect(screen.getByRole('button', { name: schedule.addBlockToDay(LUNES) })).toHaveFocus();
    expect(
      within(screen.getByRole('group', { name: 'lunes' })).getByText(schedule.noBlocks),
    ).toBeInTheDocument();
  });

  it('registers a provider with two blocks on Monday and sends the flat schedule', async () => {
    let body: RegisterProviderRequest | undefined;
    // The response waits until the test has checked the pending state.
    const gate: { open?: () => void } = {};
    const responded = new Promise<void>((resolve) => {
      gate.open = resolve;
    });
    server.use(
      http.post(apiUrl('/providers'), async ({ request }) => {
        body = (await request.json()) as RegisterProviderRequest;
        await responded;
        return HttpResponse.json(
          {
            id: '00000000-0000-4000-8000-0000000000aa',
            ...body,
            full_name: body.full_name,
            is_active: true,
            working_blocks: body.working_blocks ?? [],
            created_at: '2026-11-30T15:00:00Z',
          },
          { status: 201 },
        );
      }),
    );
    const { user, router } = await renderPage();

    await fillIdentity(user, '  Laura Gómez ');
    await user.selectOptions(
      screen.getByRole('combobox', { name: formMessages.timezone }),
      'Lima (America/Lima)',
    );
    await addFilledBlock(user, LUNES, 1, { start: '08:00', end: '12:00' });
    await addFilledBlock(user, LUNES, 2, { start: '14:00', end: '18:00', slot: 20 });
    await user.click(submitButton());

    // Pending state: visible text changes and the button is disabled.
    expect(await screen.findByRole('button', { name: formMessages.submitting })).toBeDisabled();
    gate.open?.();

    await waitFor(() => {
      expect(router.state.location.pathname).toBe('/providers');
    });
    expect(body).toEqual({
      full_name: 'Laura Gómez',
      specialty: 'Medicina general',
      timezone: 'America/Lima',
      working_blocks: [
        { weekday: 0, start_time: '08:00', end_time: '12:00', slot_minutes: 30 },
        { weekday: 0, start_time: '14:00', end_time: '18:00', slot_minutes: 20 },
      ],
    });
  });

  it('announces the registration before the navigation to the list', async () => {
    db.providers = db.providers.filter((provider) => provider.full_name !== 'Laura Gómez');
    const { user } = await renderPage();

    await fillIdentity(user);
    await addFilledBlock(user, LUNES, 1, { start: '08:00', end: '12:00' });
    const announced = recordAnnouncements(liveRegions().polite);
    await user.click(submitButton());

    const heading = await screen.findByRole('heading', { level: 1, name: providerTitles.list });
    // Both messages are read, the action first. Depending on render timing they are joined in one
    // write (`mode: 'append'`) or written one after the other; the order is what matters.
    await waitFor(() => {
      const transcript = announced.join(' ');
      const registered = transcript.indexOf(formMessages.registered('Laura Gómez'));
      expect(registered).toBeGreaterThanOrEqual(0);
      expect(transcript.indexOf(navigatedTo(providerTitles.list))).toBeGreaterThan(registered);
    });
    expect(heading).toHaveFocus();
    expect(await screen.findByRole('cell', { name: 'Laura Gómez' })).toBeInTheDocument();
  });

  it('validates that a block ends after it starts', async () => {
    const { user } = await renderPage();

    await fillIdentity(user);
    await addFilledBlock(user, LUNES, 1, { start: '12:00', end: '08:00' });
    await user.click(submitButton());

    const end = blockField(1, LUNES, schedule.end);
    expect(end).toHaveAttribute('aria-invalid', 'true');
    expect(describedText(end)).toBe(validation.endBeforeStart);
    expect(blockField(1, LUNES, schedule.start)).not.toHaveAttribute('aria-invalid');
    expect(end).toHaveFocus();
    await waitFor(() => {
      expect(liveRegions().assertive).toHaveTextContent(errorMessages.formErrors(1));
    });
  });

  it('flags overlapping blocks of the same day on the later block and allows contiguous ones', async () => {
    let posted = false;
    server.use(
      http.post(apiUrl('/providers'), () => {
        posted = true;
        return errorResponse(500, 'internal_error');
      }),
    );
    const { user, container } = await renderPage();

    await addFilledBlock(user, LUNES, 1, { start: '08:00', end: '12:00' });
    await addFilledBlock(user, LUNES, 2, { start: '12:00', end: '14:00' });
    await addFilledBlock(user, LUNES, 3, { start: '13:00', end: '15:00' });
    await user.click(submitButton());

    // Name and specialty are empty (2 errors) and block 3 overlaps block 2 (1 error).
    await waitFor(() => {
      expect(liveRegions().assertive).toHaveTextContent(errorMessages.formErrors(3));
    });
    const name = screen.getByRole('textbox', { name: formMessages.fullName });
    expect(name).toHaveFocus();
    expect(describedText(name)).toBe(validation.fullNameRequired);

    const thirdStart = blockField(3, LUNES, schedule.start);
    expect(thirdStart).toHaveAttribute('aria-invalid', 'true');
    expect(describedText(thirdStart)).toBe(validation.overlap(LUNES, '12:00', '14:00'));
    // Contiguous blocks (08:00-12:00 and 12:00-14:00) are valid.
    expect(blockField(1, LUNES, schedule.start)).not.toHaveAttribute('aria-invalid');
    expect(blockField(2, LUNES, schedule.start)).not.toHaveAttribute('aria-invalid');
    expect(posted).toBe(false);
    expect(await axe(container)).toHaveNoViolations();
  });

  it('focuses the first invalid field in visual order, not in array order', async () => {
    const { user } = await renderPage();

    await fillIdentity(user);
    // Tuesday's block is working_blocks.0 but is rendered after Monday's (working_blocks.1).
    await addBlock(user, MARTES);
    await addBlock(user, LUNES);
    await user.click(submitButton());

    expect(blockField(1, LUNES, schedule.start)).toHaveFocus();
    await waitFor(() => {
      expect(liveRegions().assertive).toHaveTextContent(errorMessages.formErrors(4));
    });
  });

  it('maps backend validation details onto the matching block field', async () => {
    const backendMessage = 'La hora de fin debe ser posterior a la de inicio.';
    server.use(
      http.post(apiUrl('/providers'), () =>
        errorResponse(422, 'validation_error', 'Datos inválidos.', [
          { field: 'working_blocks.0.end_time', message: backendMessage },
        ]),
      ),
    );
    const { user, container } = await renderPage();

    await fillIdentity(user);
    // working_blocks.0 is Tuesday's block even though Monday is rendered first.
    await addFilledBlock(user, MARTES, 1, { start: '09:00', end: '10:00' });
    await addFilledBlock(user, LUNES, 1, { start: '08:00', end: '12:00' });
    await user.click(submitButton());

    const tuesdayEnd = blockField(1, MARTES, schedule.end);
    await waitFor(() => {
      expect(tuesdayEnd).toHaveAttribute('aria-invalid', 'true');
    });
    expect(describedText(tuesdayEnd)).toBe(backendMessage);
    expect(tuesdayEnd).toHaveFocus();
    expect(blockField(1, LUNES, schedule.end)).not.toHaveAttribute('aria-invalid');
    await waitFor(() => {
      expect(liveRegions().assertive).toHaveTextContent(errorMessages.formErrors(1));
    });
    expect(screen.getByRole('heading', { level: 1, name: providerTitles.create })).toBeVisible();
    expect(await axe(container)).toHaveNoViolations();
  });

  it('shows a backend error on the whole schedule next to it and focuses it', async () => {
    const backendMessage = 'El horario no es válido.';
    server.use(
      http.post(apiUrl('/providers'), () =>
        errorResponse(422, 'validation_error', 'Datos inválidos.', [
          { field: 'working_blocks', message: backendMessage },
        ]),
      ),
    );
    const { user } = await renderPage();

    await fillIdentity(user);
    await addFilledBlock(user, LUNES, 1, { start: '08:00', end: '12:00' });
    await user.click(submitButton());

    const error = await screen.findByText(backendMessage);
    await waitFor(() => {
      expect(error).toHaveFocus();
    });
    await waitFor(() => {
      expect(liveRegions().assertive).toHaveTextContent(errorMessages.formErrors(1));
    });
  });

  it('announces business rule errors from the backend and shows them in an alert', async () => {
    const message = 'Los bloques del lunes se solapan.';
    server.use(
      http.post(apiUrl('/providers'), () =>
        errorResponse(422, 'overlapping_working_blocks', message),
      ),
    );
    const { user } = await renderPage();

    await fillIdentity(user);
    await addFilledBlock(user, LUNES, 1, { start: '08:00', end: '12:00' });
    await user.click(submitButton());

    expect(await screen.findByText(message)).toBeInTheDocument();
    expect(screen.getByText(formMessages.errorTitle)).toBeInTheDocument();
    expect(screen.queryByRole('alert')).not.toBeInTheDocument();
    await waitFor(() => {
      expect(liveRegions().assertive).toHaveTextContent(message);
    });
  });

  it('keeps the values and announces a network failure', async () => {
    server.use(http.post(apiUrl('/providers'), () => HttpResponse.error()));
    const { user, router } = await renderPage();

    await fillIdentity(user);
    await addFilledBlock(user, LUNES, 1, { start: '08:00', end: '12:00' });
    await user.click(submitButton());

    expect(await screen.findByText(errorMessages.server)).toBeInTheDocument();
    await waitFor(() => {
      expect(liveRegions().assertive).toHaveTextContent(errorMessages.server);
    });
    expect(router.state.location.pathname).toBe('/providers/new');
    expect(screen.getByRole('textbox', { name: formMessages.fullName })).toHaveValue('Laura Gómez');
    expect(blockField(1, LUNES, schedule.start)).toHaveValue('08:00');
    expect(submitButton()).toBeEnabled();
  });
});
