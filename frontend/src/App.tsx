import type { ReactNode } from 'react';
import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom';
import { AppShellLayout } from './layouts/AppShellLayout';
import { AuthPage } from './pages/AuthPage';
import { WelcomePage } from './pages/WelcomePage';
import { DeviceLinkPage } from './pages/DeviceLinkPage';
import { MetricsPage } from './pages/MetricsPage';
import { HistoryPage } from './pages/HistoryPage';
import { NotificationsPage } from './pages/ReportsAlertsPage';
import { SettingsPage } from './pages/SettingsPage';
import { DiagnosticsPage } from './pages/DiagnosticsPage';
import { ChatPage } from './pages/ChatPage';
import { SettingsHistoryDiagnosticsPage } from './pages/SettingsHistoryDiagnosticsPage';
import { RepairsPage } from './pages/RepairsPage';
import { AuthProvider, useAuth } from './store/AuthContext';

function ProtectedRoute({ children }: { children: ReactNode }) {
  const { user, isInitializing } = useAuth();
  if (isInitializing) return <main className="app-main auth-loading" role="status"><div className="card"><span className="loading-indicator" aria-hidden="true"/>Checking your session...</div></main>;
  if (!user) return <Navigate to="/auth" replace />;
  return <AppShellLayout>{children}</AppShellLayout>;
}

function StandaloneProtectedRoute({ children }: { children: ReactNode }) {
  const { user, isInitializing } = useAuth();
  if (isInitializing) return <div className="auth-screen auth-loading" role="status"><span className="loading-indicator" aria-hidden="true"/>Loading your session...</div>;
  if (!user) return <Navigate to="/auth" replace />;
  return <>{children}</>;
}

function HomeRedirect() {
  const { user, hasLinkedDevice, isInitializing } = useAuth();
  if (isInitializing) return <main className="app-main auth-loading" role="status"><div className="card"><span className="loading-indicator" aria-hidden="true"/>Loading...</div></main>;
  if (!user) return <WelcomePage />;
  return <Navigate to={hasLinkedDevice ? '/chat' : '/link-device'} replace />;
}

const protectedElement = (page: ReactNode) => <ProtectedRoute>{page}</ProtectedRoute>;

export function AppRoutes() {
  return <Routes>
    <Route path="/auth" element={<AuthPage />} />
    <Route path="/" element={<HomeRedirect />} />
    <Route path="/link-device" element={<StandaloneProtectedRoute><DeviceLinkPage /></StandaloneProtectedRoute>} />
    <Route path="/dashboard" element={<Navigate to="/chat" replace />} />
    <Route path="/metrics" element={protectedElement(<MetricsPage />)} />
    <Route path="/history/faults-repairs" element={protectedElement(<HistoryPage kind="faults" />)} />
    <Route path="/history/software-updates" element={protectedElement(<HistoryPage kind="software" />)} />
    <Route path="/notifications" element={protectedElement(<NotificationsPage />)} />
    <Route path="/settings" element={protectedElement(<SettingsPage />)} />
    <Route path="/settings/history-diagnostics" element={protectedElement(<SettingsHistoryDiagnosticsPage />)} />
    <Route path="/chat" element={protectedElement(<ChatPage />)} />
    <Route path="/chat/:sessionId" element={protectedElement(<ChatPage />)} />
    <Route path="/diagnostics" element={protectedElement(<DiagnosticsPage />)} />
    <Route path="/diagnostics/:sessionId" element={protectedElement(<DiagnosticsPage />)} />
    <Route path="/repairs" element={protectedElement(<RepairsPage />)} />
    <Route path="/repairs/:proposalId" element={protectedElement(<RepairsPage />)} />
    <Route path="*" element={<HomeRedirect />} />
  </Routes>;
}

export function App() {
  return <AuthProvider><BrowserRouter><AppRoutes /></BrowserRouter></AuthProvider>;
}
