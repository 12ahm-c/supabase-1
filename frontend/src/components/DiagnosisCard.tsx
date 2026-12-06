import { useState } from 'react';
import type { ChatDiagnosis } from '../types/api';

function formatDate(value: string | null | undefined) {
  if (!value) return 'Not available';
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? 'Not available' : new Intl.DateTimeFormat('en', { dateStyle: 'medium', timeStyle: 'short' }).format(date);
}

function formatAge(seconds: number | null) {
  if (seconds === null || !Number.isFinite(seconds)) return 'Age unavailable';
  if (seconds < 60) return `${seconds}s old`;
  if (seconds < 3600) return `${Math.floor(seconds / 60)}m old`;
  return `${Math.floor(seconds / 3600)}h ${Math.floor((seconds % 3600) / 60)}m old`;
}

function MetricTrendChart({ samples }: { samples: NonNullable<ChatDiagnosis['metricHistory']> }) {
  const series = [
    { key: 'cpuPercent' as const, label: 'CPU', color: '#58c9e8' },
    { key: 'ramPercent' as const, label: 'Memory', color: '#9c8dff' },
    { key: 'storageUsedPercent' as const, label: 'Storage', color: '#68d7a7' },
  ].map((item) => ({ ...item, values: samples.map((sample) => sample[item.key]) })).filter((item) => item.values.filter((value) => typeof value === 'number').length > 1);
  const x = (index: number) => 28 + (index / Math.max(samples.length - 1, 1)) * 544;
  const y = (value: number) => 162 - (Math.max(0, Math.min(100, value)) / 100) * 140;
  return <div className="diagnosis-trend-chart-wrap">
    <svg className="diagnosis-trend-chart" viewBox="0 0 600 190" role="img" aria-label="Chart of recorded CPU, memory, and storage measurements over time">
      <title>Recorded computer measurements over time, in percent</title>
      {[0, 50, 100].map((value) => <g key={value}><line x1="28" x2="574" y1={y(value)} y2={y(value)} className="trend-gridline"/><text x="2" y={y(value) + 4} className="trend-axis-label">{value}%</text></g>)}
      {series.map((item) => {
        const points = item.values.map((value, index) => typeof value === 'number' ? `${x(index)},${y(value)}` : null).filter(Boolean).join(' ');
        return <g key={item.key}><polyline points={points} fill="none" stroke={item.color} strokeWidth="3" strokeLinecap="round" strokeLinejoin="round"/>{item.values.map((value, index) => typeof value === 'number' ? <circle key={index} cx={x(index)} cy={y(value)} r="3.5" fill={item.color}/> : null)}</g>;
      })}
    </svg>
    <div className="diagnosis-trend-legend">{series.map((item) => <span key={item.key}><i style={{ backgroundColor: item.color }}/>{item.label}</span>)}</div>
    <div className="diagnosis-trend-range"><time>{formatDate(samples[0]?.observedAt)}</time><time>{formatDate(samples[samples.length - 1]?.observedAt)}</time></div>
  </div>;
}

function MetricRing({ label, value, unit = '%', tone, detail }: { label: string; value: number | null; unit?: string; tone: string; detail?: string }) {
  const [expanded, setExpanded] = useState(false);
  const circumference = 2 * Math.PI * 20;
  const normalized = typeof value === 'number' ? Math.min(100, Math.max(0, value)) : 0;
  const dash = `${(normalized / 100) * circumference} ${circumference}`;
  return <button className={`diagnosis-metric diagnosis-tone-${tone}`} type="button" aria-expanded={expanded} onClick={() => setExpanded((current) => !current)}>
    <span className="diagnosis-ring" aria-hidden="true">
      <svg viewBox="0 0 52 52"><circle className="diagnosis-ring-track" cx="26" cy="26" r="20"/><circle className="diagnosis-ring-value" cx="26" cy="26" r="20" strokeDasharray={dash}/></svg>
      <b>{typeof value === 'number' ? `${Number(value.toFixed(1))}${unit}` : '—'}</b>
    </span>
    <span className="diagnosis-metric-label">{label}</span>
    {expanded && <span className="diagnosis-metric-detail">{detail || (value === null ? 'This sensor did not provide a reliable reading.' : 'Observed measurement. No health threshold is applied.')}</span>}
  </button>;
}

export function DiagnosisCard({ diagnosis }: { diagnosis: ChatDiagnosis }) {
  const [copied, setCopied] = useState(false);
  const metrics = diagnosis.metrics;
  const status = diagnosis.deviceStatus;
  const stateLabel = status?.connectionState === 'online' ? 'Online' : status?.connectionState === 'offline' ? 'Offline' : status?.connectionState === 'stale' ? 'Status may be stale' : 'Status unknown';
  const confidenceLabel = diagnosis.confidenceLevel.charAt(0).toUpperCase() + diagnosis.confidenceLevel.slice(1);
  const summaryText = [diagnosis.problem, ...diagnosis.evidence].filter(Boolean).join('\n');
  const copySummary = async () => {
    try { await navigator.clipboard.writeText(summaryText); setCopied(true); window.setTimeout(() => setCopied(false), 1600); }
    catch { setCopied(false); }
  };
  const showMetrics = diagnosis.presentation === 'metrics';
  const showProcesses = diagnosis.presentation === 'processes';
  const cardTitle = diagnosis.presentation === 'metrics' ? 'Computer measurements' : diagnosis.presentation === 'processes' ? 'Process overview' : 'Diagnostic summary';

  return <article className="diagnosis-visual" aria-label="Technician diagnosis summary">
    <header className="diagnosis-visual-header">
      <span className="diagnosis-visual-icon" aria-hidden="true"><svg viewBox="0 0 24 24"><path d="m12 3 1.6 5.1L19 10l-5.4 1.9L12 17l-1.6-5.1L5 10l5.4-1.9L12 3Z"/><path d="m19 15 .8 2.2L22 18l-2.2.8L19 21l-.8-2.2L16 18l2.2-.8L19 15Z"/></svg></span>
      <div className="diagnosis-headline"><span className="diagnosis-eyebrow">{cardTitle}</span><h3>{diagnosis.problem || 'Here is what I found'}</h3></div>
      <span className={`diagnosis-confidence confidence-${diagnosis.confidenceLevel}`}>{confidenceLabel} confidence</span>
    </header>

    {showMetrics && <>
      <div className={`diagnosis-freshness state-${status?.connectionState ?? 'unknown'}`} role="status">
        <span className="diagnosis-status-dot" aria-hidden="true"/>
        <span>{stateLabel}</span>
        <span className="diagnosis-freshness-divider" aria-hidden="true">&middot;</span>
        <span>{metrics?.observedAt ? `${formatAge(status?.latestMeasurementAgeSeconds ?? null)} ? measured ${formatDate(metrics.observedAt)}` : 'No stored metric reading'}</span>
      </div>
      <div className="diagnosis-metric-grid" aria-label="Measurements requested by the user">
        {metrics?.cpuPercent != null && <MetricRing label="CPU" value={metrics.cpuPercent} tone="mint" detail="Processor utilization recorded by the connected computer."/>}
        {metrics?.ramPercent != null && <MetricRing label="Memory" value={metrics.ramPercent} tone="blue" detail={metrics.ramUsedMb != null && metrics.ramTotalMb != null ? `${metrics.ramUsedMb.toLocaleString()} of ${metrics.ramTotalMb.toLocaleString()} MB used.` : undefined}/>}
        {metrics?.storageUsedPercent != null && <MetricRing label="Storage" value={metrics.storageUsedPercent} tone="violet" detail={metrics.storageFreeGb != null ? `${metrics.storageFreeGb} GB free.` : undefined}/>}
        <MetricRing label="Battery" value={metrics?.batteryStatus === 'available' ? metrics.batteryPercent : null} tone="amber" detail={metrics?.batteryStatus === 'unavailable' ? 'Battery reading unavailable.' : undefined}/>
        <div className="diagnosis-temp"><span className="diagnosis-temp-icon" aria-hidden="true">&#176;</span><span><small>Temperature</small><b>{metrics?.temperatureStatus === 'available' && metrics.temperatureC != null ? `${metrics.temperatureC}\u00b0C` : 'Unavailable'}</b></span></div>
      </div>
      {diagnosis.metricHistory && diagnosis.metricHistory.length > 1 && <details className="diagnosis-disclosure diagnosis-trend-disclosure"><summary>Recent measured trends <small>{diagnosis.metricHistory.length} samples</small></summary><MetricTrendChart samples={diagnosis.metricHistory}/><div className="diagnosis-history-list">{diagnosis.metricHistory.map((sample) => <div key={sample.observedAt}><time>{formatDate(sample.observedAt)}</time><span>CPU {sample.cpuPercent ?? 'N/A'}%</span><span>Memory {sample.ramPercent ?? 'N/A'}%</span><span>Storage {sample.storageUsedPercent ?? 'N/A'}%</span></div>)}</div></details>}
    </>}

    {diagnosis.evidence.length > 0 && <section className="diagnosis-evidence-block"><div className="diagnosis-section-title"><span>What the computer reported</span><small>{diagnosis.evidence.length} observations</small></div><ul>{diagnosis.evidence.map((item, index) => <li key={`${index}-${item}`}><span className="diagnosis-evidence-check" aria-hidden="true">✓</span>{item}</li>)}</ul></section>}

    {(diagnosis.possibleCauses.length > 0 || diagnosis.suggestedSolutions.length > 0) && <div className="diagnosis-next-steps">
      {diagnosis.possibleCauses.length > 0 && <details className="diagnosis-disclosure"><summary><span>Possible explanations</span><span className="diagnosis-disclosure-count">{diagnosis.possibleCauses.length}</span></summary><ul>{diagnosis.possibleCauses.map((item, index) => <li key={`${index}-${item}`}>{item}</li>)}</ul></details>}
      {diagnosis.suggestedSolutions.length > 0 && <details className="diagnosis-disclosure"><summary><span>Suggested next steps</span><span className="diagnosis-disclosure-count">{diagnosis.suggestedSolutions.length}</span></summary><ol>{diagnosis.suggestedSolutions.map((item, index) => <li key={`${index}-${item}`}><span>{index + 1}</span>{item}</li>)}</ol></details>}
    </div>}

    {showProcesses && diagnosis.computerSnapshot && (diagnosis.computerSnapshot.topCpuProcesses.length > 0 || diagnosis.computerSnapshot.topMemoryProcesses.length > 0) && <details className="diagnosis-disclosure diagnosis-processes"><summary><span>Process sample</span><small>Names and resource use only</small></summary><div className="diagnosis-process-grid">
      <div><b>CPU sample</b>{diagnosis.computerSnapshot.topCpuProcesses.map((process) => <div className="diagnosis-process-row" key={`cpu-${process.pid}`}><span>{process.name}</span><b>{process.cpuPercent.toFixed(1)}%</b></div>)}</div>
      <div><b>Memory sample</b>{diagnosis.computerSnapshot.topMemoryProcesses.map((process) => <div className="diagnosis-process-row" key={`memory-${process.pid}`}><span>{process.name}</span><b>{process.memoryPercent.toFixed(1)}%</b></div>)}</div>
    </div></details>}

    <footer className="diagnosis-visual-footer">
      <span>{showMetrics ? 'Observed values; no automatic changes were made.' : 'Suggestions are yours to review; nothing changes automatically.'}</span>
      <button type="button" onClick={() => void copySummary()} aria-label="Copy diagnosis summary">{copied ? 'Copied' : 'Copy summary'}</button>
    </footer>
    {diagnosis.explanation && <details className="diagnosis-explanation"><summary>Technician’s explanation</summary><p>{diagnosis.explanation}</p></details>}
  </article>;
}
