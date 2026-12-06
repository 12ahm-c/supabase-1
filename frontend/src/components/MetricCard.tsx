import type { ReactNode } from 'react';

interface MetricCardProps {
  title: string;
  value: number | null;
  unit: string;
  status?: 'available' | 'unavailable';
  digits?: number;
  icon?: ReactNode;
}

export function MetricCard({ title, value, unit, status, digits = 0, icon }: MetricCardProps) {
  const unavailable = value === null || status === 'unavailable';
  return (
    <article className="metric-card" aria-label={title}>
      <div className="metric-card-heading"><span>{title}</span>{icon}</div>
      <strong>{unavailable ? 'Unavailable' : `${value.toFixed(digits)} ${unit}`}</strong>
      {unavailable && <span className="metric-card-status">A reliable reading could not be obtained.</span>}
    </article>
  );
}
