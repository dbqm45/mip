import { useState } from 'react';
import { Link } from 'react-router-dom';
import { api, Mapping, MappingProvider } from '../api';
import { useAsync } from '../hooks';
import {
  CoverageLegend, Empty, NextStep, PageHeader, Pill, Section, SideMark, StatCard, StatGroup, StateDot, StatusBar, StepList,
} from '../components/ui';
import {
  COVERAGE_LABEL, DIMENSIONS, DIMENSION_LABEL, fmtDate, fmtTokens, fmtUsd, pct, STATUS_HINT, STATUS_LABEL, TERMS,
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

const LEFT_ORDER = ['PARTIALLY_MIGRATED', 'REQUIRES_REVIEW', 'NOT_STARTED', 'DIFFERENT_BY_DESIGN'] as const;

export function OverviewPage() {
  const { projectId, target, dashboard: d } = useProject();
  const analysisId = d?.latest_analysis?.id;
  const queue = useAsync(() => api.decisionQueue(projectId), [projectId, analysisId, d?.kpi?.review_pending]);
  const mappings = useAsync(() => api.allMappings(projectId), [projectId, analysisId]);
  const targets = useAsync(() => (target ? api.allFeatures(target.id) : Promise.resolve(undefined)), [target?.id, analysisId]);
  const readiness = useAsync(() => api.readiness(projectId), [projectId, analysisId]);

  if (!d) return <div className="loading">Loading…</div>;

  if (!d.kpi) {
    return (
      <div className="page">
        <PageHeader title={pageTitle('')} />
        {d.last_failed_analysis && (
          <div className="note error">The last analysis failed: {d.last_failed_analysis.error}</div>
        )}
        <Empty title={d.running_analysis ? 'Analysis in progress' : 'No analysis results'} icon={d.running_analysis ? 'progress' : 'overview'}
               action={!d.running_analysis && <RunAnalysis />}>
          <p>{d.running_analysis
            ? 'We are scanning the repositories and building the feature catalog. Results will appear here automatically.'
            : 'Run an analysis to find the features of B, look for each of them in A and list what is missing.'}</p>
          <p className="small muted">The repositories of both applications are set in <Link to="../setup">Apps &amp; repositories</Link>.</p>
        </Empty>
      </div>
    );
  }

  const k = d.kpi;
  const dist = d.status_distribution ?? {};
  const tested = dist.FUNCTIONALLY_VERIFIED ?? 0;
  const covered = tested + (dist.IMPLEMENTED ?? 0);
  const counts = queue.data?.counts ?? {};
  const pairs = counts.mapping ?? 0;
  const findings = counts.approve ?? 0;
  const serious = (d.gaps_by_severity?.CRITICAL ?? 0) + (d.gaps_by_severity?.HIGH ?? 0);
  const untested = k.source_features - tested;
  const tests = readiness.data?.criteria.find((c) => c.key === 'tests_and_evidence');

  // the features of B by area, and the features of A that nothing in B points to
  const areas = new Map<string, Mapping[]>();
  (mappings.data?.items ?? []).forEach((m) => {
    const a = m.source_feature.business_capability || TERMS.noDomain;
    areas.set(a, [...(areas.get(a) ?? []), m]);
  });
  const paired = new Set((mappings.data?.items ?? []).flatMap((m) => m.candidates.map((c) => c.feature.id)));
  const onlyA = (targets.data?.items ?? []).filter((f) => f.active && !paired.has(f.id));

  const next = pairs
    ? { title: `Check the ${pairs} ${pairs === 1 ? 'pair' : 'pairs'} where A does not behave like B.`, detail: 'You decide whether each difference is a problem or intended.', to: '../decisions' }
    : findings
      ? { title: `Confirm what the tool found for ${findings} ${findings === 1 ? 'feature' : 'features'}.`, detail: 'Only a confirmed finding counts for readiness.', to: '../decisions' }
      : serious
        ? { title: `Fix the ${serious} critical and high gaps.`, detail: 'They stop A from replacing B.', to: '../gaps' }
        : { title: 'Run tests on A.', detail: 'A passing test is what makes a covered feature safe to rely on.', to: '../verification' };

  return (
    <div className="page">
      <PageHeader
        title={pageTitle('')}
        subtitle="What application B does today, and how much of it application A already covers."
        actions={<RunAnalysis />}
      />

      <section className="panel ov-hero" aria-label="Feature parity">
        <div className="ov-hero-top">
          <div className="ov-hero-main">
            <span className="ov-hero-eyebrow">Feature parity <SideMark side="B" /> {d.applications.SOURCE?.name ?? 'Source'} <span className="ov-dots" aria-hidden /> <SideMark side="A" /> {d.applications.TARGET?.name ?? 'Target'}</span>
            <p className="ov-hero-figure"><strong>{covered}<span> of {k.source_features}</span></strong> features of B look covered in A</p>
            <p className="ov-hero-note">
              <strong>{tested} {tested === 1 ? 'has' : 'have'} a passing test.</strong>
              {covered - tested > 0 && <> The other {covered - tested} {covered - tested === 1 ? 'was' : 'were'} only found in the code, so {covered - tested === 1 ? 'it still needs' : 'they still need'} a test before you rely on {covered - tested === 1 ? 'it' : 'them'}.</>}
            </p>
          </div>
          <div className="ov-hero-side">
            <span>Migration progress <strong>{pct(k.progress)}</strong></span>
            {d.latest_analysis && <span>Last analysis {fmtDate(d.latest_analysis.finished_at)}</span>}
          </div>
        </div>
        <StatusBar dist={dist} size="large" label="Features of B" />
        <StatGroup label="Features of B by state">
          <StatCard state={{ kind: 'status', value: 'FUNCTIONALLY_VERIFIED' }} value={covered} label="Covered" to="../features?show=covered"
                    sub={`${tested} tested, ${covered - tested} not tested yet`} title={STATUS_HINT.FUNCTIONALLY_VERIFIED} />
          {LEFT_ORDER.map((s) => (
            <StatCard key={s} state={{ kind: 'status', value: s }} value={dist[s] ?? 0} label={STATUS_LABEL[s]} sub={STATUS_HINT[s]}
                      to={`../features?show=${s}`} />
          ))}
        </StatGroup>
      </section>

      <NextStep title={next.title} detail={next.detail} to={next.to} />

      <Section title="By domain" actions={<Link className="link" to="../features">See every feature</Link>}>
        <div className="area-grid">
          {[...areas.entries()].sort(([a], [b]) => a.localeCompare(b, 'en')).map(([area, list]) => {
            const ad: Record<string, number> = {};
            list.forEach((m) => { ad[m.source_feature.status] = (ad[m.source_feature.status] ?? 0) + 1; });
            const ac = (ad.FUNCTIONALLY_VERIFIED ?? 0) + (ad.IMPLEMENTED ?? 0);
            return (
              <Link key={area} className="area-card" to={`../features?capability=${encodeURIComponent(area)}`}>
                <span className="area-head"><h3>{area}</h3><span>{ac} of {list.length} covered</span></span>
                <StatusBar dist={ad} label={area} />
                <ul>
                  {list.map((m) => (
                    <li key={m.id}>
                      <StateDot kind="status" value={m.source_feature.status} />
                      <span className="grow">{m.source_feature.name}</span>
                      <Pill kind="status" value={m.source_feature.status} text />
                    </li>
                  ))}
                </ul>
              </Link>
            );
          })}
          {onlyA.length > 0 && (
            <Link className="area-card is-new" to="../features">
              <span className="area-head"><h3>Only in A</h3><span>{onlyA.length} {onlyA.length === 1 ? 'feature' : 'features'}</span></span>
              <p className="small muted">New in A. Nothing in B to compare with.</p>
              <ul>
                {onlyA.map((f) => <li key={f.id}><Icon name="plus" size={12} /><span className="grow">{f.name}</span><span className="small muted">New in A</span></li>)}
              </ul>
            </Link>
          )}
        </div>
      </Section>

      <div className="ov-grid">
        <section className="panel">
          <Section title="What to do, in order">
            <StepList label="What to do, in order" steps={[
              { count: pairs, title: 'Check the pairs', detail: 'A has a counterpart, but it does not behave like B', to: '../decisions' },
              { count: findings, title: 'Confirm what the tool found', detail: 'A person says whether the finding for each feature is right', to: '../decisions' },
              { count: serious, title: 'Fix the critical and high gaps', detail: `${k.open_gaps} gaps open in total`, to: '../gaps' },
              { count: untested, title: 'Run tests on A', detail: tests?.detail ?? 'A covered feature is safe to rely on once a test of A passed', to: '../verification' },
            ]} />
          </Section>
        </section>
        <section className="panel">
          <Section title="Coverage by layer" actions={<CoverageLegend />}>
            <div className="dim-list">
              {DIMENSIONS.filter((dim) => d.coverage_by_dimension?.[dim]).map((dim) => {
                const c = d.coverage_by_dimension![dim];
                const total = c.FULL + c.PARTIAL + c.NONE;
                return (
                  <div key={dim} className="dim-item">
                    <span className="dim-name">{DIMENSION_LABEL[dim]}</span>
                    <div className="dim-bar">
                      {(['FULL', 'PARTIAL', 'NONE'] as const).map((cv) => c[cv] ? (
                        <span key={cv} className={`cv-${cv}`} style={{ flexGrow: c[cv] }} title={`${COVERAGE_LABEL[cv]}: ${c[cv]}`} />
                      ) : null)}
                    </div>
                    <span className="small muted"><strong>{c.FULL}</strong> of {total} full</span>
                  </div>
                );
              })}
            </div>
            <p className="small muted">Counted per feature of B, for the layers each feature has.</p>
          </Section>
        </section>
      </div>

      <StatGroup label="Facts about the analysis">
        <StatCard value={pct(k.evidence_ratio)} label="Findings backed by code" />
        <StatCard value={k.target_features} label="Features in A" to="../features/list?side=A" />
        <StatCard value={k.recommendations} label="Tasks in the backlog" to="../backlog" />
        {d.llm_usage && (
          <StatCard value={fmtUsd(d.llm_usage.cost_usd)} label="AI cost in this project"
                    title="Estimate based on Anthropic API pricing, excluding discounts; total of all AI analyses in the project"
                    sub={<>{fmtTokens(d.llm_usage.total_tokens)} tokens · {d.llm_usage.analyses} {d.llm_usage.analyses === 1 ? 'analysis' : 'analyses'} · last {fmtUsd(d.llm_usage.last_analysis_cost_usd)}</>} />
        )}
      </StatGroup>
    </div>
  );
}
