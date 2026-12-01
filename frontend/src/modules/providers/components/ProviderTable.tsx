import { StatusBadge } from '../../../shared/ui/StatusBadge.tsx';
import type { Provider, WorkingBlock } from '../api.ts';
import { providerListMessages as messages, weekdayName } from '../messages.ts';

interface ProviderTableProps {
  providers: readonly Provider[];
  caption: string;
}

/** Blocks ordered by day and start time, as the API returns them; sorted again to be safe. */
function sortedBlocks(blocks: readonly WorkingBlock[]): WorkingBlock[] {
  return [...blocks].sort(
    (a, b) => a.weekday - b.weekday || a.start_time.localeCompare(b.start_time),
  );
}

const headerClassName =
  'border-b border-zinc-200 bg-zinc-50 px-4 py-2.5 text-left text-xs font-semibold tracking-wide text-slate-500 uppercase';
const cellClassName = 'border-b border-zinc-100 px-4 py-3 align-top';

/**
 * Providers with their weekly schedule. Name and specialty lead each row; time zone and schedule
 * are secondary data in a smaller size. Each schedule line keeps its readable text
 * ("lunes 08:00–12:00 (30 min)") while day, hours and slot length get their own weight.
 */
export function ProviderTable({ providers, caption }: ProviderTableProps) {
  return (
    <div className="overflow-x-auto rounded-lg border border-zinc-200 bg-white shadow-sm">
      <table className="w-full border-collapse text-slate-900">
        <caption className="px-4 pt-3 pb-2 text-left text-sm text-slate-500">{caption}</caption>
        <thead>
          <tr>
            <th scope="col" className={headerClassName}>
              {messages.columns.name}
            </th>
            <th scope="col" className={headerClassName}>
              {messages.columns.specialty}
            </th>
            <th scope="col" className={headerClassName}>
              {messages.columns.timezone}
            </th>
            <th scope="col" className={headerClassName}>
              {messages.columns.schedule}
            </th>
            <th scope="col" className={headerClassName}>
              {messages.columns.status}
            </th>
          </tr>
        </thead>
        <tbody>
          {providers.map((provider) => (
            <tr
              key={provider.id}
              className="transition-colors hover:bg-zinc-50/70 [&:last-child>td]:border-b-0"
            >
              <td className={`${cellClassName} font-semibold whitespace-nowrap text-slate-900`}>
                {provider.full_name}
              </td>
              <td className={`${cellClassName} text-slate-700`}>{provider.specialty}</td>
              <td className={`${cellClassName} text-sm whitespace-nowrap text-slate-500`}>
                {provider.timezone}
              </td>
              <td className={`${cellClassName} text-sm`}>
                {provider.working_blocks.length === 0 ? (
                  <span className="text-slate-500 italic">{messages.noSchedule}</span>
                ) : (
                  <ul className="space-y-0.5 leading-5">
                    {sortedBlocks(provider.working_blocks).map((block) => (
                      <li
                        key={`${String(block.weekday)}-${block.start_time}`}
                        className="grid grid-cols-[4.75rem_auto_auto] items-baseline justify-start gap-x-2 whitespace-nowrap"
                      >
                        <span className="text-slate-500 capitalize">
                          {weekdayName(block.weekday)}
                        </span>{' '}
                        <span className="font-medium text-slate-800 tabular-nums">
                          {block.start_time}–{block.end_time}
                        </span>{' '}
                        <span className="text-xs text-slate-500 tabular-nums">
                          ({String(block.slot_minutes)} min)
                        </span>
                      </li>
                    ))}
                  </ul>
                )}
              </td>
              <td className={cellClassName}>
                {provider.is_active ? (
                  <StatusBadge tone="success">{messages.active}</StatusBadge>
                ) : (
                  <StatusBadge tone="danger">{messages.inactive}</StatusBadge>
                )}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
