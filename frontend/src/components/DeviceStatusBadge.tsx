import type { ConnectionState } from '../types/api';

interface DeviceStatusBadgeProps {
  hasLinkedDevice: boolean;
  connectionState?: ConnectionState;
}

const labelMap: Record<ConnectionState, string> = {
  online: 'Online',
  offline: 'Offline',
  stale: 'Sync delayed',
};

export function DeviceStatusBadge({ hasLinkedDevice, connectionState = 'offline' }: DeviceStatusBadgeProps) {
  if (!hasLinkedDevice) return <span className="badge badge-unlinked">Not connected</span>;
  return <span className={`badge badge-${connectionState}`}>{labelMap[connectionState]}</span>;
}
