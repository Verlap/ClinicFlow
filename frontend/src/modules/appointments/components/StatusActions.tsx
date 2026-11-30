import { useQueryClient } from '@tanstack/react-query';
import { useId } from 'react';
import { useAnnouncer } from '../../../shared/a11y/useAnnouncer.ts';
import { describeApiError } from '../../../shared/api/errorMessages.ts';
import { isApiError } from '../../../shared/api/errors.ts';
import { Alert } from '../../../shared/ui/Alert.tsx';
import { Button } from '../../../shared/ui/Button.tsx';
import {
  detailMessages,
  isStatusChangeTarget,
  PENDING_LABEL,
  statusActionLabels,
} from '../agendaMessages.ts';
import {
  appointmentKeys,
  useChangeAppointmentStatus,
  type Appointment,
  type StatusChangeTarget,
} from '../api.ts';
import { appointmentErrors } from '../messages.ts';

interface StatusActionsProps {
  appointment: Appointment;
  /**
   * Called after the API accepted the change, with the updated appointment. The parent
   * announces it and moves focus: the clicked button usually disappears with the new status.
   */
  onChanged: (target: StatusChangeTarget, updated: Appointment) => void;
}

const variants: Record<StatusChangeTarget, 'primary' | 'secondary' | 'danger'> = {
  confirmed: 'primary',
  completed: 'primary',
  cancelled: 'danger',
  no_show: 'secondary',
};

/**
 * One button per transition the backend allows (`allowed_transitions`); the frontend never
 * duplicates the state machine. While a change is saving, the clicked button reads
 * "Guardando..." and every button is disabled. Failures are announced (assertive) and shown.
 */
export function StatusActions({ appointment, onChanged }: StatusActionsProps) {
  const { announce } = useAnnouncer();
  const queryClient = useQueryClient();
  const groupLabelId = useId();
  const mutation = useChangeAppointmentStatus(appointment.id);
  const targets = appointment.allowed_transitions.filter(isStatusChangeTarget);

  if (targets.length === 0) {
    return <p>{detailMessages.finalStatus}</p>;
  }

  return (
    <div className="space-y-3">
      <div role="group" aria-labelledby={groupLabelId} className="flex flex-wrap gap-3">
        <span id={groupLabelId} className="sr-only">
          {detailMessages.actionsLabel}
        </span>
        {targets.map((target) => (
          <Button
            key={target}
            variant={variants[target]}
            disabled={mutation.isPending}
            isPending={mutation.isPending && mutation.variables === target}
            pendingLabel={PENDING_LABEL}
            onClick={() => {
              mutation.mutate(target, {
                onSuccess: (updated) => {
                  onChanged(target, updated);
                },
                onError: (error) => {
                  announce(describeApiError(error, { notFound: appointmentErrors.notFound }), {
                    politeness: 'assertive',
                  });
                  // A rejected transition means the status shown is stale (changed elsewhere).
                  if (isApiError(error) && error.status === 422) {
                    void queryClient.invalidateQueries({
                      queryKey: appointmentKeys.detail(appointment.id),
                    });
                  }
                },
              });
            }}
          >
            {statusActionLabels[target]}
          </Button>
        ))}
      </div>

      {mutation.isError && (
        <Alert tone="error">
          {describeApiError(mutation.error, { notFound: appointmentErrors.notFound })}
        </Alert>
      )}
    </div>
  );
}
