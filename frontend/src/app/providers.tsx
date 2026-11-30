import { type QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { type ReactNode, useState } from 'react';
import { LiveRegionProvider } from '../shared/a11y/LiveRegionProvider.tsx';
import { createQueryClient } from '../shared/api/queryClient.ts';

interface AppProvidersProps {
  children: ReactNode;
  /** Tests pass their own client (no retries, isolated cache); the app creates one. */
  queryClient?: QueryClient;
}

/**
 * App-wide providers. `LiveRegionProvider` wraps the router so the live regions exist from the
 * first render, before any page content they will announce.
 */
export function AppProviders({ children, queryClient }: AppProvidersProps) {
  const [defaultClient] = useState(createQueryClient);

  return (
    <QueryClientProvider client={queryClient ?? defaultClient}>
      <LiveRegionProvider>{children}</LiveRegionProvider>
    </QueryClientProvider>
  );
}
