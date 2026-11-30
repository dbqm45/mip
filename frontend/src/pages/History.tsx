import { useState } from 'react';
import { api, AnalysisRun } from '../api';
import { useAsync } from '../hooks';
import { Empty, ErrorNote, Loading, RunPill, Tag } from '../components/ui';
import { AGENT_LABEL, DECISION_LABEL, fmtDate, fmtTokens, fmtUsd, RUN_STATUS_LABEL, shortSha } from '../labels';
import { useProject } from './ProjectLayout';

export function HistoryPage() {
  const { projectId, dashboard } = useProject();
  const runs = useAsync(() => api.analyses(projectId), [projectId, dashboard?.running_analysis?.id, dashboard?.latest_analysis?.id]);
  const decisions = useAsync(() => api.decisions(projectId), [projectId]);
  const [open, setOpen] = useState<string | null>(null);

  return (
    <div className="page">
      <header className="page-head">
        <div>
          <h1>Historia analiz</h1>
          <p className="muted">Każda analiza jest odtwarzalna: zapisane commity A i B, wersje promptów, model i konfiguracja.</p>
        </div>
      </header>
      <ErrorNote error={runs.error} />
      {runs.loading && !runs.data && <Loading />}
      {runs.data?.length === 0 && <Empty title="Nie uruchomiono jeszcze analizy" />}
      <ol className="run-list">
        {runs.data?.map((r) => (
          <li key={r.id} className="run">
            <button className="run-head" onClick={() => setOpen(open === r.id ? null : r.id)} aria-expanded={open === r.id}>
              <span className="run-state"><RunPill status={r.status} label={RUN_STATUS_LABEL[r.status]} /></span>
              <span>{fmtDate(r.finished_at ?? r.started_at ?? r.created_at)}</span>
              <span className="small muted">
                {r.summary?.source_features != null
                  ? `${r.summary.source_features} funkcj. B · ${r.summary.mappings} mapowań · ${r.summary.gaps} luk`
                  : r.scope.join(', ')}
                {r.summary?.llm && ` · LLM ${fmtTokens(r.summary.llm.total_tokens)} tokenów, ${fmtUsd(r.summary.llm.cost_usd)}`}
              </span>
            </button>
            {r.error && <div className="note error">{r.error}</div>}
            {open === r.id && <RunDetail run={r} />}
          </li>
        ))}
      </ol>

      <section className="panel">
        <h2>Decyzje recenzentów</h2>
        {decisions.data?.length ? (
          <ol className="timeline">
            {decisions.data.map((d) => (
              <li key={d.id}>
                <strong>{DECISION_LABEL[d.decision]}</strong> · {d.reviewer} · <span className="muted">{fmtDate(d.created_at)}</span>
                {d.comment && <p className="small">{d.comment}</p>}
              </li>
            ))}
          </ol>
        ) : <p className="muted">Brak decyzji.</p>}
      </section>
    </div>
  );
}

function RunDetail({ run }: { run: AnalysisRun }) {
  const agents = useAsync(() => api.agents(run.id), [run.id]);
  const repos: Record<string, string> = run.snapshots?.repositories ?? {};
  return (
    <div className="run-detail">
      <div className="two-sides small">
        <div><h4>Snapshoty B</h4><ul>{(run.snapshots?.source ?? []).map((s: string, i: number) =>
          <li key={s}>{repos[s] ?? s} <code>{shortSha(run.snapshots?.source_commits?.[i])}</code></li>)}</ul></div>
        <div><h4>Snapshoty A</h4><ul>{(run.snapshots?.target ?? []).map((s: string, i: number) =>
          <li key={s}>{repos[s] ?? s} <code>{shortSha(run.snapshots?.target_commits?.[i])}</code></li>)}</ul></div>
      </div>
      <h4>Ślad pracy agentów</h4>
      <table className="table">
        <thead><tr><th>Agent</th><th>Model / prompt</th><th>Status</th><th>Wynik</th><th>Odrzucone</th></tr></thead>
        <tbody>
          {agents.data?.map((a) => (
            <tr key={a.id}>
              <td>{AGENT_LABEL[a.agent_name] ?? a.agent_name}</td>
              <td className="small mono">{a.model} / {a.prompt_version}</td>
              <td><Tag tone={a.status === 'FAILED' ? 'bad' : 'neutral'}>{RUN_STATUS_LABEL[a.status]}</Tag></td>
              <td className="small">
                {summarize(a.output_summary)}
                {a.output_summary?.llm && <LlmStats s={a.output_summary.llm} />}
                {a.error && <div className="note error inline">{a.error}</div>}
              </td>
              <td className="small" title="Odpowiedzi niezgodne ze schematem — nie trafiły do bazy">{a.rejected_outputs}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function LlmStats({ s }: { s: Record<string, any> }) {
  const u = s.usage ?? {};
  return (
    <div className="llm-stats">
      LLM: {s.calls} wywołań{s.failures ? `, ${s.failures} nieudanych` : ''} · effort {s.effort} ·
      koszt <strong>{fmtUsd(s.cost_usd)}</strong>{s.cost_complete === false ? ' (część modeli bez cennika)' : ''} ·
      tokeny wej. {fmtTokens(u.input_tokens ?? 0)}, z cache {fmtTokens(u.cache_read_input_tokens ?? 0)},
      zapis cache {fmtTokens(u.cache_creation_input_tokens ?? 0)}, wyj. {fmtTokens(u.output_tokens ?? 0)}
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
    .map(([k, v]) => (typeof v === 'number' ? `${k}: ${v}` : `${k}: ${v.features} funkcj.`))
    .join(', ') || '—';
}
