import '@testing-library/jest-dom/vitest';
import { cleanup } from '@testing-library/react';
import { afterAll, afterEach, beforeAll, expect } from 'vitest';
import * as axeMatchers from 'vitest-axe/matchers';
import { resetSlowServerNotice } from '../shared/api/useSlowServerNotice.ts';
import { resetDb } from './msw/db.ts';
import { server } from './msw/server.ts';

// vitest-axe ships its type augmentation for the legacy `Vi` namespace, which
// current Vitest no longer reads, so the matcher is typed here instead.
declare module 'vitest' {
  interface Matchers<R> {
    /** Fails when the axe-core results contain any accessibility violation. */
    toHaveNoViolations: () => R;
  }
}

expect.extend(axeMatchers);

// A request without a handler is a test bug, not something to let through to the network.
beforeAll(() => {
  server.listen({ onUnhandledFrame: 'error' });
});

// Globals are disabled, so Testing Library cannot register its automatic cleanup.
afterEach(() => {
  cleanup();
  server.resetHandlers();
  resetDb();
  // The cold-start notice is shown once per session; each test starts a new "session".
  resetSlowServerNotice();
});

afterAll(() => {
  server.close();
});
