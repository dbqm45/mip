import { useEffect, useMemo, useRef, useState } from 'react';
import { Link } from 'react-router-dom';
import { api, QueueItem } from '../api';
import { useAsync, useShortcuts } from '../hooks';
import { AnalysisContext, Drawer, Empty, ErrorNote, Loading, PageHeader, Pill, Section, Tag } from '../components/ui';
import { RequirementPanel } from '../components/RequirementPanel';
import { pct, TERMS } from '../labels';
import { pageTitle, useProject } from './ProjectLayout';

/** What needs a person, riskiest first. Confidence only orders the list; every outcome is a person's decision. */

const keyOf = (i: QueueItem) => `${i.kind}:${i.requirement_id ?? i.mapping_id}`;
const MAIN_KINDS = ['mapping', 'approve'];

export function QueuePage() {
  const { projectId, dashboard, refresh } = useProject();
  const queue = useAsync(() => api.decisionQueue(projectId), [projectId, dashboard?.latest_analysis?.id]);
  const items = queue.data?.items ?? [];
  const [selected, setSelected] = useState<string>();
  const lastIndex = useRef(0);

  // The drawer stays open after a decision: the item disappears, so move on to the next one at the same position.
  useEffect(() => {
    if (!selected || items.some((i) => keyOf(i) === selected)) return;
    setSelected(items.length ? keyOf(items[Math.min(lastIndex.current, items.length - 1)]) : undefined);
  }, [items, selected]);

  const current = items.find((i) => keyOf(i) === selected);
  // j and k: the next and the previous item of the queue, in the order it is shown (the first one when none is open)
  const move = (step: 1 | -1) => {
    const order = [...main, ...rest].flatMap(([, g]) => g.items);
    if (!order.length) return;
    const at = current ? order.indexOf(current) : -1;
    const next = order[Math.max(0, Math.min(order.length - 1, at + step))];
    lastIndex.current = items.indexOf(next);
    setSelected(keyOf(next));
  };
  useShortcuts({ j: () => move(1), k: () => move(-1) }, items.length > 0);
  const groups = useMemo(() => {
    const g = new Map<string, { label: string; items: QueueItem[] }>();
    items.forEach((i) => { const e = g.get(i.kind) ?? { label: i.label, items: [] }; e.items.push(i); g.set(i.kind, e); });
    return g;
  }, [items]);
  // the two big work lists sit side by side; the rarer groups form a strip above them
  const main = MAIN_KINDS.flatMap((k) => (groups.has(k) ? [[k, groups.get(k)!] as const] : []));
  const rest = [...groups.entries()].filter(([k]) => !MAIN_KINDS.includes(k));
  const q = queue.data;

  const group = ([kind, g]: readonly [string, { label: string; items: QueueItem[] }]) => (
    <Section key={kind} className="queue-col" id={`q-${kind}`} title={g.label} count={g.items.length}>
      <ul>
        {g.items.map((i) => (
          <li key={keyOf(i)}>
            <button className={`queue-item sel-card${selected === keyOf(i) ? ' is-selected' : ''}`} aria-pressed={selected === keyOf(i)}
                    aria-haspopup="dialog" onClick={() => pick(i)}>
              <strong>{i.feature}</strong>
              <span className="small muted">{i.capability ?? TERMS.noArea}</span>
              <span className="row-wrap">
                {i.outcome && <Pill kind="outcome" value={i.outcome} />}
                {i.open_gaps > 0 && <span className="count neu">{i.open_gaps} {i.open_gaps === 1 ? 'gap' : 'gaps'}</span>}
              </span>
            </button>
          </li>
        ))}
      </ul>
    </Section>
  );

  const pick = (i: QueueItem) => { lastIndex.current = items.indexOf(i); setSelected(keyOf(i)); };
  const changed = () => { queue.reload(); refresh(); };

  return (
    <div className="page">
      <PageHeader
        title={pageTitle('')}
        subtitle="What needs you, riskiest first. The tool proposes; every outcome is your decision."
        context={q?.analysis_id && q.total > 0 && dashboard?.latest_analysis && (
          <><AnalysisContext analysis={dashboard.latest_analysis} /> &middot; {q.total} to decide</>
        )}
      />

      <ErrorNote error={queue.error} />
      {queue.loading && !q && <Loading />}
      {q && !q.analysis_id && (
        <Empty icon="inbox" title="No analysis yet"><p>Run an analysis on the <Link to={`/p/${projectId}/overview`}>Overview</Link> page to get decisions to make.</p></Empty>
      )}
      {q?.analysis_id && q.total === 0 && (
        <Empty icon="inbox" title="Nothing needs you right now">
          <p>All mappings are reviewed and every requirement is decided or waiting for an analysis. See the <Link to={`/p/${projectId}/assessment`}>assessment</Link> for the full picture.</p>
        </Empty>
      )}

      {q?.analysis_id && q.total > 0 && (
        <>
          {rest.length > 0 && <div className="queue-strip">{rest.map(group)}</div>}
          <div className="queue-main">{main.map(group)}</div>

          <Drawer open={!!current} onClose={() => setSelected(undefined)} title={current?.feature ?? ''}
                  subtitle={current && <>
                    <Pill kind="queue" value={current.kind} label={current.label} />
                    {current.confidence != null && <Tag title="Tool confidence; used for ordering only">Confidence {pct(current.confidence)}</Tag>}
                  </>}>
            {current && (
              <div className="stack">
                <p>{current.reason}</p>
                <div className="row-wrap">
                  {current.mapping_id && <Link className="btn ghost small" to={`/p/${projectId}/mapping?open=${current.mapping_id}`}>Mapping and evidence ›</Link>}
                  <Link className="btn ghost small" to={`/p/${projectId}/compare?q=${encodeURIComponent(current.feature_key)}`}>Compare ›</Link>
                </div>
                {current.requirement_id && <RequirementPanel key={current.requirement_id} requirementId={current.requirement_id} onChanged={changed} />}
                {!current.requirement_id && <p className="muted small">Decide on the mapping page; the requirement appears after the next analysis.</p>}
              </div>
            )}
          </Drawer>
        </>
      )}
    </div>
  );
}
