export interface ApiError {
  code: string;
  message: string;
  fields?: Record<string, string>;
}

export interface PaginationMeta {
  page: number;
  limit: number;
  total: number;
}

export interface ApiEnvelope<T> {
  success: boolean;
  data: T | null;
  error: ApiError | null;
  meta: PaginationMeta | null;
}

export interface Profile {
  id: string;
  email: string;
  fullName: string | null;
  createdAt: string;
}

export type ConnectionState = 'online' | 'offline' | 'stale';

export interface Device {
  id: string;
  userId: string;
  deviceName: string;
  osName: string;
  osVersion: string;
  architecture: string;
  agentVersion: string;
  connectionState: ConnectionState;
  lastSeenAt: string | null;
  lastSyncAt: string | null;
  linkedAt: string;
}

export interface AuthResponse {
  user: Profile;
  linkedDevice: Device | null;
  accessToken: string;
  refreshToken: string;
  accessTokenExpiresAt: string;
}

export interface RefreshResponse {
  accessToken: string;
  refreshToken: string;
  accessTokenExpiresAt: string;
}

export interface MeResponse {
  user: Profile;
  linkedDevice: Device | null;
}

export interface CurrentDeviceResponse {
  hasLinkedDevice: boolean;
  device: Device | null;
  unlinkedNotice: string | null;
}

export interface LinkRequestResponse {
  linkingCode: string;
  expiresAt: string;
  dataCollectionSummary: string[];
}

export interface CollectionCategory {
  category: string;
  purpose: string;
}

export interface CollectionScopeResponse {
  collectedCategories: CollectionCategory[];
  excludedData: string[];
  retentionPolicy: string;
}

export interface MetricSample {
  id: string;
  deviceId: string;
  clientRecordId?: string;
  occurredAt: string;
  syncedAt?: string;
  cpuPercent: number;
  ramPercent: number;
  ramUsedMb: number;
  ramTotalMb: number;
  storageUsedPercent: number;
  storageFreeGb: number;
  batteryPercent: number | null;
  batteryStatus: 'available' | 'unavailable';
  temperatureC: number | null;
  temperatureStatus: 'available' | 'unavailable';
  connectionState: ConnectionState;
  isStale: boolean;
}

export interface DashboardResponse {
  hasLinkedDevice: boolean;
  deviceStatus: {
    deviceId: string;
    deviceName: string;
    connectionState: ConnectionState;
    isStale: boolean;
    lastSeenAt: string | null;
    lastSyncAt: string | null;
    overallHealth: 'healthy' | 'warning' | 'critical' | 'unknown';
  } | null;
  latestMetrics: MetricSample | null;
  activeIssuesCount: number;
  unreadAlertsCount: number;
  recentAlerts: unknown[];
  recentDiagnostics: unknown[];
  recentRepairs: unknown[];
  pendingApprovalsCount: number;
}

export interface MetricsHistoryResponse {
  samples: MetricSample[];
  trendSummary: {
    cpuAvgPercent: number | null;
    ramAvgPercent: number | null;
    storageFreeMinGb: number | null;
    transientSpikesFiltered: boolean;
  };
}

export interface HistoryItem extends Record<string, unknown> {
  occurredAt: string;
  entryType?: string;
  category?: string;
  title: string;
  status?: string;
  source?: string;
}

export interface PeriodicReport {
  id: string;
  deviceId: string;
  periodType: 'daily' | 'weekly';
  periodStart: string;
  periodEnd: string;
  healthSummary: string;
  changesSummary: Record<string, number>;
  faultsCount: number;
  repairsCount: number;
  createdAt: string;
}

export interface Notification {
  id: string;
  deviceId: string;
  severity: 'critical' | 'warning' | 'info';
  title: string;
  body: string;
  reason: string;
  source: string;
  isRead: boolean;
  readAt: string | null;
  createdAt: string;
}

export type DiagnosticStatus = 'waiting_for_agent' | 'running' | 'needs_more_checks' | 'completed' | 'undetermined' | 'failed';
export interface DiagnosticSession {
  id: string;
  deviceId: string;
  status: DiagnosticStatus;
  triggerSource: 'auto_monitoring' | 'manual_user_request' | 'chat_escalation';
  summary: string | null;
  createdAt: string;
  completedAt: string | null;
}
export interface DiagnosticFinding {
  id: string;
  sessionId: string;
  classification: 'confirmed_issue' | 'probable_cause' | 'recommendation' | 'undetermined';
  confidenceLevel: 'high' | 'medium' | 'low' | 'undetermined';
  title: string;
  explanation: string;
  evidence: string[];
  checkedItems: string[];
  uncheckedItems: string[];
  knowledgeArticleId: string | null;
}
export interface DiagnosticCheckResult {
  id: string;
  checkKey: string;
  status: 'queued' | 'issued' | 'completed' | 'failed' | 'unavailable';
  rawFindings: Record<string, unknown>;
  errorMessage: string | null;
  issuedAt: string;
  observedAt: string | null;
}
export interface KnowledgeArticle {
  id: string;
  slug: string;
  title: string;
  category: string;
  symptomsSummary: string;
  diagnosticGuidance: string;
  safeSolutionsSummary: string;
  updatedAt: string;
}
export interface DiagnosticDetail {
  session: DiagnosticSession;
  findings: DiagnosticFinding[];
  checkResults: DiagnosticCheckResult[];
  repairProposals: Record<string, unknown>[];
}
export interface ChatSession {
  id: string;
  deviceId: string | null;
  title: string;
  diagnosticSessionId: string | null;
  createdAt: string;
  updatedAt: string;
}
export interface ChatMessage {
  id: string;
  sessionId: string;
  role: 'user' | 'assistant';
  content: string;
  confidenceLevel: 'confirmed' | 'high' | 'medium' | 'low' | 'undetermined' | null;
  diagnosis?: ChatDiagnosis | null;
  workspaceResults?: { items: Array<{ name: string; path: string; relativePath: string; kind: 'file' | 'folder'; excerpt?: string | null }>; scannedCount?: number; truncated?: boolean; error?: string } | null;
  workspaceSearchTaskId?: string | null;
  actionProposal?: {
    actionId: string;
    actionType: string;
    targetPath: string;
    destinationPath: string;
    name: string;
    commandKey: string;
    label: string;
    reason: string;
    status: 'awaiting_approval' | 'executing' | 'completed' | 'failed' | 'cancelled';
    result?: { message?: string; path?: string; command?: string[]; exitCode?: number; output?: string };
  } | null;
  checkedItems: string[];
  uncheckedItems: string[];
  suggestedDiagnosticSessionId?: string | null;
  suggestedProposalId?: string | null;
  createdAt: string;
}
export interface ChatDiagnosis {
  presentation: 'diagnosis' | 'metrics' | 'processes';
  problem: string;
  confidenceLevel: 'confirmed' | 'high' | 'medium' | 'low' | 'undetermined';
  evidence: string[];
  possibleCauses: string[];
  suggestedSolutions: string[];
  checkedItems: string[];
  uncheckedItems: string[];
  explanation: string;
  metrics: {
    observedAt: string | null;
    cpuPercent: number | null;
    ramPercent: number | null;
    ramUsedMb: number | null;
    ramTotalMb: number | null;
    storageUsedPercent: number | null;
    storageFreeGb: number | null;
    batteryPercent: number | null;
    batteryStatus: 'available' | 'unavailable';
    temperatureC: number | null;
    temperatureStatus: 'available' | 'unavailable';
  } | null;
  metricHistory?: Array<{
    observedAt: string;
    cpuPercent: number | null;
    ramPercent: number | null;
    storageUsedPercent: number | null;
  }>;
  computerSnapshot: {
    observedAt: string | null;
    topCpuProcesses: Array<{ pid: number; name: string; cpuPercent: number; memoryPercent: number }>;
    topMemoryProcesses: Array<{ pid: number; name: string; cpuPercent: number; memoryPercent: number }>;
  } | null;
  deviceStatus: {
    connectionState: 'online' | 'offline' | 'stale' | 'unknown';
    isStale: boolean;
    lastSeenAt: string | null;
    lastSyncAt: string | null;
    serverNow: string;
    latestMeasurementAgeSeconds: number | null;
  } | null;
}
export interface RepairProposal {
  id: string;
  deviceId: string;
  sessionId: string;
  findingId: string | null;
  actionKey: string;
  title: string;
  whatWillChange: string;
  whyProposed: string;
  risksAndSideEffects: string;
  status: 'pending_approval' | 'approved' | 'rejected' | 'queued_for_agent' | 'executing' | 'completed' | 'failed';
  createdAt: string;
}
export interface RepairExecution {
  id: string;
  proposalId: string;
  approvalId: string;
  status: 'waiting_for_agent' | 'queued' | 'executing' | 'completed' | 'failed';
  executedAt: string | null;
  verificationStatus: 'improved' | 'unchanged' | 'worsened' | 'failed' | 'pending';
  beforeState: Record<string, unknown> | null;
  afterState: Record<string, unknown> | null;
  errorMessage: string | null;
}
export interface RepairProposalDetail {
  proposal: RepairProposal;
  approval: { id: string; proposalId: string; userId: string; decision: 'approved' | 'rejected'; risksDisplayedSnapshot: string; decidedAt: string } | null;
  execution: RepairExecution | null;
}
