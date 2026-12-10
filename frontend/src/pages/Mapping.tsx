import { useState } from 'react';
import { api, Mapping } from '../api';
import { useAsync, useUrlFilters } from '../hooks';
import {
  Confidence, CoverageLegend, CoverageStrip, DataList, Empty, ErrorNote, FilterBar, Loading, PageHeader, Pager, Pill, RowMain, SearchField,
  Select, SideMark, Tag,
} from '../components/ui';
import { RELATION_LABEL, REVIEW_LABEL, STATUS_LABEL, TERMS } from '../labels';
import { FeaturePanel } from '../components/FeaturePanel';
import { pageTitle, useProject } from './ProjectLayout';

/** Features, by layer: each feature of B, what A has for it, and how far A covers each layer (API, data, tests…). */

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
        title={pageTitle('features')}
        subtitle="Every feature of B, what A has for it, and how far A covers each layer of it."
        actions={<CoverageLegend />}
      />

      <FilterBar
        search={<SearchField value={q} onChange={(v) => setParam('q', v)} placeholder="Search features, e.g. export" />}
        toggles={(
          <label className="check toggle">
            <input type="checkbox" checked={review} onChange={(e) => setParam('review', e.target.checked ? '1' : null)} />
            Only pairs to check
          </label>
        )}
        status={<Select label="State" value={status} onChange={(v) => setParam('status', v)}
                        options={[['', 'All'], ...Object.entries(STATUS_LABEL).filter(([k]) => k !== 'IDENTIFIED')]} />}
        area={<Select label="Area" value={capability} onChange={(v) => setParam('capability', v)}
                      options={[['', 'All'], ...(caps.data ?? []).map((c): [string, string] => [c, c])]} />}
        count={list.data && `${list.data.total} ${list.data.total === 1 ? 'feature' : 'features'}`}
      />

      <ErrorNote error={list.error} />
      {list.loading && !list.data && <Loading />}
      {list.data && (
        <DataList
          label="Features of B and what A has for them"
          wide
          columns={[
            { label: <><SideMark side="B" /> Feature in B</>, width: 'minmax(0, 1.3fr)' },
            { label: 'Pair', width: '140px' },
            { label: <><SideMark side="A" /> In A</>, width: 'minmax(0, 1.2fr)' },
            { label: 'Layers', width: '150px' },
            { label: 'State', width: '190px', end: true },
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

      <FeaturePanel mappingId={openId} onClose={() => setParam('open', null)} onChanged={() => { list.reload(); refresh(); }} />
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
            : <> · <span className="method-llm" title="Claude read the code on both sides">AI read the code</span></>)}
          {m.method === 'heuristic_fallback' && <> · <span className="method-fallback" title="The AI analysis failed; names were compared instead">names only</span></>}
          {m.findings.length > 0 && <> · {m.findings.length} {m.findings.length === 1 ? 'difference' : 'differences'}</>}
      </>}
    />,
    <Tag tone={m.relation_type === 'NO_EQUIVALENT' ? 'bad' : undefined}>{RELATION_LABEL[m.relation_type]}</Tag>,
    <div className="map-tgt">
      {m.candidates.length
        ? m.candidates.map((c) => <span key={c.feature.id}>{c.feature.name}</span>)
        : <span className="muted">{TERMS.noEquivalent}</span>}
      {m.relation_type !== 'NO_EQUIVALENT' && <Confidence value={m.confidence} />}
    </div>,
    <CoverageStrip coverage={m.coverage} compact />,
    <div className="map-status">
      <Pill kind="status" value={m.source_feature.status} />
      {pending && <span className="small review-flag">{REVIEW_LABEL[m.review_status]} ›</span>}
    </div>,
  ];
}
