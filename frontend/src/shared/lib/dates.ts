/**
 * Date helpers. Instants travel as ISO 8601 strings in UTC (`...Z`, as the API returns them)
 * and are always displayed in an explicit IANA time zone (the provider's), never in the
 * browser's. Calendar dates travel as `YYYY-MM-DD` strings (`IsoDate`).
 */

/** Locale of every date shown in the UI. */
export const LOCALE = 'es-CO';

/**
 * Zone used when there is no provider to take it from (e.g. the date filters of the agenda).
 * Matches the backend's `DEFAULT_TIMEZONE`.
 */
export const CLINIC_TIMEZONE = 'America/Bogota';

/** Calendar date `YYYY-MM-DD`. */
export type IsoDate = string;

/** Weekday names indexed like the API's `weekday` (0 = lunes ... 6 = domingo). */
export const WEEKDAY_NAMES = [
  'lunes',
  'martes',
  'miércoles',
  'jueves',
  'viernes',
  'sábado',
  'domingo',
] as const;

const ISO_DATE_PATTERN = /^(\d{4})-(\d{2})-(\d{2})$/;

export function isIsoDate(value: string): value is IsoDate {
  const match = ISO_DATE_PATTERN.exec(value);
  if (match === null) return false;
  const [, year, month, day] = match.map(Number);
  if (year === undefined || month === undefined || day === undefined) return false;
  const date = new Date(Date.UTC(year, month - 1, day));
  return (
    date.getUTCFullYear() === year && date.getUTCMonth() === month - 1 && date.getUTCDate() === day
  );
}

function parseIsoDate(date: IsoDate): { year: number; month: number; day: number } {
  const match = ISO_DATE_PATTERN.exec(date);
  const [, year, month, day] = (match ?? []).map(Number);
  if (match === null || year === undefined || month === undefined || day === undefined) {
    throw new RangeError(`Fecha inválida: ${date}`);
  }
  return { year, month, day };
}

/** `YYYY-MM-DD` of an instant as seen in `timeZone`. */
export function toIsoDateInZone(instant: Date | string, timeZone: string): IsoDate {
  // en-CA formats dates as YYYY-MM-DD.
  return new Intl.DateTimeFormat('en-CA', {
    timeZone,
    year: 'numeric',
    month: '2-digit',
    day: '2-digit',
  }).format(new Date(instant));
}

/** Today's calendar date in `timeZone`. `now` is injectable for tests. */
export function todayInZone(timeZone: string, now: Date = new Date()): IsoDate {
  return toIsoDateInZone(now, timeZone);
}

/** Adds (or subtracts) whole days to a calendar date. */
export function addDays(date: IsoDate, days: number): IsoDate {
  const { year, month, day } = parseIsoDate(date);
  return new Date(Date.UTC(year, month - 1, day + days)).toISOString().slice(0, 10);
}

/** Weekday of a calendar date in the API convention (0 = lunes ... 6 = domingo). */
export function weekdayOf(date: IsoDate): number {
  const { year, month, day } = parseIsoDate(date);
  return (new Date(Date.UTC(year, month - 1, day)).getUTCDay() + 6) % 7;
}

/** Milliseconds `timeZone` is ahead of UTC at `instant`. */
function zoneOffsetMs(instant: number, timeZone: string): number {
  const parts = new Intl.DateTimeFormat('en-US', {
    timeZone,
    hourCycle: 'h23',
    year: 'numeric',
    month: 'numeric',
    day: 'numeric',
    hour: 'numeric',
    minute: 'numeric',
    second: 'numeric',
  }).formatToParts(new Date(instant));
  const get = (type: Intl.DateTimeFormatPartTypes) =>
    Number(parts.find((part) => part.type === type)?.value ?? 0);
  const asUtc = Date.UTC(
    get('year'),
    get('month') - 1,
    get('day'),
    get('hour'),
    get('minute'),
    get('second'),
  );
  return asUtc - (instant - (instant % 1000));
}

/**
 * UTC instant (ISO string) of the start of `date` (00:00) in `timeZone`. Used to turn the
 * agenda's date filters into the `date_from` / `date_to` datetimes the API expects.
 */
export function startOfDayInZone(date: IsoDate, timeZone: string): string {
  const { year, month, day } = parseIsoDate(date);
  const wallClockAsUtc = Date.UTC(year, month - 1, day);
  // Two passes settle the offset on days where it changes (DST).
  let instant = wallClockAsUtc - zoneOffsetMs(wallClockAsUtc, timeZone);
  instant = wallClockAsUtc - zoneOffsetMs(instant, timeZone);
  return new Date(instant).toISOString();
}

function format(instant: Date | string, timeZone: string, options: Intl.DateTimeFormatOptions) {
  return new Intl.DateTimeFormat(LOCALE, { timeZone, ...options }).format(new Date(instant));
}

/** "martes 2 de diciembre" for an instant, in `timeZone`. */
export function formatDate(instant: Date | string, timeZone: string): string {
  // es-CO renders "miércoles, 2 de diciembre"; the UI texts (docs/03) read without the comma.
  return format(instant, timeZone, { weekday: 'long', day: 'numeric', month: 'long' }).replace(
    ',',
    '',
  );
}

/** "10:00" (24 h) for an instant, in `timeZone`. */
export function formatTime(instant: Date | string, timeZone: string): string {
  return format(instant, timeZone, { hour: '2-digit', minute: '2-digit', hourCycle: 'h23' });
}

/** "martes 2 de diciembre a las 10:00" for an instant, in `timeZone`. */
export function formatDateTime(instant: Date | string, timeZone: string): string {
  return `${formatDate(instant, timeZone)} a las ${formatTime(instant, timeZone)}`;
}

/** "martes 2 de diciembre" for a calendar date (no time zone involved). */
export function formatIsoDate(date: IsoDate): string {
  const { year, month, day } = parseIsoDate(date);
  // Noon UTC formatted in UTC can never roll over to another day.
  return formatDate(new Date(Date.UTC(year, month - 1, day, 12)), 'UTC');
}
