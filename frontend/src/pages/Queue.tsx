import { useMemo, useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import { api, Decision, Mapping, QueueItem } from '../api';
import { useAsync } from '../hooks';
import { AnalysisContext, Drawer, Empty, ErrorNote, Loading, PageHeader, PairRow, Pill, Section, Segmented, StateDot } from '../components/ui';
import { RequirementPanel } from '../components/RequirementPanel';
import { FeaturePanel } from '../components/FeaturePanel';
import { Icon } from '../components/icons';
import { DECISION_EFFECT, DECISION_LABEL, pct, TERMS } from '../labels';
import { noteOf } from './Compare';
import { pageTitle, useProject } from './ProjectLayout';

/**
 * What needs a person, riskiest first: the pairs to check (the tool matched a feature of B with one in A, but they
 * do not behave the same), then the findings to confirm, by area. Confidence only orders the list; every outcome is
 * a person's decision. Each feature opens the feature panel, where the same decisions are taken with the evidence.
 */

type Show = 'all' | 'mapping' | 'approve';
const keyOf = (i: QueueItem) => `${i.kind}:${i.requirement_id ?? i.mapping_id}`;
const PAIR_CHOICES: Decision[] = ['ACCEPT_MAPPING', 'DIFFERENT_BY_DESIGN', 'REJECT_MAPPING'];

export function QueuePage() {
  const { projectId, dashboard, refresh } = useProject();
  const [params, setParams] = useSearchParams();
  const analysisId = dashboard?.latest_analysis?.id;
  const queue = useAsync(() => api.decisionQueue(projectId), [projectId, analysisId]);
  const mappings = useAsync(() => api.allMappings(projectId), [projectId, analysisId]);
  const byId = useMemo(() => new Map((mappings.data?.items ?? []).map((m): [string, Mapping] => [m.id, m])), [mappings.data]);
  const [other, setOther] = useState<string>();
  const [unfolded, setUnfolded] = useState<Set<string>>();
  const [busy, setBusy] = useState<string>();
  const [error, setError] = useState<Error>();

  const items = queue.data?.items ?? [];
  const show = (params.get('show') as Show) || 'all';
  const open = params.get('open');
  const setParam = (k: string, v: string | null) => {
    const next = new URLSearchParams(params);
    if (v) next.set(k, v); else next.delete(k);
    setParams(next, { replace: true });
  };

  const pairs = items.filter((i) => i.kind === 'mapping' && i.mapping_id);
  const findings = items.filter((i) => i.kind === 'approve');
  const rest = items.filter((i) => !pairs.includes(i) && !findings.includes(i));
  const areas = useMemo(() => {
    const g = new Map<string, QueueItem[]>();
    findings.forEach((i) => { const a = i.capability ?? TERMS.noDomain; g.set(a, [...(g.get(a) ?? []), i]); });
    return [...g.entries()];
  }, [findings]);
  const isOpen = (area: string, n: number) => (unfolded ? unfolded.has(area) : n === 0);
  const fold = (area: string, n: number) => setUnfolded((s) => {
    const next = new Set(s ?? (areas[0] ? [areas[0][0]] : []));
    if (isOpen(area, n)) next.delete(area); else next.add(area);
    return next;
  });
  const statusOf = (i: QueueItem) => (i.mapping_id ? byId.get(i.mapping_id)?.source_feature.status : undefined);
  const tested = findings.filter((i) => statusOf(i) === 'FUNCTIONALLY_VERIFIED');

  const changed = () => { queue.reload(); mappings.reload(); refresh(); };
  const run = async (key: string, work: () => Promise<unknown>) => {
    setBusy(key); setError(undefined);
    try { await work(); changed(); } catch (e) { setError(e as Error); }
    setBusy(undefined);
  };
  const review = (m: string, decision: Decision) => run(m, () => api.review(m, { decision }));
  /** Confirms what the tool found, as the tool proposed it (the type of change and the criteria stay as they are). */
  const confirm = async (reqId: string) => {
    const r = await api.requirement(reqId);
    await api.decideRequirement(reqId, { decision: 'APPROVE_REQUIREMENT', transformation_type: r.transformation_type, acceptance_criteria: r.acceptance_criteria });
  };
  const confirmTested = () => run('tested', async () => { for (const i of tested) await confirm(i.requirement_id!); });
  const openItem = (i: QueueItem) => (i.mapping_id ? setParam('open', i.mapping_id) : setOther(keyOf(i)));
  const current = items.find((i) => keyOf(i) === other);
  const q = queue.data;

  const pairCard = (i: QueueItem) => {
    const m = byId.get(i.mapping_id!);
    if (!m) return null;
    const st = m.source_feature.status;
    const a = m.candidates[0]?.feature;
    return (
      <article key={keyOf(i)} className="decide-card">
        <PairRow status={st} selected={open === m.id} onOpen={() => setParam('open', m.id)}
                 b={{ name: m.source_feature.name, sub: m.source_feature.key }}
                 a={a && m.relation_type !== 'NO_EQUIVALENT' ? { name: m.candidates.map((c) => c.feature.name).join(', '), sub: a.key } : undefined} />
        <div className="decide-card-foot">
          <p className="decide-card-note">
            {noteOf(m) ?? i.reason}
            <span className="muted"> · {m.open_gaps} open {m.open_gaps === 1 ? 'gap' : 'gaps'} · the tool is {pct(m.confidence)} sure of this pair</span>
          </p>
          <div className="row-wrap">
            <button type="button" className="btn primary small" disabled={!!busy} onClick={() => void review(m.id, 'ACCEPT_MAPPING')}>
              <Icon name="check" size={16} />{DECISION_LABEL.ACCEPT_MAPPING}
            </button>
            {/* By design needs a reason, so it is taken in the feature panel */}
            <button type="button" className="btn small" disabled={!!busy} onClick={() => setParam('open', m.id)}>{TERMS.markIntentional}</button>
            <button type="button" className="btn small" disabled={!!busy} onClick={() => void review(m.id, 'REJECT_MAPPING')}>{DECISION_LABEL.REJECT_MAPPING}</button>
            <button type="button" className="btn ghost small" onClick={() => setParam('open', m.id)} aria-haspopup="dialog">
              Details<Icon name="forward" size={16} />
            </button>
          </div>
        </div>
      </article>
    );
  };

  const findingRow = (i: QueueItem) => {
    const m = i.mapping_id ? byId.get(i.mapping_id) : undefined;
    const st = m?.source_feature.status;
    const sub = m?.source_feature.key ?? i.feature_key;
    return (
      <tr key={keyOf(i)}>
        <td>
          <button type="button" className="link-cell" onClick={() => openItem(i)} aria-haspopup="dialog">
            {st && <StateDot kind="status" value={st} />}
            <span><strong>{i.feature}</strong><span className="small muted">{sub}</span></span>
          </button>
        </td>
        <td>{i.outcome ? <Pill kind="outcome" value={i.outcome} /> : <span className="muted">Not assessed</span>}</td>
        <td>{st === 'FUNCTIONALLY_VERIFIED' ? <Pill kind="status" value="FUNCTIONALLY_VERIFIED" label="Passed" /> : <span className="muted">None yet</span>}</td>
        <td className="actions">{i.open_gaps}</td>
        <td className="actions">
          <button type="button" className="btn small" disabled={!!busy} onClick={() => void run(keyOf(i), () => confirm(i.requirement_id!))}>Confirm</button>
        </td>
      </tr>
    );
  };

  return (
    <div className="page">
      <PageHeader
        title={pageTitle('decisions')}
        subtitle={q && q.total > 0
          ? `${q.total} things wait for a person. Start with the pairs: the tool matched a feature of B with one in A, but they do not behave the same.`
          : 'What needs you, riskiest first. The tool proposes; every outcome is your decision.'}
        context={q?.analysis_id && q.total > 0 && dashboard?.latest_analysis && <AnalysisContext analysis={dashboard.latest_analysis} />}
      />

      <ErrorNote error={queue.error ?? mappings.error ?? error} />
      {queue.loading && !q && <Loading />}
      {q && !q.analysis_id && (
        <Empty icon="inbox" title="No analysis yet"><p>Run an analysis on the <Link to={`/p/${projectId}`}>Overview</Link> page to get decisions to make.</p></Empty>
      )}
      {q?.analysis_id && q.total === 0 && (
        <Empty icon="inbox" title="Nothing needs you right now">
          <p>Every pair is checked and every finding is confirmed or waits for an analysis. See <Link to={`/p/${projectId}/readiness/analysis`}>how it was analysed</Link> for the full picture.</p>
        </Empty>
      )}

      {q?.analysis_id && q.total > 0 && (
        <>
          <Segmented label="Show" value={show} onChange={(v) => setParam('show', v === 'all' ? null : v)}
                     options={[{ value: 'all', label: 'Everything', count: q.total },
                               { value: 'mapping', label: TERMS.pairsToCheck, count: pairs.length },
                               { value: 'approve', label: 'Findings to confirm', count: findings.length }]} />

          {show !== 'approve' && pairs.length > 0 && (
            <section className="decide-group" aria-labelledby="q-pairs">
              <div className="decide-group-head">
                <h2 id="q-pairs">{TERMS.pairsToCheck}</h2>
                <span>{pairs.length} {pairs.length === 1 ? 'feature' : 'features'} where A differs from B</span>
              </div>
              <p className="decide-choices">
                {PAIR_CHOICES.map((c) => (
                  <span key={c}><strong>{c === 'DIFFERENT_BY_DESIGN' ? TERMS.markIntentional : DECISION_LABEL[c]}:</strong> {DECISION_EFFECT[c]}</span>
                ))}
              </p>
              {mappings.loading && !mappings.data ? <Loading /> : <div className="stack">{pairs.map(pairCard)}</div>}
            </section>
          )}

          {show !== 'mapping' && findings.length > 0 && (
            <section className="decide-group" aria-labelledby="q-findings">
              <div className="decide-group-head">
                <h2 id="q-findings">Findings to confirm</h2>
                <span>For each feature, a person says whether what the tool found is right</span>
                {tested.length > 0 && (
                  <button type="button" className="btn small" disabled={!!busy} onClick={() => void confirmTested()}>
                    Confirm the {tested.length} with a passing test
                  </button>
                )}
              </div>
              <div className="stack">
                {areas.map(([area, list], n) => (
                  <div key={area} className="panel decide-area">
                    <button type="button" className="fold" aria-expanded={isOpen(area, n)} onClick={() => fold(area, n)}>
                      <Icon name={isOpen(area, n) ? 'chevronDown' : 'forward'} size={16} />{area}
                      <span className="small muted">{list.length} {list.length === 1 ? 'finding' : 'findings'}</span>
                    </button>
                    {isOpen(area, n) && (
                      <table className="table">
                        <thead>
                          <tr><th>Feature in B</th><th>The tool found</th><th>Passing test</th><th className="actions">Open gaps</th><th className="actions"><span className="sr-only">Action</span></th></tr>
                        </thead>
                        <tbody>{list.map(findingRow)}</tbody>
                      </table>
                    )}
                  </div>
                ))}
              </div>
            </section>
          )}

          {show === 'all' && rest.length > 0 && (
            <Section title="Other things to decide" count={rest.length}>
              <ul className="decide-rest">
                {rest.map((i) => (
                  <li key={keyOf(i)}>
                    <button type="button" className="queue-item sel-card" onClick={() => openItem(i)} aria-haspopup="dialog">
                      <strong>{i.feature}</strong>
                      <span className="small muted">{i.label} · {i.capability ?? TERMS.noDomain}</span>
                      {i.outcome && <span className="row-wrap"><Pill kind="outcome" value={i.outcome} /></span>}
                    </button>
                  </li>
                ))}
              </ul>
            </Section>
          )}

          <FeaturePanel mappingId={open} onClose={() => setParam('open', null)} onChanged={changed} />
          <Drawer open={!!current} onClose={() => setOther(undefined)} title={current?.feature ?? ''}
                  subtitle={current && <Pill kind="queue" value={current.kind} label={current.label} />}>
            {current && (
              <div className="stack">
                <p>{current.reason}</p>
                {current.requirement_id
                  ? <RequirementPanel key={current.requirement_id} requirementId={current.requirement_id} onChanged={changed} />
                  : <p className="muted small">The exit plan for this feature appears after the next analysis.</p>}
              </div>
            )}
          </Drawer>
        </>
      )}
    </div>
  );
}
