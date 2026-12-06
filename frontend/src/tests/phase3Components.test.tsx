import { render, screen } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import { MetricCard } from '../components/MetricCard';
import { ConnectionStatusBanner } from '../components/ConnectionStatusBanner';

describe('Phase 3 shared telemetry components', () => {
  it('shows unavailable instead of a fabricated sensor value', () => {
    render(<MetricCard title="Battery" value={null} unit="%" status="unavailable" />);
    expect(screen.getByText('Unavailable')).toBeInTheDocument();
  });

  it.each([['online', 'Online'], ['offline', 'Offline'], ['stale', 'Sync delayed']] as const)(
    'labels %s status in text', (connectionState, label) => {
      render(<ConnectionStatusBanner connectionState={connectionState} lastSeenAt={null} lastSyncAt={null} />);
      expect(screen.getByText(label)).toBeInTheDocument();
    },
  );
});
