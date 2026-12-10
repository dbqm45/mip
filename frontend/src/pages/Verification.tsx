import { useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import { api, Repository, VerificationRun } from '../api';
import { useAsync } from '../hooks';
import { CountKey, Drawer, DrawerSection, Empty, ErrorNote, Loading, PageHeader, Pill, SideMark, StatusBar, Tag } from '../components/ui';
import { Icon } from '../components/icons';
import { fmtDate, shortSha } from '../labels';
import { pageTitle, useProject } from './ProjectLayout';

/**
 * The tests run on A: how many features of B have a passing test, then every run, newest first, with what was run,
 * on which commit, and the end of its log. A run opens in a panel with the whole log, and can be run again.
 */

const TEST_ORDER = ['PASSED', 'FAILED', 'NOT_RUN'];
/** the last lines of a log that say something (no rulers, no blank lines) */
const tail = (o: string | null, n = 9) => (o ?? '').split('\n').map((l) => l.trimEnd()).filter((l) => l && !/^[=\-~^\s]+$/.test(l)).slice(-n).join('\n');

export function VerificationPage() {
  const { projectId, dashboard, target } = useProject();
  const runs = useAsync(() => api.projectVerifications(projectId), [projectId], 5000);
  const repos = useAsync(() => (target ? api.repositories(target.id) : Promise.resolve([] as Repository[])), [target?.id]);
  const [params, setParams] = useSearchParams();
  const openId = params.get('open');
  const setOpen = (id: string | null) => {
    const n = new URLSearchParams(params);
    if (id) n.set('open', id); else n.delete('open');
    setParams(n, { replace: true });
  };
  const list = runs.data ?? [];
  const open = list.find((r) => r.id === openId);

  // features of B with a passing test (the state the analysis gives them), features whose latest run failed, the rest
  const total = Object.values(dashboard?.status_distribution ?? {}).reduce((a, b) => a + b, 0);
  const passed = dashboard?.status_distribution?.FUNCTIONALLY_VERIFIED ?? 0;
  const latest = new Map<string, VerificationRun>();
  list.forEach((r) => { if (!latest.has(r.feature_id)) latest.set(r.feature_id, r); });
  const failed = [...latest.values()].filter((r) => ['FAILED', 'ERROR'].includes(r.result)).length;
  const dist = { PASSED: passed, FAILED: failed, NOT_RUN: Math.max(0, total - passed - failed) };

  return (
    <div className="page">
      <PageHeader
        title={pageTitle('verification')}
        subtitle="Tests run on the analysed commit of A. A feature counts as tested only when its test passes."
        actions={<Link className="btn primary" to="../features/list?side=A" title="Pick a feature of A, then run its test"><Icon name="play" size={16} />Run a test</Link>}
      />
      {total > 0 && (
        <section className="panel verify-summary" aria-label="Features with a passing test">
          <p className="verify-big"><strong>{passed}<span className="muted"> of {total}</span></strong> features with a passing test</p>
          <StatusBar kind="test" dist={dist} order={TEST_ORDER} label="Features of B by test" />
          <CountKey kind="test" dist={dist} order={TEST_ORDER} />
        </section>
      )}
      <ErrorNote error={runs.error} />
      {runs.loading && !runs.data && <Loading />}
      {runs.data?.length === 0 && (
        <Empty icon="verification" title="No test has been run yet">
          <p>Open a feature of A in <Link className="link" to="../features/list?side=A">the list</Link> and run its test, for example <code>pytest tests/test_accounts.py</code>.</p>
        </Empty>
      )}
      {list.length > 0 && (
        <section className="decide-group" aria-labelledby="runs-h">
          <div className="decide-group-head">
            <h2 id="runs-h">Test runs</h2>
            <span>{list.length} {list.length === 1 ? 'run' : 'runs'}, newest first</span>
          </div>
          {list.map((r) => (
            <article key={r.id} className={`panel run-card${openId === r.id ? ' is-selected' : ''}`}>
              <div className="run-card-head">
                <button type="button" className="link-cell" onClick={() => setOpen(r.id)} aria-haspopup="dialog">
                  <Pill kind="run" value={r.result} /><SideMark side="A" /><strong className="run-card-title">{r.feature_name}</strong>
                </button>
                <span className="small muted">{fmtDate(r.finished_at ?? r.created_at)}</span>
              </div>
              <dl className="facts">
                <div><dt>Suite</dt><dd>{r.test_suite ?? '—'}</dd></div>
                <div><dt>Command</dt><dd className="mono">{r.command ?? '—'}</dd></div>
                <div><dt>Commit</dt><dd className="mono" title={r.commit_sha ?? ''}>{shortSha(r.commit_sha)}{r.on_current_snapshot === false && r.commit_sha && <Tag tone="wa">Old snapshot</Tag>}</dd></div>
                <div><dt>Environment</dt><dd>{r.environment ?? '—'}</dd></div>
              </dl>
              {r.output ? <pre className="log">{tail(r.output)}</pre> : <p className="small muted">This run left no log.</p>}
            </article>
          ))}
        </section>
      )}
      <RunPanel run={open} repos={repos.data ?? []} onClose={() => setOpen(null)} onRan={runs.reload} />
    </div>
  );
}

/** One test run: where and what was run, its whole log, and a way to run it again. */
function RunPanel({ run, repos, onClose, onRan }: { run?: VerificationRun; repos: Repository[]; onClose: () => void; onRan: () => void }) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<Error>();
  const repo = repos.find((x) => x.id === run?.repository_id);
  const again = async () => {
    if (!run?.command) return;
    setBusy(true); setError(undefined);
    try {
      await api.verify(run.feature_id, { repository_id: run.repository_id ?? undefined, command: run.command, test_suite: run.test_suite ?? undefined });
      onRan();
    } catch (e) { setError(e as Error); }
    setBusy(false);
  };
  return (
    <Drawer open={!!run} onClose={onClose} wide title={run?.feature_name ?? 'Test run'}
            subtitle={run && <>
              <Pill kind="run" value={run.result} />
              {run.test_suite && <Tag>{run.test_suite}</Tag>}
              {run.feature_key && <span className="small muted mono">{run.feature_key}</span>}
            </>}
            footer={run?.command && (
              <button type="button" className="btn primary" disabled={busy} onClick={() => void again()}><Icon name="play" size={16} />Run again</button>
            )}>
      {run && (
        <div className="stack">
          <ErrorNote error={error} />
          <dl className="facts is-rows">
            <div><dt>Repository</dt><dd><SideMark side="A" /> {repo?.name ?? '—'}</dd></div>
            <div><dt>Commit</dt><dd className="mono" title={run.commit_sha ?? ''}>{shortSha(run.commit_sha)}</dd></div>
            <div><dt>Command</dt><dd className="mono">{run.command ?? '—'}</dd></div>
            <div><dt>Finished</dt><dd>{fmtDate(run.finished_at)}</dd></div>
            <div><dt>Exit code</dt><dd className="mono">{run.exit_code ?? '—'}</dd></div>
          </dl>
          <DrawerSection title="Output" bare>
            {run.output ? <pre className="log is-tall" aria-label="Test log">{run.output.trim()}</pre> : <p className="muted small">This run left no log.</p>}
          </DrawerSection>
        </div>
      )}
    </Drawer>
  );
}
