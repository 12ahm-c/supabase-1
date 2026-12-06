import { useNavigate } from 'react-router-dom';

import { useAuth } from '../store/AuthContext';

interface PlaceholderPageProps {
  title: string;
  description: string;
  requiresLinkedDevice?: boolean;
}

export function PlaceholderPage({
  title,
  description,
  requiresLinkedDevice = true,
}: PlaceholderPageProps) {
  const { hasLinkedDevice, linkedDevice, unlinkedNotice } = useAuth();
  const navigate = useNavigate();

  if (requiresLinkedDevice && !hasLinkedDevice) {
    return (
      <section className="card">
        <h2 style={{ marginTop: 0 }}>{title}</h2>
        <div className="alert alert-warning" role="status">
          {unlinkedNotice}
        </div>
        <button
          type="button"
          className="btn btn-primary"
          onClick={() => navigate('/link-device')}
        >
          الانتقال إلى صفحة ربط الحاسوب
        </button>
      </section>
    );
  }

  return (
    <section className="card">
      <h2 style={{ marginTop: 0 }}>{title}</h2>
      <p style={{ color: 'var(--text-muted)' }}>{description}</p>
      {linkedDevice && (
        <div className="alert alert-info">
          الحاسوب المرتبط: <strong>{linkedDevice.deviceName}</strong> — {linkedDevice.osName}{' '}
          {linkedDevice.osVersion} ({linkedDevice.architecture})
        </div>
      )}
    </section>
  );
}
