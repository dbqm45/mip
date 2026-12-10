import { useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { api, MappingProvider } from '../api';
import { useAsync } from '../hooks';
import { AnalysisContext, CardTitle, CoverageLegend, DataList, Empty, IconTile, PageHeader, Pill, RowMain, StatCard, StatGroup, StatusBar } from '../components/ui';
import {
  DIMENSIONS, DIMENSION_LABEL, fmtTokens, fmtUsd, pct, stateOf, STATUS_HINT, STATUS_ORDER,
} from '../labels';
import { pageTitle, useProject } from './ProjectLayout';
import { Icon } from '../components/icons';
import { SCOPES } from './NewProject';

/** Start an analysis. One button with one label everywhere ("Run analysis"), whether or not one ran before. */
export function RunAnalysis() {
  const { projectId, source, target, dashboard, refresh } = useProject();
  const [error, setError] = useState<string>();
  const [provider, setProvider] = useState<MappingProvider>(() => {
    try { return (localStorage.getItem('mip.provider') as MappingProvider) || 'heuristic'; } catch { return 'heuristic'; }
  });
  const choose = (p: MappingProvider) => {
    setProvider(p);
    try { localStorage.setItem('mip.provider', p); } catch { /* storage unavailable */ }
  };
  const running = !!dashboard?.running_analysis;
  const start = async () => {
    if (!source || !target) return;
    setError(undefined);
    try {
      await api.startAnalysis(projectId, {
        source_application_id: source.id, target_application_id: target.id, analysis_scope: SCOPES.map((s) => s[0]),
        mapping_provider: provider,
      });
      refresh();
    } catch (e) { setError((e as Error).message); }
  };
  return (
    <div className="run-btn">
      <select aria-label="Mapping method" value={provider} onChange={(e) => choose(e.target.value as MappingProvider)}
              title="The heuristic compares names; Claude reads the code on both sides and assesses behavioral equivalence">
        <option value="heuristic">Mapping: heuristic</option>
        <option value="anthropic">Mapping: Claude (LLM)</option>
        <option value="demo">Mapping: LLM simulation (demo)</option>
      </select>
      <button className="btn primary" onClick={start} disabled={running || !source || !target}>
        {running ? 'Analysis in progress…' : 'Run analysis'}
        {!running && <Icon name="play" size={14} />}
      </button>
      {error && <span className="note error inline">{error}</span>}
    </div>
  );
}

const toneOf = (s: string) => stateOf('status', s).tone;

export function OverviewPage() {
  const { projectId, dashboard: d } = useProject();
  const navigate = useNavigate();
  const review = useAsync(
    () => api.mappings(projectId, { review_status: 'PENDING,NEEDS_REVIEW', limit: 6 }),
    [projectId, d?.latest_analysis?.id, d?.kpi?.review_pending],
  );

  if (!d) return <div className="loading">Loading…</div>;

  if (!d.kpi) {
    return (
      <div className="page">
        <PageHeader title={pageTitle('overview')} />
        {d.last_failed_analysis && (
          <div className="note error">The last analysis failed: {d.last_failed_analysis.error}</div>
        )}
        <Empty title={d.running_analysis ? 'Analysis in progress' : 'No analysis results'} icon={d.running_analysis ? 'progress' : 'overview'}
               action={!d.running_analysis && <RunAnalysis />}>
          <p>{d.running_analysis
            ? 'We are scanning the repositories and building the feature catalog. Results will appear here automatically.'
            : 'Run an analysis to build the feature catalog for B, find equivalents in A and identify gaps.'}</p>
          <p className="small muted">You can configure application repositories in the <Link to="../setup">Applications & repositories</Link> tab.</p>
        </Empty>
      </div>
    );
  }

  const k = d.kpi;
  const dist = d.status_distribution ?? {};
  const moved = (dist.FUNCTIONALLY_VERIFIED ?? 0) + (dist.IMPLEMENTED ?? 0) + (dist.DIFFERENT_BY_DESIGN ?? 0);

  return (
    <div className="page">
      <PageHeader
        title={pageTitle('overview')}
        subtitle={<>
          {moved} of {k.source_features} features of application B have a full equivalent in A.
          Weighted progress: <strong>{pct(k.progress)}</strong>.
        </>}
        context={d.latest_analysis && <AnalysisContext analysis={d.latest_analysis} prefix="Analysis from" />}
        actions={<RunAnalysis />}
      />

      <section className="ov-statusbar" aria-label="Migration status distribution">
        <StatusBar dist={dist} />
        <StatGroup label="Features of B by status" cols={STATUS_ORDER.filter((s) => dist[s]).length}>
          {STATUS_ORDER.filter((s) => dist[s]).map((s) => (
            <StatCard key={s} to={`../mapping?status=${s}`} tone={toneOf(s)} value={dist[s]}
                      label={stateOf('status', s).label} title={STATUS_HINT[s]} />
          ))}
        </StatGroup>
      </section>

      <div className="ov-grid">
        <section className="frame">
          <CardTitle icon="wait" title="Awaiting your decision" count={k.review_pending}
                     actions={<Link to="../mapping?review=1" className="link muted">All &rsaquo;</Link>} />
          <DataList
            label="Mappings awaiting a decision"
            columns={[{ width: 'minmax(0, 1fr)' }, { width: '90px', end: true }]}
            rows={review.data?.items ?? []}
            rowKey={(m) => m.id}
            onOpen={(m) => navigate(`../mapping?open=${m.id}`)}
            rowTitle={() => 'Open the mapping'}
            cells={(m) => [
              <RowMain lead={<IconTile icon="mapping" tone="wa" />} title={m.source_feature.name}
                       meta={<>&rarr; {m.candidates.map((c) => c.feature.name).join(', ') || 'no equivalent'}{m.method === 'llm' ? ' · LLM assessment' : ''}</>} />,
              <span className="btn ghost small">Decide</span>,
            ]}
            empty={<Empty icon="check" title="All ambiguous mappings have a decision" />}
          />
        </section>

        <section className="frame">
          <CardTitle icon="gaps" title="Open gaps" count={k.open_gaps} actions={<Link to="../gaps" className="link muted">All &rsaquo;</Link>} />
          <div className="inner">
            <StatGroup cols={4} label="Open gaps by severity">
              {(['CRITICAL', 'HIGH', 'MEDIUM', 'LOW'] as const).map((s) => (
                <StatCard key={s} to={`../gaps?severity=${s}`} tone={stateOf('severity', s).tone}
                          value={d.gaps_by_severity?.[s] ?? 0} label={stateOf('severity', s).label} />
              ))}
            </StatGroup>
            <ul className="cat-list">
              {Object.entries(d.gaps_by_category ?? {}).sort((a, b) => b[1] - a[1]).map(([c, n]) => (
                <li key={c}><Link to={`../gaps?category=${c}`}>{DIMENSION_LABEL[c] ?? c}</Link><span>{n}</span></li>
              ))}
            </ul>
          </div>
        </section>
      </div>

      <section className="frame">
        <CardTitle title="Progress by area" actions={<span className="small muted">least advanced first</span>} />
        <div className="inner flush">
          <table className="cap-table">
            <tbody>
              {d.capabilities?.map((c) => (
                <tr key={c.name}>
                  <th scope="row"><Link to={`../mapping?capability=${encodeURIComponent(c.name)}`}>{c.name}</Link></th>
                  <td className="cap-bar"><StatusBar dist={c.statuses} /></td>
                  <td className="num-cell">{pct(c.progress)}</td>
                  <td className="small muted">{c.features} {c.features === 1 ? 'feature' : 'features'}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>

      <section className="frame">
        <CardTitle title="Coverage by dimension" actions={<CoverageLegend />} />
        <div className="inner">
          <div className="dim-grid">
            {DIMENSIONS.filter((dim) => d.coverage_by_dimension?.[dim]).map((dim) => {
              const c = d.coverage_by_dimension![dim];
              const total = c.FULL + c.PARTIAL + c.NONE;
              return (
                <div key={dim} className="dim-item">
                  <span className="dim-name">{DIMENSION_LABEL[dim]}</span>
                  <div className="dim-bar">
                    {(['FULL', 'PARTIAL', 'NONE'] as const).map((cv) => c[cv] ? (
                      <span key={cv} className={`cv-${cv}`} style={{ flexGrow: c[cv] }} title={`${cv}: ${c[cv]}`} />
                    ) : null)}
                  </div>
                  <span className="small muted">{c.FULL}/{total} full</span>
                </div>
              );
            })}
          </div>
        </div>
      </section>

      <StatGroup label="Facts about the analysis">
        <StatCard value={pct(k.evidence_ratio)} label="Findings with evidence" />
        <StatCard value={k.target_features} label="Features in A" to="../features?side=A" />
        <StatCard value={k.recommendations} label="Recommendations" to="../backlog" />
        {d.llm_usage && (
          <StatCard value={fmtUsd(d.llm_usage.cost_usd)} label="LLM cost in project"
                    title="Estimate based on Anthropic API pricing, excluding discounts; total of all LLM analyses in the project"
                    sub={<>{fmtTokens(d.llm_usage.total_tokens)} tokens · {d.llm_usage.analyses} {d.llm_usage.analyses === 1 ? 'analysis' : 'analyses'} · last {fmtUsd(d.llm_usage.last_analysis_cost_usd)}</>} />
        )}
      </StatGroup>
      <p className="footnote">
        The <Pill kind="status" value="FUNCTIONALLY_VERIFIED" /> status is granted only by a passing result of tests run against the analyzed
        snapshot of A. AI proposes mappings and gaps — a human makes the decisions in ambiguous cases.
      </p>
    </div>
  );
}
