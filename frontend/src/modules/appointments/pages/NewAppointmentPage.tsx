import { PageTitle } from '../../../shared/ui/PageTitle.tsx';
import { NewAppointmentForm } from '../components/NewAppointmentForm.tsx';
import { appointmentTitles } from '../messages.ts';
import { newAppointmentMessages } from '../newAppointmentMessages.ts';

/** `/appointments/new`: books an appointment in a provider's free slot. */
export function NewAppointmentPage() {
  return (
    <div className="space-y-6">
      <PageTitle>{appointmentTitles.create}</PageTitle>
      <p className="text-slate-700">{newAppointmentMessages.intro}</p>
      <NewAppointmentForm />
    </div>
  );
}
