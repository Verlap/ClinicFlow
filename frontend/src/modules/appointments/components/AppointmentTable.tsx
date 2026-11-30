import { Link } from 'react-router';
import { CLINIC_TIMEZONE, formatDateTime } from '../../../shared/lib/dates.ts';
import { StatusBadge } from '../../../shared/ui/StatusBadge.tsx';
import type { Provider } from '../../providers/api.ts';
import { agendaMessages, tableMessages } from '../agendaMessages.ts';
import type { Appointment } from '../api.ts';
import { statusLabels, statusTones } from '../messages.ts';

interface AppointmentTableProps {
  appointments: readonly Appointment[];
  /** Total across every page, shown in the caption. */
  total: number;
  /** Providers by id, for names and time zones. Empty while they load. */
  providersById: ReadonlyMap<string, Provider>;
}

const headerClassName = 'border-b-2 border-slate-400 px-3 py-2 text-left font-semibold';
const cellClassName = 'border-b border-slate-200 px-3 py-2 align-top';

/**
 * Appointments of the current page. Dates are shown in the provider's time zone (the clinic's
 * while providers load). Each row link has a unique accessible name with patient and time.
 */
export function AppointmentTable({ appointments, total, providersById }: AppointmentTableProps) {
  return (
    <div className="overflow-x-auto">
      <table className="w-full border-collapse text-slate-900">
        <caption className="mb-2 text-left text-lg font-semibold">
          {tableMessages.caption(total)}
        </caption>
        <thead>
          <tr>
            <th scope="col" className={headerClassName}>
              {tableMessages.columns.dateTime}
            </th>
            <th scope="col" className={headerClassName}>
              {tableMessages.columns.patient}
            </th>
            <th scope="col" className={headerClassName}>
              {tableMessages.columns.provider}
            </th>
            <th scope="col" className={headerClassName}>
              {tableMessages.columns.status}
            </th>
            <th scope="col" className={headerClassName}>
              {tableMessages.columns.actions}
            </th>
          </tr>
        </thead>
        <tbody>
          {appointments.map((appointment) => {
            const provider = providersById.get(appointment.provider_id);
            const dateTime = formatDateTime(
              appointment.starts_at,
              provider?.timezone ?? CLINIC_TIMEZONE,
            );
            return (
              <tr key={appointment.id}>
                <td className={cellClassName}>{dateTime}</td>
                <td className={cellClassName}>{appointment.patient_name}</td>
                <td className={cellClassName}>
                  {provider?.full_name ?? agendaMessages.unknownProvider}
                </td>
                <td className={cellClassName}>
                  <StatusBadge tone={statusTones[appointment.status]}>
                    {statusLabels[appointment.status]}
                  </StatusBadge>
                </td>
                <td className={cellClassName}>
                  <Link
                    to={`/appointments/${appointment.id}`}
                    aria-label={tableMessages.viewLinkLabel(appointment.patient_name, dateTime)}
                    className="font-medium text-blue-800 underline underline-offset-4 hover:text-blue-950"
                  >
                    {tableMessages.viewLink}
                  </Link>
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}
