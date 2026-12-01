import { Link } from 'react-router';
import { PageTitle } from '../../shared/ui/PageTitle.tsx';
import { notFoundMessages } from './messages.ts';

export function NotFoundPage() {
  return (
    <div className="space-y-4">
      <PageTitle>{notFoundMessages.title}</PageTitle>
      <p>{notFoundMessages.body}</p>
      <p>
        <Link
          to="/appointments"
          className="font-medium text-teal-700 underline underline-offset-4 hover:text-teal-900"
        >
          {notFoundMessages.backToAgenda}
        </Link>
      </p>
    </div>
  );
}
