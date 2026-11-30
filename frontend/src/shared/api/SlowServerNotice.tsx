import { Alert } from '../ui/Alert.tsx';
import { apiMessages } from './messages.ts';
import { useSlowServerNotice } from './useSlowServerNotice.ts';

/**
 * Visual counterpart of the cold start announcement. Rendered once by the root layout; the
 * announcement itself goes through the `LiveRegion` system, so the `Alert` has no live role.
 */
export function SlowServerNotice() {
  const { isVisible } = useSlowServerNotice();
  if (!isVisible) return null;
  return <Alert tone="info">{apiMessages.slowServer}</Alert>;
}
