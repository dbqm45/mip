import { useState } from 'react';
import { api, InventoryField, InventoryRequest, InventoryResult } from '../api';
import { useExpertRole } from '../hooks';
import { TERMS } from '../labels';
import { Banner, DataList, Drawer, DrawerSection, ErrorNote, Pill, RowMain, Segmented } from './ui';

/**
 * Import of an inventory table: the list of views and processes a team keeps in a table, pasted or loaded from a file.
 * Two steps, so that nothing is written before the table has been read and shown: read it, then import it.
 * What the table says about owners is a guess when it carries a question mark; that is kept, and shown.
 */

const FIELDS: [InventoryField, string][] = [
  ['name', 'Name of the view or process'], ['group', 'Group (area)'], ['owner', 'Owning team'], ['sunset_blocker', 'Sunset blocker (yes or no)'],
  ['priority', 'Priority'], ['dependencies', 'Dependencies'], ['notes', 'Notes'], ['kind', 'Kind (view or process)'],
];
const plural = (n: number, one: string, many = `${one}s`) => `${n} ${n === 1 ? one : many}`;

export function InventoryImport({ open, onClose, projectId, onImported }: {
  open: boolean; onClose: () => void; projectId: string; onImported: () => void;
}) {
  const expert = useExpertRole();
  const [table, setTable] = useState('');
  const [carry, setCarry] = useState(true);
  const [kind, setKind] = useState<'VIEW' | 'PROCESS' | 'OTHER'>('OTHER');
  const [source, setSource] = useState<'paste' | 'file'>('paste');
  const [mapping, setMapping] = useState<Partial<Record<InventoryField, string>>>({});
  const [leaveOut, setLeaveOut] = useState<string[]>([]);
  const [reason, setReason] = useState('');
  const [read, setRead] = useState<InventoryResult>();
  const [done, setDone] = useState<InventoryResult>();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<Error>();

  const request = (over: Partial<InventoryRequest> = {}, map = mapping): InventoryRequest => ({
    table, mapping: map, carry_group: carry, default_kind: kind, ...over,
  });
  const run = async (action: () => Promise<void>) => {
    setBusy(true);
    try { await action(); setError(undefined); } catch (e) { setError(e as Error); setRead(undefined); } finally { setBusy(false); }
  };
  const readTable = (map = mapping) => run(async () => {
    setRead(await api.importInventory(projectId, request({ dry_run: true }, map)));
  });
  const importTable = () => run(async () => {
    const result = await api.importInventory(projectId, request({ leave_out_groups: leaveOut, leave_out_reason: reason.trim() || undefined }));
    setDone(result);
    onImported();
  });
  const reset = () => {
    setTable(''); setSource('paste'); setMapping({}); setLeaveOut([]); setReason(''); setRead(undefined); setDone(undefined); setError(undefined);
  };
  const close = () => { reset(); onClose(); };
  const load = async (file?: File) => { if (file) { setTable(await file.text()); setRead(undefined); setDone(undefined); } };
  const setColumn = (field: InventoryField, header: string) => {
    const next = { ...mapping, [field]: header };
    if (!header) delete next[field];
    setMapping(next);
    void readTable(next);
  };
  const toggleGroup = (name: string) => setLeaveOut((g) => (g.includes(name) ? g.filter((x) => x !== name) : [...g, name]));
  const canImport = !!read && !busy && expert.allowed && (!leaveOut.length || !!reason.trim());

  return (
    <Drawer open={open} onClose={close} title="Import a table"
            subtitle={<span className="small muted">Views and processes the business already lists in a table. Nothing is written until you import it.</span>}
            footer={done ? <button className="btn primary" onClick={close}>Close</button> : (
              <>
                {read && (
                  <button className="btn primary" disabled={!canImport} title={expert.allowed ? undefined : expert.why} onClick={importTable}>
                    Import {plural(read.rows, 'row')}
                  </button>
                )}
                <button className={read ? 'btn' : 'btn primary'} disabled={busy || !table.trim()} onClick={() => readTable()}>{read ? 'Read it again' : 'Read the table'}</button>
                <button className="btn ghost" onClick={close}>Cancel</button>
              </>
            )}>
      <div className="stack">
        <ErrorNote error={error} />
        {done && (
          <Banner tone="ok" icon="check" title="Imported">
            <span>
              {plural(done.created ?? 0, 'new feature')} and {plural(done.updated ?? 0, 'known one')} updated.
              {' '}{plural(done.owners_set ?? 0, 'owner')} set{done.owners_kept ? `, ${done.owners_kept} kept as a person set them` : ''}.
              {' '}{plural(done.sunset_set ?? 0, 'sunset blocker answer')} taken from the table.
              {done.left_out_now ? ` ${plural(done.left_out_now, 'row')} left out of scope.` : ''}
            </span>
          </Banner>
        )}
        {!done && (
          <>
            <Segmented label="Where the table comes from" value={source} onChange={setSource}
                       options={[{ value: 'paste', label: 'Paste a table' }, { value: 'file', label: 'Load a file' }]} />
            {source === 'paste' ? (
              <label className="field"><span className="field-label">Table</span>
                <textarea className="mono" rows={14} value={table} placeholder={'Group\tName\tKind'} spellCheck={false}
                          onChange={(e) => { setTable(e.target.value); setRead(undefined); }} />
                <span className="small muted">Paste it from a spreadsheet, a wiki page or a design board. The first row holds the column names.</span>
              </label>
            ) : (
              <label className="field"><span className="field-label">File</span>
                <input type="file" accept=".csv,.tsv,.txt,text/csv,text/plain" onChange={(e) => void load(e.target.files?.[0])} />
                <span className="small muted">A CSV or a tab-separated text file. The first row holds the column names.{table && ` Loaded: ${plural(table.trim().split('\n').length, 'line')}.`}</span>
              </label>
            )}
            <label className="check"><input type="checkbox" checked={carry} onChange={(e) => { setCarry(e.target.checked); setRead(undefined); }} /> A blank group takes the group of the row above</label>
            <label className="field"><span className="field-label">A row without a kind is a</span>
              <select value={kind} onChange={(e) => { setKind(e.target.value as typeof kind); setRead(undefined); }}>
                <option value="OTHER">Feature</option><option value="VIEW">View</option><option value="PROCESS">Process</option>
              </select>
            </label>

            {read && (
              <>
                <DrawerSection title="What it read" bare>
                  <p>
                    <strong>{plural(read.rows, 'row')}</strong> in {plural(read.groups.length, 'group')}, separated by {read.delimiter}s:
                    {' '}{read.new} new, {read.known} known from an earlier import.
                    {read.carried_group > 0 && <> {plural(read.carried_group, 'row')} took the group of the row above.</>}
                  </p>
                  <p className="small">
                    Owners: {read.owners.confirmed} stated, <strong>{read.owners.probable} guessed</strong> (marked with a question mark), {read.owners.none} none.
                    {' '}Sunset blocker: {read.sunset_blocker.YES} yes, {read.sunset_blocker.NO} no, {read.sunset_blocker.unanswered} not answered.
                  </p>
                  <div className="stack">
                    {FIELDS.map(([field, label]) => (
                      <label key={field} className="field inline"><span>{label}</span>
                        <select value={read.mapping[field] ?? ''} onChange={(e) => setColumn(field, e.target.value)}>
                          <option value="">{field === 'name' ? 'choose the column' : 'none'}</option>
                          {read.headers.filter(Boolean).map((h) => <option key={h} value={h}>{h}</option>)}
                        </select>
                      </label>
                    ))}
                  </div>
                  {read.problems.length > 0 && (
                    <ul className="small">{read.problems.map((p, i) => <li key={i}>Row {p.row}: {p.message}</li>)}</ul>
                  )}
                </DrawerSection>

                <DrawerSection title="Leave groups out of scope" bare>
                  <p className="small muted">For what is not yours, for example because another team owns it. They stay in the list, marked as left out, and can be brought back.</p>
                  <div className="stack">
                    {read.groups.filter((g) => g.name).map((g) => (
                      <label key={g.name} className="check">
                        <input type="checkbox" checked={leaveOut.includes(g.name!)} onChange={() => toggleGroup(g.name!)} /> {g.name} <span className="muted">({plural(g.rows, 'row')})</span>
                      </label>
                    ))}
                  </div>
                  {leaveOut.length > 0 && (
                    <label className="field"><span>Why (required, written once for all of them)</span>
                      <textarea rows={2} value={reason} onChange={(e) => setReason(e.target.value)} />
                    </label>
                  )}
                </DrawerSection>

                <DrawerSection title="The first rows" bare>
                  <DataList
                    label="The first rows of the table"
                    columns={[{ width: 'minmax(0, 1fr)' }, { width: '180px' }, { width: '210px', end: true }]}
                    rows={read.preview.slice(0, 8)}
                    rowKey={(r) => String(r.row)}
                    cells={(r) => [
                      <RowMain title={r.name} meta={`Row ${r.row}${r.known ? ' · known' : ''}`} />,
                      <span>{r.group ?? TERMS.noArea}</span>,
                      r.owner ? <Pill kind="ownerCertainty" value={r.certainty} label={r.owner} /> : <span className="muted">no owner</span>,
                    ]}
                  />
                </DrawerSection>
              </>
            )}
          </>
        )}
      </div>
    </Drawer>
  );
}
