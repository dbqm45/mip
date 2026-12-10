import { api, UiJourneys } from '../api';
import { useAsync } from '../hooks';
import { DataList, ErrorNote, Loading, RowMain, Tag } from './ui';

const plural = (n: number, one: string, many = `${one}s`) => `${n} ${n === 1 ? one : many}`;
const way = (journey: string[]) => journey.join(' → ');

const VERDICT: Record<UiJourneys['compare'][number]['verdict'], { label: string; tone: 'ok' | 'wa' | 'neu' }> = {
  REACHED: { label: 'A leads to it', tone: 'ok' },
  NOT_REACHED: { label: 'No screen of A leads to it', tone: 'wa' },
  NO_COUNTERPART: { label: 'Nothing in A does it', tone: 'neu' },
};

/**
 * What a user can reach in the interface of B, and whether the interface of A leads to what the mapping says is the same, in how
 * many clicks. Screens are not compared, and neither is how they look: only where a user can get to.
 */
export function Journeys({ projectId }: { projectId: string }) {
  const j = useAsync(() => api.uiJourneys(projectId), [projectId]);
  if (j.loading && !j.data) return <Loading />;
  if (!j.data) return <ErrorNote error={j.error} />;
  const d = j.data;
  return (
    <div className="stack">
      {[...d.source.say, ...d.target.say].map((t) => <p key={t} className="note inline">{t}</p>)}
      {[...d.source.stack.map((t) => `B: ${t}`), ...d.target.stack.map((t) => `A: ${t}`)].map((t) => <p key={t} className="small muted">{t}</p>)}
      {d.compare.length > 0 && (
        <DataList
          label="What a user reaches in B and whether A leads to it"
          columns={[{ width: 'minmax(0, 1fr)' }, { width: 'minmax(0, 1.4fr)' }]}
          rows={d.compare}
          rowKey={(c) => c.feature_key}
          cells={(c) => [
            <RowMain title={c.feature} meta={<Tag tone={VERDICT[c.verdict].tone}>{VERDICT[c.verdict].label}</Tag>} />,
            <span className="small">
              <span className="muted">In B, {plural(c.source_steps, 'click')}: </span><span className="mono">{way(c.source_journey)}</span>
              <br />
              {c.target_journey
                ? <><span className="muted">In A, {plural(c.target_steps ?? 0, 'click')}: </span><span className="mono">{way(c.target_journey)}</span></>
                : <span className="muted">{c.verdict === 'NO_COUNTERPART' ? 'Nothing in A does it.' : `In A: no screen leads to ${c.targets.join(', ')}.`}</span>}
            </span>,
          ]}
        />
      )}
    </div>
  );
}
