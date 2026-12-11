import { FormEvent, ReactNode, useEffect, useMemo, useState } from 'react';
import { Link } from 'react-router-dom';
import { api, Feature, FeatureDetail, MigrationStatus, Repository, VerificationRun } from '../api';
import { useAsync, useUrlFilters } from '../hooks';
import { Confidence, DataList, DescriptionPart, Drawer, DrawerSection, Empty, ErrorNote, EvidenceList, IconTile, Loading, Pill, RowMain, Segmented, SideMark } from '../components/ui';
import { AddFeatureDrawer, FeaturesHeader, foldedWords, RANK, Show, shows } from '../components/FeaturesChrome';
import { Icon } from '../components/icons';
import { where } from './Compare';
import { fmtDate, shortSha, stateOf, STATUS_LABEL, TERMS } from '../labels';
import { pageTitle, useProject } from './ProjectLayout';
import { FeaturePanel } from '../components/FeaturePanel';

type Side = 'A' | 'B';

/** One row of the list of B: a feature, what A has for it and its open gaps. A feature not compared yet has no pair. */
interface RowB { id: string; name: string; sub?: string; area: string; status: MigrationStatus; a: string[]; gaps: number }

export function FeaturesPage() {
  const { projectId, source, target, dashboard } = useProject();
  const { params, get, set } = useUrlFilters({ side: 'B' });
  const side = get('side') as Side;
  const show = (params.get('show') as Show) || 'todo';
  const q = get('q').toLowerCase();
  const open = params.get('open');
  const [adding, setAdding] = useState(false);
  const [unfolded, setUnfolded] = useState(false);
  const analysisId = dashboard?.latest_analysis?.id;
  const mappings = useAsync(() => api.allMappings(projectId), [projectId, analysisId]);
  const sources = useAsync(() => (source ? api.allFeatures(source.id) : Promise.resolve(undefined)), [source?.id, analysisId]);
  const targets = useAsync(() => (target ? api.allFeatures(target.id) : Promise.resolve(undefined)), [target?.id, analysisId]);
  const reload = () => { mappings.reload(); sources.reload(); targets.reload(); };

  const byId = useMemo(() => new Map([...(sources.data?.items ?? []), ...(targets.data?.items ?? [])].map((f): [string, Feature] => [f.id, f])),
    [sources.data, targets.data]);
  const matches = (...names: (string | undefined)[]) => !q || names.some((n) => n?.toLowerCase().includes(q));
  const maps = (mappings.data?.items ?? []).filter((m) => matches(m.source_feature.name, m.source_feature.key, ...m.candidates.map((c) => c.feature.name)));

  // the features of B: every pair, and the features not compared yet
  const rowsB = useMemo(() => {
    const paired = new Set(maps.map((m) => m.source_feature.id));
    const rows: RowB[] = maps.map((m) => ({
      id: m.source_feature.id, name: m.source_feature.name, sub: where(byId.get(m.source_feature.id)),
      area: m.source_feature.business_capability ?? TERMS.noDomain, status: m.source_feature.status,
      a: m.relation_type === 'NO_EQUIVALENT' ? [] : m.candidates.map((c) => c.feature.name), gaps: m.open_gaps,
    }));
    (sources.data?.items ?? []).filter((f) => f.active && !paired.has(f.id) && matches(f.name, f.key)).forEach((f) => rows.push({
      id: f.id, name: f.name, sub: where(f), area: f.business_capability ?? TERMS.noDomain, status: f.status, a: [], gaps: 0,
    }));
    return rows.sort((x, y) => RANK.indexOf(x.status) - RANK.indexOf(y.status) || x.name.localeCompare(y.name, 'en'));
  }, [maps, sources.data, byId]); // eslint-disable-line react-hooks/exhaustive-deps
  const shownB = rowsB.filter((r) => shows(show, r.status));
  const restB = show === 'todo' ? rowsB.filter((r) => !shows(show, r.status)) : [];

  // the features of A, with the features of B they stand for
  const forB = useMemo(() => {
    const m = new Map<string, string[]>();
    (mappings.data?.items ?? []).filter((x) => x.relation_type !== 'NO_EQUIVALENT')
      .forEach((x) => x.candidates.forEach((c) => m.set(c.feature.id, [...(m.get(c.feature.id) ?? []), x.source_feature.name])));
    return m;
  }, [mappings.data]);
  const rowsA = (targets.data?.items ?? []).filter((f) => f.active && matches(f.name, f.key))
    .sort((x, y) => (x.business_capability ?? '').localeCompare(y.business_capability ?? '', 'en') || x.name.localeCompare(y.name, 'en'));

  const countB = (sources.data?.items ?? []).filter((f) => f.active).length;
  const countA = (targets.data?.items ?? []).filter((f) => f.active).length;
  const loaded = !!mappings.data && !!sources.data;
  const error = mappings.error ?? sources.error ?? targets.error;

  const rowB = (r: RowB) => (
    <tr key={r.id} className={open === r.id ? 'is-selected' : undefined}>
      <td>
        <button type="button" className="link-cell" onClick={() => set('open', r.id)} aria-haspopup="dialog">
          <span><strong>{r.name}</strong>{r.sub && <span className="small muted">{r.sub}</span>}</span>
        </button>
      </td>
      <td className="muted">{r.area}</td>
      <td><Pill kind="status" value={r.status} /></td>
      <td>{r.a.length ? r.a.join(', ') : <span className="muted">None</span>}</td>
      <td className="actions">{r.gaps}</td>
    </tr>
  );

  return (
    <div className="page">
      <FeaturesHeader title={pageTitle('features')} mappings={mappings.data?.items ?? []} show={show}
                      onShow={(v) => { set('show', v === 'todo' ? null : v); setUnfolded(false); }}
                      q={get('q')} onSearch={(v) => set('q', v)} onAdd={() => setAdding(true)}
                      right={<Segmented label="Application" value={side} onChange={(v) => set('side', v)} options={[
                        { value: 'B' as Side, label: 'Found in B', count: countB },
                        { value: 'A' as Side, label: 'Found in A', count: countA },
                      ]} />} />

      <ErrorNote error={error} />
      {!loaded && !error && <Loading />}
      {loaded && side === 'B' && (
        rowsB.length === 0
          ? <Empty icon="features" title={q ? 'No feature matches' : 'No features'}><p>{q ? 'Change or clear the search.' : 'The list is built when an analysis runs.'}</p></Empty>
          : (
            <div className="panel table-panel">
              <table className="table">
                <thead><tr><th>Feature in B</th><th>{TERMS.domain}</th><th>State in A</th><th>Counterpart in A</th><th className="actions">Open gaps</th></tr></thead>
                <tbody>
                  {shownB.map(rowB)}
                  {unfolded && restB.map(rowB)}
                </tbody>
              </table>
              {shownB.length === 0 && !unfolded && <p className="small muted table-foot">Nothing left to do.</p>}
              {restB.length > 0 && (
                <div className="table-foot is-fold">
                  <button type="button" className="fold small" aria-expanded={unfolded} onClick={() => setUnfolded(!unfolded)}>
                    <Icon name={unfolded ? 'chevronDown' : 'forward'} size={15} />{unfolded ? 'Hide' : 'Show'} {foldedWords(restB.map((r) => r.status))}
                  </button>
                </div>
              )}
            </div>
          )
      )}
      {loaded && side === 'A' && (
        rowsA.length === 0
          ? <Empty icon="features" title={q ? 'No feature matches' : 'No features'}><p>{q ? 'Change or clear the search.' : 'The list is built when an analysis runs.'}</p></Empty>
          : (
            <div className="panel table-panel">
              <table className="table">
                <thead><tr><th>Feature in A</th><th>{TERMS.domain}</th><th>Stands for in B</th><th className="actions">Evidence</th></tr></thead>
                <tbody>
                  {rowsA.map((f) => (
                    <tr key={f.id} className={open === f.id ? 'is-selected' : undefined}>
                      <td>
                        <button type="button" className="link-cell" onClick={() => set('open', f.id)} aria-haspopup="dialog">
                          <span><strong>{f.name}</strong>{where(f) && <span className="small muted">{where(f)}</span>}</span>
                        </button>
                      </td>
                      <td className="muted">{f.business_capability ?? TERMS.noDomain}</td>
                      <td>{forB.get(f.id)?.join(', ') ?? <span className="muted">Only in A</span>}</td>
                      <td className="actions">{f.evidence_count}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )
      )}

      {side === 'B'
        ? <FeatureOfB id={open} onClose={() => set('open', null)} onChanged={reload} />
        : <FeatureDrawer id={open} onClose={() => set('open', null)} />}
      <AddFeatureDrawer open={adding} appId={(side === 'B' ? source : target)?.id} side={side} projectId={projectId}
                        onClose={() => setAdding(false)} onDone={() => { setAdding(false); reload(); }} />
    </div>
  );
}

/** A feature of B opens the feature panel of its pair; one without a pair (added by hand, not analysed yet) its own card. */
function FeatureOfB({ id, onClose, onChanged }: { id: string | null; onClose: () => void; onChanged: () => void }) {
  const f = useAsync(() => (id ? api.feature(id) : Promise.resolve(undefined)), [id]);
  if (id && f.data?.id === id && !f.data.mapping_id) return <FeatureDrawer id={id} onClose={onClose} />;
  return <FeaturePanel mappingId={id && f.data?.id === id ? f.data.mapping_id : null} onClose={onClose} onChanged={onChanged} />;
}

function FeatureDrawer({ id, onClose }: { id: string | null; onClose: () => void }) {
  const { target } = useProject();
  const [f, setF] = useState<FeatureDetail>();
  const [runs, setRuns] = useState<VerificationRun[]>([]);
  const [error, setError] = useState<string>();
  const repos = useAsync(() => (target ? api.repositories(target.id) : Promise.resolve([] as Repository[])), [target?.id]);

  const load = () => {
    if (!id) return;
    api.feature(id).then(setF).catch((e) => setError(e.message));
    api.featureVerifications(id).then(setRuns).catch(() => undefined);
  };
  useEffect(() => { setF(undefined); setRuns([]); setError(undefined); load(); }, [id]); // eslint-disable-line

  const c = f?.components ?? {};
  return (
    <Drawer open={!!id} onClose={onClose} wide title={f?.name ?? 'Feature'}>
      {error && <div className="note error">{error}</div>}
      {!f && !error && <Loading />}
      {f && (
        <div className="stack">
          <div className="row-wrap">
            <Pill kind="status" value={f.status} />
            <span className="mono small">{f.key}</span>
            <Confidence value={f.confidence} />
            {f.mapping_id && <Link className="link" to={`../features/layers?open=${f.mapping_id}`}>Open mapping</Link>}
          </div>
          {f.description && (
            <ul className="desc-lines">
              {f.description.split(/;\s+/).filter(Boolean).map((line, i) => <li key={i}><DescriptionPart text={line} /></li>)}
            </ul>
          )}
          {f.mapped_from.length > 0 && (
            <p className="small">Equivalent of B feature:{' '}
              {f.mapped_from.map((m) => <Link key={m.mapping_id} className="link" to={`../features/layers?open=${m.mapping_id}`}>{m.name}</Link>)
                .reduce<ReactNode[]>((a, x, i) => (i ? [...a, ', ', x] : [x]), [])}
            </p>
          )}
          <DrawerSection title="Components" icon="overview" bare>
           <div className="comp-grid">
            <Comp title="API endpoints" items={(c.api_endpoints ?? []).map((e: any) => `${e.method} ${e.path}${e.secured ? '  🔒' : ''}`)} mono />
            <Comp title="UI views" items={(c.frontend_routes ?? []).map((r: any) => `${r.path}${r.component ? ` (${r.component})` : ''}`)} mono />
            <Comp title="Data entities" items={(c.data_entities ?? []).map((e: any) => e.table ? `${e.name} → ${e.table}` : e.name)} />
            <Comp title="Integrations" items={(c.integrations ?? []).map((i: any) => `${i.type}: ${i.name}`)} />
            <Comp title="Tests" items={(c.tests ?? []).map((t: any) => t.file)} mono />
            <Comp title="Services" items={c.services ?? []} />
           </div>
          </DrawerSection>
          <DrawerSection title="Evidence" icon="search" bare>
            <EvidenceList items={f.evidence} boxed />
          </DrawerSection>
          <VerificationBox featureId={f.id} repos={repos.data ?? []} runs={runs} onRun={load} />
        </div>
      )}
    </Drawer>
  );
}

function Comp({ title, items, mono }: { title: string; items: string[]; mono?: boolean }) {
  return (
    <div className="comp">
      <h4>{title}</h4>
      {items.length ? <ul>{items.map((x, i) => <li key={i} className={mono ? 'mono small' : 'small'}>{x}</li>)}</ul>
        : <p className="small muted">none</p>}
    </div>
  );
}

export function VerificationBox({ featureId, repos, runs, onRun }: {
  featureId: string; repos: Repository[]; runs: VerificationRun[]; onRun: () => void;
}) {
  const [repo, setRepo] = useState('');
  const [command, setCommand] = useState('');
  const [suite, setSuite] = useState('');
  const [error, setError] = useState<string>();
  const [busy, setBusy] = useState(false);
  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setBusy(true); setError(undefined);
    try {
      await api.verify(featureId, { repository_id: repo || undefined, command, test_suite: suite || undefined });
      setTimeout(onRun, 800);
    } catch (err) { setError((err as Error).message); }
    setBusy(false);
  };
  return (
    <DrawerSection title="Test" icon="verification">
      <p className="small muted">Runs a test command in a repository of A. Only a passing test on the analysed commit makes a
        feature {STATUS_LABEL.FUNCTIONALLY_VERIFIED}.</p>
      <form className="verify-form" onSubmit={submit}>
        <select aria-label="Repository A" value={repo} onChange={(e) => setRepo(e.target.value)}>
          <option value="">Repository A: choose automatically</option>
          {repos.map((r) => <option key={r.id} value={r.id}>{r.name}</option>)}
        </select>
        <input aria-label="Command" required placeholder="e.g. pytest tests/test_accounts.py" value={command}
               onChange={(e) => setCommand(e.target.value)} />
        <input aria-label="Test suite" placeholder="suite (optional)" value={suite} onChange={(e) => setSuite(e.target.value)} />
        <button className="btn primary" disabled={busy}>Run tests</button>
      </form>
      {error && <div className="note error">{error}</div>}
      {runs.length > 0 && <RunsWithLog runs={runs} />}
    </DrawerSection>
  );
}

/** Test runs inside a drawer: picking a run shows its log under the list (a drawer does not open another drawer). */
function RunsWithLog({ runs }: { runs: VerificationRun[] }) {
  const [open, setOpen] = useState<string | null>(null);
  const run = runs.find((r) => r.id === open);
  return (
    <div className="stack">
      <RunList runs={runs} selected={open} onOpen={(r) => setOpen(open === r.id ? null : r.id)} />
      {run?.output && <pre className="log" aria-label="Test log">{run.output}</pre>}
    </div>
  );
}

/** Test runs against application A: what ran, on which commit, when, and the result. Opening a run shows its log. */
export function RunList({ runs, withFeature, selected, onOpen }: {
  runs: VerificationRun[]; withFeature?: boolean; selected?: string | null; onOpen: (r: VerificationRun) => void;
}) {
  const old = (r: VerificationRun) => (r.on_current_snapshot === false && r.commit_sha ? ' · old snapshot' : '');
  return (
    <DataList
      label="Test runs"
      columns={[
        { label: withFeature ? <><SideMark side="A" /> Feature</> : 'Command', width: 'minmax(0, 1fr)' },
        { label: 'Commit A', width: '110px' },
        { label: 'Finished', width: '150px' },
        { label: 'Result', width: '150px', end: true },
      ]}
      rows={runs}
      rowKey={(r) => r.id}
      selected={selected}
      onOpen={onOpen}
      rowTitle={(r) => (r.output ? 'Open the log' : 'No log')}
      cells={(r) => [
        withFeature
          ? <RowMain lead={<IconTile icon="verification" tone={stateOf('run', r.result).tone} />} title={r.feature_name}
                     meta={<><span className="mono">{r.command}</span>{old(r)}</>} />
          : <RowMain title={<span className="mono small">{r.command}</span>} meta={old(r) ? 'old snapshot' : undefined} />,
        <code title={r.commit_sha ?? ''}>{shortSha(r.commit_sha)}</code>,
        <span className="small muted">{fmtDate(r.finished_at)}</span>,
        <Pill kind="run" value={r.result} />,
      ]}
    />
  );
}
