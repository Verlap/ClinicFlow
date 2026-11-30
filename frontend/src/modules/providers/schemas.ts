import { z } from 'zod';
import { CLINIC_TIMEZONE } from '../../shared/lib/dates.ts';
import { providerValidationMessages as messages } from './messages.ts';

/** Slot durations the API accepts (docs/04, "POST /providers"). */
export const SLOT_MINUTES_OPTIONS = [15, 20, 30, 45, 60] as const;

export type SlotMinutes = (typeof SLOT_MINUTES_OPTIONS)[number];

/** Duration preselected in a new block. */
export const DEFAULT_SLOT_MINUTES: SlotMinutes = 30;

/** Short list of IANA zones offered by the form; the clinic's zone comes first. */
export const TIMEZONE_OPTIONS = [
  { value: 'America/Bogota', label: 'Bogotá (America/Bogota)' },
  { value: 'America/Mexico_City', label: 'Ciudad de México (America/Mexico_City)' },
  { value: 'America/Lima', label: 'Lima (America/Lima)' },
  { value: 'America/Santiago', label: 'Santiago de Chile (America/Santiago)' },
  {
    value: 'America/Argentina/Buenos_Aires',
    label: 'Buenos Aires (America/Argentina/Buenos_Aires)',
  },
  { value: 'America/New_York', label: 'Nueva York (America/New_York)' },
  { value: 'Europe/Madrid', label: 'Madrid (Europe/Madrid)' },
] as const;

/** `HH:MM`, 00:00 to 23:59. */
const TIME_PATTERN = /^([01]\d|2[0-3]):[0-5]\d$/;

function isSlotMinutes(value: unknown): value is SlotMinutes {
  return SLOT_MINUTES_OPTIONS.some((option) => option === value);
}

/**
 * One working block. Times are plain strings here: every rule about them lives in the
 * `working_blocks` refinement below. Zod skips the refinements of a schema whose parsing hit a
 * non-continuable issue, so the block itself only uses checks that let it run (a `.refine`
 * issue is continuable); that way the overlap check is reported together with the other errors.
 */
const workingBlockSchema = z.object({
  weekday: z.number().int().min(0).max(6),
  start_time: z.string(),
  end_time: z.string(),
  slot_minutes: z.number().refine(isSlotMinutes, { error: messages.slotMinutes }),
});

type WorkingBlockInput = z.input<typeof workingBlockSchema>;

/**
 * Schedule rules of docs/04: `HH:MM` times, `start < end`, no block ending at midnight (the
 * maximum end is 23:59) and no overlapping blocks on the same day
 * (contiguous blocks are fine). Errors point at the exact field of the flat array
 * (`working_blocks.3.end_time`), like the backend's `validation_error` details.
 */
function validateWorkingBlocks(blocks: WorkingBlockInput[], ctx: z.RefinementCtx): void {
  const validBlocks: { index: number; block: WorkingBlockInput }[] = [];

  blocks.forEach((block, index) => {
    const startValid = TIME_PATTERN.test(block.start_time);
    const endValid = TIME_PATTERN.test(block.end_time);

    if (block.start_time === '') {
      ctx.addIssue({
        code: 'custom',
        message: messages.startRequired,
        path: [index, 'start_time'],
      });
    } else if (!startValid) {
      ctx.addIssue({ code: 'custom', message: messages.timeFormat, path: [index, 'start_time'] });
    }

    if (block.end_time === '') {
      ctx.addIssue({ code: 'custom', message: messages.endRequired, path: [index, 'end_time'] });
    } else if (!endValid) {
      ctx.addIssue({ code: 'custom', message: messages.timeFormat, path: [index, 'end_time'] });
    } else if (block.end_time === '00:00') {
      ctx.addIssue({ code: 'custom', message: messages.endAtMidnight, path: [index, 'end_time'] });
    } else if (startValid && block.start_time >= block.end_time) {
      ctx.addIssue({ code: 'custom', message: messages.endBeforeStart, path: [index, 'end_time'] });
    } else if (startValid) {
      validBlocks.push({ index, block });
    }
  });

  // Overlaps: per day, sweep blocks by start time. A block that starts before the latest end
  // seen so far overlaps that block; the error goes on the later block's start time. `HH:MM`
  // strings compare correctly as text, and `<` (not `<=`) keeps contiguous blocks valid.
  for (let weekday = 0; weekday <= 6; weekday += 1) {
    const dayBlocks = validBlocks
      .filter(({ block }) => block.weekday === weekday)
      .sort((a, b) => a.block.start_time.localeCompare(b.block.start_time) || a.index - b.index);
    let latest: WorkingBlockInput | undefined;
    for (const { index, block } of dayBlocks) {
      if (latest !== undefined && block.start_time < latest.end_time) {
        ctx.addIssue({
          code: 'custom',
          message: messages.overlap(weekday, latest.start_time, latest.end_time),
          path: [index, 'start_time'],
        });
      }
      if (latest === undefined || block.end_time > latest.end_time) {
        latest = block;
      }
    }
  }
}

export const providerFormSchema = z.object({
  full_name: z
    .string()
    .trim()
    .min(1, messages.fullNameRequired)
    .min(2, messages.fullNameLength)
    .max(120, messages.fullNameLength),
  specialty: z
    .string()
    .trim()
    .min(1, messages.specialtyRequired)
    .min(2, messages.specialtyLength)
    .max(80, messages.specialtyLength),
  timezone: z.string().min(1, messages.timezoneRequired),
  working_blocks: z
    .array(workingBlockSchema)
    .superRefine(validateWorkingBlocks)
    // Only reached when every block is valid; narrows `slot_minutes` to the API's literal type.
    .transform((blocks) =>
      blocks.map((item) => ({
        ...item,
        slot_minutes: isSlotMinutes(item.slot_minutes) ? item.slot_minutes : DEFAULT_SLOT_MINUTES,
      })),
    ),
});

/** Values held by the form: the API body, with `working_blocks` as one flat array. */
export type ProviderFormValues = z.input<typeof providerFormSchema>;
/** Validated values, ready to send as `RegisterProviderRequest`. */
export type ProviderFormOutput = z.output<typeof providerFormSchema>;
export type WorkingBlockFormValues = ProviderFormValues['working_blocks'][number];

export const providerFormDefaults: ProviderFormValues = {
  full_name: '',
  specialty: '',
  timezone: CLINIC_TIMEZONE,
  working_blocks: [],
};

/** A new, empty block for `weekday`; the user fills in the times. */
export function emptyBlock(weekday: number): WorkingBlockFormValues {
  return { weekday, start_time: '', end_time: '', slot_minutes: DEFAULT_SLOT_MINUTES };
}
