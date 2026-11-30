import { act, render, renderHook, screen } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { axe } from 'vitest-axe';
import { LiveRegionProvider } from '../LiveRegionProvider.tsx';
import { ANNOUNCE_WRITE_DELAY_MS, DEFAULT_CLEAR_AFTER_MS, joinAnnouncements } from '../messages.ts';
import { useAnnouncer } from '../useAnnouncer.ts';

const SAVED = 'Cita creada para Ana Pérez el martes 2 de diciembre a las 10:00';
const OVERLAP = 'Ese horario ya no está disponible. Elige otro hueco.';

function politeRegion(): HTMLElement {
  return screen.getByTestId('live-region-polite');
}

function assertiveRegion(): HTMLElement {
  return screen.getByTestId('live-region-assertive');
}

function renderAnnouncer() {
  return renderHook(() => useAnnouncer(), { wrapper: LiveRegionProvider });
}

function advance(ms: number): void {
  act(() => {
    vi.advanceTimersByTime(ms);
  });
}

describe('LiveRegionProvider', () => {
  describe('regions', () => {
    it('renders both regions on mount with aria-live and aria-atomic', () => {
      render(
        <LiveRegionProvider>
          <p>Contenido</p>
        </LiveRegionProvider>,
      );

      expect(politeRegion()).toHaveAttribute('aria-live', 'polite');
      expect(politeRegion()).toHaveAttribute('aria-atomic', 'true');
      expect(politeRegion()).toHaveClass('sr-only');
      expect(politeRegion()).toBeEmptyDOMElement();
      expect(assertiveRegion()).toHaveAttribute('aria-live', 'assertive');
      expect(assertiveRegion()).toHaveAttribute('aria-atomic', 'true');
      expect(assertiveRegion()).toHaveClass('sr-only');
      expect(assertiveRegion()).toBeEmptyDOMElement();
      expect(screen.getByText('Contenido')).toBeInTheDocument();
    });

    it('has no detectable accessibility violations', async () => {
      const { container } = render(
        <LiveRegionProvider>
          <main>
            <h1>ClinicFlow</h1>
          </main>
        </LiveRegionProvider>,
      );

      expect(await axe(container)).toHaveNoViolations();
    });
  });

  describe('announce', () => {
    beforeEach(() => {
      vi.useFakeTimers();
    });

    afterEach(() => {
      vi.useRealTimers();
    });

    it('writes to the polite region by default after the write delay', () => {
      const { result } = renderAnnouncer();

      act(() => {
        result.current.announce(SAVED);
      });
      expect(politeRegion()).toBeEmptyDOMElement();

      advance(ANNOUNCE_WRITE_DELAY_MS);
      expect(politeRegion()).toHaveTextContent(SAVED);
      expect(assertiveRegion()).toBeEmptyDOMElement();
    });

    it('writes to the assertive region when asked to', () => {
      const { result } = renderAnnouncer();

      act(() => {
        result.current.announce(OVERLAP, { politeness: 'assertive' });
      });
      advance(ANNOUNCE_WRITE_DELAY_MS);

      expect(assertiveRegion()).toHaveTextContent(OVERLAP);
      expect(politeRegion()).toBeEmptyDOMElement();
    });

    it('empties the region before writing the same message again', () => {
      const { result } = renderAnnouncer();

      act(() => {
        result.current.announce(OVERLAP, { politeness: 'assertive' });
      });
      advance(ANNOUNCE_WRITE_DELAY_MS);
      expect(assertiveRegion()).toHaveTextContent(OVERLAP);

      act(() => {
        result.current.announce(OVERLAP, { politeness: 'assertive' });
      });
      expect(assertiveRegion()).toBeEmptyDOMElement();

      advance(ANNOUNCE_WRITE_DELAY_MS);
      expect(assertiveRegion()).toHaveTextContent(OVERLAP);
    });

    it('keeps only the last message when several arrive before writing', () => {
      const { result } = renderAnnouncer();

      act(() => {
        result.current.announce('Cargando citas...');
        result.current.announce('3 citas encontradas');
        result.current.announce('12 citas encontradas');
      });
      advance(ANNOUNCE_WRITE_DELAY_MS);

      expect(politeRegion()).toHaveTextContent(/^12 citas encontradas$/);
    });

    it('appends to a pending message in append mode', () => {
      const { result } = renderAnnouncer();

      act(() => {
        result.current.announce(SAVED);
        result.current.announce('Navegaste a Detalle de cita', { mode: 'append' });
      });
      advance(ANNOUNCE_WRITE_DELAY_MS);

      expect(politeRegion()).toHaveTextContent(
        joinAnnouncements(SAVED, 'Navegaste a Detalle de cita'),
      );
      expect(politeRegion().textContent).toBe(`${SAVED}. Navegaste a Detalle de cita`);
    });

    it('behaves like replace in append mode when nothing is pending', () => {
      const { result } = renderAnnouncer();

      act(() => {
        result.current.announce(SAVED);
      });
      advance(ANNOUNCE_WRITE_DELAY_MS);
      act(() => {
        result.current.announce('Navegaste a Detalle de cita', { mode: 'append' });
      });
      advance(ANNOUNCE_WRITE_DELAY_MS);

      expect(politeRegion().textContent).toBe('Navegaste a Detalle de cita');
    });

    it('does not append across regions', () => {
      const { result } = renderAnnouncer();

      act(() => {
        result.current.announce(OVERLAP, { politeness: 'assertive' });
        result.current.announce('Navegaste a Nueva cita', { mode: 'append' });
      });
      advance(ANNOUNCE_WRITE_DELAY_MS);

      expect(assertiveRegion().textContent).toBe(OVERLAP);
      expect(politeRegion().textContent).toBe('Navegaste a Nueva cita');
    });

    it('empties the region after the default clearAfterMs', () => {
      const { result } = renderAnnouncer();

      act(() => {
        result.current.announce(SAVED);
      });
      advance(ANNOUNCE_WRITE_DELAY_MS);
      advance(DEFAULT_CLEAR_AFTER_MS - 1);
      expect(politeRegion()).toHaveTextContent(SAVED);

      advance(1);
      expect(politeRegion()).toBeEmptyDOMElement();
    });

    it('honours a custom clearAfterMs', () => {
      const { result } = renderAnnouncer();

      act(() => {
        result.current.announce(SAVED, { clearAfterMs: 1000 });
      });
      advance(ANNOUNCE_WRITE_DELAY_MS + 1000);

      expect(politeRegion()).toBeEmptyDOMElement();
    });

    it('keeps the message when clearAfterMs is 0', () => {
      const { result } = renderAnnouncer();

      act(() => {
        result.current.announce(SAVED, { clearAfterMs: 0 });
      });
      advance(ANNOUNCE_WRITE_DELAY_MS + DEFAULT_CLEAR_AFTER_MS * 10);

      expect(politeRegion()).toHaveTextContent(SAVED);
    });

    it('clears one region, or both when no politeness is given', () => {
      const { result } = renderAnnouncer();

      act(() => {
        result.current.announce(SAVED, { clearAfterMs: 0 });
        result.current.announce(OVERLAP, { politeness: 'assertive', clearAfterMs: 0 });
      });
      advance(ANNOUNCE_WRITE_DELAY_MS);

      act(() => {
        result.current.clear('assertive');
      });
      expect(assertiveRegion()).toBeEmptyDOMElement();
      expect(politeRegion()).toHaveTextContent(SAVED);

      act(() => {
        result.current.clear();
      });
      expect(politeRegion()).toBeEmptyDOMElement();
    });

    it('cancels a pending write when cleared', () => {
      const { result } = renderAnnouncer();

      act(() => {
        result.current.announce(SAVED);
        result.current.clear();
      });
      advance(ANNOUNCE_WRITE_DELAY_MS);

      expect(politeRegion()).toBeEmptyDOMElement();
    });

    it('keeps announce and clear referentially stable across renders', () => {
      const { result, rerender } = renderAnnouncer();
      const first = result.current;

      act(() => {
        first.announce(SAVED);
      });
      rerender();

      expect(result.current.announce).toBe(first.announce);
      expect(result.current.clear).toBe(first.clear);
    });

    it('clears its timers on unmount', () => {
      const { result, unmount } = renderAnnouncer();

      act(() => {
        result.current.announce(SAVED);
        result.current.announce(OVERLAP, { politeness: 'assertive' });
      });
      expect(vi.getTimerCount()).toBeGreaterThan(0);

      unmount();
      expect(vi.getTimerCount()).toBe(0);
    });
  });

  describe('useAnnouncer', () => {
    it('throws a descriptive error outside the provider', () => {
      // React reports the thrown render error to console.error; keep the test output clean.
      vi.spyOn(console, 'error').mockImplementation(() => undefined);

      expect(() => renderHook(() => useAnnouncer())).toThrow(/LiveRegionProvider/);
    });
  });
});
