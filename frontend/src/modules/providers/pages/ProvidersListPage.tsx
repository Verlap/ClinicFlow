import { PageTitle } from '../../../shared/ui/PageTitle.tsx';
import { providerTitles } from '../messages.ts';

/** Entry page of the providers module. The list and registration form come in Phase 5. */
export function ProvidersListPage() {
  return (
    <div className="space-y-4">
      <PageTitle>{providerTitles.list}</PageTitle>
      <p>Consulta los profesionales de la clínica y sus horarios de atención.</p>
    </div>
  );
}
