import { PageTitle } from '../../../shared/ui/PageTitle.tsx';
import { appointmentTitles } from '../messages.ts';

/** Placeholder; detail, reschedule and status changes are implemented in Phase 5. */
export function AppointmentDetailPage() {
  return <PageTitle>{appointmentTitles.detail}</PageTitle>;
}
