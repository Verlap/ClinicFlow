import '@testing-library/jest-dom/vitest';
import { cleanup } from '@testing-library/react';
import { afterEach, expect } from 'vitest';
import * as axeMatchers from 'vitest-axe/matchers';

// vitest-axe ships its type augmentation for the legacy `Vi` namespace, which
// current Vitest no longer reads, so the matcher is typed here instead.
declare module 'vitest' {
  interface Matchers<R> {
    /** Fails when the axe-core results contain any accessibility violation. */
    toHaveNoViolations: () => R;
  }
}

expect.extend(axeMatchers);

// Globals are disabled, so Testing Library cannot register its automatic cleanup.
afterEach(() => {
  cleanup();
});

// The MSW server lifecycle (listen / resetHandlers / close) is added in Phase 4.
