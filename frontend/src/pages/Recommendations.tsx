import { useState } from 'react';
import { Link } from 'react-router-dom';
import { api, RecommendationCtx } from '../api';
import { useAsync, useUrlFilters } from '../hooks';
import {
  DataList, Drawer, DrawerSection, Empty, ErrorNote, ExportButton, FilterBar, Loading, PageHeader, Pager, Pill, RowMain, Select, Tag,
} from '../components/ui';
import { DIMENSION_LABEL, REC_STATUS_LABEL, stateOf } from '../labels';
import { pageTitle, useProject } from './ProjectLayout';

const LIMIT = 50;

export function RecommendationsPage() {
  const { projectId, dashboard } = useProject();
  const [page, setPage] = useState(1);
  const { params, get, set } = useUrlFilters({}, () => setPage(1));
  const priority = get('priority');
  const category = get('category');
  const status = get('status');
  const openId = params.get('open');
  const list = useAsync(
    () => api.recommendations(projectId, { priority: priority || undefined, category: category || undefined, status: status || undefined, page, limit: LIMIT }),
    [projectId, priority, category, status, page, dashboard?.latest_analysis?.id],
  );
  const open = list.data?.items.find((r) => r.id === openId);
  return (
    <div className="page">
      <PageHeader
        title={pageTitle('backlog')}
        subtitle="Tasks generated from gaps, with acceptance criteria and dependencies. Approve them, assign them and track progress."
        actions={<div className="row-wrap">
            <ExportButton format="CSV" href={api.exportUrl(projectId, 'csv')} />
            <ExportButton format="JSON" href={api.exportUrl(projectId, 'json')} />
          </div>}
      />
      <FilterBar
        status={<Select label="Status" value={status} onChange={(v) => set('status', v)}
                        options={[['', 'All'], ...Object.entries(REC_STATUS_LABEL)]} />}
        level={<Select label="Priority" value={priority} onChange={(v) => set('priority', v)}
                       options={[['', 'All'], ['P1', 'P1'], ['P2', 'P2'], ['P3', 'P3']]} />}
        category={<Select label="Category" value={category} onChange={(v) => set('category', v)}
                          options={[['', 'All'], ...Object.entries(DIMENSION_LABEL)]} />}
        count={list.data && `${list.data.total} ${list.data.total === 1 ? 'task' : 'tasks'}`}
      />
      <ErrorNote error={list.error} />
      {list.loading && !list.data && <Loading />}
      {list.data && (
        <DataList
          label="Backlog tasks"
          columns={[
            { label: 'Priority', width: '64px' },
            { label: 'Task', width: 'minmax(0, 1fr)' },
            { label: 'Severity', width: '120px' },
            { label: 'Assignee', width: '160px' },
            { label: 'Status', width: '140px', end: true },
          ]}
          rows={list.data.items}
          rowKey={(r) => r.id}
          selected={openId}
          onOpen={(r) => set('open', r.id)}
          cells={(r) => [
            <Tag tone={stateOf('priority', r.priority).tone}>{r.priority}</Tag>,
            <RowMain title={r.title} meta={`${r.feature.business_capability} · ${DIMENSION_LABEL[r.gap_category]}`} />,
            <Pill kind="severity" value={r.gap_severity} />,
            r.assignee ? <span>{r.assignee}</span> : <span className="muted">unassigned</span>,
            <Pill kind="rec" value={r.status} />,
          ]}
          empty={<Empty icon="backlog" title="The backlog is empty for the selected filters" />}
          footer={list.data.total > LIMIT && (
            <>
              <span>Showing {(page - 1) * LIMIT + 1}&ndash;{Math.min(page * LIMIT, list.data.total)} of {list.data.total}</span>
              <Pager page={page} total={list.data.total} limit={LIMIT} onPage={setPage} />
            </>
          )}
        />
      )}
      <TaskDrawer r={open} onClose={() => set('open', null)} onChanged={list.reload} />
    </div>
  );
}

/** A backlog task: what to do and how to check it; status, priority and assignee are changed here. */
function TaskDrawer({ r, onClose, onChanged }: { r?: RecommendationCtx; onClose: () => void; onChanged: () => void }) {
  const [error, setError] = useState<string>();
  const patch = async (b: Partial<{ status: string; assignee: string; ticket: string; priority: string }>) => {
    if (!r) return;
    try { await api.updateRecommendation(r.id, b); setError(undefined); onChanged(); }
    catch (e) { setError((e as Error).message); }
  };
  return (
    <Drawer open={!!r} onClose={onClose} wide title={r?.title ?? 'Task'}
            subtitle={r && <>
              <Pill kind="rec" value={r.status} />
              <Tag tone={stateOf('priority', r.priority).tone}>{r.priority}</Tag>
              <Pill kind="severity" value={r.gap_severity} />
              <Tag>{DIMENSION_LABEL[r.gap_category]}</Tag>
            </>}
            footer={r && (
              <label className="field inline"><span>Task status</span>
                <select value={r.status} onChange={(e) => patch({ status: e.target.value })}>
                  {Object.entries(REC_STATUS_LABEL).map(([k, l]) => <option key={k} value={k}>{l}</option>)}
                </select>
              </label>
            )}>
      {r && (
        <div className="stack">
          {error && <div className="note error">{error}</div>}
          <div className="row-wrap">
            <span className="small muted">{r.feature.business_capability}</span>
            <Link className="link" to={`../gaps?open=${r.gap_id}`}>Open the gap &rsaquo;</Link>
          </div>
          <p>{r.description}</p>
          <DrawerSection title="Assignment" icon="setup">
            <div className="row-wrap">
              <label className="field inline"><span>Priority</span>
                <select value={r.priority} onChange={(e) => patch({ priority: e.target.value })}>
                  <option>P1</option><option>P2</option><option>P3</option>
                </select>
              </label>
              <label className="field inline"><span>Assignee</span>
                <input key={r.id} defaultValue={r.assignee ?? ''} placeholder="unassigned"
                       onBlur={(e) => e.target.value !== (r.assignee ?? '') && patch({ assignee: e.target.value })} />
              </label>
              <label className="field inline"><span>Epic or ticket</span>
                <input key={`t${r.id}`} defaultValue={r.ticket ?? ''} placeholder="for example EBO-123"
                       onBlur={(e) => e.target.value !== (r.ticket ?? '') && patch({ ticket: e.target.value })} />
              </label>
            </div>
          </DrawerSection>
          <DrawerSection title="Acceptance criteria" icon="check">
            <ul className="small">{r.acceptance_criteria.map((a) => <li key={a}>{a}</li>)}</ul>
          </DrawerSection>
          <DrawerSection title="Tests" icon="verification">
            {r.suggested_tests.length ? <ul className="small">{r.suggested_tests.map((a) => <li key={a}>{a}</li>)}</ul> : <p className="small muted">none</p>}
          </DrawerSection>
          <DrawerSection title="Dependencies" icon="mapping">
            {r.dependencies.length ? <ul className="small">{r.dependencies.map((a) => <li key={a}>{a}</li>)}</ul> : <p className="small muted">none</p>}
          </DrawerSection>
        </div>
      )}
    </Drawer>
  );
}
