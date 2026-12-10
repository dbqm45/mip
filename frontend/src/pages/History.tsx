import { Link, useSearchParams } from 'react-router-dom';
import { api, AnalysisRun } from '../api';
import { useAsync } from '../hooks';
import { Banner, DataList, Drawer, DrawerSection, Empty, ErrorNote, Loading, PageHeader, Pill, Tag } from '../components/ui';
import { AGENT_LABEL, fmtDate, fmtTokens, fmtUsd, shortSha } from '../labels';
import { pageTitle, useProject } from './ProjectLayout';

const resultOf = (r: AnalysisRun) => (r.summary?.source_features != null
  ? `${r.summary.source_features} features in B · ${r.summary.mappings} mappings · ${r.summary.gaps} gaps`
  : r.scope.join(', '));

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
  const open = runs.data?.find((r) => r.id === openId);

  return (
    <div className="page">
      <PageHeader
        title={pageTitle('history')}
        subtitle="Every analysis is reproducible: recorded commits of A and B, prompt versions, model and configuration."
      />
      <ErrorNote error={runs.error} />
      {runs.loading && !runs.data && <Loading />}
      {runs.data?.length === 0 && <Empty icon="history" title="No analysis has been run yet" />}
      {!!runs.data?.length && (
        <DataList
          label="Analysis runs"
          columns={[
            { label: 'State', width: '150px' }, { label: 'Started', width: '170px' },
            { label: 'Result', width: 'minmax(0, 1fr)' }, { label: 'AI usage', width: '190px', end: true },
          ]}
          rows={runs.data}
          rowKey={(r) => r.id}
          selected={openId}
          onOpen={(r) => setOpen(r.id)}
          cells={(r) => [
            <Pill kind="run" value={r.status} />,
            <span className="small">{fmtDate(r.started_at ?? r.created_at)}</span>,
            <span className="small">{r.error ? `Failed: ${r.error}` : resultOf(r)}</span>,
            r.summary?.llm
              ? <Tag tone="ai">{fmtTokens(r.summary.llm.total_tokens)} tokens &middot; {fmtUsd(r.summary.llm.cost_usd)}</Tag>
              : <span className="small muted">heuristic only</span>,
          ]}
        />
      )}

      <Banner tone="neu" icon="timeline"
              actions={<Link className="btn ghost small banner-end" to={`/p/${projectId}/timeline?kind=decision`}>Open Timeline: Decisions &rsaquo;</Link>}>
        <span>Reviewer decisions are on the Timeline.</span>
      </Banner>

      <Drawer open={!!open} onClose={() => setOpen(null)} wide title={open ? `Analysis of ${fmtDate(open.started_at ?? open.created_at)}` : 'Analysis'}
              subtitle={open && <><Pill kind="run" value={open.status} /><span className="small muted">{resultOf(open)}</span></>}>
        {open && <RunDetail run={open} />}
      </Drawer>
    </div>
  );
}

/** What an analysis ran on (the snapshots of both sides) and what each agent did. */
function RunDetail({ run }: { run: AnalysisRun }) {
  const agents = useAsync(() => api.agents(run.id), [run.id]);
  const repos: Record<string, string> = run.snapshots?.repositories ?? {};
  return (
    <div className="stack">
      {run.error && <div className="note error">{run.error}</div>}
      <DrawerSection title="Snapshots" icon="repo">
        <div className="two-sides small">
          <div><h4>B</h4><ul>{(run.snapshots?.source ?? []).map((s: string, i: number) =>
            <li key={s}>{repos[s] ?? s} <code>{shortSha(run.snapshots?.source_commits?.[i])}</code></li>)}</ul></div>
          <div><h4>A</h4><ul>{(run.snapshots?.target ?? []).map((s: string, i: number) =>
            <li key={s}>{repos[s] ?? s} <code>{shortSha(run.snapshots?.target_commits?.[i])}</code></li>)}</ul></div>
        </div>
      </DrawerSection>
      <DrawerSection title="Agent activity trace" icon="history" bare>
      <table className="table">
        <thead><tr><th>Agent</th><th>Model / prompt</th><th>Status</th><th>Result</th><th>Rejected</th></tr></thead>
        <tbody>
          {agents.data?.map((a) => (
            <tr key={a.id}>
              <td>{AGENT_LABEL[a.agent_name] ?? a.agent_name}</td>
              <td className="small mono">{a.model} / {a.prompt_version}</td>
              <td><Pill kind="run" value={a.status} /></td>
              <td className="small">
                {summarize(a.output_summary)}
                {a.output_summary?.llm && <LlmStats s={a.output_summary.llm} />}
                {a.error && <div className="note error inline">{a.error}</div>}
              </td>
              <td className="small" title="Responses that did not match the schema — not saved to the database">{a.rejected_outputs}</td>
            </tr>
          ))}
        </tbody>
      </table>
      </DrawerSection>
    </div>
  );
}

function LlmStats({ s }: { s: Record<string, any> }) {
  const u = s.usage ?? {};
  return (
    <div className="llm-stats">
      LLM: {s.calls} calls{s.failures ? `, ${s.failures} failed` : ''} · effort {s.effort} ·
      cost <strong>{fmtUsd(s.cost_usd)}</strong>{s.cost_complete === false ? ' (some models have no pricing)' : ''} ·
      input tokens {fmtTokens(u.input_tokens ?? 0)}, cached {fmtTokens(u.cache_read_input_tokens ?? 0)},
      cache writes {fmtTokens(u.cache_creation_input_tokens ?? 0)}, output {fmtTokens(u.output_tokens ?? 0)}
      {s.by_model && Object.keys(s.by_model).length > 1 && (
        <div>{Object.entries(s.by_model as Record<string, any>).map(([m, v]) => `${m}: ${v.calls}× ${fmtUsd(v.cost_usd)}`).join(' · ')}</div>
      )}
      {s.errors?.length > 0 && <div className="muted">{s.errors.join('; ')}</div>}
    </div>
  );
}

function summarize(o: Record<string, any>): string {
  return Object.entries(o ?? {})
    .filter(([, v]) => typeof v === 'number' || (v && typeof v === 'object' && 'features' in v))
    .map(([k, v]) => (typeof v === 'number' ? `${k}: ${v}` : `${k}: ${v.features} features`))
    .join(', ') || '—';
}
