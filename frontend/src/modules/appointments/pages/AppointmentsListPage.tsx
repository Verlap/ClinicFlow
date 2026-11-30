import { PageTitle } from '../../../shared/ui/PageTitle.tsx';
import { appointmentTitles } from '../messages.ts';

/** Entry page of the appointments module. The list with filters and pagination comes in Phase 5. */
export function AppointmentsListPage() {
  return (
    <div className="space-y-4">
      <PageTitle>{appointmentTitles.list}</PageTitle>
      <p>Consulta y gestiona las citas de los profesionales de la clínica.</p>
    </div>
  );
}
