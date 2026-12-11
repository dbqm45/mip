import { CSSProperties, useState } from 'react';
import { useSearchParams } from 'react-router-dom';
import { api, ReferenceItem } from '../api';
import { useAsync } from '../hooks';
import { Drawer, ErrorNote, Loading, PageHeader, Pill, SideMark, Tag } from '../components/ui';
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
  const importButton = (primary?: boolean) => (
    <button className={primary ? 'btn primary' : 'btn'} onClick={() => setImporting(true)}><Icon name="upload" size={16} />Import a table</button>
  );
  const cover = r?.coverage ?? 0;

  return (
    <div className="page">
      <PageHeader
        title={pageTitle('coverage')}
        subtitle="Checks the features MIP found against a list you trust, such as the views and processes the business keeps."
        actions={r && r.rows > 0 && importButton()}
      />
      <ErrorNote error={data.error ?? error} />
      {data.loading && !r && <Loading />}

      {r && r.rows === 0 && (
        <div className="panel empty-hero">
          <span className="empty-hero-icon"><Icon name="upload" size={22} /></span>
          <h2>No reference list yet</h2>
          <p>Import a table of views and processes. MIP then shows which rows it found among the features of B, which are missing, and which features the list does not mention.</p>
          <div className="row-wrap">{importButton(true)}</div>
        </div>
      )}

      {r && r.rows > 0 && (
        <>
          <section className="panel ref-summary" aria-label="How much of the list was found">
            <div className="ref-main">
              <p className="found-figure"><strong>{pct(r.coverage)}</strong>{r.found} of {r.rows} reference rows were found in B</p>
              <div className="ref-bar" role="img" aria-label={`${pct(r.coverage)} found, target ${pct(r.target)}`}>
                <span style={{ width: `${Math.round(cover * 100)}%` } as CSSProperties} />
                <i style={{ left: `${Math.round(r.target * 100)}%` } as CSSProperties} />
              </div>
              <p className="row-wrap small muted">
                {r.meets_target ? <Pill kind="reference" value="FOUND" label="Target met" /> : <Tag tone="wa"><Icon name="half" size={12} /> Below target</Tag>}
                Target {pct(r.target)}, marked on the bar
              </p>
            </div>
            <div className="ref-stats">
              {([[r.found, 'Found', 'Matched to a feature'], [r.missing, 'Missing', 'Not found in the code'], [r.extra, 'Extra', 'In the code, not on the list']] as const).map(([n, l, sub]) => (
                <div key={l}><strong>{n}</strong><span className="strong">{l}</span><span className="small muted">{sub}</span></div>
              ))}
            </div>
          </section>

          <div className="panel table-panel">
            <table className="table">
              <thead><tr><th>Reference row</th><th>{TERMS.area}</th><th>Result</th><th>Matched feature in B</th><th>Matched</th><th className="actions">Score</th></tr></thead>
              <tbody>
                {r.items.map((i) => (
                  <tr key={i.id} className={openId === i.id ? 'is-selected' : undefined}>
                    <td>
                      <button type="button" className="link-cell" onClick={() => setOpen(i.id)} aria-haspopup="dialog">
                        <span><strong>{i.name}</strong>{i.description && <span className="small muted">{i.description}</span>}</span>
                      </button>
                    </td>
                    <td className="muted">{i.area ?? TERMS.noArea}</td>
                    <td><Pill kind="reference" value={i.status} /></td>
                    <td>{i.feature ? i.feature.name : <span className="muted">No match</span>}</td>
                    <td className="muted">{i.how === 'auto' ? 'Auto' : 'By hand'}</td>
                    <td className="actions">{i.how === 'auto' ? pct(i.score) : '—'}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          {r.extras.length > 0 && (
            <section className="decide-group" aria-labelledby="extras">
              <div className="decide-group-head"><h2 id="extras">In the code, not on the list</h2><span>{r.extras.length} features of B nobody listed</span></div>
              <div className="panel table-panel">
                <table className="table">
                  <thead><tr><th>Feature in B</th><th>{TERMS.domain}</th></tr></thead>
                  <tbody>
                    {r.extras.map((f) => (
                      <tr key={f.id}><td><strong>{f.name}</strong> <code className="muted">{f.key}</code></td><td className="muted">{f.capability ?? TERMS.noDomain}</td></tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </section>
          )}
        </>
      )}

      <RowDrawer item={open} features={features.data?.items ?? []} busy={busy} onClose={() => setOpen(null)}
                 onChange={(fn) => run(fn)} />
      <ImportDrawer open={importing} hasRows={!!r && r.rows > 0} busy={busy} onClose={() => setImporting(false)}
                    onImport={(csv, replace) => run(async () => { await api.importReferenceRows(projectId, { csv, replace }); setImporting(false); })} />
    </div>
  );
}

/** One row of the list: what it matched, the other candidates, and the person's say over the match. */
function RowDrawer({ item, features, busy, onClose, onChange }: {
  item?: ReferenceItem; features: { id: string; name: string; key: string }[]; busy: boolean;
  onClose: () => void; onChange: (fn: () => Promise<unknown>) => void;
}) {
  const others = item ? item.candidates.filter((c) => c.feature_id !== item.feature?.id) : [];
  return (
    <Drawer open={!!item} onClose={onClose} title={item?.name ?? 'Row'}
            subtitle={item && <>
              <Pill kind="reference" value={item.status} />
              {item.how === 'manual'
                ? <Tag tone="wa" title={item.override_by ? `Set by ${item.override_by}` : undefined}>Set by a person</Tag>
                : <Tag>{item.feature ? 'Matched automatically' : 'No match found'}</Tag>}
              <span className="small muted">{[item.description, item.area].filter(Boolean).join(' · ')}</span>
            </>}
            footer={item && <>
              <button className="btn" disabled={busy} onClick={() => onChange(() => api.overrideReferenceRow(item.id, { none: true }))}>It is not in the code</button>
              {item.how === 'manual' && <button className="btn ghost" disabled={busy} onClick={() => onChange(() => api.overrideReferenceRow(item.id, { clear: true }))}>Let the tool decide</button>}
              <span className="grow" />
              <button className="btn danger" disabled={busy} onClick={() => { onChange(() => api.deleteReferenceRow(item.id)); onClose(); }}>Remove row</button>
            </>}>
      {item && (
        <div className="stack">
          <section>
            <h3 className="section-h">Matched to</h3>
            {item.feature
              ? <div className="cand is-main"><SideMark side="B" /><strong>{item.feature.name}</strong><code className="ellipsis muted grow">{item.feature.key}</code>
                  {item.how === 'auto' ? <span className="ok-text strong">{pct(item.score)} fit</span> : <span className="muted">set by a person</span>}</div>
              : <p className="small muted">Not matched to any feature.</p>}
          </section>
          {others.length > 0 && (
            <section>
              <h3 className="section-h">Other candidates · {others.length}</h3>
              {others.map((c) => (
                <div key={c.feature_id} className="cand">
                  <SideMark side="B" /><strong>{c.name}</strong><code className="ellipsis muted grow">{c.key}</code>
                  <span className="muted nowrap">{pct(c.score)} fit</span>
                  <button className="btn small" disabled={busy} onClick={() => onChange(() => api.overrideReferenceRow(item.id, { feature_id: c.feature_id }))}>Use this</button>
                </div>
              ))}
            </section>
          )}
          <section>
            <h3 className="section-h">Overrule the match</h3>
            <label className="field"><span className="field-label">Match to a feature</span>
              <select value={item.how === 'manual' && item.feature ? item.feature.id : ''} disabled={busy}
                      onChange={(e) => e.target.value && onChange(() => api.overrideReferenceRow(item.id, { feature_id: e.target.value }))}>
                <option value="">Choose a feature…</option>
                {[...features].sort((x, y) => x.name.localeCompare(y.name, 'en')).map((f) => <option key={f.id} value={f.id}>{f.name} ({f.key})</option>)}
              </select>
              <span className="small muted">Your choice stays when the list is checked again.</span>
            </label>
          </section>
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
    <Drawer open={open} onClose={onClose} title={hasRows ? 'Add or replace rows' : 'Import a table'}
            subtitle={<span className="small muted">One row per line, or CSV with the columns name, description, area (comma or semicolon).</span>}
            footer={<>
              <button className="btn primary" disabled={busy || !rows}
                      onClick={() => { onImport(csv, replace); setCsv(''); setReplace(false); }}>
                <Icon name="upload" size={16} />Import {rows || ''} {rows === 1 ? 'row' : 'rows'}
              </button>
              <button className="btn ghost" onClick={onClose}>Cancel</button>
            </>}>
      <div className="stack">
        <label className="field"><span className="field-label">Rows</span>
          <textarea className="mono" rows={16} value={csv} placeholder="name, description, area" spellCheck={false} onChange={(e) => setCsv(e.target.value)} />
        </label>
        {hasRows && <label className="check"><input type="checkbox" checked={replace} onChange={(e) => setReplace(e.target.checked)} /> Replace the current list</label>}
      </div>
    </Drawer>
  );
}
