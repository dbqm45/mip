import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { api, GapDetail, MappingDetail } from '../api';
import { useAsync, useUrlFilters } from '../hooks';
import {
  CountKey, Drawer, DrawerSection, Empty, ErrorNote, EvidenceList, Loading, PageHeader, Pager, PairRow, Pill, Segmented, Select, StateDot,
  StatusBar, Tag,
} from '../components/ui';
import { Icon } from '../components/icons';
import { GAP_STATUS_LABEL, gapTitle, LAYER_LABEL, plain, SEVERITY_ORDER, stateOf, TERMS } from '../labels';
import { pageTitle, useProject } from './ProjectLayout';

/**
 * What A still lacks compared with B: how many by severity and by layer, then one row per gap, with the feature of B
 * it is about. A gap opens in a panel: what is missing, why it matters, where it shows and the work that closes it.
 */

const LIMIT = 100;
const OPEN = 'OPEN,IN_PROGRESS';

export function GapsPage() {
  const { projectId, dashboard, refresh } = useProject();
  const [page, setPage] = useState(1);
  const { params, get: f, set } = useUrlFilters({ status: OPEN }, () => setPage(1));
  const status = f('status');
  const list = useAsync(
    () => api.gaps(projectId, { category: f('layer') || undefined, severity: f('severity') || undefined,
      status: status || undefined, feature_id: f('feature') || undefined, page, limit: LIMIT }),
    [projectId, f('layer'), f('severity'), status, f('feature'), page, dashboard?.latest_analysis?.id],
  );
  const sev = dashboard?.gaps_by_severity ?? {};
  const layers = Object.entries(dashboard?.gaps_by_category ?? {}).sort((a, b) => b[1] - a[1]);
  const open = Object.values(sev).reduce((a, b) => a + b, 0);
  const serious = (sev.CRITICAL ?? 0) + (sev.HIGH ?? 0);
  // the counts on the tabs are of the open gaps: shown only while the list shows those
  const counted = status === OPEN && !f('layer') && !f('feature');

  return (
    <div className="page">
      <PageHeader
        title={pageTitle('gaps')}
        subtitle={dashboard?.latest_analysis
          ? `What A still lacks compared with B. ${open} open, ${serious} of them critical or high.`
          : 'What A still lacks compared with B, once an analysis has run.'}
        actions={<Link className="btn" to={`/p/${projectId}/backlog`}>Open the backlog<Icon name="forward" size={16} /></Link>}
      />

      {open > 0 && (
        <section className="panel gaps-summary" aria-label="Open gaps">
          <div>
            <h2 className="gaps-summary-h">By severity</h2>
            <StatusBar kind="severity" dist={sev} order={SEVERITY_ORDER} label="Open gaps by severity" />
            <CountKey kind="severity" dist={sev} order={SEVERITY_ORDER} />
          </div>
          <div>
            <h2 className="gaps-summary-h">By layer</h2>
            <div className="chips" role="group" aria-label="Show the gaps of one layer">
              {layers.map(([k, n]) => (
                <button key={k} type="button" className="chip" aria-pressed={f('layer') === k} onClick={() => set('layer', f('layer') === k ? null : k)}>
                  {LAYER_LABEL[k] ?? k}<strong>{n}</strong>
                </button>
              ))}
            </div>
          </div>
        </section>
      )}

      <div className="toolbar">
        <Segmented label="Severity" value={f('severity')} onChange={(v) => set('severity', v || null)}
                   options={[{ value: '', label: 'All', count: counted ? open : undefined },
                             ...SEVERITY_ORDER.map((s) => ({ value: s, label: stateOf('severity', s).label, count: counted ? sev[s] ?? 0 : undefined }))]} />
        <Select label="Status" value={status} onChange={(v) => set('status', v)}
                options={[[OPEN, 'Open and in progress'], ['', 'All'], ...Object.entries(GAP_STATUS_LABEL)]} />
        {(f('layer') || f('feature')) && (
          <button type="button" className="btn ghost small" onClick={() => { set('layer', null); set('feature', null); }}>
            <Icon name="close" size={14} />{f('layer') ? `Only ${LAYER_LABEL[f('layer')] ?? f('layer')}` : 'Only one feature'}
          </button>
        )}
        {list.data && <span className="small muted toolbar-end">{list.data.total} {list.data.total === 1 ? 'gap' : 'gaps'}</span>}
      </div>

      <ErrorNote error={list.error} />
      {list.loading && !list.data && <Loading />}
      {list.data && (list.data.items.length === 0
        ? <Empty icon="gaps" title={open || status !== OPEN ? 'No gap matches' : 'No open gaps'}>
            {open || status !== OPEN ? <p>Change the tabs or the status above.</p> : <p>A lacks nothing the analysis can see. Gaps appear here after an analysis.</p>}
          </Empty>
        : (
          <div className="panel table-panel">
            <table className="table">
              <thead>
                <tr><th>Gap</th><th>Feature in B</th><th>Layer</th><th>Severity</th><th>Status</th></tr>
              </thead>
              <tbody>
                {list.data.items.map((g) => (
                  <tr key={g.id} className={params.get('open') === g.id ? 'is-selected' : undefined}>
                    <td><button type="button" className="link-cell" onClick={() => set('open', g.id)} aria-haspopup="dialog"><strong>{gapTitle(g.title)}</strong></button></td>
                    <td><span className="cell-dot"><StateDot kind="status" value={g.feature.status} /><span className="ellipsis">{g.feature.name}</span></span></td>
                    <td className="muted">{LAYER_LABEL[g.category] ?? g.category}</td>
                    <td><Pill kind="severity" value={g.severity} /></td>
                    <td>{g.status === 'OPEN' ? <span className="muted">Open</span> : <Pill kind="gap" value={g.status} />}</td>
                  </tr>
                ))}
              </tbody>
            </table>
            {list.data.total > LIMIT && (
              <div className="table-foot">
                <span>Showing {(page - 1) * LIMIT + 1}&ndash;{Math.min(page * LIMIT, list.data.total)} of {list.data.total}</span>
                <Pager page={page} total={list.data.total} limit={LIMIT} onPage={setPage} />
              </div>
            )}
          </div>
        ))}
      <GapPanel id={params.get('open')} onClose={() => set('open', null)} onChanged={() => { list.reload(); refresh(); }} />
    </div>
  );
}

/** A gap: what is missing and why it matters, where it shows (the pair), the work that closes it, and its status. */
export function GapPanel({ id, onClose, onChanged }: { id: string | null; onClose: () => void; onChanged: () => void }) {
  const { projectId } = useProject();
  const [g, setG] = useState<GapDetail>();
  const [pair, setPair] = useState<MappingDetail>();
  const [error, setError] = useState<Error>();
  useEffect(() => {
    setG(undefined); setPair(undefined); setError(undefined);
    if (!id) return;
    api.gap(id).then((d) => { setG(d); return api.mapping(d.mapping_id).then(setPair); }).catch(setError);
  }, [id]);
  const setStatus = async (s: string) => {
    if (!id) return;
    try { setG(await api.updateGap(id, s)); onChanged(); } catch (e) { setError(e as Error); }
  };
  const [lead, ...more] = plain(g?.description).split('\n\n');
  const a = pair && pair.relation_type !== 'NO_EQUIVALENT' ? pair.candidates : [];
  return (
    <Drawer open={!!id} onClose={onClose} wide title={g ? gapTitle(g.title) : 'Gap'}
            subtitle={g && <>
              <Pill kind="severity" value={g.severity} />
              <Tag>{LAYER_LABEL[g.category] ?? g.category}</Tag>
              <Pill kind="gap" value={g.status} />
              <span className="small muted">{g.feature.name} · {g.feature.business_capability ?? TERMS.noDomain}</span>
            </>}
            footer={g && <>
              {g.recommendation_items[0] && <Link className="btn primary" to={`/p/${projectId}/backlog?open=${g.recommendation_items[0].id}`}>Open in backlog<Icon name="forward" size={16} /></Link>}
              <Link className="btn" to={`/p/${projectId}/features?open=${g.mapping_id}`}>Open the feature</Link>
              <span className="grow" />
              <Select label="Gap status" value={g.status} onChange={setStatus} options={Object.entries(GAP_STATUS_LABEL)} />
            </>}>
      <ErrorNote error={error} />
      {!g && !error && <Loading />}
      {g && (
        <div className="stack">
          <div>
            {lead && <p className="lead">{lead}</p>}
            {(g.business_impact || g.technical_impact) && (
              <div className="fact-tiles">
                {g.business_impact && <div><span>For the business</span><strong>{plain(g.business_impact)}</strong></div>}
                {g.technical_impact && <div><span>For the team</span><strong>{plain(g.technical_impact)}</strong></div>}
              </div>
            )}
          </div>
          {pair && (
            <DrawerSection title="Where it shows" bare>
              <PairRow status={pair.source_feature.status} b={{ name: pair.source_feature.name, sub: pair.source_feature.key }}
                       a={a.length ? { name: a.map((c) => c.feature.name).join(', '), sub: a[0].feature.key } : undefined} />
            </DrawerSection>
          )}
          {g.recommendation_items.length > 0 && (
            <DrawerSection title="Work that closes it" bare>
              {g.recommendation_items.map((r) => (
                <article key={r.id} className="work-card">
                  <div className="work-card-head">
                    <Link to={`/p/${projectId}/backlog?open=${r.id}`}><strong>{r.title}</strong></Link>
                    <span className="row-wrap"><Tag>{r.priority}</Tag><Pill kind="rec" value={r.status} /></span>
                  </div>
                  <span className="small muted">Owner: {r.assignee || 'none yet'}</span>
                  {r.acceptance_criteria.length + r.suggested_tests.length > 0 && (
                    <>
                      <h4>Done when</h4>
                      <ul className="checklist">{[...r.acceptance_criteria, ...r.suggested_tests].map((x) => <li key={x}>{x}</li>)}</ul>
                    </>
                  )}
                </article>
              ))}
            </DrawerSection>
          )}
          {(g.evidence_refs.length > 0 || more.length > 0) && (
            <details className="fold-box">
              <summary>For the people who know the code</summary>
              {more.map((p, i) => <p key={i} className="small muted">{p}</p>)}
              {g.evidence_refs.length > 0 && <EvidenceList items={g.evidence_refs} boxed />}
            </details>
          )}
        </div>
      )}
    </Drawer>
  );
}
