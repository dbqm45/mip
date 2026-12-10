import { useState } from 'react';
import { useSearchParams } from 'react-router-dom';
import { api, ReferenceItem } from '../api';
import { useAsync } from '../hooks';
import { DataList, Drawer, Empty, ErrorNote, Loading, PageHeader, Pill, RowMain, Section, StatCard, StatGroup, Tag } from '../components/ui';
import { Icon } from '../components/icons';
import { pct, TERMS } from '../labels';
import { pageTitle, useProject } from './ProjectLayout';

/**
 * How much of the human-made inventory (reference rows) the tool found. The difference between the list and the
 * findings is a result: neither side is silently trusted. A person can overrule a match in either direction.
 */

export function CoveragePage() {
  const { projectId, source } = useProject();
  const data = useAsync(() => api.referenceCoverage(projectId), [projectId]);
  const features = useAsync(() => (source ? api.allFeatures(source.id) : Promise.resolve(undefined)), [source?.id]);
  const [params, setParams] = useSearchParams();
  const [importing, setImporting] = useState(false);
  const [error, setError] = useState<Error>();
  const [busy, setBusy] = useState(false);
  const r = data.data;
  const openId = params.get('open');
  const open = r?.items.find((i) => i.id === openId);
  const setOpen = (id: string | null) => {
    const n = new URLSearchParams(params);
    if (id) n.set('open', id); else n.delete('open');
    setParams(n, { replace: true });
  };

  const run = async (fn: () => Promise<unknown>) => {
    setBusy(true);
    try { await fn(); setError(undefined); data.reload(); } catch (e) { setError(e as Error); } finally { setBusy(false); }
  };
  const importButton = (
    <button className="btn" onClick={() => setImporting(true)}><Icon name="plus" size={16} />Import a list</button>
  );

  return (
    <div className="page">
      <PageHeader
        title={pageTitle('coverage')}
        subtitle="Your own list of what the source application does, set against what the tool found. The list is a yardstick, not the truth: rows the tool missed and features nobody listed are both shown."
        actions={r && r.rows > 0 && importButton}
      />
      <ErrorNote error={data.error ?? error} />
      {data.loading && !r && <Loading />}

      {r && r.rows > 0 && (
        <StatGroup label="Reference coverage" live>
          <StatCard value={pct(r.coverage)} tone={r.meets_target ? undefined : 'bad'} label={`of ${r.rows} rows found · target ${pct(r.target)}`} />
          <StatCard value={r.found} label="found" />
          <StatCard value={r.missing} label="not found in the code" />
          <StatCard value={r.extra} label="found, but not on your list" />
        </StatGroup>
      )}

      {r && r.rows === 0 && (
        <Empty icon="file" title="No reference rows yet" action={importButton}>
          <p>Import your list (one row per line, or CSV with name, description, area) to see how much of it the analysis found.</p>
        </Empty>
      )}

      {r && r.rows > 0 && (
        <>
          <Section title="Your list" count={r.items.length}>
            <DataList
              label="Reference rows"
              columns={[
                { label: 'Row', width: 'minmax(0, 1fr)' },
                { label: 'Matched to', width: 'minmax(0, 1fr)' },
                { label: 'Result', width: '150px', end: true },
              ]}
              rows={r.items}
              rowKey={(i) => i.id}
              selected={openId}
              onOpen={(i) => setOpen(i.id)}
              cells={(i) => [
                <RowMain title={i.name} meta={[i.area, i.description].filter(Boolean).join(' · ') || undefined} />,
                i.feature
                  ? <RowMain title={i.feature.name} meta={<><span className="mono">{i.feature.key}</span>{i.how === 'auto' ? ` · fit ${pct(i.score)}` : ' · set by a person'}</>} />
                  : <span className="small muted">{i.candidates.length ? `Closest: ${i.candidates[0].name} (${pct(i.candidates[0].score)})` : 'Nothing close'}</span>,
                <Pill kind="reference" value={i.status === 'FOUND' ? 'FOUND' : 'NOT_FOUND'} />,
              ]}
            />
          </Section>
          <Section title="Found in the code, not on your list" count={r.extras.length}>
            <DataList
              label="Features not on the list"
              columns={[{ label: 'Feature', width: 'minmax(0, 1fr)' }, { label: 'Area', width: 'minmax(0, 0.6fr)' }]}
              rows={r.extras}
              rowKey={(f) => f.id}
              cells={(f) => [
                <RowMain title={f.name} meta={<span className="mono">{f.key}</span>} />,
                <span className="small muted">{f.capability ?? TERMS.noArea}</span>,
              ]}
              empty={<Empty icon="check" title="Every feature the tool found matches a row" />}
            />
          </Section>
        </>
      )}

      <RowDrawer item={open} features={features.data?.items ?? []} busy={busy} onClose={() => setOpen(null)}
                 onChange={(fn) => run(fn)} />
      <ImportDrawer open={importing} hasRows={!!r && r.rows > 0} busy={busy} onClose={() => setImporting(false)}
                    onImport={(csv, replace) => run(async () => { await api.importReferenceRows(projectId, { csv, replace }); setImporting(false); })} />
    </div>
  );
}

/** One row of the list: what it matched, and the person's say over the match. */
function RowDrawer({ item, features, busy, onClose, onChange }: {
  item?: ReferenceItem; features: { id: string; name: string; key: string }[]; busy: boolean;
  onClose: () => void; onChange: (fn: () => Promise<unknown>) => void;
}) {
  return (
    <Drawer open={!!item} onClose={onClose} title={item?.name ?? 'Row'}
            subtitle={item && <>
              <Pill kind="reference" value={item.status === 'FOUND' ? 'FOUND' : 'NOT_FOUND'} />
              {item.area && <Tag>{item.area}</Tag>}
              {item.how === 'manual' && <Tag tone="wa" title={item.override_by ? `Set by ${item.override_by}` : undefined}>Set by a person</Tag>}
            </>}
            footer={item && <>
              <button className="btn ghost" disabled={busy} onClick={() => { onChange(() => api.deleteReferenceRow(item.id)); onClose(); }}>Remove row</button>
              {item.how === 'manual' && <button className="btn ghost" disabled={busy} onClick={() => onChange(() => api.overrideReferenceRow(item.id, { clear: true }))}>Let the tool decide</button>}
              <button className="btn" disabled={busy} onClick={() => onChange(() => api.overrideReferenceRow(item.id, { none: true }))}>It is not in the code</button>
            </>}>
      {item && (
        <div className="stack">
          {item.description && <p>{item.description}</p>}
          {item.feature
            ? <p className="small">Matched to <strong>{item.feature.name}</strong> <span className="muted mono">{item.feature.key}</span>{item.how === 'auto' && <span className="muted"> · fit {pct(item.score)}</span>}</p>
            : <p className="small muted">Not matched to any feature.</p>}
          {!item.feature && item.candidates.length > 0 && <p className="small muted">Closest: {item.candidates.map((c) => `${c.name} (${pct(c.score)})`).join(', ')}</p>}
          <label className="field"><span>Match to a feature</span>
            <select value={item.how === 'manual' && item.feature ? item.feature.id : ''} disabled={busy}
                    onChange={(e) => e.target.value && onChange(() => api.overrideReferenceRow(item.id, { feature_id: e.target.value }))}>
              <option value="">{item.how === 'manual' ? 'Choose a feature…' : 'Choose a feature to overrule…'}</option>
              {features.map((f) => <option key={f.id} value={f.id}>{f.name} ({f.key})</option>)}
            </select>
          </label>
        </div>
      )}
    </Drawer>
  );
}

function ImportDrawer({ open, hasRows, busy, onClose, onImport }: {
  open: boolean; hasRows: boolean; busy: boolean; onClose: () => void; onImport: (csv: string, replace: boolean) => void;
}) {
  const [csv, setCsv] = useState('');
  const [replace, setReplace] = useState(false);
  const rows = csv.split('\n').map((l) => l.trim()).filter((l) => l && !/^name[;,]/i.test(l)).length;
  return (
    <Drawer open={open} onClose={onClose} title={hasRows ? 'Add or replace rows' : 'Import a list'}
            subtitle={<span className="small muted">One row per line, or CSV with the columns name, description, area (comma or semicolon)</span>}
            footer={<>
              <button className="btn ghost" onClick={onClose}>Cancel</button>
              <button className="btn primary" disabled={busy || !rows}
                      onClick={() => { onImport(csv, replace); setCsv(''); setReplace(false); }}>
                Import {rows || ''} {rows === 1 ? 'row' : 'rows'}
              </button>
            </>}>
      <div className="stack">
        <label className="field"><span>Rows</span>
          <textarea rows={8} value={csv} placeholder={'name;description;area\nSearch customers;;Customers\nExport customers;to a file;Customers'} onChange={(e) => setCsv(e.target.value)} />
        </label>
        {hasRows && <label className="check"><input type="checkbox" checked={replace} onChange={(e) => setReplace(e.target.checked)} /> Replace the current list</label>}
      </div>
    </Drawer>
  );
}
