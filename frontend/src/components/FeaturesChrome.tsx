import { FormEvent, ReactNode, useState } from 'react';
import { api, Mapping, MigrationStatus } from '../api';
import { useAsync } from '../hooks';
import { STATUS_LABEL, TERMS } from '../labels';
import { Icon } from './icons';
import { Drawer, ErrorNote, PageHeader, SearchField, Segmented, StateKey } from './ui';

/**
 * What the three views of Features share (Side by side · List · By layer): the search, "Add a feature by hand", the tabs
 * by state with their counts and the meaning of each state. A view brings its own control for the right of the tabs.
 */

/** Which features a tab shows: what is left to do, one state, everything covered, or all. */
export type Show = 'todo' | 'covered' | 'all' | 'NOT_STARTED' | 'PARTIALLY_MIGRATED' | 'REQUIRES_REVIEW' | 'DIFFERENT_BY_DESIGN';

/** What is left to do, in the order to look at it: nothing in A, A differs, A does part. */
export const LEFT: MigrationStatus[] = ['NOT_STARTED', 'REQUIRES_REVIEW', 'PARTIALLY_MIGRATED'];
export const COVERED: MigrationStatus[] = ['FUNCTIONALLY_VERIFIED', 'IMPLEMENTED'];
/** The order of the rows: what is left first, then what is covered, then what was left out on purpose. */
export const RANK: MigrationStatus[] = [...LEFT, ...COVERED, 'DIFFERENT_BY_DESIGN', 'IDENTIFIED'];

export const shows = (show: Show, st: MigrationStatus) =>
  show === 'all' || (show === 'todo' ? LEFT.includes(st) : show === 'covered' ? COVERED.includes(st) : st === show);

/** "7 covered and 2 by design": what the "Left to do" tab folds away. */
export function foldedWords(statuses: MigrationStatus[]) {
  const covered = statuses.filter((s) => COVERED.includes(s)).length;
  const byDesign = statuses.filter((s) => s === 'DIFFERENT_BY_DESIGN').length;
  const other = statuses.length - covered - byDesign;
  return [covered ? `${covered} covered` : '', byDesign ? `${byDesign} by design` : '', other ? `${other} more` : ''].filter(Boolean).join(' and ');
}

export function FeaturesHeader({ title, mappings, show, onShow, q, onSearch, onAdd, right, subtitle }: {
  title: string; mappings: Mapping[]; show: Show; onShow: (s: Show) => void; q: string; onSearch: (q: string) => void; onAdd?: () => void;
  right?: ReactNode; subtitle?: string;
}) {
  const count = (s: Show) => mappings.filter((m) => shows(s, m.source_feature.status)).length;
  const tab = (value: Show, label: string) => ({ value, label, count: count(value) });
  return (
    <>
      <PageHeader title={title} subtitle={subtitle ?? 'Every feature of B and what A offers for it. What is covered is folded away.'}
                  actions={<>
                    <SearchField value={q} onChange={onSearch} placeholder="Find a feature" label="Find a feature" />
                    {onAdd && <button className="btn" onClick={onAdd}><Icon name="plus" size={16} />Add a feature by hand</button>}
                  </>} />
      <div className="row-between">
        <Segmented label="Show" value={show} onChange={onShow} options={[
          tab('todo', 'Left to do'),
          tab('NOT_STARTED', STATUS_LABEL.NOT_STARTED),
          tab('PARTIALLY_MIGRATED', STATUS_LABEL.PARTIALLY_MIGRATED),
          tab('REQUIRES_REVIEW', STATUS_LABEL.REQUIRES_REVIEW),
          tab('covered', 'Covered'),
          tab('DIFFERENT_BY_DESIGN', STATUS_LABEL.DIFFERENT_BY_DESIGN),
          tab('all', 'All'),
        ]} />
        {right}
      </div>
      <StateKey meanings />
    </>
  );
}

/** A feature the team knows about and the analysis did not find. It stays when the next analysis runs. */
export function AddFeatureDrawer({ open, appId, side, projectId, onClose, onDone }: {
  open: boolean; appId?: string; side: 'A' | 'B'; projectId: string; onClose: () => void; onDone: () => void;
}) {
  const caps = useAsync(() => (open ? api.capabilities(projectId) : Promise.resolve(undefined)), [projectId, open]);
  const [key, setKey] = useState('');
  const [name, setName] = useState('');
  const [cap, setCap] = useState('');
  const [desc, setDesc] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<Error>();
  const formId = 'add-feature';
  const submit = async (e: FormEvent) => {
    e.preventDefault();
    if (!appId) return;
    setBusy(true);
    try {
      await api.createFeature(appId, { key: key.trim(), name: name.trim(), business_capability: cap || undefined, description: desc.trim() || undefined });
      setKey(''); setName(''); setCap(''); setDesc(''); setError(undefined);
      onDone();
    } catch (err) { setError(err as Error); } finally { setBusy(false); }
  };
  return (
    <Drawer open={open} onClose={onClose} title="Add a feature by hand"
            subtitle={<span className="small muted">Use this when the analysis did not find a feature of {side} that the team knows about.</span>}
            footer={<>
              <button className="btn primary" type="submit" form={formId} disabled={busy || !appId || !key.trim() || !name.trim()}>
                <Icon name="plus" size={16} />Add feature
              </button>
              <button className="btn ghost" type="button" onClick={onClose}>Cancel</button>
            </>}>
      <form id={formId} className="stack" onSubmit={submit}>
        <label className="field"><span className="field-label">Key</span>
          <input required value={key} onChange={(e) => setKey(e.target.value)} placeholder="area.action" />
          <span className="small muted">Lower case, the area first.</span>
        </label>
        <label className="field"><span className="field-label">Name</span>
          <input required value={name} onChange={(e) => setName(e.target.value)} placeholder="Area — action" />
        </label>
        <label className="field"><span className="field-label">{TERMS.area}</span>
          <select value={cap} onChange={(e) => setCap(e.target.value)}>
            <option value="">{TERMS.noArea}</option>
            {(caps.data ?? []).map((c) => <option key={c} value={c}>{c}</option>)}
          </select>
        </label>
        <label className="field"><span className="field-label">Description</span>
          <textarea rows={5} value={desc} onChange={(e) => setDesc(e.target.value)} placeholder="What the feature does for its user" />
        </label>
        <p className="soft-box is-row small muted"><Icon name="help" size={16} />A feature added by hand is not removed by the analyses that follow.</p>
        <ErrorNote error={error} />
      </form>
    </Drawer>
  );
}
