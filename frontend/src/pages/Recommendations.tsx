import { useState } from 'react';
import { Link } from 'react-router-dom';
import { api, RecommendationCtx } from '../api';
import { useAsync, useUrlFilters } from '../hooks';
import { Drawer, DrawerSection, Empty, ErrorNote, ExportButton, Loading, PageHeader, Pill, Segmented, Tag } from '../components/ui';
import { Icon } from '../components/icons';
import { LAYER_LABEL, REC_STATUS_LABEL, SEVERITY_ORDER, stateOf, TERMS } from '../labels';
import { pageTitle, useProject } from './ProjectLayout';

/**
 * The migration backlog: the work that closes the gaps, one item per gap, in three columns by priority. An item opens
 * in a panel where its status, priority, owner and ticket are set.
 */

const PRIORITIES = ['P1', 'P2', 'P3'] as const;
const STATUSES = Object.keys(REC_STATUS_LABEL);

export function RecommendationsPage() {
  const { projectId, dashboard } = useProject();
  const { params, get, set } = useUrlFilters();
  const status = get('status');
  const list = useAsync(() => api.allRecommendations(projectId), [projectId, dashboard?.latest_analysis?.id]);
  const all = list.data?.items ?? [];
  const shown = all.filter((r) => !status || r.status === status);
  const open = all.find((r) => r.id === params.get('open'));
  const count = (s: string) => all.filter((r) => r.status === s).length;
  const noOwner = all.filter((r) => !r.assignee && !['DONE', 'REJECTED'].includes(r.status)).length;

  return (
    <div className="page">
      <PageHeader
        title={pageTitle('backlog')}
        subtitle="The work that closes the gaps, most urgent first. One item per gap."
        actions={<div className="row-wrap">
            <ExportButton format="CSV" href={api.exportUrl(projectId, 'csv')} />
            <ExportButton format="JSON" href={api.exportUrl(projectId, 'json')} />
          </div>}
      />
      <ErrorNote error={list.error} />
      {list.loading && !list.data && <Loading />}
      {list.data && all.length === 0 && (
        <Empty icon="backlog" title="The backlog is empty"><p>Each gap the analysis finds gets an item here, with what to do and how to check it.</p></Empty>
      )}
      {all.length > 0 && (
        <>
          <div className="toolbar">
            <Segmented label="Status" value={status} onChange={(v) => set('status', v || null)}
                       options={[{ value: '', label: 'All', count: all.length },
                                 ...STATUSES.filter((s) => count(s)).map((s) => ({ value: s, label: REC_STATUS_LABEL[s], count: count(s) }))]} />
            {noOwner > 0 && <span className="small muted toolbar-end"><strong className="ink">{noOwner}</strong> {noOwner === 1 ? 'item has' : 'items have'} no owner yet</span>}
          </div>
          <div className="board">
            {PRIORITIES.map((p) => {
              const items = shown.filter((r) => r.priority === p);
              const sev = SEVERITY_ORDER.filter((s) => items.some((r) => r.gap_severity === s)).map((s) => stateOf('severity', s).label.toLowerCase());
              return (
                <section key={p} className="board-col" aria-labelledby={`col-${p}`}>
                  <div className="board-col-head">
                    <h2 id={`col-${p}`}>{p}</h2>
                    <span>{items.length} {items.length === 1 ? 'item' : 'items'}{sev.length > 0 && ` · closes ${sev.join(' and ')} gaps`}</span>
                  </div>
                  {items.length === 0 && <p className="small muted board-none">Nothing here.</p>}
                  {items.map((r) => (
                    <button key={r.id} type="button" className={`board-card${open?.id === r.id ? ' is-selected' : ''}`} onClick={() => set('open', r.id)} aria-haspopup="dialog">
                      <strong>{r.title}</strong>
                      <span className="board-card-foot">
                        <Pill kind="rec" value={r.status} />
                        <span className={`owner${r.assignee ? '' : ' muted'}`}><Icon name="user" size={14} />{r.assignee || 'No owner'}</span>
                      </span>
                    </button>
                  ))}
                </section>
              );
            })}
          </div>
        </>
      )}
      <TaskPanel r={open} onClose={() => set('open', null)} onChanged={list.reload} />
    </div>
  );
}

/** A backlog item: what to do and how to check it; its status, priority, owner and ticket are set here. */
function TaskPanel({ r, onClose, onChanged }: { r?: RecommendationCtx; onClose: () => void; onChanged: () => void }) {
  const { projectId } = useProject();
  const [error, setError] = useState<Error>();
  const patch = async (b: Partial<{ status: string; assignee: string; ticket: string; priority: string }>) => {
    if (!r) return;
    try { await api.updateRecommendation(r.id, b); setError(undefined); onChanged(); }
    catch (e) { setError(e as Error); }
  };
  return (
    <Drawer open={!!r} onClose={onClose} wide title={r?.title ?? 'Item'}
            subtitle={r && <>
              <span className="tag is-ink">{r.priority}</span>
              <Pill kind="severity" value={r.gap_severity} />
              <Tag>{LAYER_LABEL[r.gap_category] ?? r.gap_category}</Tag>
              <Pill kind="rec" value={r.status} />
              <span className="small muted">
                {r.feature.name} · {r.feature.business_capability ?? TERMS.noDomain} · <Link className="link" to={`/p/${projectId}/gaps?open=${r.gap_id}`}>Open the gap</Link>
              </span>
            </>}>
      {r && (
        <div className="stack">
          <ErrorNote error={error} />
          {r.description && <p className="lead">{r.description}</p>}
          <DrawerSection title="Status" bare>
            <Segmented label="Status" value={r.status} onChange={(v) => void patch({ status: v })}
                       options={STATUSES.map((s) => ({ value: s, label: REC_STATUS_LABEL[s] }))} />
          </DrawerSection>
          <DrawerSection title="Assignment" bare>
            <div className="field-row">
              <span className="field-label">Priority</span>
              <Segmented label="Priority" value={r.priority} onChange={(v) => void patch({ priority: v })}
                         options={PRIORITIES.map((p) => ({ value: p, label: p }))} />
            </div>
            <div className="field-grid">
              <label className="field"><span>Assignee</span>
                <input key={r.id} defaultValue={r.assignee ?? ''} placeholder="Nobody yet"
                       onBlur={(e) => e.target.value !== (r.assignee ?? '') && void patch({ assignee: e.target.value })} />
              </label>
              <label className="field"><span>Epic or ticket</span>
                <input key={`t${r.id}`} defaultValue={r.ticket ?? ''} placeholder="Link or key"
                       onBlur={(e) => e.target.value !== (r.ticket ?? '') && void patch({ ticket: e.target.value })} />
              </label>
            </div>
          </DrawerSection>
          <DrawerSection title="Acceptance criteria" bare>
            {r.acceptance_criteria.length ? <ul className="checklist">{r.acceptance_criteria.map((a) => <li key={a}>{a}</li>)}</ul> : <p className="small muted">None</p>}
          </DrawerSection>
          <DrawerSection title="Tests" bare>
            {r.suggested_tests.length ? <ul className="checklist">{r.suggested_tests.map((a) => <li key={a}>{a}</li>)}</ul> : <p className="small muted">None</p>}
          </DrawerSection>
          <DrawerSection title="Dependencies" bare>
            <p className="small muted">{r.dependencies.length ? r.dependencies.join(', ') : 'None'}</p>
          </DrawerSection>
        </div>
      )}
    </Drawer>
  );
}
