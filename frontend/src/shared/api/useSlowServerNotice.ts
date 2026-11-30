import { useEffect, useEffectEvent, useRef, useState } from 'react';
import { useAnnouncer } from '../a11y/useAnnouncer.ts';
import { apiMessages } from './messages.ts';
import { requestMonitor, type RequestEvent } from './requestMonitor.ts';

// The notice is about the backend waking up, which happens once per session: after the first
// slow request the server is warm, so later slow requests are not worth announcing again.
let noticeShownThisSession = false;

/** Restores the "not shown yet" state. Tests only. */
export function resetSlowServerNotice(): void {
  noticeShownThisSession = false;
}

export interface SlowServerNoticeState {
  /** True while the slow request that triggered the notice is still pending. */
  isVisible: boolean;
}

/**
 * Cold start notice (docs/03, scenario 2). The first time in the session a request stays
 * pending longer than `SLOW_REQUEST_MS`, it announces `apiMessages.slowServer` (polite) and
 * reports `isVisible` so a visual equivalent is rendered; when that request settles it announces
 * `apiMessages.serverConnected` and hides the notice. Mount it once (`SlowServerNotice`).
 */
export function useSlowServerNotice(): SlowServerNoticeState {
  const { announce } = useAnnouncer();
  const [isVisible, setIsVisible] = useState(false);
  const slowRequestId = useRef<number | null>(null);

  const onRequestEvent = useEffectEvent((event: RequestEvent) => {
    if (event.type === 'slow') {
      if (noticeShownThisSession) return;
      noticeShownThisSession = true;
      slowRequestId.current = event.requestId;
      setIsVisible(true);
      announce(apiMessages.slowServer, { politeness: 'polite' });
      return;
    }
    if (event.requestId === slowRequestId.current) {
      slowRequestId.current = null;
      setIsVisible(false);
      announce(apiMessages.serverConnected, { politeness: 'polite' });
    }
  });

  useEffect(
    () =>
      requestMonitor.subscribe((event) => {
        onRequestEvent(event);
      }),
    [],
  );

  return { isVisible };
}
