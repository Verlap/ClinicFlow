import { describe, expect, it } from 'vitest';
import { providerValidationMessages } from '../messages.ts';
import { providerFormSchema, type ProviderFormValues } from '../schemas.ts';

type Block = ProviderFormValues['working_blocks'][number];

function block(weekday: number, start: string, end: string, slot: Block['slot_minutes'] = 30) {
  return { weekday, start_time: start, end_time: end, slot_minutes: slot };
}

function parse(blocks: unknown[], overrides: Partial<Record<string, unknown>> = {}) {
  return providerFormSchema.safeParse({
    full_name: 'Laura Gómez',
    specialty: 'Medicina general',
    timezone: 'America/Bogota',
    working_blocks: blocks,
    ...overrides,
  });
}

/**
 * `path -> message` of the first issue of each field (the one React Hook Form shows), e.g.
 * `{ 'working_blocks.1.start_time': '...' }`.
 */
function issues(result: ReturnType<typeof parse>): Record<string, string> {
  const byPath: Record<string, string> = {};
  if (result.success) return byPath;
  for (const issue of result.error.issues) {
    byPath[issue.path.join('.')] ??= issue.message;
  }
  return byPath;
}

describe('providerFormSchema', () => {
  it('accepts an empty schedule and contiguous blocks on the same day', () => {
    expect(parse([]).success).toBe(true);
    expect(parse([block(0, '08:00', '12:00'), block(0, '12:00', '16:00')]).success).toBe(true);
    // The same hours on different days never overlap.
    expect(parse([block(0, '08:00', '12:00'), block(1, '08:00', '12:00')]).success).toBe(true);
  });

  it('trims names and requires 2 characters after trimming', () => {
    const result = parse([], { full_name: '  Laura Gómez  ' });
    expect(result.success && result.data.full_name).toBe('Laura Gómez');
    expect(issues(parse([], { full_name: '  L  ' }))).toEqual({
      full_name: providerValidationMessages.fullNameLength,
    });
    expect(issues(parse([], { specialty: '' }))).toEqual({
      specialty: providerValidationMessages.specialtyRequired,
    });
  });

  it('requires start before end and rejects blocks ending at midnight', () => {
    expect(issues(parse([block(0, '12:00', '08:00'), block(1, '10:00', '10:00')]))).toEqual({
      'working_blocks.0.end_time': providerValidationMessages.endBeforeStart,
      'working_blocks.1.end_time': providerValidationMessages.endBeforeStart,
    });
    expect(issues(parse([block(0, '20:00', '00:00')]))).toEqual({
      'working_blocks.0.end_time': providerValidationMessages.endAtMidnight,
    });
    expect(parse([block(0, '20:00', '23:59')]).success).toBe(true);
    expect(issues(parse([block(0, '', '')]))).toEqual({
      'working_blocks.0.start_time': providerValidationMessages.startRequired,
      'working_blocks.0.end_time': providerValidationMessages.endRequired,
    });
  });

  it('marks the start of the later block when two blocks of a day overlap', () => {
    // Listed out of order: the error still goes on the block that starts later (index 0).
    expect(issues(parse([block(0, '11:00', '13:00'), block(0, '08:00', '12:00')]))).toEqual({
      'working_blocks.0.start_time': providerValidationMessages.overlap(0, '08:00', '12:00'),
    });
    // A block inside a longer one overlaps the longer one, not the previous short block.
    expect(
      issues(
        parse([block(2, '08:00', '18:00'), block(2, '09:00', '10:00'), block(2, '12:00', '13:00')]),
      ),
    ).toEqual({
      'working_blocks.1.start_time': providerValidationMessages.overlap(2, '08:00', '18:00'),
      'working_blocks.2.start_time': providerValidationMessages.overlap(2, '08:00', '18:00'),
    });
  });

  it('rejects slot durations outside 15, 20, 30, 45 and 60 and still checks overlaps', () => {
    expect(
      issues(
        parse([
          { weekday: 0, start_time: '08:00', end_time: '12:00', slot_minutes: 25 },
          block(0, '10:00', '11:00'),
        ]),
      ),
    ).toEqual({
      'working_blocks.0.slot_minutes': providerValidationMessages.slotMinutes,
      'working_blocks.1.start_time': providerValidationMessages.overlap(0, '08:00', '12:00'),
    });
  });
});
