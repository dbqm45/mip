import { Link, useSearchParams } from 'react-router-dom';
import { api } from '../api';
import { useAsync } from '../hooks';
import { Drawer, Empty, ErrorNote, Loading, PageHeader, Pill, StatCard, StatGroup, Tag } from '../components/ui';
import { fmtDate, shortSha } from '../labels';
import { RunList } from './Features';
import { pageTitle, useProject } from './ProjectLayout';

export function VerificationPage() {
  const { projectId } = useProject();
  const runs = useAsync(() => api.projectVerifications(projectId), [projectId], 5000);
  const [params, setParams] = useSearchParams();
  const openId = params.get('open');
  const setOpen = (id: string | null) => {
    const n = new URLSearchParams(params);
    if (id) n.set('open', id); else n.delete('open');
    setParams(n, { replace: true });
  };
  const open = runs.data?.find((r) => r.id === openId);
  const counts = (runs.data ?? []).reduce<Record<string, number>>((a, r) => ({ ...a, [r.result]: (a[r.result] ?? 0) + 1 }), {});
  return (
    <div className="page">
      <PageHeader
        title={pageTitle('verification')}
        subtitle={<>Results of tests actually run against application A. AI can interpret them but does not replace them. You can run a test from a feature card in the <Link className="link" to="../features/list?side=A">catalog</Link>.</>}
      />
      {runs.data && runs.data.length > 0 && (
        <StatGroup cols={4} label="Test runs">
          <StatCard value={counts.PASSED ?? 0} tone="ok" label="Passed" />
          <StatCard value={counts.FAILED ?? 0} tone="bad" label="Failed" />
          <StatCard value={counts.ERROR ?? 0} label="Execution errors" />
          <StatCard value={(counts.RUNNING ?? 0) + (counts.QUEUED ?? 0)} label="Running" />
        </StatGroup>
      )}
      <ErrorNote error={runs.error} />
      {runs.loading && !runs.data && <Loading />}
      {runs.data?.length === 0 && (
        <Empty icon="verification" title="No verification has been run yet">
          <p>Open a feature of application A and run a test, e.g. <code>pytest tests/test_accounts.py</code>.</p>
        </Empty>
      )}
      {!!runs.data?.length && <RunList runs={runs.data} withFeature selected={openId} onOpen={(r) => setOpen(r.id)} />}
      <Drawer open={!!open} onClose={() => setOpen(null)} wide title={open?.feature_name ?? 'Test run'}
              subtitle={open && <>
                <Pill kind="run" value={open.result} />
                <Tag mono title={open.commit_sha ?? ''}>A {shortSha(open.commit_sha)}</Tag>
                {open.on_current_snapshot === false && open.commit_sha && <Tag tone="wa">Old snapshot</Tag>}
              </>}>
        {open && (
          <div className="stack">
            <p className="small"><span className="mono">{open.command}</span> · finished {fmtDate(open.finished_at)}</p>
            {open.output ? <pre className="log" aria-label="Test log">{open.output}</pre> : <p className="muted small">This run left no log.</p>}
          </div>
        )}
      </Drawer>
    </div>
  );
}
