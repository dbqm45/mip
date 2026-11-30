import { useState } from 'react';
import { Link } from 'react-router-dom';
import { api, RecommendationCtx } from '../api';
import { useAsync } from '../hooks';
import { Empty, ErrorNote, Loading, Pager, Select, Tag } from '../components/ui';
import { DIMENSION_LABEL, REC_STATUS_LABEL, SEVERITY_LABEL } from '../labels';
import { useProject } from './ProjectLayout';

const LIMIT = 50;

export function RecommendationsPage() {
  const { projectId, dashboard } = useProject();
  const [priority, setPriority] = useState('');
  const [status, setStatus] = useState('');
  const [page, setPage] = useState(1);
  const list = useAsync(
    () => api.recommendations(projectId, { priority: priority || undefined, status: status || undefined, page, limit: LIMIT }),
    [projectId, priority, status, page, dashboard?.latest_analysis?.id],
  );
  return (
    <div className="page">
      <header className="page-head">
        <div>
          <h1>Backlog migracji</h1>
          <p className="muted">Zadania wygenerowane z luk, z kryteriami akceptacji i zależnościami. Zatwierdź je, przypisz i śledź realizację.</p>
        </div>
        <div className="row-wrap">
          <a className="btn ghost" href={api.exportUrl(projectId, 'csv')}>Eksportuj CSV</a>
          <a className="btn ghost" href={api.exportUrl(projectId, 'json')}>Eksportuj JSON</a>
        </div>
      </header>
      <div className="filters">
        <Select label="Priorytet" value={priority} onChange={(v) => { setPriority(v); setPage(1); }}
                options={[['', 'Wszystkie'], ['P1', 'P1'], ['P2', 'P2'], ['P3', 'P3']]} />
        <Select label="Status" value={status} onChange={(v) => { setStatus(v); setPage(1); }}
                options={[['', 'Wszystkie'], ...Object.entries(REC_STATUS_LABEL)]} />
      </div>
      <ErrorNote error={list.error} />
      {list.loading && !list.data && <Loading />}
      {list.data?.items.length === 0 && <Empty title="Backlog jest pusty dla wybranych filtrów" />}
      {!!list.data?.items.length && (
        <table className="table backlog">
          <thead>
            <tr><th>Prio</th><th>Zadanie</th><th>Kategoria</th><th>Status</th><th>Osoba</th></tr>
          </thead>
          <tbody>
            {list.data.items.map((r) => <Row key={r.id} r={r} />)}
          </tbody>
        </table>
      )}
      {list.data && <Pager page={page} total={list.data.total} limit={LIMIT} onPage={setPage} />}
    </div>
  );
}

function Row({ r: initial }: { r: RecommendationCtx }) {
  const [r, setR] = useState(initial);
  const [expanded, setExpanded] = useState(false);
  const [error, setError] = useState<string>();
  const patch = async (b: Partial<{ status: string; assignee: string; priority: string }>) => {
    try { const u = await api.updateRecommendation(r.id, b); setR({ ...r, ...u }); setError(undefined); }
    catch (e) { setError((e as Error).message); }
  };
  return (
    <>
      <tr>
        <td>
          <select aria-label="Priorytet" className={`prio prio-${r.priority}`} value={r.priority} onChange={(e) => patch({ priority: e.target.value })}>
            <option>P1</option><option>P2</option><option>P3</option>
          </select>
        </td>
        <td>
          <button className="linklike" onClick={() => setExpanded(!expanded)} aria-expanded={expanded}><strong>{r.title}</strong></button>
          <div className="small muted">{r.feature.business_capability} · <Link className="link" to={`../gaps?open=${r.gap_id}`}>luka</Link>
            {' '}<Tag tone={`sev-${r.gap_severity}`}>{SEVERITY_LABEL[r.gap_severity]}</Tag></div>
          {error && <div className="note error inline">{error}</div>}
        </td>
        <td className="small">{DIMENSION_LABEL[r.gap_category]}</td>
        <td>
          <select aria-label="Status" value={r.status} onChange={(e) => patch({ status: e.target.value })}>
            {Object.entries(REC_STATUS_LABEL).map(([k, l]) => <option key={k} value={k}>{l}</option>)}
          </select>
        </td>
        <td>
          <input aria-label="Osoba odpowiedzialna" className="assignee" defaultValue={r.assignee ?? ''} placeholder="nieprzypisane"
                 onBlur={(e) => e.target.value !== (r.assignee ?? '') && patch({ assignee: e.target.value })} />
        </td>
      </tr>
      {expanded && (
        <tr className="expand">
          <td />
          <td colSpan={4}>
            <p className="small">{r.description}</p>
            <div className="three-cols small">
              <div><h4>Kryteria akceptacji</h4><ul>{r.acceptance_criteria.map((a) => <li key={a}>{a}</li>)}</ul></div>
              <div><h4>Testy</h4><ul>{r.suggested_tests.map((a) => <li key={a}>{a}</li>)}</ul></div>
              <div><h4>Zależności</h4>{r.dependencies.length ? <ul>{r.dependencies.map((a) => <li key={a}>{a}</li>)}</ul> : <p className="muted">brak</p>}</div>
            </div>
          </td>
        </tr>
      )}
    </>
  );
}
