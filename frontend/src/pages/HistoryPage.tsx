import { useCallback, useEffect, useState } from 'react';
import { AsyncStateWrapper } from '../components/AsyncStateWrapper';
import { phase3Service } from '../services/phase3.service';
import type { HistoryItem } from '../types/api';

interface Props { kind: 'faults' | 'software'; }

export function HistoryPage({ kind }: Props) {
  const [items, setItems] = useState<HistoryItem[]>([]);
  const [page, setPage] = useState(1);
  const [filter, setFilter] = useState('all');
  const [search, setSearch] = useState('');
  const [from, setFrom] = useState('');
  const [to, setTo] = useState('');
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const result = kind === 'faults'
        ? await phase3Service.faultsRepairs(page, filter, from || undefined, to || undefined)
        : await phase3Service.softwareHistory(page, filter, search, from || undefined, to || undefined);
      setItems(result);
      setError(null);
    } catch (e) { setError(e instanceof Error ? e.message : 'Could not load history.'); }
    finally { setLoading(false); }
  }, [kind, page, filter, search, from, to]);

  useEffect(() => { void load(); }, [load]);
  const title = kind === 'faults' ? 'Computer history' : 'Software & updates';
  const options: [string, string][] = kind === 'faults'
    ? [['all', 'All'], ['fault', 'Faults'], ['diagnostic', 'Checks'], ['repair', 'Repairs']]
    : [['all', 'All'], ['installed_software', 'Installed software'], ['software_updates', 'Updates']];

  return (
    <section>
      <div className="feature-heading">
        <div><span className="feature-kicker">YOUR ACCOUNT</span><h1>{title}</h1><p>A timeline of events saved for your computer.</p></div>
        <button className="soft-action" onClick={() => void load()}>Refresh</button>
      </div>
      <div className="card filter-row">
        <label>Type <select className="form-input" value={filter} onChange={(e) => { setPage(1); setFilter(e.target.value); }}>
          {options.map(([value, label]) => <option key={value} value={value}>{label}</option>)}
        </select></label>
        {kind === 'software' && <label>Search <input className="form-input" value={search} onChange={(e) => { setPage(1); setSearch(e.target.value); }} /></label>}
        <label>From <input className="form-input" type="datetime-local" value={from ? new Date(from).toLocaleString('sv-SE').replace(' ', 'T').slice(0, 16) : ''} onChange={(e) => { setPage(1); setFrom(e.target.value ? new Date(e.target.value).toISOString() : ''); }} /></label>
        <label>To <input className="form-input" type="datetime-local" value={to ? new Date(to).toLocaleString('sv-SE').replace(' ', 'T').slice(0, 16) : ''} onChange={(e) => { setPage(1); setTo(e.target.value ? new Date(e.target.value).toISOString() : ''); }} /></label>
      </div>
      <AsyncStateWrapper isLoading={loading} error={error} isEmpty={items.length === 0} emptyMessage="No history is available for these filters." onRetry={() => void load()}>
        <div className="history-table-wrap"><table className="history-table"><thead><tr><th>Date</th><th>Type</th><th>Title</th><th>Status</th><th>Source</th></tr></thead><tbody>
          {items.map((item, index) => <tr key={`${item.occurredAt}-${index}`}><td>{new Intl.DateTimeFormat('en', { dateStyle: 'medium', timeStyle: 'short' }).format(new Date(item.occurredAt))}</td><td>{item.entryType ?? item.category}</td><td>{item.title}</td><td>{item.status ?? '—'}</td><td>{item.source ?? '—'}</td></tr>)}
        </tbody></table></div>
        <div className="history-list">{items.map((item, index) => <article className="card history-item" key={`${item.occurredAt}-${index}`}><time>{new Intl.DateTimeFormat('en', { dateStyle: 'medium', timeStyle: 'short' }).format(new Date(item.occurredAt))}</time><h2>{item.title}</h2><div className="history-meta"><span>{item.entryType ?? item.category}</span>{item.status && <span>{item.status}</span>}{item.source && <span>{item.source}</span>}</div></article>)}</div>
      </AsyncStateWrapper>
      <div className="pagination-row"><button className="soft-action" disabled={page <= 1} onClick={() => setPage((value) => value - 1)}>Previous</button><span>Page {page}</span><button className="soft-action" disabled={items.length < 20} onClick={() => setPage((value) => value + 1)}>Next</button></div>
    </section>
  );
}
