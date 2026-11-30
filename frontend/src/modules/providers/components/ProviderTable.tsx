import { StatusBadge } from '../../../shared/ui/StatusBadge.tsx';
import type { Provider, WorkingBlock } from '../api.ts';
import { providerListMessages as messages, scheduleSummary } from '../messages.ts';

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

const headerClassName = 'border-b-2 border-slate-400 px-3 py-2 text-left font-semibold';
const cellClassName = 'border-b border-slate-200 px-3 py-2 align-top';

/** Providers with their weekly schedule as readable text ("lunes 08:00–12:00 (30 min)"). */
export function ProviderTable({ providers, caption }: ProviderTableProps) {
  return (
    <div className="overflow-x-auto">
      <table className="w-full border-collapse text-slate-900">
        <caption className="mb-2 text-left text-sm text-slate-700">{caption}</caption>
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
            <tr key={provider.id}>
              <td className={`${cellClassName} font-medium`}>{provider.full_name}</td>
              <td className={cellClassName}>{provider.specialty}</td>
              <td className={cellClassName}>{provider.timezone}</td>
              <td className={cellClassName}>
                {provider.working_blocks.length === 0 ? (
                  messages.noSchedule
                ) : (
                  <ul className="space-y-0.5">
                    {sortedBlocks(provider.working_blocks).map((block) => (
                      <li key={`${String(block.weekday)}-${block.start_time}`}>
                        {scheduleSummary(block)}
                      </li>
                    ))}
                  </ul>
                )}
              </td>
              <td className={cellClassName}>
                {provider.is_active ? (
                  <StatusBadge tone="success">{messages.active}</StatusBadge>
                ) : (
                  <StatusBadge tone="neutral">{messages.inactive}</StatusBadge>
                )}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
