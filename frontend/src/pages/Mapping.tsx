import { useMemo, useState } from 'react';
import { api, Mapping } from '../api';
import { useAsync, useUrlFilters } from '../hooks';
import { Empty, ErrorNote, ExportButton, Loading, Pill, StateDot } from '../components/ui';
import { AddFeatureDrawer, FeaturesHeader, foldedWords, RANK, Show, shows } from '../components/FeaturesChrome';
import { Icon } from '../components/icons';
import { LAYER_COLUMNS, LAYER_LABEL, LAYER_SHORT, pct, stateOf } from '../labels';
import { FeaturePanel } from '../components/FeaturePanel';
import { pageTitle, useProject } from './ProjectLayout';

/** Features, by layer: each feature of B, what A has for it, and how far A covers each layer of it (backend, API, UI…). */

const pending = (m: Mapping) => m.review_status === 'PENDING' || m.review_status === 'NEEDS_REVIEW';

/** One layer of a pair: a dot in the colour of how far A covers it, or a dash where the layer does not apply. */
function LayerCell({ value, layer }: { value?: string; layer: string }) {
  const c = value ?? 'NOT_APPLICABLE';
  const label = `${LAYER_LABEL[layer] ?? layer}: ${stateOf('coverage', c).label}`;
  if (c === 'NOT_APPLICABLE') return <span className="muted" title={label}><span className="sr-only">{label}</span><span aria-hidden>–</span></span>;
  return <span role="img" aria-label={label} title={label}><StateDot kind="coverage" value={c} /></span>;
}

export function MappingPage() {
  const { projectId, source, dashboard, refresh } = useProject();
  const [adding, setAdding] = useState(false);
  const { params, get, set } = useUrlFilters({});
  const review = params.get('review') === '1';
  const show = (params.get('show') as Show) || (review ? 'all' : 'todo');
  const q = get('q').toLowerCase();
  const openId = params.get('open');
  const [unfolded, setUnfolded] = useState(false);
  const list = useAsync(() => api.allMappings(projectId), [projectId, dashboard?.latest_analysis?.id]);

  const found = useMemo(() => (list.data?.items ?? [])
    .filter((m) => (!review || pending(m)) && (!q || [m.source_feature.name, m.source_feature.key, ...m.candidates.map((c) => c.feature.name)].some((x) => x.toLowerCase().includes(q))))
    .sort((x, y) => RANK.indexOf(x.source_feature.status) - RANK.indexOf(y.source_feature.status) || x.source_feature.name.localeCompare(y.source_feature.name, 'en')),
  [list.data, review, q]);
  const shown = found.filter((m) => shows(show, m.source_feature.status));
  const rest = show === 'todo' ? found.filter((m) => !shows(show, m.source_feature.status)) : [];

  const row = (m: Mapping) => {
    const none = m.relation_type === 'NO_EQUIVALENT' || !m.candidates.length;
    const byDesign = m.source_feature.status === 'DIFFERENT_BY_DESIGN';
    return (
      <tr key={m.id} className={openId === m.id ? 'is-selected' : undefined}>
        <td>
          <button type="button" className="link-cell" onClick={() => set('open', m.id)} aria-haspopup="dialog">
            <span><strong className="ellipsis">{m.source_feature.name}</strong>{pending(m) && <span className="small review-flag">To check</span>}</span>
          </button>
        </td>
        <td>{none
          ? <span className={byDesign ? 'muted' : 'bad-text'}>{byDesign ? 'Left out on purpose' : 'None'}</span>
          : <span className="ellipsis">{m.candidates.map((c) => c.feature.name).join(', ')}</span>}</td>
        <td><Pill kind="status" value={m.source_feature.status} /></td>
        {LAYER_COLUMNS.map((d) => <td key={d} className="layer-cell"><LayerCell value={m.coverage[d]} layer={d} /></td>)}
        <td className="actions">{none ? <span className="muted" aria-label="Not applicable">–</span> : pct(m.confidence)}</td>
      </tr>
    );
  };

  return (
    <div className="page">
      <FeaturesHeader title={pageTitle('features')} mappings={(list.data?.items ?? []).filter((m) => !review || pending(m))}
                      show={show} onShow={(v) => { set('show', v === (review ? 'all' : 'todo') ? null : v); setUnfolded(false); }}
                      q={get('q')} onSearch={(v) => set('q', v)} onAdd={() => setAdding(true)}
                      right={<label className="check"><input type="checkbox" checked={review} onChange={(e) => set('review', e.target.checked ? '1' : null)} /> Only pairs to check</label>} />

      <ErrorNote error={list.error} />
      {list.loading && !list.data && <Loading />}
      {list.data && found.length === 0 && (
        <Empty icon="mapping" title={dashboard?.latest_analysis ? 'Nothing matches' : 'No analysis results'}>
          <p>{dashboard?.latest_analysis ? 'Change or clear the search.' : 'Run an analysis on the Overview page.'}</p>
        </Empty>
      )}
      {found.length > 0 && (
        <div className="panel table-panel">
          <div className="table-head">
            <div className="legend" aria-label="What the dots mean">
              {(['FULL', 'PARTIAL', 'NONE'] as const).map((c) => (
                <span key={c}><StateDot kind="coverage" value={c} />{c === 'FULL' ? 'In A' : c === 'PARTIAL' ? 'Partly in A' : 'Not in A'}</span>
              ))}
              <span>– does not apply</span>
              <span>Sure: how sure the tool is of the pair</span>
            </div>
            <ExportButton format="CSV" href={api.exportUrl(projectId, 'csv')} />
          </div>
          <div className="table-scroll">
            <table className="table layer-table">
              <thead>
                <tr>
                  <th>Feature in B</th><th>Counterpart in A</th><th>State</th>
                  {LAYER_COLUMNS.map((d) => <th key={d} className="layer-cell" title={LAYER_LABEL[d] ?? d}>{LAYER_SHORT[d]}</th>)}
                  <th className="actions">Sure</th>
                </tr>
              </thead>
              <tbody>
                {shown.map(row)}
                {unfolded && rest.map(row)}
              </tbody>
            </table>
          </div>
          {shown.length === 0 && !unfolded && <p className="small muted table-foot">Nothing left to do.</p>}
          {rest.length > 0 && (
            <div className="table-foot is-fold">
              <button type="button" className="fold small" aria-expanded={unfolded} onClick={() => setUnfolded(!unfolded)}>
                <Icon name={unfolded ? 'chevronDown' : 'forward'} size={15} />{unfolded ? 'Hide' : 'Show'} {foldedWords(rest.map((m) => m.source_feature.status))}
              </button>
            </div>
          )}
        </div>
      )}

      <AddFeatureDrawer open={adding} appId={source?.id} side="B" projectId={projectId} onClose={() => setAdding(false)}
                        onDone={() => { setAdding(false); list.reload(); }} />
      <FeaturePanel mappingId={openId} onClose={() => set('open', null)} onChanged={() => { list.reload(); refresh(); }} />
    </div>
  );
}
