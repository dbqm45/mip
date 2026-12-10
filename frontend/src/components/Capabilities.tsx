import { useState } from 'react';
import { api, CapabilityRow } from '../api';
import { useAsync, useExpertRole } from '../hooks';
import { DataList, Drawer, Empty, ErrorNote, Loading, RowMain, Tag } from './ui';

const plural = (n: number, one: string, many = `${one}s`) => `${n} ${n === 1 ? one : many}`;

type Mode = { id: string; kind: 'rename' | 'merge' } | null;

/** Why the features are in an area, in words: "5 by name, 2 from an accepted mapping, 1 by a person". */
const WHY: [keyof CapabilityRow['membership'], string][] = [['NAME', 'by name'], ['TABLE', 'from a table'], ['MAPPING', 'from an accepted mapping'], ['PERSON', 'by a person']];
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
    <Drawer open={open} onClose={() => { setMode(null); onClose(); }} wide title="Areas"
            subtitle={<span className="small muted">What the plan groups features by. Put two together when they are the same thing.</span>}>
      <div className="stack">
        <ErrorNote error={list.error} />
        {list.loading && !list.data && <Loading />}
        {list.data && items.length === 0 && <Empty icon="inbox" title="No areas yet"><p>They appear when an analysis is run or a table is imported.</p></Empty>}
        {items.length > 0 && (
          <DataList
            label="Areas of the project"
            columns={[{ width: 'minmax(0, 1fr)' }, { width: '230px' }, { width: '210px', end: true }]}
            rows={items}
            rowKey={(c) => c.id}
            cells={(c) => [
              <RowMain title={c.name} meta={c.aliases.length ? `Also called: ${c.aliases.join(', ')}` : undefined} />,
              <span className="small">
                {plural(c.features_source, 'feature')} in B, {c.features_target} in A · {plural(c.requirements, 'requirement')}
                {why(c) && <><br /><span className="muted">In it {why(c)}</span></>}
              </span>,
              <span className="row-wrap">
                <button className="btn ghost small" disabled={!expert.allowed} title={expert.why} onClick={() => start(c, 'rename')}>Rename</button>
                <button className="btn ghost small" disabled={!expert.allowed || items.length < 2} title={expert.why} onClick={() => start(c, 'merge')}>Put into…</button>
              </span>,
            ]}
          />
        )}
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
