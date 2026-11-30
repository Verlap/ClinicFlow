import { useEffect, useId, useRef } from 'react';
import { Link, useParams } from 'react-router';
import { useAnnouncer } from '../../../shared/a11y/useAnnouncer.ts';
import { useLoadingAnnouncement } from '../../../shared/a11y/useLoadingAnnouncement.ts';
import { describeApiError, isNotFound } from '../../../shared/api/errorMessages.ts';
import { CLINIC_TIMEZONE, formatDateTime } from '../../../shared/lib/dates.ts';
import { Alert } from '../../../shared/ui/Alert.tsx';
import { Button } from '../../../shared/ui/Button.tsx';
import { PageTitle } from '../../../shared/ui/PageTitle.tsx';
import { Spinner } from '../../../shared/ui/Spinner.tsx';
import { StatusBadge } from '../../../shared/ui/StatusBadge.tsx';
import { useProviderOptions } from '../../providers/api.ts';
import {
  agendaMessages,
  detailMessages,
  rescheduleMessages,
  statusChangedMessages,
} from '../agendaMessages.ts';
import { useAppointment, type Appointment, type StatusChangeTarget } from '../api.ts';
import { RescheduleForm } from '../components/RescheduleForm.tsx';
import { StatusActions } from '../components/StatusActions.tsx';
import { appointmentErrors, appointmentTitles, statusLabels, statusTones } from '../messages.ts';

const linkClassName = 'font-medium text-blue-800 underline underline-offset-4 hover:text-blue-950';

/**
 * Detail of an appointment: data, status changes and rescheduling.
 *
 * Focus: after a status change the clicked button usually disappears (the new status offers
 * other transitions), so focus moves to the "Estado de la cita" heading (`tabIndex={-1}`),
 * which is stable and sits right before the new badge and buttons. After a reschedule the form
 * closes and focus returns to its disclosure button (see `RescheduleForm`).
 */
export function AppointmentDetailPage() {
  const { appointmentId } = useParams();
  const { announce } = useAnnouncer();
  const appointment = useAppointment(appointmentId);
  const providers = useProviderOptions();
  const provider = providers.data?.find((item) => item.id === appointment.data?.provider_id);

  useLoadingAnnouncement(appointment.isPending && appointment.isFetching, {
    loadingMessage: detailMessages.loading,
  });

  const { error } = appointment;
  useEffect(() => {
    if (error !== null) {
      announce(describeApiError(error, { notFound: appointmentErrors.notFound }), {
        politeness: 'assertive',
      });
    }
  }, [error, announce]);

  return (
    <div className="space-y-6">
      <PageTitle>{appointmentTitles.detail}</PageTitle>
      <p>
        <Link to="/appointments" className={linkClassName}>
          {detailMessages.backToAgenda}
        </Link>
      </p>

      <div aria-busy={appointment.isFetching} className="space-y-6">
        {appointment.isPending && <Spinner label={detailMessages.loading} />}

        {appointment.isError && (
          <Alert tone="error">
            <div className="flex flex-wrap items-center gap-3">
              <span>
                {describeApiError(appointment.error, { notFound: appointmentErrors.notFound })}
              </span>
              {!isNotFound(appointment.error) && (
                <Button
                  variant="secondary"
                  isPending={appointment.isFetching}
                  pendingLabel={detailMessages.loading}
                  onClick={() => {
                    void appointment.refetch();
                  }}
                >
                  {detailMessages.retry}
                </Button>
              )}
            </div>
          </Alert>
        )}

        {appointment.isSuccess && (
          <AppointmentDetails
            appointment={appointment.data}
            providerName={provider?.full_name}
            timeZone={provider?.timezone}
            providersReady={!providers.isPending}
          />
        )}
      </div>
    </div>
  );
}

interface AppointmentDetailsProps {
  appointment: Appointment;
  providerName: string | undefined;
  /** Provider zone; the clinic's is used until providers load or if the provider is missing. */
  timeZone: string | undefined;
  /** Rescheduling waits for providers so the default date is computed in the right zone. */
  providersReady: boolean;
}

function AppointmentDetails({
  appointment,
  providerName,
  timeZone = CLINIC_TIMEZONE,
  providersReady,
}: AppointmentDetailsProps) {
  // The availability refetch every change triggers is silent (see SlotPicker), so the success
  // message can be announced right away.
  const { announce: announceSuccess } = useAnnouncer();
  const summaryHeadingId = useId();
  const statusHeadingId = useId();
  const statusHeadingRef = useRef<HTMLHeadingElement>(null);
  const canReschedule = appointment.status === 'scheduled' || appointment.status === 'confirmed';

  function handleStatusChanged(target: StatusChangeTarget) {
    announceSuccess(statusChangedMessages[target]);
    statusHeadingRef.current?.focus();
  }

  function handleRescheduled(updated: Appointment) {
    announceSuccess(rescheduleMessages.success(formatDateTime(updated.starts_at, timeZone)));
  }

  return (
    <>
      <section aria-labelledby={summaryHeadingId} className="space-y-3">
        <h2 id={summaryHeadingId} className="text-xl font-semibold text-slate-900">
          {detailMessages.summaryHeading}
        </h2>
        <dl className="grid gap-x-6 gap-y-2 sm:grid-cols-[max-content_1fr]">
          <dt className="font-medium text-slate-700">{detailMessages.patient}</dt>
          <dd>{appointment.patient_name}</dd>
          <dt className="font-medium text-slate-700">{detailMessages.email}</dt>
          <dd>{appointment.patient_email}</dd>
          <dt className="font-medium text-slate-700">{detailMessages.provider}</dt>
          <dd>{providerName ?? agendaMessages.unknownProvider}</dd>
          <dt className="font-medium text-slate-700">{detailMessages.dateTime}</dt>
          <dd>{formatDateTime(appointment.starts_at, timeZone)}</dd>
          <dt className="font-medium text-slate-700">{detailMessages.reason}</dt>
          <dd>{appointment.reason ?? detailMessages.noReason}</dd>
        </dl>
      </section>

      <section aria-labelledby={statusHeadingId} className="space-y-3">
        <h2
          id={statusHeadingId}
          ref={statusHeadingRef}
          tabIndex={-1}
          className="text-xl font-semibold text-slate-900"
        >
          {detailMessages.statusHeading}
        </h2>
        <p className="flex items-center gap-2">
          <span>{detailMessages.currentStatus}</span>
          <StatusBadge tone={statusTones[appointment.status]}>
            {statusLabels[appointment.status]}
          </StatusBadge>
        </p>
        <StatusActions
          appointment={appointment}
          onChanged={(target) => {
            handleStatusChanged(target);
          }}
        />
      </section>

      {canReschedule && providersReady && (
        <RescheduleForm
          appointment={appointment}
          timeZone={timeZone}
          onRescheduled={handleRescheduled}
        />
      )}
    </>
  );
}
