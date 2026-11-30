import { describe, expect, it } from 'vitest';
import {
  addDays,
  formatDate,
  formatDateTime,
  formatIsoDate,
  formatTime,
  isIsoDate,
  startOfDayInZone,
  todayInZone,
  toIsoDateInZone,
  weekdayOf,
} from '../dates.ts';

describe('dates', () => {
  it('validates calendar dates', () => {
    expect(isIsoDate('2026-12-02')).toBe(true);
    expect(isIsoDate('2026-02-30')).toBe(false);
    expect(isIsoDate('2026-12-2')).toBe(false);
    expect(isIsoDate('')).toBe(false);
  });

  it('adds days across month and year boundaries', () => {
    expect(addDays('2026-12-31', 1)).toBe('2027-01-01');
    expect(addDays('2026-03-01', -1)).toBe('2026-02-28');
  });

  it('uses the API weekday convention (0 = lunes)', () => {
    expect(weekdayOf('2026-11-30')).toBe(0); // lunes
    expect(weekdayOf('2026-12-06')).toBe(6); // domingo
  });

  it('reads the calendar date of an instant in a time zone', () => {
    // 03:00 UTC is still the previous evening in Bogotá (UTC-5).
    expect(toIsoDateInZone('2026-12-02T03:00:00Z', 'America/Bogota')).toBe('2026-12-01');
    expect(todayInZone('America/Bogota', new Date('2026-12-02T03:00:00Z'))).toBe('2026-12-01');
  });

  it('computes the UTC start of a local day, including DST zones', () => {
    expect(startOfDayInZone('2026-12-02', 'America/Bogota')).toBe('2026-12-02T05:00:00.000Z');
    expect(startOfDayInZone('2026-07-01', 'Europe/Madrid')).toBe('2026-06-30T22:00:00.000Z');
    expect(startOfDayInZone('2026-12-01', 'Europe/Madrid')).toBe('2026-11-30T23:00:00.000Z');
    // Day of the spring-forward change in Madrid: midnight is still UTC+1.
    expect(startOfDayInZone('2026-03-29', 'Europe/Madrid')).toBe('2026-03-28T23:00:00.000Z');
  });

  it('formats instants in the given zone, in Spanish, with a 24 h clock', () => {
    const instant = '2026-12-02T15:00:00Z';
    expect(formatTime(instant, 'America/Bogota')).toBe('10:00');
    expect(formatDate(instant, 'America/Bogota')).toBe('miércoles 2 de diciembre');
    expect(formatDateTime(instant, 'America/Bogota')).toBe('miércoles 2 de diciembre a las 10:00');
  });

  it('formats calendar dates without shifting the day', () => {
    expect(formatIsoDate('2026-12-02')).toBe('miércoles 2 de diciembre');
  });
});
