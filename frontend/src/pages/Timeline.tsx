import { Link } from 'react-router-dom';
import { api, TimelineEvent } from '../api';
import { useAsync, useUrlFilters } from '../hooks';
import { Empty, ErrorNote, Loading, PageHeader, Segmented } from '../components/ui';
import { Icon } from '../components/icons';
import { fmtDate, plain, stateOf } from '../labels';
import { RunAnalysis } from './Overview';
import { pageTitle, useProject } from './ProjectLayout';

/** the word of each kind of event in the tabs; its label, tone and icon are STATES.event */
const TAB: Record<TimelineEvent['kind'], string> = {
  decision: 'Decisions', analysis: 'Analyses', attestation: 'Readiness', change: 'Repositories',
};
const KINDS = Object.keys(TAB) as TimelineEvent['kind'][];

/** Migration timeline: what happened to this migration, newest first, narrowed by the kind of event. */
export function TimelinePage() {
  const { projectId, dashboard } = useProject();
  const data = useAsync(() => api.timeline(projectId, 200), [projectId, dashboard?.latest_analysis?.id]);
  const { get, set } = useUrlFilters();
  const kind = get('kind') as TimelineEvent['kind'] | '';
  const events = data.data ?? [];
  const count = (k: string) => events.filter((e) => e.kind === k).length;
  const shown = events.filter((e) => !kind || e.kind === kind);

  return (
    <div className="page">
      <PageHeader title={pageTitle('history')} actions={<RunAnalysis />} />
      {events.length > 0 && (
        <div>
          <Segmented label="Kind of event" value={kind} onChange={(v) => set('kind', v || null)}
                     options={[
                       { value: '' as const, label: 'Everything', count: events.length },
                       // Readiness statements and pushes only when there are some
                       ...KINDS.filter((k) => k === 'decision' || k === 'analysis' || count(k) > 0 || kind === k)
                         .map((k) => ({ value: k, label: TAB[k], count: count(k) })),
                     ]} />
        </div>
      )}
      <ErrorNote error={data.error} />
      {data.loading && !data.data && <Loading />}
      {data.data && events.length === 0 && <Empty icon="timeline" title="Nothing has happened yet"><p>Run an analysis to start the timeline.</p></Empty>}
      {events.length > 0 && shown.length === 0 && <Empty icon="timeline" title="Nothing of this kind yet"><p>Show everything instead.</p></Empty>}
      {shown.length > 0 && (
        <section className="panel tl-list-panel" aria-label="Events, newest first">
          <ol className="tl-list">
            {shown.map((e, i) => {
              const decided = e.kind === 'decision' && e.decision;
              const st = decided ? stateOf('decision', e.decision!) : stateOf('event', e.kind);
              const text = decided ? e.comment : e.detail;
              return (
                <li key={i}>
                  <span className={`tl-mark${decided ? ` tone-${st.tone}` : ' is-solid'}`} title={st.label}><Icon name={st.icon} size={15} stroke={2.2} /></span>
                  <div className="tl-body">
                    <div className="tl-head">
                      <span><strong>{plain(e.title)}</strong>{decided && e.subject && <span className="muted"> · {e.subject}</span>}</span>
                      <span className="small muted nowrap">{fmtDate(e.at)}</span>
                    </div>
                    {text && <p>{text}</p>}
                    {e.kind === 'change' && e.analysis_id && (
                      <p className="small muted">Taken into account by <Link to={`/p/${projectId}/history/runs`}>an analysis</Link>.</p>
                    )}
                    {e.actor && <span className="tl-actor"><Icon name="user" size={13} />{e.actor}</span>}
                  </div>
                </li>
              );
            })}
          </ol>
        </section>
      )}
    </div>
  );
}
