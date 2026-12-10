import { useState } from 'react';
import { Link } from 'react-router-dom';
import { api } from '../api';
import { useAsync, useUrlFilters } from '../hooks';
import { Icon } from '../components/icons';
import { Empty, ErrorNote, ExportButton, FilterBar, Loading, PageHeader, Pager, Select, TimelineCards, TimelineEntry } from '../components/ui';

const LIMIT = 50;
const METHOD_LABEL: Record<string, string> = { POST: 'Added or started', PATCH: 'Changed', PUT: 'Changed', DELETE: 'Deleted' };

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
  return (
    <div className="page-solo">
      <PageHeader back={{ to: '/', label: 'Projects' }} title="Activity" subtitle="Who changed what, and when. Reading is not recorded."
                  actions={<ExportButton format="CSV" onClick={exportCsv} />} />
      <FilterBar
        status={<Select label="Status" value={failed} onChange={(v) => set('failed', v)}
                        options={[['', 'All changes'], ['no', 'Only those that went through'], ['yes', 'Only those that were refused or failed']]} />}
        more={<>
          <label className="field inline"><span>From</span><input type="date" value={since} max={until || undefined}
            onChange={(e) => set('since', e.target.value)} /></label>
          <label className="field inline"><span>To</span><input type="date" value={until} min={since || undefined}
            onChange={(e) => set('until', e.target.value)} /></label>
        </>}
        count={list.data && `${list.data.total} ${list.data.total === 1 ? 'change' : 'changes'}`}
      />
      <ErrorNote error={list.error ?? exportError} />
      {list.loading && !list.data && <Loading />}
      {list.data?.items.length === 0 && (filtered
        ? <Empty icon="history" title="No changes match"><p>Change or clear the filters.</p></Empty>
        : (
          <Empty icon="history" title="Nothing has been changed yet"
                 action={demo.data?.project_id && (
                   <Link className="btn" to={`/p/${demo.data.project_id}/timeline`}><Icon name="timeline" size={16} />Open the demo Timeline</Link>
                 )}>
            <p>Decisions, imports and edits made in MIP appear here.
              {demo.data?.project_id && ' The demo project was loaded with its decisions already in place, so they are on its Timeline, not here.'}</p>
          </Empty>
        ))}
      {list.data && list.data.items.length > 0 && (
        <section className="panel tl-panel">
          <TimelineCards entries={list.data.items.map((e): TimelineEntry => ({
            id: e.id,
            at: e.created_at,
            tone: e.status >= 400 ? 'bad' : 'ok',
            icon: e.status >= 400 ? 'cross' : e.method === 'DELETE' ? 'dash' : 'check',
            title: e.summary ?? `${METHOD_LABEL[e.method] ?? e.method}: ${e.route.replace('/api/v1', '')}`,
            subtitle: e.signed_in ? e.user : `${e.user} (not signed in: a claim)`,
            detail: e.status >= 400 ? `Refused or failed (${e.status})` : null,
          }))} />
        </section>
      )}
      {list.data && <Pager page={page} total={list.data.total} limit={LIMIT} onPage={setPage} />}
    </div>
  );
}