import { useMemo, useState } from 'react';
import { api, CapabilityRow } from '../api';
import { useAsync, useExpertRole } from '../hooks';
import { Drawer, Empty, ErrorNote, Loading, StateKey, StatusBar, Tag } from './ui';

const plural = (n: number, one: string, many = `${one}s`) => `${n} ${n === 1 ? one : many}`;

type Mode = { id: string; kind: 'rename' | 'merge' } | null;

/** Why the features are in an area, in words: "5 by name, 2 from an accepted mapping, 1 by a person". */
const WHY: [keyof CapabilityRow['membership'], string][] = [['NAME', 'by their name'], ['TABLE', 'from a table'], ['MAPPING', 'through an accepted pair'], ['PERSON', 'by a person']];
const why = (c: CapabilityRow) => WHY.filter(([k]) => c.membership[k]).map(([k, t]) => `${c.membership[k]} ${t}`).join(', ');

/**
 * The areas of the project, as people mean them: an area that the scan split in two (a name in B, another in A) is put together
 * here, and an area gets a better name. The name that is left behind stays as another name of the area, so that a new scan or an
 * imported table that still says it lands in the right area. For a domain expert; everybody may read.
 */
export function Capabilities({ open, projectId, onClose, onChanged }: { open: boolean; projectId: string; onClose: () => void; onChanged: () => void }) {
  const list = useAsync(() => (open ? api.capabilityList(projectId) : Promise.resolve(undefined)), [projectId, open]);
  const expert = useExpertRole();
  const [mode, setMode] = useState<Mode>(null);
  const [name, setName] = useState('');
  const [into, setInto] = useState('');
  const [error, setError] = useState<Error>();
  const [busy, setBusy] = useState(false);
  const items = list.data?.items ?? [];
  // the features of B in each area, by state, for the bar of the area
  const mappings = useAsync(() => (open ? api.allMappings(projectId) : Promise.resolve(undefined)), [projectId, open]);
  const byArea = useMemo(() => {
    const m = new Map<string, Record<string, number>>();
    (mappings.data?.items ?? []).forEach((x) => {
      const area = x.source_feature.business_capability;
      if (!area) return;
      const d = m.get(area) ?? {};
      d[x.source_feature.status] = (d[x.source_feature.status] ?? 0) + 1;
      m.set(area, d);
    });
    return m;
  }, [mappings.data]);
  const all = useMemo(() => {
    const d: Record<string, number> = {};
    byArea.forEach((a) => Object.entries(a).forEach(([k, n]) => { d[k] = (d[k] ?? 0) + n; }));
    return d;
  }, [byArea]);
  const current = items.find((c) => c.id === mode?.id);

  const start = (c: CapabilityRow, kind: 'rename' | 'merge') => {
    setMode({ id: c.id, kind });
    setName(c.name);
    setInto(items.find((o) => o.id !== c.id)?.id ?? '');
    setError(undefined);
  };
  const submit = async () => {
    if (!mode) return;
    setBusy(true);
    setError(undefined);
    try {
      if (mode.kind === 'rename') await api.renameCapability(mode.id, name.trim());
      else await api.mergeCapability(mode.id, into);
      setMode(null);
      list.reload();
      onChanged();
    } catch (e) { setError(e as Error); }
    setBusy(false);
  };

  return (
    <Drawer open={open} onClose={() => { setMode(null); onClose(); }} title="Areas"
            subtitle={<span className="small muted">What the plan groups features by. Put two together when they are the same thing.</span>}>
      <div className="stack">
        <ErrorNote error={list.error} />
        {list.loading && !list.data && <Loading />}
        {list.data && items.length === 0 && <Empty icon="inbox" title="No areas yet"><p>They appear when an analysis is run or a table is imported.</p></Empty>}
        {items.length > 0 && (
          <ul className="area-list" aria-label="Areas of the project">
            {items.map((c) => {
              const dist = byArea.get(c.name) ?? {};
              return (
                <li key={c.id}>
                  <div className="area-list-head">
                    <div className="area-list-name">
                      <strong>{c.name}</strong>
                      {c.aliases.length > 0 && <span className="small muted">Also called: {c.aliases.join(', ')}</span>}
                    </div>
                    <span className="row-wrap">
                      <button className="btn small" disabled={!expert.allowed} title={expert.why} onClick={() => start(c, 'rename')}>Rename</button>
                      <button className="btn small" disabled={!expert.allowed || items.length < 2} title={expert.why} onClick={() => start(c, 'merge')}>Put into…</button>
                    </span>
                  </div>
                  {Object.keys(dist).length > 0 && <StatusBar dist={dist} label={`Features of B in ${c.name}`} />}
                  <p className="small muted">
                    <strong className="ink">{c.features_source}</strong> {c.features_source === 1 ? 'feature' : 'features'} in B, <strong className="ink">{c.features_target}</strong> in A
                    {' · '}{plural(c.requirements, 'finding')}{why(c) && <> · placed here: {why(c)}</>}
                  </p>
                </li>
              );
            })}
          </ul>
        )}
        {Object.keys(all).length > 0 && <StateKey dist={all} />}
        {mode && current && (
          <form className="note inline stack" onSubmit={(e) => { e.preventDefault(); submit(); }}>
            {mode.kind === 'rename' ? (
              <label className="field"><span>New name for {current.name} <Tag>the old name stays as another name</Tag></span>
                <input value={name} onChange={(e) => setName(e.target.value)} maxLength={200} autoFocus />
              </label>
            ) : (
              <label className="field"><span>Put {current.name} into</span>
                <select value={into} onChange={(e) => setInto(e.target.value)}>
                  {items.filter((o) => o.id !== current.id).map((o) => <option key={o.id} value={o.id}>{o.name}</option>)}
                </select>
              </label>
            )}
            {mode.kind === 'merge' && (
              <p className="small">Its features and requirements move there, and {current.name} stays as another name of it. This is hard to take back.</p>
            )}
            <ErrorNote error={error} />
            <div className="row-wrap">
              <button type="submit" className="btn primary" disabled={busy || (mode.kind === 'rename' ? !name.trim() || name.trim() === current.name : !into)}>
                {mode.kind === 'rename' ? 'Rename' : 'Put together'}
              </button>
              <button type="button" className="btn ghost" onClick={() => setMode(null)}>Cancel</button>
            </div>
          </form>
        )}
      </div>
    </Drawer>
  );
}
