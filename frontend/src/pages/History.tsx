import { Link, useSearchParams } from 'react-router-dom';
import { api, AgentRun, AnalysisRun } from '../api';
import { useAsync } from '../hooks';
import { Banner, Drawer, DrawerSection, Empty, ErrorNote, Loading, PageHeader, Pill, SideMark, Tag } from '../components/ui';
import { Icon } from '../components/icons';
import { AGENT_LABEL, fmtDate, fmtTokens, fmtUsd, shortSha, stateOf } from '../labels';
import { SCOPES } from './NewProject';
import { RunAnalysis } from './Overview';
import { pageTitle, useProject } from './ProjectLayout';

const resultOf = (r: AnalysisRun) => (r.summary?.source_features != null
  ? `${r.summary.source_features} features in B · ${r.summary.mappings} pairs · ${r.summary.gaps} gaps`
  : r.scope.join(', '));
const scopeLabel = (s: string) => SCOPES.find(([k]) => k === s)?.[1] ?? s;
const sameCommits = (a: AnalysisRun, b: AnalysisRun) =>
  JSON.stringify([a.snapshots?.source_commits, a.snapshots?.target_commits]) === JSON.stringify([b.snapshots?.source_commits, b.snapshots?.target_commits]);

/** Every analysis of the project, newest first: what changed since the run before, and what each run found. */
export function HistoryPage() {
  const { projectId, dashboard } = useProject();
  const runs = useAsync(() => api.analyses(projectId), [projectId, dashboard?.running_analysis?.id, dashboard?.latest_analysis?.id]);
  const [params, setParams] = useSearchParams();
  const openId = params.get('open');
  const setOpen = (id: string | null) => {
    const n = new URLSearchParams(params);
    if (id) n.set('open', id); else n.delete('open');
    setParams(n, { replace: true });
  };
  const list = runs.data ?? [];
  const open = list.find((r) => r.id === openId);
  const done = list.filter((r) => r.status === 'COMPLETED' && r.summary?.source_features != null);
  const [cur, prev] = done;
  const latest = list[0];

  return (
    <div className="page">
      <PageHeader title={pageTitle('history')} actions={<RunAnalysis />} />
      <ErrorNote error={runs.error} />
      {runs.loading && !runs.data && <Loading />}
      {runs.data?.length === 0 && <Empty icon="history" title="No analysis has been run yet" />}

      {cur && prev && (
        <section className="panel" aria-labelledby="since-prev">
          <div className="table-head">
            <h2 id="since-prev" className="form-section-title">Since the previous run</h2>
            <span className="small muted">{sameCommits(cur, prev) ? 'Same commits, analysed again' : 'New commits since then'}</span>
          </div>
          <div className="delta-grid">
            <DeltaTile label="Pairs to check" before={prev.summary.review_required ?? 0} after={cur.summary.review_required ?? 0} />
            <DeltaTile label="Open gaps" before={prev.summary.gaps ?? 0} after={cur.summary.gaps ?? 0} />
            <DeltaTile label="Backlog items" before={prev.summary.recommendations ?? 0} after={cur.summary.recommendations ?? 0} />
          </div>
        </section>
      )}

      {list.length > 0 && (
        <section className="panel table-panel" aria-labelledby="runs-title">
          <div className="table-head"><h2 id="runs-title" className="form-section-title">Runs</h2></div>
          <div className="table-scroll">
            <table className="table runs-table">
              <thead>
                <tr><th>Finished</th><th>Result</th><th className="num">Features B / A</th><th className="num">Pairs</th>
                  <th className="num">To check</th><th className="num">Gaps</th><th className="num">Backlog</th><th>Model</th></tr>
              </thead>
              <tbody>
                {list.map((r, i) => {
                  const s = r.summary ?? {};
                  const has = s.source_features != null;
                  return (
                    <tr key={r.id} className={openId === r.id ? 'is-selected' : undefined}>
                      <td>
                        <button type="button" className="link-cell" onClick={() => setOpen(r.id)} aria-haspopup="dialog">
                          <span><strong className="nowrap">{fmtDate(r.finished_at ?? r.started_at ?? r.created_at)}</strong>
                            {i === 0 && <span className="small muted">Latest</span>}</span>
                        </button>
                      </td>
                      <td><Pill kind="run" value={r.status} title={r.error ?? undefined} /></td>
                      <td className="num">{has ? `${s.source_features} / ${s.target_features}` : '—'}</td>
                      <td className="num">{has ? s.mappings : '—'}</td>
                      <td className="num">{has ? s.review_required ?? '—' : '—'}</td>
                      <td className="num">{has ? s.gaps : '—'}</td>
                      <td className="num">{has ? s.recommendations ?? '—' : '—'}</td>
                      <td>
                        {s.llm
                          ? <><code className="strong">{s.llm.model}</code>
                            <div className="small muted">{s.llm.calls} calls · {fmtTokens(s.llm.total_tokens)} tokens · {fmtUsd(s.llm.cost_usd)}</div></>
                          : <span className="muted">No model used</span>}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
          {latest && (
            <div className="table-foot is-fold">
              <span className="chips">Scope of the latest run{latest.scope.map((s) => <Tag key={s}>{scopeLabel(s)}</Tag>)}</span>
            </div>
          )}
        </section>
      )}

      <Banner tone="neu" icon="timeline"
              actions={<Link className="btn ghost small banner-end" to={`/p/${projectId}/history?kind=decision`}>Open Timeline: Decisions &rsaquo;</Link>}>
        <span>Reviewer decisions are on the Timeline.</span>
      </Banner>

      <Drawer open={!!open} onClose={() => setOpen(null)} title={open ? `Analysis of ${fmtDate(open.finished_at ?? open.started_at ?? open.created_at)}` : 'Analysis'}
              subtitle={open && <><Pill kind="run" value={open.status} /><span className="small muted">{resultOf(open)}</span></>}>
        {open && <RunDetail run={open} />}
      </Drawer>
    </div>
  );
}

/** A count before and after, as two bars on one scale. */
function DeltaTile({ label, before, after }: { label: string; before: number; after: number }) {
  const max = Math.max(before, after, 1);
  const d = after - before;
  return (
    <div className="delta-tile">
      <div className="delta-tile-head"><span className="strong">{label}</span>
        <span className="delta-tile-diff">{d > 0 ? `+${d}` : d < 0 ? `−${-d}` : '0'}</span></div>
      {([['Before', before], ['Latest', after]] as const).map(([l, v]) => (
        <div key={l} className={`delta-row${l === 'Latest' ? ' is-latest' : ''}`}>
          <span>{l}</span><span className="delta-track"><span style={{ width: `${Math.round((v / max) * 100)}%` }} /></span><strong>{v}</strong>
        </div>
      ))}
    </div>
  );
}

/** What a step found, in words. */
function stepResult(a: AgentRun): string {
  const o = a.output_summary ?? {};
  switch (a.agent_name) {
    case 'architecture_discovery': return '';
    case 'feature_discovery': return o.SOURCE ? `B: ${o.SOURCE.features} features${o.TARGET ? ` · A: ${o.TARGET.features} features` : ''}` : '';
    case 'semantic_mapping': return `${o.mappings ?? 0} pairs · ${o.review_required ?? 0} to check`;
    case 'behavioral_analysis': return `${o.mappings_compared ?? 0} pairs compared · ${o.differences ?? 0} differences`;
    case 'gap_analysis': return `${o.gaps ?? 0} gaps`;
    case 'recommendation': return `${o.recommendations ?? 0} recommendations`;
    default: return summarize(o);
  }
}

/** What an analysis read (the commits of both sides) and what each step did. */
function RunDetail({ run }: { run: AnalysisRun }) {
  const agents = useAsync(() => api.agents(run.id), [run.id]);
  const repos: Record<string, string> = run.snapshots?.repositories ?? {};
  const side = (ids: string[] = [], commits: string[] = []) =>
    ids.map((id, i) => ({ name: repos[id] ?? id, sha: commits[i] })).sort((a, b) => a.name.localeCompare(b.name));
  const sides = [
    { side: 'B' as const, list: side(run.snapshots?.source, run.snapshots?.source_commits) },
    { side: 'A' as const, list: side(run.snapshots?.target, run.snapshots?.target_commits) },
  ];
  const steps = agents.data ?? [];
  const rejected = steps.reduce((n, a) => n + a.rejected_outputs, 0);
  return (
    <div className="stack">
      {run.error && <div className="note error">{run.error}</div>}
      <DrawerSection title="Code it read" bare>
        <div className="two-sides run-sides">
          {sides.map(({ side: s, list }) => (
            <div key={s}>
              <div className="run-side-head"><SideMark side={s} />{list.length} {list.length === 1 ? 'repository' : 'repositories'}</div>
              <ul className="run-repos">
                {list.map((r) => <li key={r.name}><span className="ellipsis">{r.name}</span><code>{shortSha(r.sha)}</code></li>)}
              </ul>
            </div>
          ))}
        </div>
      </DrawerSection>
      <DrawerSection title={`What ran · ${steps.length} ${steps.length === 1 ? 'step' : 'steps'}`} bare>
        <ErrorNote error={agents.error} />
        {agents.loading && !agents.data && <Loading />}
        <ol className="run-steps">
          {steps.map((a) => {
            const st = stateOf('run', a.status);
            const res = stepResult(a);
            return (
              <li key={a.id}>
                <span className={`run-step-mark tone-${st.tone}`} title={st.label}><Icon name={st.icon} size={13} stroke={2.4} /></span>
                <div className="run-step-body">
                  <div className="run-step-head"><strong>{AGENT_LABEL[a.agent_name] ?? a.agent_name}</strong>
                    <code>{a.model}{a.prompt_version ? ` / ${a.prompt_version}` : ''}</code></div>
                  {res && <div className="small muted">{res}</div>}
                  {a.output_summary?.llm && <LlmStats s={a.output_summary.llm} />}
                  {a.rejected_outputs > 0 && <div className="small bad-text">{a.rejected_outputs} {a.rejected_outputs === 1 ? 'answer was' : 'answers were'} rejected: not in the expected shape, so not saved</div>}
                  {a.error && <div className="note error inline">{a.error}</div>}
                </div>
              </li>
            );
          })}
        </ol>
        {agents.data && rejected === 0 && <p className="small muted">Nothing was rejected in any step.</p>}
      </DrawerSection>
    </div>
  );
}

function LlmStats({ s }: { s: Record<string, any> }) {
  const u = s.usage ?? {};
  return (
    <div className="small muted">
      {s.calls} LLM calls{s.failures ? `, ${s.failures} failed` : ''} · {fmtUsd(s.cost_usd)}{s.cost_complete === false ? ' (some models have no pricing)' : ''} ·{' '}
      {fmtTokens(u.input_tokens ?? 0)} input, {fmtTokens(u.cache_read_input_tokens ?? 0)} cached, {fmtTokens(u.output_tokens ?? 0)} output tokens
      {s.by_model && Object.keys(s.by_model).length > 1 && (
        <div>{Object.entries(s.by_model as Record<string, any>).map(([m, v]) => `${m}: ${v.calls}× ${fmtUsd(v.cost_usd)}`).join(' · ')}</div>
      )}
      {s.errors?.length > 0 && <div>{s.errors.join('; ')}</div>}
    </div>
  );
}

function summarize(o: Record<string, any>): string {
  return Object.entries(o ?? {})
    .filter(([, v]) => typeof v === 'number' || (v && typeof v === 'object' && 'features' in v))
    .map(([k, v]) => (typeof v === 'number' ? `${k}: ${v}` : `${k}: ${v.features} features`))
    .join(', ');
}
