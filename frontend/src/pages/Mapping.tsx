import { useEffect, useRef, useState } from 'react';
import { api, Decision, Mapping, MappingDetail } from '../api';
import { useAsync, useExpertRole, useShortcuts, useUrlFilters } from '../hooks';
import { Confidence, CoverageLegend, CoverageStrip, DataList, Drawer, DrawerSection, Empty, ErrorNote, EvidencePairs, FilterBar, Loading, PageHeader, Pager, Pill, RowMain, SearchField, Select, SideMark, Tag, TimelineCards, TimelineEntry } from '../components/ui';
import {
  COVERAGE_LABEL, DECISION_LABEL, DIMENSIONS, DIMENSION_LABEL, fmtTokens, fmtUsd, RELATION_LABEL, REVIEW_LABEL,
  stateOf, STATUS_LABEL, TERMS,
} from '../labels';

const METHOD_LABEL: Record<string, string> = {
  heuristic: 'heuristic', llm: 'LLM assessment', heuristic_fallback: 'heuristic (LLM unavailable)',
};
import { pageTitle, useProject } from './ProjectLayout';

const LIMIT = 50;

export function MappingPage() {
  const { projectId, dashboard, refresh } = useProject();
  const [page, setPage] = useState(1);
  const { params, set: setParam } = useUrlFilters({}, () => setPage(1));
  const review = params.get('review') === '1';
  const capability = params.get('capability') ?? '';
  const status = params.get('status') ?? '';
  const q = params.get('q') ?? '';
  const openId = params.get('open');

  const caps = useAsync(() => api.capabilities(projectId), [projectId]);
  const list = useAsync(
    () => api.mappings(projectId, {
      review_status: review ? 'PENDING,NEEDS_REVIEW' : undefined, capability: capability || undefined,
      feature_status: status || undefined, q: q || undefined, page, limit: LIMIT,
    }),
    [projectId, review, capability, status, q, page, dashboard?.latest_analysis?.id],
  );

  return (
    <div className="page">
      <PageHeader
        title={pageTitle('mapping')}
        subtitle="Every feature of application B with its equivalents in A and coverage in each dimension."
        actions={<CoverageLegend />}
      />

      <FilterBar
        search={<SearchField value={q} onChange={(v) => setParam('q', v)} placeholder="Search features, e.g. export" />}
        toggles={(
          <label className="check toggle">
            <input type="checkbox" checked={review} onChange={(e) => setParam('review', e.target.checked ? '1' : null)} />
            Only pending decision
          </label>
        )}
        status={<Select label="Status" value={status} onChange={(v) => setParam('status', v)}
                        options={[['', 'All'], ...Object.entries(STATUS_LABEL).filter(([k]) => k !== 'IDENTIFIED')]} />}
        area={<Select label="Area" value={capability} onChange={(v) => setParam('capability', v)}
                      options={[['', 'All'], ...(caps.data ?? []).map((c): [string, string] => [c, c])]} />}
        count={list.data && `${list.data.total} ${list.data.total === 1 ? 'mapping' : 'mappings'}`}
      />

      <ErrorNote error={list.error} />
      {list.loading && !list.data && <Loading />}
      {list.data && (
        <DataList
          label="Feature mappings"
          wide
          columns={[
            { label: <><SideMark side="B" /> Source feature</>, width: 'minmax(0, 1.3fr)' },
            { label: 'Relation', width: '120px' },
            { label: <><SideMark side="A" /> Equivalent in A</>, width: 'minmax(0, 1.2fr)' },
            { label: 'Coverage', width: '150px' },
            { label: 'Status', width: '170px', end: true },
          ]}
          rows={list.data.items}
          rowKey={(m) => m.id}
          selected={openId}
          onOpen={(m) => setParam('open', m.id)}
          cells={mappingCells}
          empty={(
            <Empty icon="mapping" title={dashboard?.latest_analysis ? 'Nothing matches the filters' : 'No analysis results'}>
              <p>{dashboard?.latest_analysis ? 'Change or clear the filters.' : 'Run an analysis on the Overview page.'}</p>
            </Empty>
          )}
          footer={list.data.total > LIMIT && (
            <>
              <span>Showing {(page - 1) * LIMIT + 1}&ndash;{Math.min(page * LIMIT, list.data.total)} of {list.data.total}</span>
              <Pager page={page} total={list.data.total} limit={LIMIT} onPage={setPage} />
            </>
          )}
        />
      )}

      <MappingDrawer id={openId} onClose={() => setParam('open', null)}
                     onChanged={() => { list.reload(); refresh(); }} />
    </div>
  );
}

function mappingCells(m: Mapping) {
  const pending = m.review_status === 'PENDING' || m.review_status === 'NEEDS_REVIEW';
  return [
    <RowMain
      title={m.source_feature.name}
      meta={<>
          {m.source_feature.business_capability}
          {m.method === 'llm' && (m.llm_usage?.model === 'demo-mock'
            ? <> · <span className="method-llm" title="Simulated model assessment in demo data, no API call">AI simulation</span></>
            : <> · <span className="method-llm" title="Equivalence assessed by Claude based on the code">AI assessment</span></>)}
          {m.method === 'heuristic_fallback' && <> · <span className="method-fallback" title="LLM analysis failed — heuristic result">no LLM</span></>}
          {m.findings.length > 0 && <> · {m.findings.length} {m.findings.length === 1 ? 'diff.' : 'diffs.'}</>}
      </>}
    />,
    <Tag tone={m.relation_type === 'NO_EQUIVALENT' ? 'bad' : undefined}>{RELATION_LABEL[m.relation_type]}</Tag>,
    <div className="map-tgt">
      {m.candidates.length
        ? m.candidates.map((c) => <span key={c.feature.id}>{c.feature.name}</span>)
        : <span className="muted">—</span>}
      {m.relation_type !== 'NO_EQUIVALENT' && <Confidence value={m.confidence} />}
    </div>,
    <CoverageStrip coverage={m.coverage} compact />,
    <div className="map-status">
      <Pill kind="status" value={m.source_feature.status} />
      {pending && <span className="small review-flag">{REVIEW_LABEL[m.review_status]} ›</span>}
    </div>,
  ];
}

const DECISIONS: Decision[] = ['ACCEPT_MAPPING', 'REJECT_MAPPING', 'DIFFERENT_BY_DESIGN', 'NEEDS_REVIEW'];

function MappingDrawer({ id, onClose, onChanged }: { id: string | null; onClose: () => void; onChanged: () => void }) {
  const [detail, setDetail] = useState<MappingDetail>();
  const [error, setError] = useState<string>();
  const [comment, setComment] = useState('');
  const [busy, setBusy] = useState(false);
  const expert = useExpertRole();

  const shownAt = useRef(Date.now());  // when the person began to look at it: the effort of a review is the time until the decision

  useEffect(() => {
    setDetail(undefined); setError(undefined); setComment('');
    if (id) api.mapping(id).then((d) => { shownAt.current = Date.now(); setDetail(d); }).catch((e) => setError(e.message));
  }, [id]);

  const decide = async (decision: Decision) => {
    if (!id) return;
    setBusy(true); setError(undefined);
    try {
      const spent = Math.min(3600, Math.round((Date.now() - shownAt.current) / 1000));
      const d = await api.review(id, { decision, comment: comment || undefined, spent_seconds: spent });
      shownAt.current = Date.now();
      setDetail(d); setComment(''); onChanged();
    } catch (e) { setError((e as Error).message); }
    setBusy(false);
  };

  useShortcuts({
    a: () => void decide('ACCEPT_MAPPING'),
    r: () => void decide('REJECT_MAPPING'),
    n: () => void decide('NEEDS_REVIEW'),
    ...(expert.allowed ? { d: () => void decide('DIFFERENT_BY_DESIGN') } : {}),
  }, !!id && !!detail && !busy);

  return (
    <Drawer open={!!id} onClose={onClose} wide title={detail ? detail.source_feature.name : 'Mapping'}
            subtitle={detail && <>
              <Pill kind="review" value={detail.review_status} />
              {detail.relation_type !== 'NO_EQUIVALENT' && <Pill kind="edge" value={detail.edge_status} />}
              <Pill kind="status" value={detail.source_feature.status} />
              <Tag>{RELATION_LABEL[detail.relation_type]}</Tag>
              {detail.relation_type !== 'NO_EQUIVALENT' && <Confidence value={detail.confidence} />}
            </>}
            footer={detail && [...DECISIONS].reverse().map((d) => (
              <button key={d} className={`btn ${d === 'ACCEPT_MAPPING' ? 'primary' : d === 'REJECT_MAPPING' ? 'danger' : 'ghost'}`}
                      disabled={busy || (d === 'DIFFERENT_BY_DESIGN' && !expert.allowed)}
                      title={d === 'DIFFERENT_BY_DESIGN' ? expert.why : undefined}
                      onClick={() => decide(d)}>{DECISION_LABEL[d]}</button>
            ))}>
      {!detail && !error && <Loading />}
      <ErrorNote error={error ? new Error(error) : undefined} />
      {detail && (
        <div className="stack">
          <p className="small muted" aria-label="Keyboard shortcuts">
            Keys: <kbd>A</kbd> accept &middot; <kbd>R</kbd> reject{expert.allowed && <> &middot; <kbd>D</kbd> intentional difference</>} &middot; <kbd>N</kbd> needs analysis
          </p>
          <div className="row-wrap">
            <Tag tone={detail.method === 'llm' ? 'ai' : detail.method === 'heuristic_fallback' ? 'wa' : undefined}>{detail.llm_usage?.model === 'demo-mock' ? 'LLM simulation (demo)' : METHOD_LABEL[detail.method ?? 'heuristic']}</Tag>
            {detail.llm_usage && (
              <span className="small muted" title={`input ${detail.llm_usage.input_tokens}, cache read ${detail.llm_usage.cache_read_input_tokens}, cache write ${detail.llm_usage.cache_creation_input_tokens}, output ${detail.llm_usage.output_tokens}`}>
                {fmtTokens(detail.llm_usage.total_tokens)} tokens · {fmtUsd(detail.llm_usage.cost_usd)} · {detail.llm_usage.model}
              </span>
            )}
          </div>

          <section className="bridge">
            <div className="bridge-side bridge-B">
              <h3 className="side-head"><SideMark side="B" /> {detail.source_feature.name}</h3>
              <span className="small muted mono">{detail.source_feature.key}</span>
            </div>
            <div className="bridge-mid" aria-hidden />
            <div className="bridge-side bridge-A">
              {detail.candidates.length ? detail.candidates.map((c) => (
                <div key={c.feature.id} className="cand">
                  <h3 className="side-head"><SideMark side="A" /> {c.feature.name}</h3>
                  <span className="small muted">{c.reason}</span>
                </div>
              )) : <h3 className="muted">{TERMS.noEquivalent} in A</h3>}
            </div>
          </section>

          <DrawerSection title="Dimension coverage" icon="features">
            <table className="cov-table">
              <tbody>
                {DIMENSIONS.filter((d) => detail.coverage[d]).map((d) => (
                  <tr key={d}>
                    <th scope="row">{DIMENSION_LABEL[d]}</th>
                    <td><span className={`sw cv-${detail.coverage[d]}`} /> {COVERAGE_LABEL[detail.coverage[d]]}</td>
                  </tr>
                ))}
              </tbody>
            </table>
            {detail.open_gaps > 0 && <p className="small">Open gaps for this feature: <strong>{detail.open_gaps}</strong>.</p>}
          </DrawerSection>

          {detail.findings.length > 0 && (
            <DrawerSection title="Behavior differences detected in code" icon="sparkle">
              <p className="small muted">Model suggestions, each referencing code in B (and A). Verify before deciding.</p>
              <ul className="findings">
                {detail.findings.map((f, i) => (
                  <li key={i}>
                    <Pill kind="severity" value={f.severity} />
                    <div>
                      <strong>{DIMENSION_LABEL[f.dimension]}:</strong> {f.description}
                      {f.intentional_difference_suspected && <Tag tone="wa">Possible intentional difference</Tag>}
                      <div className="ev-meta">
                        <code className="path">B: {f.source_path}{f.source_line ? `:${f.source_line}` : ''}</code>
                        {f.target_path && <code className="path">A: {f.target_path}{f.target_line ? `:${f.target_line}` : ''}</code>}
                      </div>
                    </div>
                  </li>
                ))}
              </ul>
            </DrawerSection>
          )}

          <DrawerSection title="Decision" icon="check" cardClass="review-box">
            <p className="small muted">Decide with the buttons at the bottom. The decision is saved in the history and carried over to subsequent analyses. "{TERMS.markIntentional}" requires a justification.</p>
            <textarea rows={2} placeholder="Comment, e.g. confirmed with the domain owner" value={comment} aria-label="Comment on the decision"
                      onChange={(e) => setComment(e.target.value)} />
            {detail.decisions.length > 0 && (
              <TimelineCards entries={detail.decisions.map((d): TimelineEntry => {
                const s = stateOf('decision', d.decision);
                return { id: d.id, at: d.created_at, tone: s.tone, icon: s.icon,
                         title: s.label, subtitle: d.reviewer, detail: d.comment };
              })} />
            )}
          </DrawerSection>

          {detail.rationale && (
            <DrawerSection title="Analysis rationale" icon="file">
              <p className="small">{detail.rationale}</p>
            </DrawerSection>
          )}

          <section>
            <EvidencePairs
              left={detail.source_evidence}
              right={Object.values(detail.target_evidence).flat()}
              leftEmpty={<p className="muted">No evidence — this finding cannot be treated as fact.</p>}
              rightEmpty={<p className="muted">None — no implementation found in A.</p>}
            />
          </section>
        </div>
      )}
    </Drawer>
  );
}
