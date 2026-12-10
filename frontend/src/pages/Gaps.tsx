import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { api, GapDetail } from '../api';
import { useAsync, useUrlFilters } from '../hooks';
import { DataList, Drawer, DrawerSection, Empty, ErrorNote, FilterBar, EvidenceList, IconTile, Loading, PageHeader, Pager, Pill, RowMain, Select, SideMark, Tag } from '../components/ui';
import { DIMENSION_LABEL, GAP_STATUS_LABEL, SEVERITY_LABEL, stateOf } from '../labels';
import { pageTitle, useProject } from './ProjectLayout';

const LIMIT = 50;

export function GapsPage() {
  const { projectId, dashboard, refresh } = useProject();
  const [page, setPage] = useState(1);
  const { params, get: f, set } = useUrlFilters({ status: 'OPEN,IN_PROGRESS' }, () => setPage(1));
  const status = f('status');
  const list = useAsync(
    () => api.gaps(projectId, { category: f('category') || undefined, severity: f('severity') || undefined,
      status: status || undefined, page, limit: LIMIT }),
    [projectId, f('category'), f('severity'), status, page, dashboard?.latest_analysis?.id],
  );

  return (
    <div className="page">
      <PageHeader
        title={pageTitle('gaps')}
        subtitle="Missing pieces, discrepancies and risks: what needs to be done in A for the feature from B to work correctly."
      />
      <FilterBar
        status={<Select label="Status" value={status} onChange={(v) => set('status', v)}
                        options={[['OPEN,IN_PROGRESS', 'Open and in progress'], ['', 'All'], ...Object.entries(GAP_STATUS_LABEL)]} />}
        level={<Select label="Severity" value={f('severity')} onChange={(v) => set('severity', v)}
                       options={[['', 'All'], ...Object.entries(SEVERITY_LABEL)]} />}
        category={<Select label="Category" value={f('category')} onChange={(v) => set('category', v)}
                          options={[['', 'All'], ...Object.entries(DIMENSION_LABEL)]} />}
        count={list.data && `${list.data.total} ${list.data.total === 1 ? 'gap' : 'gaps'}`}
      />
      <ErrorNote error={list.error} />
      {list.loading && !list.data && <Loading />}
      {list.data && (
        <DataList
          label="Gaps"
          columns={[{ label: 'Gap', width: 'minmax(0, 1fr)' }, { label: 'Severity', width: '120px' }, { label: 'Status', width: '140px', end: true }]}
          rows={list.data.items}
          rowKey={(g) => g.id}
          selected={params.get('open')}
          onOpen={(g) => set('open', g.id)}
          cells={(g) => [
            <RowMain lead={<IconTile icon={g.category === 'FUNCTIONAL' ? 'cross' : 'gaps'} tone={stateOf('severity', g.severity).tone} />}
                     title={g.title} meta={`${g.feature.business_capability} · ${DIMENSION_LABEL[g.category]}`} />,
            <Pill kind="severity" value={g.severity} />,
            <Pill kind="gap" value={g.status} />,
          ]}
          empty={<Empty icon="gaps" title="No gaps match the selected filters" />}
          footer={list.data.total > LIMIT && (
            <>
              <span>Showing {(page - 1) * LIMIT + 1}&ndash;{Math.min(page * LIMIT, list.data.total)} of {list.data.total}</span>
              <Pager page={page} total={list.data.total} limit={LIMIT} onPage={setPage} />
            </>
          )}
        />
      )}
      <GapDrawer id={params.get('open')} onClose={() => set('open', null)} onChanged={() => { list.reload(); refresh(); }} />
    </div>
  );
}

function GapDrawer({ id, onClose, onChanged }: { id: string | null; onClose: () => void; onChanged: () => void }) {
  const [g, setG] = useState<GapDetail>();
  const [error, setError] = useState<string>();
  useEffect(() => {
    setG(undefined); setError(undefined);
    if (id) api.gap(id).then(setG).catch((e) => setError(e.message));
  }, [id]);
  const setStatus = async (s: string) => {
    if (!id) return;
    try { setG(await api.updateGap(id, s)); onChanged(); } catch (e) { setError((e as Error).message); }
  };
  return (
    <Drawer open={!!id} onClose={onClose} wide title={g?.title ?? 'Gap'}
            subtitle={g && <>
              <Pill kind="gap" value={g.status} />
              <Pill kind="severity" value={g.severity} />
              <Tag>{DIMENSION_LABEL[g.category]}</Tag>
            </>}
            footer={g && (
              <label className="field inline"><span>Gap status</span>
                <select value={g.status} onChange={(e) => setStatus(e.target.value)}>
                  {Object.entries(GAP_STATUS_LABEL).map(([k, l]) => <option key={k} value={k}>{l}</option>)}
                </select>
              </label>
            )}>
      {error && <div className="note error">{error}</div>}
      {!g && !error && <Loading />}
      {g && (
        <div className="stack">
          <div className="row-wrap">
            <Pill kind="status" value={g.feature.status} />
            <Link className="link" to={`../features/layers?open=${g.mapping_id}`}>Mapping: {g.feature.name}</Link>
          </div>
          <p>{g.description}</p>
          <div className="two-sides">
            <DrawerSection title="Business impact" icon="coin"><p className="small">{g.business_impact}</p></DrawerSection>
            <DrawerSection title="Technical impact" icon="setup"><p className="small">{g.technical_impact}</p></DrawerSection>
          </div>
          <DrawerSection title="Recommended actions" icon="backlog" bare>
            {g.recommendation_items.map((r) => (
              <article key={r.id} className="rec-card">
                <div className="row-between"><strong>{r.title}</strong><span className="row-wrap"><Tag>{r.priority}</Tag><Pill kind="rec" value={r.status} /></span></div>
                <p className="small">{r.description}</p>
                <h4>Acceptance criteria</h4>
                <ul className="small">{r.acceptance_criteria.map((a) => <li key={a}>{a}</li>)}</ul>
                {r.suggested_tests.length > 0 && <><h4>Verification tests</h4>
                  <ul className="small">{r.suggested_tests.map((a) => <li key={a}>{a}</li>)}</ul></>}
                {r.dependencies.length > 0 && <><h4>Dependencies</h4>
                  <ul className="small">{r.dependencies.map((a) => <li key={a}>{a}</li>)}</ul></>}
              </article>
            ))}
          </DrawerSection>
          <DrawerSection title="Evidence in application B" icon={<SideMark side="B" />} bare>
            <EvidenceList items={g.evidence_refs} boxed />
          </DrawerSection>
        </div>
      )}
    </Drawer>
  );
}
