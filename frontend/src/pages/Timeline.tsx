import { Link } from 'react-router-dom';
import { api, TimelineEvent } from '../api';
import { useAsync, useUrlFilters } from '../hooks';
import { Empty, ErrorNote, FilterBar, Loading, PageHeader, Pill, SearchField, TimelineCards, TimelineEntry } from '../components/ui';
import { stateOf } from '../labels';
import { pageTitle, useProject } from './ProjectLayout';

/** Migration timeline: what happened to this migration, newest first, narrowed by the kind of event. */

/** the word of each kind of event in the filter; its label, tone and icon are STATES.event */
const FILTER: Record<TimelineEvent['kind'], string> = {
  analysis: 'Analyses', decision: 'Decisions', attestation: 'Readiness', change: 'Repositories',
};
const KINDS = Object.keys(FILTER) as TimelineEvent['kind'][];

/** One event as a card. A decision shows what was decided, with the decision as its state. */
function entryOf(e: TimelineEvent, i: number, projectId: string): TimelineEntry {
  const k = stateOf('event', e.kind);
  const subtitle = `${k.label}${e.actor ? ` · ${e.actor}` : ''}`;
  if (e.kind === 'decision' && e.decision) {
    const s = stateOf('decision', e.decision);
    return {
      id: i, at: e.at, tone: s.tone, icon: s.icon, title: e.subject || e.title, subtitle,
      extra: <><span><Pill kind="decision" value={e.decision} /></span>{e.comment && <p className="small">{e.comment}</p>}</>,
    };
  }
  return {
    id: i, at: e.at, tone: k.tone, icon: k.icon, title: e.title, subtitle, detail: e.detail,
    extra: e.kind === 'change' && e.analysis_id
      ? <p className="small muted">Taken into account by <Link to={`/p/${projectId}/history/runs`}>an analysis</Link>.</p>
      : undefined,
  };
}

export function TimelinePage() {
  const { projectId, dashboard } = useProject();
  const data = useAsync(() => api.timeline(projectId, 200), [projectId, dashboard?.latest_analysis?.id]);
  const { get, set } = useUrlFilters();
  const kind = get('kind');
  const q = get('q').toLowerCase();
  const events = data.data ?? [];
  const shown = events.filter((e) => (!kind || e.kind === kind)
    && (!q || [e.title, e.detail, e.actor, e.subject, e.comment].some((x) => x?.toLowerCase().includes(q))));

  return (
    <div className="page">
      <PageHeader
        title={pageTitle('history')}
        subtitle="What happened to this migration: analyses, decisions, readiness statements and pushes to the repositories."
      />
      {events.length > 0 && (
        <FilterBar
          search={<SearchField value={get('q')} onChange={(v) => set('q', v)} placeholder="Search events" />}
          toggles={(
            <div className="segmented" role="group" aria-label="Kind of event">
              {[['', 'All'] as const, ...KINDS.map((k) => [k, FILTER[k]] as const)].map(([v, label]) => (
                <button key={v} type="button" aria-pressed={kind === v} className={kind === v ? 'on' : ''} onClick={() => set('kind', v)}>
                  {label}
                </button>
              ))}
            </div>
          )}
          count={`${shown.length} ${shown.length === 1 ? 'event' : 'events'}`}
        />
      )}
      <ErrorNote error={data.error} />
      {data.loading && !data.data && <Loading />}
      {data.data && events.length === 0 && <Empty icon="timeline" title="Nothing has happened yet"><p>Run an analysis to start the timeline.</p></Empty>}
      {events.length > 0 && shown.length === 0 && <Empty icon="timeline" title="No events match"><p>Change or clear the filters.</p></Empty>}
      {shown.length > 0 && (
        <section className="panel tl-panel">
          <TimelineCards entries={shown.map((e, i) => entryOf(e, i, projectId))} />
        </section>
      )}
    </div>
  );
}
