import { Link } from 'react-router';
import { CLINIC_TIMEZONE, formatDateTime } from '../../../shared/lib/dates.ts';
import type { Sort } from '../../../shared/lib/sorting.ts';
import { ColumnHeader, SortableColumnHeader } from '../../../shared/ui/ColumnHeader.tsx';
import { StatusBadge } from '../../../shared/ui/StatusBadge.tsx';
import type { Provider } from '../../providers/api.ts';
import { agendaMessages, tableMessages } from '../agendaMessages.ts';
import type { Appointment, AppointmentSortField } from '../api.ts';
import { statusLabels, statusTones } from '../messages.ts';

interface AppointmentTableProps {
  appointments: readonly Appointment[];
  /** Total across every page, shown in the caption. */
  total: number;
  /** Providers by id, for names and time zones. Empty while they load. */
  providersById: ReadonlyMap<string, Provider>;
  /** Order of `appointments`. The API sorts, so it covers every page, not just this one. */
  sort: Sort<AppointmentSortField>;
  onSortChange: (sort: Sort<AppointmentSortField>) => void;
}

const cellClassName = 'border-b border-zinc-100 px-4 py-3 align-top';

/**
 * Appointments of the current page. Dates are shown in the provider's time zone (the clinic's
 * while providers load). Each row link has a unique accessible name with patient and time.
 */
export function AppointmentTable({
  appointments,
  total,
  providersById,
  sort,
  onSortChange,
}: AppointmentTableProps) {
  return (
    <div className="overflow-x-auto rounded-lg border border-zinc-200 bg-white shadow-sm">
      <table className="w-full border-collapse text-slate-900">
        <caption className="px-4 pt-3 pb-2 text-left text-base font-semibold text-slate-900">
          {tableMessages.caption(total)}
        </caption>
        <thead>
          <tr>
            <SortableColumnHeader field="starts_at" sort={sort} onSortChange={onSortChange}>
              {tableMessages.columns.dateTime}
            </SortableColumnHeader>
            <SortableColumnHeader field="patient_name" sort={sort} onSortChange={onSortChange}>
              {tableMessages.columns.patient}
            </SortableColumnHeader>
            <SortableColumnHeader field="provider_name" sort={sort} onSortChange={onSortChange}>
              {tableMessages.columns.provider}
            </SortableColumnHeader>
            <SortableColumnHeader field="status" sort={sort} onSortChange={onSortChange}>
              {tableMessages.columns.status}
            </SortableColumnHeader>
            <ColumnHeader>{tableMessages.columns.actions}</ColumnHeader>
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
              <tr
                key={appointment.id}
                className="transition-colors hover:bg-zinc-50/70 [&:last-child>td]:border-b-0"
              >
                <td
                  className={`${cellClassName} text-sm whitespace-nowrap text-slate-600 tabular-nums`}
                >
                  {dateTime}
                </td>
                <td className={`${cellClassName} font-semibold text-slate-900`}>
                  {appointment.patient_name}
                </td>
                <td className={`${cellClassName} text-slate-700`}>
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
                    className="font-medium text-teal-700 underline underline-offset-4 hover:text-teal-900"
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
