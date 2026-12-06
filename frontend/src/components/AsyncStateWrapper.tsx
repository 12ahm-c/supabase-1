import type { ReactNode } from 'react';

interface AsyncStateWrapperProps {
  isLoading: boolean;
  error: string | null;
  isEmpty?: boolean;
  emptyMessage?: string;
  onRetry?: () => void;
  children: ReactNode;
}

export function AsyncStateWrapper({
  isLoading,
  error,
  isEmpty = false,
  emptyMessage = 'There is nothing to show yet.',
  onRetry,
  children,
}: AsyncStateWrapperProps) {
  if (isLoading) {
    return <div className="card async-state" role="status" aria-live="polite"><span className="loading-indicator" aria-hidden="true"/><p>Loading...</p></div>;
  }

  if (error) {
    return <div className="alert alert-error" role="alert"><p>{error}</p>{onRetry && <button type="button" className="btn btn-secondary" onClick={onRetry}>Try again</button>}</div>;
  }

  if (isEmpty) return <div className="card async-state"><p>{emptyMessage}</p></div>;
  return <>{children}</>;
}
