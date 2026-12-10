import { useState } from 'react';
import { Link } from 'react-router-dom';
import { api } from '../api';
import { useAsync, useUrlFilters } from '../hooks';
import { Icon } from '../components/icons';
import { Empty, ErrorNote, ExportButton, Loading, PageHeader, Pager, Pill, Segmented, Tag } from '../components/ui';
import { fmtDate } from '../labels';

const LIMIT = 50;
const METHOD_LABEL: Record<string, string> = { POST: 'Added or started', PATCH: 'Changed', PUT: 'Changed', DELETE: 'Removed' };

/** Who changed what, newest first. Refused requests are in it too (for example a decision that needs a role the person lacks). */
export function ActivityPage() {
  const [page, setPage] = useState(1);
  const { get, set } = useUrlFilters({}, () => setPage(1));
  const failed = get('failed');
  const since = get('since');
  const until = get('until');
  const [exportError, setExportError] = useState<Error>();
  const narrow = { failed: failed === '' ? undefined : failed === 'yes', since: since || undefined, until: until || undefined };
  const list = useAsync(() => api.audit({ page, limit: LIMIT, ...narrow }), [page, failed, since, until]);
  const demo = useAsync(() => api.demo(), []);
  const filtered = !!(failed || since || until);
  const exportCsv = async () => {
    setExportError(undefined);
    try { await api.downloadAudit(narrow); } catch (e) { setExportError(e as Error); }
  };
  const total = list.data?.total;
  return (
    <div className="page">
      <PageHeader title="Activity" subtitle="Who changed what, and when. Reading is not recorded."
                  actions={<ExportButton format="CSV" onClick={exportCsv} />} />
      <div className="table-head">
        <Segmented label="Show" value={failed} onChange={(v) => set('failed', v || null)}
                   options={[
                     { value: '', label: 'All changes', count: failed === '' ? total : undefined },
                     { value: 'no', label: 'Went through', count: failed === 'no' ? total : undefined },
                     { value: 'yes', label: 'Refused or failed', count: failed === 'yes' ? total : undefined },
                   ]} />
        <div className="row-wrap">
          <label className="field inline"><span>From</span><input type="date" value={since} max={until || undefined}
            onChange={(e) => set('since', e.target.value)} /></label>
          <label className="field inline"><span>To</span><input type="date" value={until} min={since || undefined}
            onChange={(e) => set('until', e.target.value)} /></label>
        </div>
      </div>
      <ErrorNote error={list.error ?? exportError} />
      {list.loading && !list.data && <Loading />}
      {list.data?.items.length === 0 && (filtered
        ? <Empty icon="history" title="No changes match"><p>Show all changes, or clear the dates.</p></Empty>
        : (
          <Empty icon="history" title="Nothing has been changed yet"
                 action={demo.data?.project_id && (
                   <Link className="btn" to={`/p/${demo.data.project_id}/history`}><Icon name="timeline" size={16} />Open the demo Timeline</Link>
                 )}>
            <p>Decisions, imports and edits made in MIP appear here.
              {demo.data?.project_id && ' The demo project was loaded with its decisions already in place, so they are on its Timeline, not here.'}</p>
          </Empty>
        ))}
      {list.data && list.data.items.length > 0 && (
        <div className="panel table-panel">
          <div className="table-scroll">
            <table className="table activity-table">
              <thead><tr><th>What changed</th><th>Who</th><th>When</th><th>Result</th></tr></thead>
              <tbody>
                {list.data.items.map((e) => (
                  <tr key={e.id}>
                    <td>
                      <div className="row-wrap">
                        <Tag>{METHOD_LABEL[e.method] ?? e.method}</Tag>
                        {e.summary ? <span>{e.summary}</span> : <code className="activity-route">{e.route.replace('/api/v1', '')}</code>}
                      </div>
                    </td>
                    <td>{e.user}<div className="small muted">{e.signed_in ? 'Signed in' : 'Not signed in: a claim'}</div></td>
                    <td className="nowrap">{fmtDate(e.created_at)}</td>
                    <td>
                      <Pill kind="audit" value={e.status >= 400 ? 'REFUSED' : 'OK'}
                            title={e.status >= 400 ? `Refused or failed (${e.status})` : undefined} />
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <div className="table-foot is-fold">{total} {total === 1 ? 'change' : 'changes'}</div>
        </div>
      )}
      {list.data && <Pager page={page} total={list.data.total} limit={LIMIT} onPage={setPage} />}
    </div>
  );
}
