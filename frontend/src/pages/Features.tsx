import { FormEvent, Fragment, ReactNode, useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { api, FeatureDetail, Repository, VerificationRun } from '../api';
import { useAsync, useUrlFilters } from '../hooks';
import { Confidence, DataList, DescriptionPart, Drawer, DrawerSection, Empty, ErrorNote, EvidenceList, FilterBar, IconTile, Loading, PageHeader, Pager, Pill, RowMain, SearchField, Segmented, Select, SideMark, Tag } from '../components/ui';
import { Icon } from '../components/icons';
import { fmtDate, shortSha, stateOf, STATUS_LABEL, TERMS } from '../labels';
import { pageTitle, useProject } from './ProjectLayout';
import { FeaturePanel } from '../components/FeaturePanel';

const LIMIT = 100;

export function FeaturesPage() {
  const { projectId, source, target, dashboard } = useProject();
  const [page, setPage] = useState(1);
  const { params, get, set } = useUrlFilters({ side: 'B' }, () => setPage(1));
  const side = get('side') as 'A' | 'B';
  const app = side === 'B' ? source : target;
  const status = get('status');
  const capability = get('capability');
  const q = get('q');
  const [adding, setAdding] = useState(false);
  const caps = useAsync(() => api.capabilities(projectId), [projectId]);
  const list = useAsync(
    () => (app ? api.features(app.id, { status: status || undefined, capability: capability || undefined, q: q || undefined, page, limit: LIMIT })
      : Promise.resolve(undefined)),
    [app?.id, status, capability, q, page, dashboard?.latest_analysis?.id],
  );
  const open = params.get('open');

  type Item = NonNullable<typeof list.data>['items'][number];
  const byArea = new Map<string, Item[]>();
  list.data?.items.forEach((f) => {
    const k = f.business_capability ?? TERMS.noArea;
    byArea.set(k, [...(byArea.get(k) ?? []), f]);
  });
  const groups = [...byArea.entries()].map(([k, rows]) => ({ key: k, title: k, rows }));

  return (
    <div className="page">
      <PageHeader
        title={pageTitle('features')}
        subtitle="Every feature the tool found in the code of B and of A, by area."
        actions={<button className="btn" onClick={() => setAdding(true)} disabled={!app}><Icon name="plus" size={16} />Add a feature by hand</button>}
      />

      <Segmented label="Application" value={side} onChange={(v) => set('side', v)} options={(['B', 'A'] as const).map((x) => ({
        value: x, label: <><SideMark side={x} /> Found in {x}</>,
      }))} />

      <FilterBar
        search={<SearchField value={q} onChange={(v) => set('q', v)} placeholder="Search by name, key or endpoint" />}
        status={<Select label="Status" value={status} onChange={(v) => set('status', v)}
                        options={[['', 'All'], ...Object.entries(STATUS_LABEL)]} />}
        area={<Select label="Area" value={capability} onChange={(v) => set('capability', v)}
                      options={[['', 'All'], ...(caps.data ?? []).map((c): [string, string] => [c, c])]} />}
        count={list.data && `${list.data.total} ${list.data.total === 1 ? 'feature' : 'features'}`}
      />

      <ErrorNote error={list.error} />
      {list.loading && !list.data && <Loading />}
      {list.data && (
        <DataList
          label="Features"
          columns={[{ label: 'Feature', width: 'minmax(0, 1fr)' }, { label: 'Labels', width: '260px', end: true }, { label: 'Status', width: '150px', end: true }]}
          groups={groups}
          rowKey={(f) => f.id}
          selected={open}
          onOpen={(f) => set('open', f.id)}
          cells={(f) => [
            <RowMain title={f.name} meta={f.description?.split(/;\s+/).filter(Boolean).map((part, i) => <Fragment key={i}>{i > 0 && '; '}<DescriptionPart text={part} /></Fragment>)} />,
            <>
              {f.manual && <Tag tone="wa">Manual</Tag>}
              {f.components?.secured && <Tag title="Authorization rules detected">Authorization</Tag>}
              <Tag mono>{f.evidence_count} evidence</Tag>
            </>,
            <Pill kind="status" value={f.status} />,
          ]}
          empty={(
            <Empty icon="features" title="No features">
              <p>The catalog is built during analysis. If an analysis has already run, change the filters.</p>
            </Empty>
          )}
          footer={list.data.total > LIMIT && (
            <>
              <span>Showing {(page - 1) * LIMIT + 1}&ndash;{Math.min(page * LIMIT, list.data.total)} of {list.data.total}</span>
              <Pager page={page} total={list.data.total} limit={LIMIT} onPage={setPage} />
            </>
          )}
        />
      )}

      {side === 'B'
        ? <FeatureOfB id={open} onClose={() => set('open', null)} onChanged={list.reload} />
        : <FeatureDrawer id={open} onClose={() => set('open', null)} />}
      {app && <AddFeatureDrawer open={adding} appId={app.id} onClose={() => setAdding(false)} onDone={() => { setAdding(false); list.reload(); }} />}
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

function AddFeatureDrawer({ open, appId, onClose, onDone }: { open: boolean; appId: string; onClose: () => void; onDone: () => void }) {
  const [key, setKey] = useState('');
  const [name, setName] = useState('');
  const [cap, setCap] = useState('');
  const [desc, setDesc] = useState('');
  const [error, setError] = useState<string>();
  const submit = async (e: FormEvent) => {
    e.preventDefault();
    try {
      await api.createFeature(appId, { key, name, business_capability: cap || undefined, description: desc || undefined });
      setKey(''); setName(''); setCap(''); setDesc('');
      onDone();
    } catch (err) { setError((err as Error).message); }
  };
  return (
    <Drawer open={open} onClose={onClose} title="Add a feature by hand">
      <form className="stack" onSubmit={submit}>
        <p className="small muted">For a feature the team knows about that the analysis did not find. A feature added by hand stays
          when the next analysis runs.</p>
        <label className="field"><span>Key</span><input required value={key} onChange={(e) => setKey(e.target.value)} placeholder="customer.merge" /></label>
        <label className="field"><span>Name</span><input required value={name} onChange={(e) => setName(e.target.value)} placeholder="Customer — duplicate merging" /></label>
        <label className="field"><span>{TERMS.area}</span><input value={cap} onChange={(e) => setCap(e.target.value)} placeholder="Customer Management" /></label>
        <label className="field"><span>Description</span><textarea rows={3} value={desc} onChange={(e) => setDesc(e.target.value)} /></label>
        {error && <div className="note error">{error}</div>}
        <div className="row-end"><button className="btn primary">Add feature</button></div>
      </form>
    </Drawer>
  );
}
